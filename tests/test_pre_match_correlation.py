"""Tests de la correlación pre-partida vs partida real (R2, report-only).

Reglas que se verifican acá:
- El pareo toma el último run TERMINADO (``finished_at``) en la ventana
  previa al inicio de la sesión; un run que termina después no cuenta.
- El internacional es el probe ``riot_international`` (IPv4 preferido);
  legacy ``riot_public`` y probes sin stats figuran ``None`` (se excluyen,
  no cuentan como 0).
- Pearson solo con n >= 3 y varianza; sin veredicto ni predicción nuevos.
- El use case lee sesiones + runs con los puertos existentes (sin schema).
"""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from gnd.application.pre_match_correlation import (
    PreMatchCorrelationConfig,
    PreMatchCorrelationUseCase,
    correlate_pre_match,
)
from gnd.domain.fakes.fake_live_match_session_repository import (
    FakeLiveMatchSessionRepository,
)
from gnd.domain.fakes.fake_run_history_reader import FakeRunHistoryReader
from gnd.models.diagnostic_run import DiagnosticRun
from gnd.models.latency_stats import LatencyStats
from gnd.models.live_match_session import LiveMatchSession
from gnd.models.pre_match_correlation import (
    CorrelationStat,
    PreMatchCorrelationPair,
)
from gnd.models.probe_result import ProbeOutcomeKind, ProbeResult
from gnd.models.recommendation import Recommendation
from gnd.models.traceroute import TracerouteHop, TracerouteResult


def _stats(avg: float) -> LatencyStats:
    return LatencyStats(
        avg_ms=avg,
        min_ms=max(0.0, avg - 5.0),
        max_ms=avg + 5.0,
        jitter_ms=2.0,
        packet_loss_pct=0.0,
        samples=4,
    )


def _probe(
    provider: str,
    avg: float | None,
    *,
    family: str = "ipv4",
) -> ProbeResult:
    if avg is None:
        return ProbeResult(
            target_name=provider,
            target_ip="203.0.113.1",
            provider=provider,
            outcome=ProbeOutcomeKind.TIMEOUT,
            stats=None,
            timestamp=datetime(2026, 12, 9, 19, 0),
            family=family,
        )
    return ProbeResult(
        target_name=provider,
        target_ip="203.0.113.1",
        provider=provider,
        outcome=ProbeOutcomeKind.SUCCESS,
        stats=_stats(avg),
        timestamp=datetime(2026, 12, 9, 19, 0),
        family=family,
    )


def _run(
    run_id: str,
    *,
    started: datetime,
    finished: datetime,
    score: int = 90,
    verdict: str = "safe_to_play",
    probes: list[ProbeResult] | None = None,
    traceroutes: list[TracerouteResult] | None = None,
) -> DiagnosticRun:
    return DiagnosticRun(
        run_id=run_id,
        started_at=started,
        finished_at=finished,
        probes=probes or [],
        traceroutes=traceroutes or [],
        active_game_server=None,
        recommendation=Recommendation(
            verdict=verdict,
            headline="ok",
            explanation=["ok"],
            responsible_component="unknown",
            score=score,
        ),
    )


def _session(
    started: datetime,
    *,
    session_id: int | None = None,
    spikes: int = 0,
    latency_max: float | None = 100.0,
) -> LiveMatchSession:
    return LiveMatchSession(
        id=session_id,
        game_server_ip="192.207.0.8",
        started_at=started,
        ended_at=started + timedelta(minutes=20),
        spikes_count=spikes,
        latency_avg_ms=latency_max,
        latency_max_ms=latency_max,
    )


def _traceroute(provider: str, culprit: int | None) -> TracerouteResult:
    return TracerouteResult(
        target_provider=provider,
        hops=[TracerouteHop(1, "203.0.113.1", None, 10.0, True)],
        culprit_hop_index=culprit,
    )


SESSION_START = datetime(2026, 12, 9, 20, 0, 0)


