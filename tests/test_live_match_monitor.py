"""Tests unitarios de ``application/live_match_monitor`` (Fase 15).

Usan fakes y intervalos cortos. No tocan red ni LCU real.
"""

from __future__ import annotations

import time

from gnd.application.live_match_monitor import LiveMatchConfig, LiveMatchMonitor
from gnd.domain.fakes.fake_lockfile_reader import FakeLockfileReader
from gnd.domain.fakes.fake_notifier import FakeDesktopNotifier
from gnd.domain.fakes.fake_ping_runner import FakePingRunner
from gnd.models.gameflow_session import GameflowSession
from gnd.models.latency_stats import LatencyStats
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
