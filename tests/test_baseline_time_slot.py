"""Tests R3: baseline por franja horaria (report-only) — Fase Mejoras Run Diagnostics.

Invariantes blindados:
- Ventana pico ``[start, end)``: borde inicial inclusivo, final exclusivo;
  ventana que cruza medianoche soportada.
- La franja solo es efectiva (``uses_time_slot``) con ``min_samples``
  muestras SUCCESS y ``min_days`` días distintos; debajo, efectivo = global.
- Nunca mezcla providers ni cuenta mediciones fallidas como 0 (Regla 4.1).
- El alias legacy R1 aplica igual dentro de la franja que en el global.
- El formatter muestra ``--``/fallback cuando la franja no alcanza mínimos.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

import pytest

from gnd.analysis.baseline import compute_baseline, compute_time_slot_baseline
from gnd.application.run_full_diagnostics import (
    DiagnosticParams,
    DiagnosticTargets,
    RunFullDiagnostics,
)
from gnd.config import Thresholds
from gnd.database.schema import ensure_schema
from gnd.database.sqlite_connection_factory import SqliteConnectionFactory
from gnd.database.sqlite_diagnostics_repository import SqliteDiagnosticsRepository
from gnd.domain.fakes.fake_connection_inspector import FakeConnectionInspector
from gnd.domain.fakes.fake_ping_runner import FakePingRunner
from gnd.domain.fakes.fake_traceroute_runner import FakeTracerouteRunner
from gnd.models.historical_baseline import (
    HistoricalBaseline,
    TimeOfDayWindow,
    TimeSlotBaseline,
)
from gnd.ui.sections import _format_time_slot_baselines

WINDOW = TimeOfDayWindow(start="19:00", end="22:30")
REFERENCE_PEAK = datetime(2026, 1, 31, 20, 0)
REFERENCE_OFF_PEAK = datetime(2026, 1, 31, 10, 0)


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    ensure_schema(conn)
    return conn


def _insert(
    conn: sqlite3.Connection,
    run_id: str,
    provider: str,
    avg_ms: float,
    *,
    timestamp: datetime,
    outcome: str = "SUCCESS",
    target_ip: str = "auth.riotgames.com",
) -> None:
    conn.execute(
        """INSERT INTO probe_results
           (run_id, target_name, target_ip, provider, outcome,
            avg_ms, min_ms, max_ms, jitter_ms, packet_loss_pct,
            samples, timestamp)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            run_id,
            f"target-{provider}",
            target_ip,
            provider,
            outcome,
            avg_ms,
            avg_ms,
            avg_ms,
            2.0,
            0.0,
            10,
            timestamp.isoformat(),
        ),
    )


def _seed_peak_and_off_peak(conn: sqlite3.Connection) -> None:
    """10 off-peak a 10 ms (10 días) + 12 pico a 50 ms (6 días, 2/día)."""
    for day in range(10):
        _insert(
            conn,
            f"off-{day}",
            "riot_international",
            10.0,
            timestamp=datetime(2026, 1, 2, 10, 0) + timedelta(days=day),
        )
    for day in range(6):
        base = datetime(2026, 1, 26, 19, 30) + timedelta(days=day)
        _insert(conn, f"peak-a-{day}", "riot_international", 50.0, timestamp=base)
        _insert(
            conn,
            f"peak-b-{day}",
            "riot_international",
            50.0,
            timestamp=base.replace(hour=21, minute=0),
        )


# ── Ventana ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("19:00", "19:00"),
        ("24:00", "22:30"),
        ("19:60", "22:30"),
        ("9:00", "22:30"),
        ("19:00", "22:30:00"),
        ("7pm", "22:30"),
    ],
)
def test_window_rejects_invalid_formats(start: str, end: str) -> None:
    with pytest.raises(ValueError):
        TimeOfDayWindow(start=start, end=end)


def test_window_boundaries_start_inclusive_end_exclusive() -> None:
    assert WINDOW.contains_moment(datetime(2026, 1, 31, 19, 0))
    assert WINDOW.contains_moment(datetime(2026, 1, 31, 22, 29))
    assert not WINDOW.contains_moment(datetime(2026, 1, 31, 22, 30))
    assert not WINDOW.contains_moment(datetime(2026, 1, 31, 18, 59))


