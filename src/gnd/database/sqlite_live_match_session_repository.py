"""Adaptador SQLite para ``LiveMatchSessionRepository`` (Fase 15.4)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from gnd.domain.ports.database import DatabaseConnectionFactory
from gnd.models.live_match_session import LiveMatchSession


class SqliteLiveMatchSessionRepository:
    """Persiste sesiones de monitoreo en vivo en SQLite.

    Pide una conexión nueva por operación vía la factory (Regla 9.1) y
    NO la cierra (la factory es dueña del lifecycle — Regla 10.3).
    """

    def __init__(self, db_factory: DatabaseConnectionFactory) -> None:
        self._db_factory = db_factory
        # Pre-warm: asegura schema (idempotente).
        conn = db_factory.create_connection()
        from gnd.database.schema import ensure_schema

        ensure_schema(conn)

    def save(self, session: LiveMatchSession) -> int:
        conn = self._db_factory.create_connection()
        cur = conn.execute(
            """
            INSERT INTO live_match_sessions (
                game_server_ip, precision_tier, region_tag, started_at, ended_at,
                samples_count, spikes_count, latency_min_ms, latency_max_ms,
                latency_avg_ms, jitter_avg_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session.game_server_ip,
                session.precision_tier,
                session.region_tag,
                _dt_to_str(session.started_at),
                _dt_to_str(session.ended_at),
                session.samples_count,
                session.spikes_count,
                session.latency_min_ms,
                session.latency_max_ms,
                session.latency_avg_ms,
                session.jitter_avg_ms,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    def list_recent(self, limit: int = 50) -> list[LiveMatchSession]:
        conn = self._db_factory.create_connection()
        cur = conn.execute(
            """
            SELECT id, game_server_ip, precision_tier, region_tag, started_at,
                   ended_at, samples_count, spikes_count, latency_min_ms,
                   latency_max_ms, latency_avg_ms, jitter_avg_ms
            FROM live_match_sessions
            ORDER BY started_at DESC
            LIMIT ?
            """,
            (limit,),
        )
        rows = cur.fetchall()
        return [_row_to_session(r) for r in rows]


def _dt_to_str(dt: datetime | None) -> str:
    if dt is None:
        return ""
    return dt.isoformat()


def _row_to_session(row: Any) -> LiveMatchSession:
    return LiveMatchSession(
        id=row[0],
        game_server_ip=row[1],
        precision_tier=row[2],
        region_tag=row[3],
        started_at=datetime.fromisoformat(row[4]) if row[4] else None,
        ended_at=datetime.fromisoformat(row[5]) if row[5] else None,
        samples_count=row[6],
        spikes_count=row[7],
        latency_min_ms=row[8],
        latency_max_ms=row[9],
        latency_avg_ms=row[10],
        jitter_avg_ms=row[11],
    )
