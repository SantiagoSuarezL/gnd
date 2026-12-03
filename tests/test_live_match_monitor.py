"""Tests unitarios de ``application/live_match_monitor`` (Fase 15).

Usan fakes y intervalos cortos. No tocan red ni LCU real.
"""

from __future__ import annotations

import time
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from gnd.application.live_match_monitor import LiveMatchConfig, LiveMatchMonitor
from gnd.domain.fakes.fake_connectivity_probe import FakeConnectivityProbe
from gnd.domain.fakes.fake_game_latency_source import FakeGameLatencySource
from gnd.domain.fakes.fake_live_match_session_repository import (
    FakeLiveMatchSessionRepository,
)
from gnd.domain.fakes.fake_lockfile_reader import FakeLockfileReader
from gnd.domain.fakes.fake_notifier import FakeDesktopNotifier
from gnd.domain.fakes.fake_ping_runner import FakePingRunner
from gnd.models.game_latency import GameLatencySample
from gnd.models.gameflow_session import GameflowSession
from gnd.models.latency_stats import LatencyStats
from gnd.models.live_match_session import LiveMatchSession
from gnd.models.lockfile_data import LockfileData
from gnd.models.probe_result import ProbeOutcomeKind, ProbeResult


def _lockfile() -> LockfileData:
    return LockfileData(
        process_name="LeagueClient",
        pid=4242,
        port=51234,
        password="secret",
        protocol="remoting-auth-token",
    )


def _session(
    phase: str, ip: str | None = "203.0.113.9", port: int | None = 5100
) -> GameflowSession:
    return GameflowSession(
        phase=phase,
        region_tag="LA1",
        server_ip=ip,
        server_port=port,
    )


def _probe(latency: float) -> ProbeResult:
    return ProbeResult(
        target_name="riot_game_server",
        target_ip="203.0.113.9",
        provider="riot_game_server",
        outcome=ProbeOutcomeKind.SUCCESS,
        stats=LatencyStats(
            avg_ms=latency,
            min_ms=latency,
            max_ms=latency,
            jitter_ms=1.0,
            packet_loss_pct=0.0,
            samples=1,
        ),
        timestamp=__import__("datetime").datetime.now(),
    )


class _SeqLcu:
    """LCU fake que devuelve una secuencia de phases y luego Lobby."""

    def __init__(self, phases: list[str]) -> None:
        self._phases = list(phases)
        self._idx = 0
        self.get_session_calls: list[LockfileData] = []

    def get_gameflow_session(self, lockfile: LockfileData) -> GameflowSession | None:
        self.get_session_calls.append(lockfile)
        if self._idx < len(self._phases):
            phase = self._phases[self._idx]
            self._idx += 1
        else:
            phase = "Lobby"
        if phase == "InProgress":
            return _session("InProgress")
        return _session(phase, ip=None, port=None)


def test_monitor_arranca_y_detiene_sin_crash() -> None:
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    lcu = _SeqLcu(["Lobby"])
    ping = FakePingRunner()
    notifier = FakeDesktopNotifier()
    cfg = LiveMatchConfig(poll_interval_seconds=0.01, ping_interval_seconds=0.01)
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=ping,
        notifier=notifier,
        config=cfg,
    )
    mon.start()
    time.sleep(0.1)
    mon.stop()
    assert not mon.is_running


def test_monitor_detecta_pico_y_notifica() -> None:
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    # InProgress dos veces (ping + poll) luego Lobby
    lcu = _SeqLcu(["InProgress", "InProgress", "InProgress", "Lobby"])
    ping = FakePingRunner()
    ping.set_default_result(_probe(400.0))  # pico
    notifier = FakeDesktopNotifier()
    statuses: list = []
    cfg = LiveMatchConfig(
        poll_interval_seconds=0.01,
        ping_interval_seconds=0.01,
        spike_threshold_ms=150.0,
        spike_min_samples=1,
        alert_cooldown_seconds=0.0,
    )
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=ping,
        notifier=notifier,
        config=cfg,
        on_status=lambda s: statuses.append(s),
    )
    mon.start()
    time.sleep(0.3)
    mon.stop()
    # Hubo al menos una alerta de pico.
    assert len(notifier.notifications) >= 1
    assert any("Pico" in n.title for n in notifier.notifications)


def test_monitor_resumen_al_finalizar() -> None:
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    lcu = _SeqLcu(["InProgress", "Lobby"])
    ping = FakePingRunner()
    ping.set_default_result(_probe(20.0))
    notifier = FakeDesktopNotifier()
    cfg = LiveMatchConfig(
        poll_interval_seconds=0.01,
        ping_interval_seconds=0.01,
        spike_min_samples=10,  # no pico
    )
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=ping,
        notifier=notifier,
        config=cfg,
    )
    mon.start()
    time.sleep(0.2)
    mon.stop()
    # Notificacion de finalizacion.
    assert any(
        "finalizada" in n.title.lower() or "Partida" in n.title
        for n in notifier.notifications
    )


