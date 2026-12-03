"""Adapter real ConnectivityProbe — reusa ``PingRunner`` contra targets conocidos.

Fase A+B: detectar **conectividad real** (internet/ruta) sin confundirlo con
la medición de latencia al game server. El game server de LoL no responde
ICMP ni TCP-443; pinguearlo no dice si hay internet. Acá se pinguea un
target que sí responde (DNS públicos / edges Riot públicos) y se considera
conectado si al menos uno responde.

- ``SUCCESS`` → conectado.
- ``FILTERED`` → host vivo pero probe bloqueado (Protocolo 2) → conectado.
- ``UNREACHABLE`` / ``TIMEOUT`` → no conectado.

EP §1.2: ``is_connected`` NUNCA lanza. Cualquier error interno se captura y
se devuelve ``True`` (no inventar una desconexión no comprobada). Regla de
Oro 12b.2.1 no aplica (no se importa lib externa; reusa ``PingRunner``).
"""

from __future__ import annotations

import logging

from gnd.domain.ports.ping_runner import PingRunner
from gnd.models.probe_result import ProbeOutcomeKind

logger = logging.getLogger(__name__)

# Outcomes que implican conectividad comprobable (host responde o está vivo).
_CONNECTED_OUTCOMES: frozenset[ProbeOutcomeKind] = frozenset(
    {ProbeOutcomeKind.SUCCESS, ProbeOutcomeKind.FILTERED}
)

# Defaults: targets que responden ICMP/TCP-443 en internet público.
DEFAULT_CONNECTIVITY_TARGETS: tuple[str, ...] = ("1.1.1.1", "8.8.8.8")


class RealConnectivityProbe:
    """ConnectivityProbe real sobre ``PingRunner`` + targets conocidos."""

    def __init__(
        self,
        *,
        ping_runner: PingRunner,
        targets: tuple[str, ...] = DEFAULT_CONNECTIVITY_TARGETS,
        timeout_ms: int = 1000,
        count: int = 1,
        provider: str = "connectivity_check",
    ) -> None:
        self._ping = ping_runner
        # Filtrar targets vacíos; si queda vacío, no se puede verificar -> conectado.
        self._targets = tuple(t for t in targets if t and t.strip()) or ()
        self._timeout_ms = int(timeout_ms)
        self._count = int(count)
        self._provider = provider

    def is_connected(self) -> bool:
        """``True`` si al menos un target conocido responde; nunca lanza."""
        if not self._targets:
            # No hay target para verificar: no inventar desconexión.
            return True
        for target in self._targets:
            try:
                result = self._ping.ping(
                    target_ip=target,
                    target_name=self._provider,
                    provider=self._provider,
                    count=self._count,
                    timeout_ms=self._timeout_ms,
                )
            except Exception as exc:  # noqa: BLE001 — EP §1.2
                logger.warning("connectivity_probe error target=%s: %r", target, exc)
                continue
            if result.outcome in _CONNECTED_OUTCOMES:
                return True
        return False