class TestPareo:
    def test_toma_el_ultimo_run_terminado_en_ventana(self) -> None:
        session = _session(SESSION_START)
        runs = [
            _run(
                "viejo",
                started=datetime(2026, 12, 9, 19, 30),
                finished=datetime(2026, 12, 9, 19, 31),
            ),
            _run(
                "medio",
                started=datetime(2026, 12, 9, 19, 50),
                finished=datetime(2026, 12, 9, 19, 51),
            ),
            _run(
                "ultimo",
                started=datetime(2026, 12, 9, 19, 55),
                finished=datetime(2026, 12, 9, 19, 56),
            ),
            # Termina DESPUÉS de que arrancó la partida: no era el
            # diagnóstico visible al entrar, no debe parearse.
            _run(
                "tarde",
                started=datetime(2026, 12, 9, 20, 1),
                finished=datetime(2026, 12, 9, 20, 2),
            ),
        ]
        report = correlate_pre_match([session], runs)
        assert report.paired_sessions == 1
        assert report.pairs[0].run_id == "ultimo"
        assert report.pairs[0].gap_seconds == 240.0

    def test_borde_de_ventana_incluido(self) -> None:
        session = _session(SESSION_START)
        runs = [
            _run(
                "borde",
                started=SESSION_START - timedelta(minutes=16),
                finished=SESSION_START - timedelta(minutes=15),
            )
        ]
        report = correlate_pre_match([session], runs)
        assert report.paired_sessions == 1

    def test_sin_run_en_ventana_no_hay_par(self) -> None:
        session = _session(SESSION_START)
        runs = [
            _run(
                "lejos",
                started=datetime(2026, 12, 9, 19, 0),
                finished=datetime(2026, 12, 9, 19, 1),
            )
        ]
        report = correlate_pre_match([session], runs)
        assert report.total_sessions == 1
        assert report.paired_sessions == 0
        assert report.unpaired_sessions == 1
        assert report.coverage_ratio == 0.0
        assert all(c.value is None and c.pairs == 0 for c in report.correlations)

    def test_ventana_configurable(self) -> None:
        session = _session(SESSION_START)
        runs = [
            _run(
                "t",
                started=datetime(2026, 12, 9, 19, 40),
                finished=datetime(2026, 12, 9, 19, 41),
            )
        ]
        assert correlate_pre_match([session], runs).paired_sessions == 0
        wide = PreMatchCorrelationConfig(window_minutes=30.0)
        assert correlate_pre_match([session], runs, wide).paired_sessions == 1


class TestExtraccion:
    def test_internacional_ipv4_preferido_sobre_ipv6(self) -> None:
        run = _run(
            "r",
            started=SESSION_START - timedelta(minutes=5),
            finished=SESSION_START - timedelta(minutes=4),
            probes=[
                _probe("riot_international", 50.0, family="ipv6"),
                _probe("riot_international", 80.0),
            ],
        )
        pair = correlate_pre_match([_session(SESSION_START)], [run]).pairs[0]
        assert pair.international_avg_ms == 80.0

    def test_internacional_timeout_none_no_cero(self) -> None:
        run = _run(
            "r",
            started=SESSION_START - timedelta(minutes=5),
            finished=SESSION_START - timedelta(minutes=4),
            probes=[_probe("riot_international", None)],
        )
        pair = correlate_pre_match([_session(SESSION_START)], [run]).pairs[0]
        assert pair.international_avg_ms is None
        assert pair.international_loss_pct is None

    def test_legacy_riot_public_no_es_internacional(self) -> None:
        run = _run(
            "r",
            started=SESSION_START - timedelta(minutes=5),
            finished=SESSION_START - timedelta(minutes=4),
            probes=[_probe("riot_public", 40.0)],
        )
        pair = correlate_pre_match([_session(SESSION_START)], [run]).pairs[0]
        assert pair.international_avg_ms is None

    def test_hop_culpable_solo_del_internacional(self) -> None:
        run = _run(
            "r",
            started=SESSION_START - timedelta(minutes=5),
            finished=SESSION_START - timedelta(minutes=4),
            traceroutes=[
                _traceroute("riot_cdn_local", 0),
                _traceroute("riot_international", 0),
            ],
        )
        pair = correlate_pre_match([_session(SESSION_START)], [run]).pairs[0]
        assert pair.has_international_traceroute
        assert pair.culprit_hop_index == 0

    def test_sin_traceroute_internacional(self) -> None:
        run = _run(
            "r",
            started=SESSION_START - timedelta(minutes=5),
            finished=SESSION_START - timedelta(minutes=4),
            traceroutes=[_traceroute("riot_cdn_local", 0)],
        )
        pair = correlate_pre_match([_session(SESSION_START)], [run]).pairs[0]
        assert not pair.has_international_traceroute
        assert pair.culprit_hop_index is None


def _dataset(n: int = 4) -> tuple[list[LiveMatchSession], list[DiagnosticRun]]:
    sessions: list[LiveMatchSession] = []
    runs: list[DiagnosticRun] = []
    for i in range(n):
        start = SESSION_START + timedelta(days=i, hours=i)
        sessions.append(
            _session(start, session_id=i + 1, spikes=i, latency_max=100.0 + 10.0 * i)
        )
        runs.append(
            _run(
                f"run-{i}",
                started=start - timedelta(minutes=6),
                finished=start - timedelta(minutes=5),
                score=100 - 10 * i,
                verdict="safe_to_play" if i < 2 else "playable",
                probes=[_probe("riot_international", 10.0 + 10.0 * i)],
                traceroutes=[_traceroute("riot_international", 0 if i == 0 else None)],
            )
        )
    return sessions, runs


