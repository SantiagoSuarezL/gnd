"""Protocolo ``LiveMatchSessionRepository`` — persistencia de sesiones de
monitoreo en vivo (Fase 15.4).

Define el contrato que la capa de aplicación (``LiveMatchMonitor``) usa
para persistir el resumen de una sesión al finalizar una partida, sin
conocer detalles de SQLite.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from gnd.models.live_match_session import LiveMatchSession


@runtime_checkable
class LiveMatchSessionRepository(Protocol):
    """Puerto de persistencia para sesiones de monitoreo en vivo."""

    def save(self, session: LiveMatchSession) -> int:
        """Persiste ``session`` y devuelve el id asignado (PK)."""
        ...

    def list_recent(self, limit: int = 50) -> list[LiveMatchSession]:
        """Devuelve las ``limit`` sesiones más recientes (desc por started_at)."""
        ...