def test_window_wrapping_midnight() -> None:
    wrap = TimeOfDayWindow(start="22:00", end="02:00")
    assert wrap.wraps_midnight
    assert wrap.contains_moment(datetime(2026, 1, 31, 22, 0))
    assert wrap.contains_moment(datetime(2026, 2, 1, 1, 59))
    assert not wrap.contains_moment(datetime(2026, 2, 1, 2, 0))
    assert not wrap.contains_moment(datetime(2026, 1, 31, 12, 0))


# ── Cálculo de franja ──────────────────────────────────────────────────


def test_slot_peak_uses_time_slot_when_minimums_met() -> None:
    conn = _conn()
    _seed_peak_and_off_peak(conn)

    result = compute_time_slot_baseline(
        conn,
        "riot_international",
        period_days=30,
        window=WINDOW,
        reference=REFERENCE_PEAK,
    )

    assert result.in_peak
    assert result.slot_baseline.sample_count == 12
    assert result.slot_baseline.avg_ms == pytest.approx(50.0)
    assert result.distinct_days == 6
    assert result.uses_time_slot
    # Global sin mezclar: (10*10 + 12*50) / 22.
    assert result.global_baseline.sample_count == 22
    assert result.global_baseline.avg_ms == pytest.approx(700.0 / 22)


def test_slot_falls_back_when_distinct_days_insufficient() -> None:
    conn = _conn()
    # 12 muestras pico pero todas el mismo día: alcanza n, no días.
    for i in range(12):
        _insert(
            conn,
            f"peak-{i}",
            "google",
            40.0,
            timestamp=datetime(2026, 1, 30, 19, 5) + timedelta(minutes=12 * i),
        )

    result = compute_time_slot_baseline(
        conn, "google", period_days=30, window=WINDOW, reference=REFERENCE_PEAK
    )

    assert result.slot_baseline.sample_count == 12
    assert result.distinct_days == 1
    assert not result.uses_time_slot
    # Fallback: la fuente a mostrar es el global (mismo objeto calculado).
    assert result.global_baseline.sample_count == 12


def test_slot_falls_back_when_samples_insufficient() -> None:
    conn = _conn()
    # 9 muestras pico en 9 días distintos: alcanza días, no n.
    for day in range(9):
        _insert(
            conn,
            f"peak-{day}",
            "google",
            40.0,
            timestamp=datetime(2026, 1, 22, 20, 0) + timedelta(days=day),
        )

    result = compute_time_slot_baseline(
        conn, "google", period_days=30, window=WINDOW, reference=REFERENCE_PEAK
    )

    assert result.slot_baseline.sample_count == 9
    assert result.distinct_days == 9
    assert not result.uses_time_slot


def test_slot_off_peak_uses_complement() -> None:
    conn = _conn()
    _seed_peak_and_off_peak(conn)

    result = compute_time_slot_baseline(
        conn,
        "riot_international",
        period_days=30,
        window=WINDOW,
        reference=REFERENCE_OFF_PEAK,
    )

    assert not result.in_peak
    assert result.bucket_label == "fuera de pico (19:00-22:30)"
    assert result.slot_baseline.sample_count == 10
    assert result.slot_baseline.avg_ms == pytest.approx(10.0)
    assert result.distinct_days == 10
    assert result.uses_time_slot


def test_slot_boundary_timestamps() -> None:
    conn = _conn()
    _insert(conn, "at-start", "google", 10.0, timestamp=datetime(2026, 1, 30, 19, 0))
    _insert(conn, "at-end", "google", 100.0, timestamp=datetime(2026, 1, 30, 22, 30))
    _insert(conn, "before", "google", 100.0, timestamp=datetime(2026, 1, 30, 18, 59))

    peak = compute_time_slot_baseline(
        conn,
        "google",
        period_days=30,
        window=WINDOW,
        reference=datetime(2026, 1, 31, 19, 0),
        min_samples=1,
        min_days=1,
    )
    assert peak.in_peak
    assert peak.slot_baseline.sample_count == 1
    assert peak.slot_baseline.avg_ms == pytest.approx(10.0)

    off_peak = compute_time_slot_baseline(
        conn,
        "google",
        period_days=30,
        window=WINDOW,
        reference=datetime(2026, 1, 31, 22, 30),
        min_samples=1,
        min_days=1,
    )
    assert not off_peak.in_peak
    assert off_peak.slot_baseline.sample_count == 2
    assert off_peak.slot_baseline.avg_ms == pytest.approx(100.0)


