"""Tests unitarios de ``SqliteLiveMatchSessionRepository`` (Fase 15.4)."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from gnd.database.sqlite_live_match_session_repository import (
    SqliteLiveMatchSessionRepository,
)
from gnd.domain.fakes import FakeDatabaseConnectionFactory
from gnd.domain.ports.live_match_session_repository import (
    LiveMatchSessionRepository,
)
from gnd.models.live_match_session import LiveMatchSession


def _make_session(**overrides) -> LiveMatchSession:
    base = dict(
        game_server_ip="192.207.0.8",
        precision_tier="exact_ip",
        region_tag="NA1",
        started_at=datetime(2026, 11, 29, 20, 0, 0),
        ended_at=datetime(2026, 11, 29, 20, 2, 0),
        samples_count=60,
        spikes_count=2,
        latency_min_ms=40.0,
        latency_max_ms=220.0,
        latency_avg_ms=75.5,
        jitter_avg_ms=8.2,
    )
    base.update(overrides)
    return LiveMatchSession(**base)


def test_repository_implements_protocol():
    conn = sqlite3.connect(":memory:")
    repo = SqliteLiveMatchSessionRepository(FakeDatabaseConnectionFactory(conn))
    assert isinstance(repo, LiveMatchSessionRepository)


def test_save_roundtrip():
    conn = sqlite3.connect(":memory:")
    repo = SqliteLiveMatchSessionRepository(FakeDatabaseConnectionFactory(conn))
    session = _make_session()
    new_id = repo.save(session)
    assert new_id >= 1

    recovered = repo.list_recent(limit=10)
    assert len(recovered) == 1
    r = recovered[0]
    assert r.id == new_id
    assert r.game_server_ip == "192.207.0.8"
    assert r.precision_tier == "exact_ip"
    assert r.region_tag == "NA1"
    assert r.samples_count == 60
    assert r.spikes_count == 2
    assert r.latency_min_ms == 40.0
    assert r.latency_max_ms == 220.0
    assert r.latency_avg_ms == 75.5
    assert r.jitter_avg_ms == 8.2


def test_list_recent_ordering_and_limit():
    conn = sqlite3.connect(":memory:")
    repo = SqliteLiveMatchSessionRepository(FakeDatabaseConnectionFactory(conn))
    s1 = _make_session(started_at=datetime(2026, 11, 29, 19, 0, 0))
    s2 = _make_session(started_at=datetime(2026, 11, 29, 20, 0, 0))
    s3 = _make_session(started_at=datetime(2026, 11, 29, 21, 0, 0))
    repo.save(s1)
    repo.save(s2)
    repo.save(s3)
    recent = repo.list_recent(limit=2)
    assert len(recent) == 2
    assert recent[0].started_at == datetime(2026, 11, 29, 21, 0, 0)
    assert recent[1].started_at == datetime(2026, 11, 29, 20, 0, 0)


def test_nullable_stats():
    conn = sqlite3.connect(":memory:")
    repo = SqliteLiveMatchSessionRepository(FakeDatabaseConnectionFactory(conn))
    session = _make_session(
        latency_min_ms=None,
        latency_max_ms=None,
        latency_avg_ms=None,
        jitter_avg_ms=None,
        precision_tier=None,
        region_tag=None,
    )
    repo.save(session)
    r = repo.list_recent(limit=1)[0]
    assert r.latency_min_ms is None
    assert r.precision_tier is None
    assert r.region_tag is None
