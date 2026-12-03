"""Fake in-memory GameLatencySource para tests sin leer logs reales."""

from __future__ import annotations

from gnd.models.game_latency import GameLatencySample


class FakeGameLatencySource:
    """Devuelve la muestra configurada (o ``None``) y registra los calls."""

    def __init__(self, sample: GameLatencySample | None = None) -> None:
        self._sample = sample
        self.calls: list[str | None] = []

    def latest(self, server_ip: str | None = None) -> GameLatencySample | None:
        self.calls.append(server_ip)
        return self._sample