# ── Regresión Fase A+B: `stats is None` no es `disconnected` ───────────


def _no_stats_probe(outcome: ProbeOutcomeKind) -> ProbeResult:
    return ProbeResult(
        target_name="riot_game_server",
        target_ip="203.0.113.9",
        provider="riot_game_server",
        outcome=outcome,
        stats=None,
        timestamp=__import__("datetime").datetime.now(),
    )


def test_stats_none_does_not_trigger_disconnected() -> None:
    """Regresión `SIN CONECTIVIDAD` falso: `stats is None` no dispara disconnected.

    `riot_game_server` no responde ICMP (`TIMEOUT`, stats=None). Con
    conectividad real (sonda independiente ok + LCU ok), N señales seguidas
    sin latencia NO deben poner `disconnected`. Bug original Fase 15.5.1.
    """
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    lcu = _SeqLcu(["InProgress"] * 100)
    ping = FakePingRunner()
    ping.set_default_result(_no_stats_probe(ProbeOutcomeKind.TIMEOUT))
    notifier = FakeDesktopNotifier()
    statuses: list = []
    cfg = LiveMatchConfig(
        poll_interval_seconds=0.01,
        ping_interval_seconds=0.01,
        disconnect_after_failures=1,  # si contara `stats is None`, dispararía
    )
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=ping,
        notifier=notifier,
        config=cfg,
        on_status=lambda s: statuses.append(s.state),
        connectivity_probe=FakeConnectivityProbe(connected=True),
    )
    mon.start()
    time.sleep(0.15)
    mon.stop()
    assert not any(s == "disconnected" for s in statuses)
    assert not any("Sin conectividad" in n.title for n in notifier.notifications)


def test_filtered_not_counted_as_connectivity_failure() -> None:
    """`FILTERED` (host vivo, probe bloqueado, Protocolo 2) no dispara disconnected."""
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    lcu = _SeqLcu(["InProgress"] * 100)
    ping = FakePingRunner()
    ping.set_default_result(_no_stats_probe(ProbeOutcomeKind.FILTERED))
    notifier = FakeDesktopNotifier()
    statuses: list = []
    cfg = LiveMatchConfig(
        poll_interval_seconds=0.01,
        ping_interval_seconds=0.01,
        disconnect_after_failures=1,
    )
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=ping,
        notifier=notifier,
        config=cfg,
        on_status=lambda s: statuses.append(s.state),
        connectivity_probe=FakeConnectivityProbe(connected=True),
    )
    mon.start()
    time.sleep(0.15)
    mon.stop()
    assert not any(s == "disconnected" for s in statuses)


def test_disconnected_and_reconnected_via_connectivity_probe() -> None:
    """Sin conectividad real (sonda falla) → disconnected; al volver → recovered."""
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    lcu = _SeqLcu(["InProgress"] * 100)
    ping = FakePingRunner()  # latencia ok; la señal de conectividad es la sonda
    notifier = FakeDesktopNotifier()
    statuses: list = []
    probe = FakeConnectivityProbe(connected=True)
    cfg = LiveMatchConfig(
        poll_interval_seconds=0.01,
        ping_interval_seconds=0.01,
        disconnect_after_failures=1,
        recover_after_successes=1,
    )
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=ping,
        notifier=notifier,
        config=cfg,
        on_status=lambda s: statuses.append(s.state),
        connectivity_probe=probe,
    )
    mon.start()
    time.sleep(0.1)
    probe.set_connected(False)
    time.sleep(0.15)
    assert any(s == "disconnected" for s in statuses)
    assert any("Sin conectividad" in n.title for n in notifier.notifications)
    probe.set_connected(True)
    time.sleep(0.15)
    mon.stop()
    assert any("Conectividad restaurada" in n.title for n in notifier.notifications)


# ── Fase 16 / Opción B: RTT real desde logs del juego ──────────────────


def _gls(
    rtt: float = 72.0, high: float | None = None, game_time_ms: int = 12000
) -> GameLatencySample:
    return GameLatencySample(
        rtt_ms=rtt,
        jitter_ms=3.0,
        latency_min_ms=rtt,
        latency_max_ms=high if high is not None else rtt,
        packet_loss_pct=0.0,
        game_time_ms=game_time_ms,
        observed_at=__import__("datetime").datetime.now(),
    )