def test_slot_excludes_non_success_never_zero() -> None:
    conn = _conn()
    _insert(
        conn,
        "ok",
        "google",
        10.0,
        timestamp=datetime(2026, 1, 30, 20, 0),
    )
    _insert(
        conn,
        "timeout",
        "google",
        999.0,
        timestamp=datetime(2026, 1, 30, 20, 30),
        outcome="TIMEOUT",
    )

    result = compute_time_slot_baseline(
        conn,
        "google",
        period_days=30,
        window=WINDOW,
        reference=REFERENCE_PEAK,
        min_samples=1,
        min_days=1,
    )

    assert result.slot_baseline.sample_count == 1
    assert result.slot_baseline.avg_ms == pytest.approx(10.0)


def test_slot_legacy_alias_applies_by_target_ip() -> None:
    conn = _conn()
    ts = datetime(2026, 1, 30, 20, 0)
    _insert(conn, "legacy-intl", "riot_public", 80.0, timestamp=ts)
    _insert(
        conn,
        "legacy-cdn",
        "riot_public",
        10.0,
        timestamp=ts,
        target_ip="lol.secure.dyn.riotcdn.net",
    )
    _insert(conn, "new-intl", "riot_international", 60.0, timestamp=ts)

    result = compute_time_slot_baseline(
        conn,
        "riot_international",
        period_days=30,
        window=WINDOW,
        reference=REFERENCE_PEAK,
        min_samples=1,
        min_days=1,
        legacy_provider="riot_public",
        legacy_hosts=("auth.riotgames.com",),
    )

    # Solo legacy del grupo internacional (80) + nuevo (60); el CDN no suma.
    assert result.slot_baseline.sample_count == 2
    assert result.slot_baseline.avg_ms == pytest.approx(70.0)


def test_slot_rejects_invalid_minimums() -> None:
    conn = _conn()
    with pytest.raises(ValueError):
        compute_time_slot_baseline(
            conn,
            "google",
            window=WINDOW,
            reference=REFERENCE_PEAK,
            min_samples=0,
        )
    with pytest.raises(ValueError):
        compute_time_slot_baseline(
            conn,
            "google",
            window=WINDOW,
            reference=REFERENCE_PEAK,
            min_days=0,
        )


def test_global_baseline_unchanged_by_slot_window() -> None:
    """Regla de reporte: el global sigue siendo el de siempre (sin franja)."""
    conn = _conn()
    _seed_peak_and_off_peak(conn)

    plain = compute_baseline(conn, "riot_international", 30, now=REFERENCE_PEAK)
    slotted = compute_time_slot_baseline(
        conn,
        "riot_international",
        period_days=30,
        window=WINDOW,
        reference=REFERENCE_PEAK,
    )

    assert slotted.global_baseline == plain


# ── Validaciones de VO / params / config ───────────────────────────────


def _baseline(provider: str, avg_ms: float, n: int) -> HistoricalBaseline:
    return HistoricalBaseline(
        provider=provider,
        period_days=30,
        avg_ms=avg_ms,
        stddev_ms=0.0 if n <= 1 else 1.0,
        sample_count=n,
    )


def test_time_slot_baseline_validates_consistency() -> None:
    with pytest.raises(ValueError):
        TimeSlotBaseline(
            provider="google",
            global_baseline=_baseline("cloudflare", 10.0, 5),
            slot_baseline=_baseline("google", 10.0, 5),
            window=WINDOW,
            in_peak=True,
            distinct_days=5,
            min_samples=10,
            min_days=5,
        )
    with pytest.raises(ValueError):
        TimeSlotBaseline(
            provider="google",
            global_baseline=_baseline("google", 10.0, 5),
            slot_baseline=_baseline("google", 10.0, 5),
            window=WINDOW,
            in_peak=True,
            distinct_days=5,
            min_samples=0,
            min_days=5,
        )


def _params(**overrides: object) -> DiagnosticParams:
    kwargs: dict[str, object] = {
        "ping_count": 8,
        "ping_timeout_ms": 1000,
        "traceroute_max_hops": 30,
        "traceroute_timeout_ms": 1000,
        "baseline_period_days": 30,
        "packet_loss_warning_pct": 1.0,
        "packet_loss_critical_pct": 3.0,
        "jitter_warning_ms": 20.0,
        "jitter_critical_ms": 40.0,
    }
    kwargs.update(overrides)
    return DiagnosticParams(**kwargs)  # type: ignore[arg-type]


