"""Tests de persistencia del LiveMatchMonitor (Fase 15.4)."""

from __future__ import annotations

import time

from gnd.application.live_match_monitor import LiveMatchConfig, LiveMatchMonitor
from gnd.domain.fakes.fake_live_match_session_repository import (
    FakeLiveMatchSessionRepository,
)
from gnd.domain.fakes.fake_lockfile_reader import FakeLockfileReader
from gnd.domain.fakes.fake_ping_runner import FakePingRunner
from tests.test_live_match_monitor import (
    _lockfile,
    _probe,
    _SeqLcu,
)


def test_persiste_sesion_al_finalizar_partida():
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    lcu = _SeqLcu(["InProgress", "InProgress", "Lobby"])
    ping = FakePingRunner()
    ping.set_default_result(_probe(80.0))
    repo = FakeLiveMatchSessionRepository()
    cfg = LiveMatchConfig(
        poll_interval_seconds=0.01,
        ping_interval_seconds=0.01,
    )
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=ping,
        repository=repo,
        config=cfg,
    )
    mon.start()
    time.sleep(0.2)
    mon.stop()
    assert len(repo.saved) == 1
    s = repo.saved[0]
    assert s.game_server_ip == "203.0.113.9"
    assert s.samples_count >= 1


def test_no_persiste_sin_repository():
    lf = FakeLockfileReader()
    lf.set_result(_lockfile())
    lcu = _SeqLcu(["InProgress", "InProgress", "Lobby"])
    ping = FakePingRunner()
    ping.set_default_result(_probe(80.0))
    cfg = LiveMatchConfig(
        poll_interval_seconds=0.01,
        ping_interval_seconds=0.01,
    )
    mon = LiveMatchMonitor(
        lockfile_reader=lf,
        lcu_client=lcu,  # type: ignore[arg-type]
        ping_runner=ping,
        config=cfg,
    )
    mon.start()
    time.sleep(0.2)
    mon.stop()
    # no crash
    assert True