def test_monitor_usa_rtt_real_del_juego_y_no_pinguea() -> None:
    """Con GameLatencySource, la latencia viene del log (sin ICMP)."""
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    lcu = _SeqLcu(["InProgress"] * 100)
    ping = FakePingRunner()
    source = FakeGameLatencySource(_gls(72.0))
    snapshots: list = []
    cfg = LiveMatchConfig(poll_interval_seconds=0.01, ping_interval_seconds=0.01)
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=ping,
        config=cfg,
        game_latency_source=source,
        on_status=lambda s: snapshots.append(
            (s.state, s.last_latency_ms, s.latency_source, s.samples)
        ),
    )
    mon.start()
    time.sleep(0.15)
    mon.stop()

    assert ping.calls == []
    assert any(
        state == "monitoring" and lat == 72.0 and src == "game_log"
        for state, lat, src, _ in snapshots
    )
    # Una sola ventana leída muchas veces: no infla `samples`.
    assert max(samples for *_, samples in snapshots) == 1


def test_monitor_alerta_pico_desde_max_de_ventana() -> None:
    """`latency_max_ms` de la ventana detecta un pico transitorio."""
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    lcu = _SeqLcu(["InProgress"] * 100)
    notifier = FakeDesktopNotifier()
    source = FakeGameLatencySource(_gls(60.0, high=400.0))
    cfg = LiveMatchConfig(
        poll_interval_seconds=0.01,
        ping_interval_seconds=0.01,
        spike_threshold_ms=150.0,
        spike_min_samples=2,  # la ventana ya es un agregado: requiere 1
        alert_cooldown_seconds=0.0,
    )
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=FakePingRunner(),
        notifier=notifier,
        config=cfg,
        game_latency_source=source,
    )
    mon.start()
    time.sleep(0.15)
    mon.stop()
    assert any("Pico" in n.title for n in notifier.notifications)


def test_sin_ventana_fresca_no_inventa_latencia() -> None:
    """Fuente sin muestra (inicio de partida/log ausente) ⇒ -- y sin ICMP."""
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    lcu = _SeqLcu(["InProgress"] * 100)
    ping = FakePingRunner()  # devolvería 10 ms si se llamara
    source = FakeGameLatencySource(None)
    snapshots: list = []
    cfg = LiveMatchConfig(poll_interval_seconds=0.01, ping_interval_seconds=0.01)
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=ping,
        config=cfg,
        game_latency_source=source,
        on_status=lambda s: snapshots.append((s.state, s.last_latency_ms)),
    )
    mon.start()
    time.sleep(0.15)
    mon.stop()
    assert ping.calls == []
    assert any(state == "monitoring" and lat is None for state, lat in snapshots)


def test_flag_conectividad_pinguea_aunque_haya_rtt_del_juego() -> None:
    """`use_game_server_icmp_as_connectivity` conserva el `outcome` ICMP."""
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    lcu = _SeqLcu(["InProgress"] * 100)
    ping = FakePingRunner()
    ping.set_default_result(_no_stats_probe(ProbeOutcomeKind.TIMEOUT))
    source = FakeGameLatencySource(_gls(72.0))
    cfg = LiveMatchConfig(
        poll_interval_seconds=0.01,
        ping_interval_seconds=0.01,
        use_game_server_icmp_as_connectivity=True,
        disconnect_after_failures=99,  # no interferir con la aserción
    )
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=ping,
        config=cfg,
        game_latency_source=source,
    )
    mon.start()
    time.sleep(0.15)
    mon.stop()
    assert ping.calls  # se pingueó por el flag de conectividad


# ── Fase 16.1 / Fase A: assessment abierto desde el buffer del monitor ─


def _session_row(avg_ms: float) -> LiveMatchSession:
    return LiveMatchSession(
        game_server_ip="203.0.113.9",
        region_tag="LA1",
        started_at=datetime(2026, 11, 29, 20, 0, 0),
        ended_at=datetime(2026, 11, 29, 20, 30, 0),
        samples_count=60,
        latency_avg_ms=avg_ms,
    )


def _monitor_with_buffer(
    samples: list[GameLatencySample],
    *,
    repository=None,
    state: str = "monitoring",
) -> LiveMatchMonitor:
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=_SeqLcu(["Lobby"]),  # type: ignore[arg-type]
        ping_runner=FakePingRunner(),
        repository=repository,
        config=LiveMatchConfig(poll_interval_seconds=0.01, ping_interval_seconds=0.01),
    )
    mon._update_status(state=state)
    for sample in samples:
        mon._append_sample(sample)
    return mon


def _timed_samples(count: int, *, rtt: float = 78.0, step: int = 10):
    start = datetime.now() - timedelta(seconds=step * count)
    return [
        GameLatencySample(
            rtt_ms=rtt,
            latency_max_ms=rtt,
            jitter_ms=3.0,
            packet_loss_pct=0.0,
            game_time_ms=i,
            observed_at=start + timedelta(seconds=step * i),
        )
        for i in range(count)
    ]


def test_assess_match_sin_buffer_es_sin_datos() -> None:
    mon = _monitor_with_buffer([])
    assert mon.assess_match().overall.verdict == "sin_datos"