def test_diagnostic_params_time_slot_defaults_and_validation() -> None:
    params = _params()
    assert params.baseline_peak_start == "19:00"
    assert params.baseline_peak_end == "22:30"
    assert params.baseline_time_slot_min_samples == 10
    assert params.baseline_time_slot_min_days == 5

    with pytest.raises(ValueError):
        _params(baseline_peak_start="25:00")
    with pytest.raises(ValueError):
        _params(baseline_time_slot_min_samples=0)
    with pytest.raises(ValueError):
        _params(baseline_time_slot_min_days=0)


def test_thresholds_time_slot_defaults() -> None:
    thresholds = Thresholds()
    assert thresholds.baseline_peak_start == "19:00"
    assert thresholds.baseline_peak_end == "22:30"
    assert thresholds.baseline_time_slot_min_samples == 10
    assert thresholds.baseline_time_slot_min_days == 5


# ── Formatter de Historical Comparison ─────────────────────────────────


def test_format_time_slot_baselines_shows_fallback_as_absent() -> None:
    slots = {
        "google": TimeSlotBaseline(
            provider="google",
            global_baseline=_baseline("google", 12.0, 40),
            slot_baseline=_baseline("google", 18.0, 12),
            window=WINDOW,
            in_peak=True,
            distinct_days=6,
            min_samples=10,
            min_days=5,
        ),
        "riot_international": TimeSlotBaseline(
            provider="riot_international",
            global_baseline=_baseline("riot_international", 85.0, 40),
            slot_baseline=_baseline("riot_international", 200.0, 3),
            window=WINDOW,
            in_peak=True,
            distinct_days=2,
            min_samples=10,
            min_days=5,
        ),
    }

    text = "\n".join(_format_time_slot_baselines(slots))

    assert "pico 19:00-22:30" in text
    assert "n>=10" in text and "dias>=5" in text
    assert "18.0ms" in text  # franja google sí alcanza mínimos
    assert "200.0ms" not in text  # franja insuficiente NO se presenta
    assert "global (fallback)" in text


def test_format_time_slot_baselines_empty_is_noop() -> None:
    assert _format_time_slot_baselines({}) == []


# ── Flujo real: execute() end-to-end con DB sembrada ───────────────────


class _FixedPeakClock:
    """Reloj fijo en horario pico para determinismo del flujo completo."""

    @classmethod
    def now(cls) -> datetime:
        return REFERENCE_PEAK


def test_execute_populates_time_slot_baselines_from_seeded_history(
    tmp_path,
) -> None:
    """Etapa 5 lee la DB real sembrada y cachea la franja del run.

    Equivale al flujo de producción (fakes solo en la capa de red):
    un run a las 20:00 con 12 muestras pico a 50 ms en 6 días debe
    mostrar franja pico utilizable, mientras el global sigue mezclando
    pico + off-peak (22 muestras) para score/motor.
    """
    factory = SqliteConnectionFactory(str(tmp_path / "history.db"))
    repository = SqliteDiagnosticsRepository(factory)

    seed_conn = factory.create_connection()
    try:
        _seed_peak_and_off_peak(seed_conn)
        seed_conn.commit()
    finally:
        seed_conn.close()

    use_case = RunFullDiagnostics(
        ping_runner=FakePingRunner(),
        traceroute_runner=FakeTracerouteRunner(),
        connection_inspector=FakeConnectionInspector(),
        repository=repository,
        db_factory=factory,
    )
    targets = DiagnosticTargets(
        gateway_ip="192.168.1.1",
        google_dns="8.8.8.8",
        cloudflare="1.1.1.1",
        quad9="9.9.9.9",
        riot_international=["auth.riotgames.com"],
        game_process_names={"League of Legends.exe"},
    )

    use_case.execute(targets, _params(), clock=_FixedPeakClock)

    slot = use_case.last_time_slot_baselines["riot_international"]
    assert slot.in_peak
    assert slot.slot_baseline.sample_count == 12
    assert slot.slot_baseline.avg_ms == pytest.approx(50.0)
    assert slot.distinct_days == 6
    assert slot.uses_time_slot
    # El global (el que usa score/motor) no cambió: 22 muestras mezcladas.
    global_baseline = use_case.last_baselines["riot_international"]
    assert global_baseline.sample_count == 22
    assert global_baseline.avg_ms == pytest.approx(700.0 / 22)
    assert slot.global_baseline == global_baseline
