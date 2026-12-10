"""Tests R4: burst probe y percentiles de cola (prototipo opt-in).

Invariantes blindados:
- Percentil nearest-rank; p95 con ~30 muestras es el 29º valor.
- Sin RTTs individuales plomados o con n<10, p95 es ausente (None/--),
  nunca 0 (Regla 4.1/R2.2).
- El baseline de percentiles solo usa corridas burst previas
  (SUCCESS, ipv4, samples >= umbral), con alias legacy R1.
- Con burst activo el count del internacional IPv4 se reemplaza
  (un solo probe persistido); apagado, comportamiento pre-R4.
"""

from __future__ import annotations

import sqlite3
import statistics
from datetime import datetime, timedelta

import pytest

from gnd.analysis.baseline import compute_burst_percentile_baseline
from gnd.analysis.burst import compute_burst_stats, percentile_nearest_rank
from gnd.application.run_full_diagnostics import (
    DiagnosticParams,
    DiagnosticTargets,
    RunFullDiagnostics,
)
from gnd.config import Probes
from gnd.database.schema import ensure_schema
from gnd.database.sqlite_connection_factory import SqliteConnectionFactory
from gnd.database.sqlite_diagnostics_repository import SqliteDiagnosticsRepository
from gnd.domain.fakes.fake_connection_inspector import FakeConnectionInspector
from gnd.domain.fakes.fake_ping_runner import FakePingRunner
from gnd.domain.fakes.fake_traceroute_runner import FakeTracerouteRunner
from gnd.models.burst_latency import BurstLatencyStats, BurstPercentileBaseline
from gnd.models.latency_stats import LatencyStats
from gnd.models.probe_result import ProbeOutcomeKind, ProbeResult
from gnd.network.real_ping_runner import RealPingRunner
from gnd.ui.sections import _format_burst_stats
from tests.conftest import load_fixture

REFERENCE = datetime(2026, 1, 31, 20, 0)
INTL_HOST = "auth.riotgames.com"


def _stats_from_rtts(rtts: tuple[float, ...]) -> LatencyStats:
    return LatencyStats(
        avg_ms=statistics.fmean(rtts),
        min_ms=min(rtts),
        max_ms=max(rtts),
        jitter_ms=statistics.pstdev(rtts) if len(rtts) > 1 else 0.0,
        packet_loss_pct=0.0,
        samples=len(rtts),
        rtt_ms=rtts,
    )


def _probe(rtts: tuple[float, ...]) -> ProbeResult:
    return ProbeResult(
        target_name=f"riot_international:{INTL_HOST}",
        target_ip=INTL_HOST,
        provider="riot_international",
        outcome=ProbeOutcomeKind.SUCCESS,
        stats=_stats_from_rtts(rtts),
        timestamp=REFERENCE,
        family="ipv4",
    )


# ── Percentil nearest-rank ─────────────────────────────────────────────


def test_percentile_nearest_rank_edges() -> None:
    assert percentile_nearest_rank([], 95.0) is None
    assert percentile_nearest_rank([42.0], 95.0) == 42.0
    values = [float(v) for v in range(1, 31)]
    # p95 de 30: rank ceil(0.95*30)=29 -> valor 29. p99/p100 -> maximo.
    assert percentile_nearest_rank(values, 95.0) == 29.0
    assert percentile_nearest_rank(values, 99.0) == 30.0
    assert percentile_nearest_rank(values, 100.0) == 30.0
    assert percentile_nearest_rank(list(reversed(values)), 50.0) == 15.0
    with pytest.raises(ValueError):
        percentile_nearest_rank(values, 0.0)
    with pytest.raises(ValueError):
        percentile_nearest_rank(values, 101.0)


# ── Burst stats de la corrida actual ───────────────────────────────────


def test_compute_burst_stats_p95_and_max() -> None:
    rtts = tuple(float(v) for v in range(100, 130))
    stats = compute_burst_stats(_probe(rtts), requested_count=30)
    assert stats.provider == "riot_international"
    assert stats.family == "ipv4"
    assert stats.requested_count == 30
    assert stats.received_samples == 30
    assert stats.p95_ms == 128.0
    assert stats.max_ms == 129.0
    assert stats.avg_ms == pytest.approx(statistics.fmean(rtts))


def test_compute_burst_stats_timeout_is_absent_not_zero() -> None:
    probe = ProbeResult(
        target_name=f"riot_international:{INTL_HOST}",
        target_ip=INTL_HOST,
        provider="riot_international",
        outcome=ProbeOutcomeKind.TIMEOUT,
        stats=None,
        timestamp=REFERENCE,
    )
    stats = compute_burst_stats(probe, requested_count=30)
    assert stats.received_samples == 0
    assert stats.p95_ms is None
    assert stats.max_ms is None
    assert stats.avg_ms is None