class TestCorrelaciones:
    def test_pearson_conocido(self) -> None:
        sessions, runs = _dataset(4)
        report = correlate_pre_match(sessions, runs)
        by_name = {c.name: c for c in report.correlations}
        # score baja mientras latency_max/spikes suben: -1 exacto.
        assert by_name["score pre-partida vs latency_max live"].value == pytest.approx(
            -1.0
        )
        assert by_name["score pre-partida vs spikes live"].value == pytest.approx(-1.0)
        # internacional sube con latency_max/spikes: +1 exacto.
        assert by_name["internacional avg vs latency_max live"].value == pytest.approx(
            1.0
        )
        assert by_name["internacional avg vs spikes live"].value == pytest.approx(1.0)
        assert all(c.pairs == 4 for c in report.correlations)

    def test_pearson_insuficiente_con_n_menor_3(self) -> None:
        sessions, runs = _dataset(2)
        report = correlate_pre_match(sessions, runs)
        assert all(c.value is None and c.pairs == 2 for c in report.correlations)

    def test_pearson_sin_varianza_es_none(self) -> None:
        sessions, runs = _dataset(3)
        sessions = [
            replace(s, latency_max_ms=100.0, latency_avg_ms=100.0) for s in sessions
        ]
        report = correlate_pre_match(sessions, runs)
        by_name = {c.name: c for c in report.correlations}
        assert by_name["score pre-partida vs latency_max live"].value is None
        assert by_name["score pre-partida vs latency_max live"].pairs == 3

    def test_grupos_por_veredicto_hora_y_hop(self) -> None:
        sessions, runs = _dataset(4)
        report = correlate_pre_match(sessions, runs)
        assert [g.label for g in report.verdict_groups] == ["safe_to_play", "playable"]
        assert report.verdict_groups[0].pairs == 2
        assert report.verdict_groups[0].avg_live_spikes == pytest.approx(0.5)
        assert [g.label for g in report.hour_groups] == [
            "20:00",
            "21:00",
            "22:00",
            "23:00",
        ]
        assert [g.label for g in report.culprit_groups] == [
            "con hop culpable",
            "sin hop culpable",
        ]
        assert report.culprit_groups[0].sessions_with_spikes == 0
        assert report.culprit_groups[1].sessions_with_spikes == 3


class TestValidaciones:
    def test_config_rechaza_ventana_cero_y_limite_cero(self) -> None:
        with pytest.raises(ValueError):
            PreMatchCorrelationConfig(window_minutes=0.0)
        with pytest.raises(ValueError):
            PreMatchCorrelationConfig(sessions_limit=0)

    def test_par_rechaza_gap_inconsistente(self) -> None:
        sessions, runs = _dataset(1)
        pair = correlate_pre_match(sessions, runs).pairs[0]
        with pytest.raises(ValueError):
            replace(pair, gap_seconds=pair.gap_seconds + 1.0)

    def test_correlacion_presente_exige_n_3(self) -> None:
        with pytest.raises(ValueError):
            CorrelationStat(name="x", value=0.5, pairs=2)
        ok = CorrelationStat(name="x", value=0.5, pairs=3)
        assert ok.value == 0.5 and math.isfinite(ok.value)  # type: ignore[operator]

    def test_par_es_inmutable(self) -> None:
        sessions, runs = _dataset(1)
        pair = correlate_pre_match(sessions, runs).pairs[0]
        assert isinstance(pair, PreMatchCorrelationPair)
        with pytest.raises(AttributeError):
            pair.score = 1  # type: ignore[misc]


class TestUseCase:
    def test_execute_cruza_sesiones_y_runs_con_fakes(self) -> None:
        repo = FakeLiveMatchSessionRepository()
        repo.save(_session(SESSION_START, spikes=2, latency_max=180.0))
        repo.save(
            _session(SESSION_START + timedelta(days=1), spikes=0, latency_max=90.0)
        )
        runs = [
            _run(
                "pareado",
                started=SESSION_START - timedelta(minutes=4),
                finished=SESSION_START - timedelta(minutes=3),
                probes=[_probe("riot_international", 70.0)],
            )
        ]
        use_case = PreMatchCorrelationUseCase(
            run_history_reader=FakeRunHistoryReader(runs=runs),
            live_session_repository=repo,
        )
        report = use_case.execute()
        assert report.total_sessions == 2
        assert report.paired_sessions == 1
        assert report.coverage_ratio == 0.5
        assert report.pairs[0].international_avg_ms == 70.0

    def test_execute_sin_sesiones_no_lee_runs(self) -> None:
        use_case = PreMatchCorrelationUseCase(
            run_history_reader=FakeRunHistoryReader(runs=[]),
            live_session_repository=FakeLiveMatchSessionRepository(),
        )
        report = use_case.execute()
        assert report.total_sessions == 0
        assert report.paired_sessions == 0
        assert report.coverage_ratio == 0.0