def test_assess_match_estable_con_12_ventanas() -> None:
    mon = _monitor_with_buffer([_gls(78.0, game_time_ms=i) for i in range(12)])
    result = mon.assess_match()
    assert result.overall.verdict == "estable"
    assert result.overall.windows == 12
    assert result.overall.duration_seconds == 120.0
    assert result.recent is None  # ventana corta: no hay bloque reciente


def test_assess_match_desconectado_es_no_ranked() -> None:
    mon = _monitor_with_buffer([], state="disconnected")
    assert mon.assess_match().overall.verdict == "no_ranked"


def test_assess_match_ignora_ventanas_viejas() -> None:
    old = datetime.now() - timedelta(hours=2)
    samples = [
        GameLatencySample(
            rtt_ms=78.0,
            latency_max_ms=78.0,
            game_time_ms=i,
            observed_at=old,
        )
        for i in range(12)
    ]
    mon = _monitor_with_buffer(samples)
    assert mon.assess_match().overall.verdict == "sin_datos"


def test_assess_match_usa_baseline_del_repositorio() -> None:
    repo = FakeLiveMatchSessionRepository()
    for _ in range(3):
        repo.save(_session_row(40.0))
    mon = _monitor_with_buffer(
        [_gls(140.0, game_time_ms=i) for i in range(12)],
        repository=repo,
    )
    result = mon.assess_match().overall
    assert result.baseline_avg_ms == 40.0
    assert result.verdict == "riesgo"


def test_assess_match_repositorio_roto_no_propaga() -> None:
    class _BrokenRepo:
        def list_recent(self, limit: int = 50):  # noqa: ANN201
            raise RuntimeError("db caída")

        def save(self, session):  # noqa: ANN001, ANN201
            return 0

    mon = _monitor_with_buffer(
        [_gls(78.0, game_time_ms=i) for i in range(12)],
        repository=_BrokenRepo(),
    )
    result = mon.assess_match().overall
    assert result.verdict == "estable"
    assert result.baseline_avg_ms is None


def test_assess_match_ventana_abierta_cubre_toda_la_partida() -> None:
    """El usuario no cortó a los 120 s: la ventana sigue hasta la última."""
    mon = _monitor_with_buffer(_timed_samples(60))  # 10 minutos
    result = mon.assess_match()
    assert result.overall.windows == 60
    assert result.overall.duration_seconds == pytest.approx(600.0)
    assert result.overall.verdict == "estable"
    # Y además trae el bloque reciente de 120 s.
    assert result.recent is not None
    assert result.recent.duration_seconds == 120.0
    assert result.recent.windows == 12
    assert result.recent.verdict == "estable"


def test_assess_match_ventana_larga_expone_racha_reciente() -> None:
    """Una racha mala al final no se diluye en el promedio de 20 minutos."""
    samples = _timed_samples(120, rtt=78.0)
    for sample in samples[-12:]:
        samples[samples.index(sample)] = replace(
            sample, rtt_ms=250.0, latency_max_ms=250.0
        )
    mon = _monitor_with_buffer(samples)
    result = mon.assess_match()
    assert result.overall.verdict == "estable"
    assert result.recent is not None
    assert result.recent.verdict == "no_ranked"


def test_assess_match_hueco_del_log_baja_la_cobertura() -> None:
    """Un hueco real de 5 minutos no puede pasar como 100% de cobertura."""
    first = _timed_samples(11, step=10)
    start = first[-1].observed_at + timedelta(minutes=5)
    assert start is not None
    second = [
        GameLatencySample(
            rtt_ms=78.0,
            latency_max_ms=78.0,
            game_time_ms=100 + i,
            observed_at=start + timedelta(seconds=10 * i),
        )
        for i in range(10)
    ]
    mon = _monitor_with_buffer(first + second)
    result = mon.assess_match().overall
    assert result.windows == 21
    assert result.duration_seconds == pytest.approx(500.0)
    assert result.coverage_ratio < 0.5
    assert result.verdict == "insuficiente"


def test_buffer_sostiene_una_partida_larga() -> None:
    mon = _monitor_with_buffer([])
    assert mon._recent_samples.maxlen is not None
    assert mon._recent_samples.maxlen >= 360  # 1 h a 10 s/ventana


def test_supports_live_assessment_solo_con_logs_del_juego() -> None:
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    base = {
        "lockfile_reader": lf,
        "lcu_client": _SeqLcu(["Lobby"]),  # type: ignore[arg-type]
        "ping_runner": FakePingRunner(),
    }
    con_logs = LiveMatchMonitor(
        game_latency_source=FakeGameLatencySource(_gls(72.0)), **base
    )
    sin_logs = LiveMatchMonitor(**base)
    assert con_logs.supports_live_assessment is True
    assert sin_logs.supports_live_assessment is False