def test_compute_burst_stats_without_plumbed_rtts_has_no_p95() -> None:
    # Fake/stub historico: agregados sin lista individual.
    stats_model = LatencyStats(
        avg_ms=80.0,
        min_ms=70.0,
        max_ms=95.0,
        jitter_ms=5.0,
        packet_loss_pct=0.0,
        samples=30,
    )
    probe = ProbeResult(
        target_name=f"riot_international:{INTL_HOST}",
        target_ip=INTL_HOST,
        provider="riot_international",
        outcome=ProbeOutcomeKind.SUCCESS,
        stats=stats_model,
        timestamp=REFERENCE,
    )
    stats = compute_burst_stats(probe, requested_count=30)
    assert stats.p95_ms is None  # ausente, nunca el promedio/maximo disfrazado
    assert stats.max_ms == 95.0
    assert stats.received_samples == 30


def test_compute_burst_stats_below_min_samples_has_no_p95() -> None:
    stats = compute_burst_stats(
        _probe((10.0, 11.0, 12.0, 13.0, 14.0)), requested_count=30
    )
    assert stats.received_samples == 5
    assert stats.p95_ms is None
    assert stats.max_ms == 14.0


# ── LatencyStats.rtt_ms ────────────────────────────────────────────────


def test_latency_stats_rtt_validation_and_equality() -> None:
    with pytest.raises(ValueError):
        LatencyStats(
            avg_ms=15.0,
            min_ms=10.0,
            max_ms=20.0,
            jitter_ms=5.0,
            packet_loss_pct=0.0,
            samples=2,
            rtt_ms=(10.0,),
        )
    with pytest.raises(ValueError):
        LatencyStats(
            avg_ms=99.0,
            min_ms=10.0,
            max_ms=20.0,
            jitter_ms=5.0,
            packet_loss_pct=0.0,
            samples=2,
            rtt_ms=(10.0, 20.0),
        )
    with_rtts = _stats_from_rtts((10.0, 20.0))
    without = LatencyStats(
        avg_ms=15.0,
        min_ms=10.0,
        max_ms=20.0,
        jitter_ms=5.0,
        packet_loss_pct=0.0,
        samples=2,
    )
    # compare=False: la igualdad historica ignora la lista plomada.
    assert with_rtts == without


class _StubProcess:
    def __init__(self, stdout: str) -> None:
        self._stdout = stdout

    def __call__(self, args: list[str], timeout_ms: int) -> tuple[str, str, int]:
        return (self._stdout, "", 0)


def test_real_ping_runner_plumbs_individual_rtts() -> None:
    runner = RealPingRunner(
        process_runner=_StubProcess(load_fixture("windows_success"))
    )
    result = runner.ping("8.8.8.8", "google_dns", "google", 5, 1000)
    assert result.stats is not None
    assert len(result.stats.rtt_ms) == result.stats.samples == 5
    assert min(result.stats.rtt_ms) == result.stats.min_ms
    assert max(result.stats.rtt_ms) == result.stats.max_ms


# ── Baseline de percentiles solo-desde-burst ───────────────────────────


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    ensure_schema(conn)
    return conn


