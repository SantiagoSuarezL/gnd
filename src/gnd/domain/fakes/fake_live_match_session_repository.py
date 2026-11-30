"""Fake ``LiveMatchSessionRepository`` para tests sin DB (Fase 15.4)."""

from __future__ import annotations

from gnd.models.live_match_session import LiveMatchSession


class FakeLiveMatchSessionRepository:
    """Implementación in-memory del port para tests."""

    def __init__(self) -> None:
        self.saved: list[LiveMatchSession] = []
        self._next_id = 1

    def save(self, session: LiveMatchSession) -> int:
        assigned = self._next_id
        self._next_id += 1
        # Persistimos una copia con id asignado (el VO es frozen, así que
        # construimos uno nuevo).
        persisted = LiveMatchSession(
            id=assigned,
            game_server_ip=session.game_server_ip,
            precision_tier=session.precision_tier,
            region_tag=session.region_tag,
            started_at=session.started_at,
            ended_at=session.ended_at,
            samples_count=session.samples_count,
            spikes_count=session.spikes_count,
            latency_min_ms=session.latency_min_ms,
            latency_max_ms=session.latency_max_ms,
            latency_avg_ms=session.latency_avg_ms,
            jitter_avg_ms=session.jitter_avg_ms,
        )
        self.saved.append(persisted)
        return assigned

    def list_recent(self, limit: int = 50) -> list[LiveMatchSession]:
        ordered = sorted(
            self.saved,
            key=lambda s: s.started_at or s.id or 0,
            reverse=True,
        )
        return list(ordered[:limit])