def _insert_probe(
    conn: sqlite3.Connection,
    run_id: str,
    *,
    provider: str = "riot_international",
    target_ip: str = INTL_HOST,
    outcome: str = "SUCCESS",
    max_ms: float | None,
    samples: int,
    family: str = "ipv4",
    timestamp: datetime,
) -> None:
    conn.execute(
        """INSERT INTO probe_results
           (run_id, target_name, target_ip, provider, outcome,
            avg_ms, min_ms, max_ms, jitter_ms, packet_loss_pct,
            samples, timestamp, family)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            run_id,
            f"target-{provider}",
            target_ip,
            provider,
            outcome,
            max_ms,
            max_ms,
            max_ms,
            2.0,
            0.0,
            samples,
            timestamp.isoformat(),
            family,
        ),
    )


def _seed_burst_history(conn: sqlite3.Connection) -> None:
    # 20 corridas burst califican: max 100..195 paso 5.
    for i in range(20):
        _insert_probe(
            conn,
            f"burst-{i}",
            max_ms=100.0 + 5.0 * i,
            samples=30,
            timestamp=datetime(2026, 1, 5, 20, 0) + timedelta(days=i),
        )
    # Legacy R1 con host del grupo: califica (max 200 -> p95 pasa a 195).
    _insert_probe(
        conn,
        "legacy-burst",
        provider="riot_public",
        max_ms=200.0,
        samples=30,
        timestamp=datetime(2026, 1, 25, 20, 0),
    )
    # Excluidas: normal (samples=8), ipv6, otro provider, no-SUCCESS,
    # fuera de periodo y legacy de host ajeno.
    _insert_probe(
        conn, "normal", max_ms=999.0, samples=8, timestamp=datetime(2026, 1, 26, 20, 0)
    )
    _insert_probe(
        conn,
        "v6",
        max_ms=999.0,
        samples=30,
        family="ipv6",
        timestamp=datetime(2026, 1, 26, 20, 0),
    )
    _insert_probe(
        conn,
        "google",
        provider="google",
        target_ip="8.8.8.8",
        max_ms=999.0,
        samples=30,
        timestamp=datetime(2026, 1, 26, 20, 0),
    )
    _insert_probe(
        conn,
        "timeout",
        outcome="TIMEOUT",
        max_ms=999.0,
        samples=30,
        timestamp=datetime(2026, 1, 26, 20, 0),
    )
    _insert_probe(
        conn,
        "old",
        max_ms=999.0,
        samples=30,
        timestamp=datetime(2025, 12, 1, 20, 0),
    )
    _insert_probe(
        conn,
        "legacy-other-host",
        provider="riot_public",
        target_ip="lol.secure.dyn.riotcdn.net",
        max_ms=999.0,
        samples=30,
        timestamp=datetime(2026, 1, 26, 20, 0),
    )


def test_burst_baseline_only_burst_runs_with_legacy_alias() -> None:
    conn = _conn()
    _seed_burst_history(conn)
    baseline = compute_burst_percentile_baseline(
        conn,
        "riot_international",
        period_days=30,
        now=REFERENCE,
        min_samples_per_run=15,
        min_runs=3,
        legacy_provider="riot_public",
        legacy_hosts=(INTL_HOST,),
    )
    # 21 corridas (20 + legacy): rank ceil(0.95*21)=20 -> 195.
    assert baseline.sample_count == 21
    assert baseline.p95_of_max_ms == 195.0
    assert baseline.uses_baseline


def test_burst_baseline_guards_insufficient_runs_and_empty() -> None:
    conn = _conn()
    empty = compute_burst_percentile_baseline(
        conn,
        "riot_international",
        now=REFERENCE,
        min_samples_per_run=15,
    )
    assert empty.sample_count == 0
    assert empty.p95_of_max_ms is None
    assert not empty.uses_baseline

    _insert_probe(
        conn, "b1", max_ms=100.0, samples=30, timestamp=datetime(2026, 1, 20, 20, 0)
    )
    _insert_probe(
        conn, "b2", max_ms=120.0, samples=30, timestamp=datetime(2026, 1, 21, 20, 0)
    )
    thin = compute_burst_percentile_baseline(
        conn,
        "riot_international",
        now=REFERENCE,
        min_samples_per_run=15,
        min_runs=3,
    )
    assert thin.sample_count == 2
    assert thin.p95_of_max_ms == 120.0  # crudo calculado...
    assert not thin.uses_baseline  # ...pero no presentable como señal


# ── Params / config ────────────────────────────────────────────────────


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


def test_burst_params_defaults_and_validation() -> None:
    params = _params()
    assert params.burst_enabled is False
    assert params.burst_count == 30
    with pytest.raises(ValueError):
        _params(burst_count=0)
    with pytest.raises(ValueError):
        _params(burst_enabled=True, burst_count=9)
    # Apagado no valida el minimo de percentiles (no se usa el burst).
    _params(burst_enabled=False, burst_count=9)
    _params(burst_enabled=True, burst_count=10)

    probes = Probes()
    assert probes.burst_enabled is False
    assert probes.burst_count == 30


# ── Formatter de Historical Comparison ─────────────────────────────────


def _burst_stats(p95: float | None = 128.0) -> BurstLatencyStats:
    return BurstLatencyStats(
        provider="riot_international",
        family="ipv4",
        requested_count=30,
        received_samples=30,
        p95_ms=p95,
        max_ms=129.0,
        avg_ms=114.5,
    )


def _burst_baseline(
    runs: int = 20, p95: float | None = 190.0
) -> BurstPercentileBaseline:
    return BurstPercentileBaseline(
        provider="riot_international",
        period_days=30,
        p95_of_max_ms=p95,
        sample_count=runs,
        min_runs=3,
        min_samples_per_run=15,
    )


def test_format_burst_stats_shows_current_and_reference() -> None:
    text = "\n".join(_format_burst_stats(_burst_stats(), _burst_baseline()))
    assert "Burst internacional" in text
    assert "p95=128.0ms" in text
    assert "max=129.0ms" in text
    assert "n=30/30 (ipv4)" in text
    assert "190.0ms" in text
    assert "n_corridas=20" in text


def test_format_burst_stats_insufficient_baseline_is_absent() -> None:
    text = "\n".join(
        _format_burst_stats(_burst_stats(), _burst_baseline(runs=2, p95=999.0))
    )
    assert "999.0ms" not in text  # crudo insuficiente NO se presenta
    assert "corridas burst n=2 < min=3" in text


def test_format_burst_stats_noop_and_missing_p95() -> None:
    assert _format_burst_stats(None, _burst_baseline()) == []
    text = "\n".join(_format_burst_stats(_burst_stats(p95=None), None))
    assert "p95=--" in text
    assert "sin DB" in text


# ── Flujo real: execute() end-to-end ───────────────────────────────────


class _FixedClock:
    @classmethod
    def now(cls) -> datetime:
        return REFERENCE


def _targets() -> DiagnosticTargets:
    return DiagnosticTargets(
        gateway_ip="192.168.1.1",
        google_dns="8.8.8.8",
        cloudflare="1.1.1.1",
        quad9="9.9.9.9",
        riot_international=[INTL_HOST],
        game_process_names={"League of Legends.exe"},
    )


def test_execute_burst_replaces_international_count(tmp_path) -> None:
    factory = SqliteConnectionFactory(str(tmp_path / "history.db"))
    repository = SqliteDiagnosticsRepository(factory)
    seed_conn = factory.create_connection()
    try:
        # 4 corridas burst previas (max 180..210) + 1 normal excluida.
        for i, mx in enumerate((180.0, 190.0, 200.0, 210.0)):
            _insert_probe(
                seed_conn,
                f"seed-burst-{i}",
                max_ms=mx,
                samples=30,
                timestamp=datetime(2026, 1, 20, 20, 0) + timedelta(days=i),
            )
        _insert_probe(
            seed_conn,
            "seed-normal",
            max_ms=999.0,
            samples=8,
            timestamp=datetime(2026, 1, 24, 20, 0),
        )
        seed_conn.commit()
    finally:
        seed_conn.close()

    ping_runner = FakePingRunner()
    ping_runner.set_result(INTL_HOST, _probe(tuple(float(v) for v in range(100, 130))))
    use_case = RunFullDiagnostics(
        ping_runner=ping_runner,
        traceroute_runner=FakeTracerouteRunner(),
        connection_inspector=FakeConnectionInspector(),
        repository=repository,
        db_factory=factory,
    )
    run = use_case.execute(
        _targets(),
        _params(burst_enabled=True, burst_count=30),
        clock=_FixedClock,
    )

    intl_calls = [c for c in ping_runner.calls if c["provider"] == "riot_international"]
    assert len(intl_calls) == 1
    assert intl_calls[0]["count"] == 30
    other_calls = [c for c in ping_runner.calls if c["provider"] == "google"]
    assert other_calls and other_calls[0]["count"] == 8

    intl_probes = [p for p in run.probes if p.provider == "riot_international"]
    assert len(intl_probes) == 1  # sin probe extra: no hay doble conteo
    assert intl_probes[0].stats is not None
    assert intl_probes[0].stats.samples == 30

    assert use_case.last_burst_stats is not None
    assert use_case.last_burst_stats.p95_ms == 128.0
    assert use_case.last_burst_stats.max_ms == 129.0
    assert use_case.last_burst_baseline is not None
    assert use_case.last_burst_baseline.sample_count == 4
    assert use_case.last_burst_baseline.p95_of_max_ms == 210.0
    assert use_case.last_burst_baseline.uses_baseline


def test_execute_burst_disabled_keeps_normal_count(tmp_path) -> None:
    factory = SqliteConnectionFactory(str(tmp_path / "history.db"))
    repository = SqliteDiagnosticsRepository(factory)
    ping_runner = FakePingRunner()
    use_case = RunFullDiagnostics(
        ping_runner=ping_runner,
        traceroute_runner=FakeTracerouteRunner(),
        connection_inspector=FakeConnectionInspector(),
        repository=repository,
        db_factory=factory,
    )
    use_case.execute(_targets(), _params(), clock=_FixedClock)

    intl_calls = [c for c in ping_runner.calls if c["provider"] == "riot_international"]
    assert len(intl_calls) == 1
    assert intl_calls[0]["count"] == 8
    assert use_case.last_burst_stats is None
    assert use_case.last_burst_baseline is None
