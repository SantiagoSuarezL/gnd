"""Value Object ``LiveMatchSession`` — resumen persistido de un monitoreo
en vivo durante una partida (Fase 15.4).

Fase 15.4. Un ``LiveMatchSession`` resume una sesión completa del
``LiveMatchMonitor``: cuándo empezó/terminó, contra qué IP de game server,
cuántas muestras se tomaron, cuántos picos se detectaron y las
estadísticas agregadas (min/max/avg de latencia + jitter promedio).

Inmutable (Protocolo 5). Se persiste vía ``LiveMatchSessionRepository``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class LiveMatchSession:
    """Resumen inmutable de una sesión de monitoreo en vivo.

    Atributos:
        id: PK autoincremental asignado por la DB (None antes de persistir).
        game_server_ip: IP del game server monitoreado (no vacío).
        precision_tier: tier de detección usado ("exact_ip" cuando viene del
            LCU, None si no se determinó).
        region_tag: platformId del LCU (ej. "NA1"), None si no se detectó.
        started_at: inicio de la sesión de monitoreo.
        ended_at: fin de la sesión de monitoreo.
        samples_count: número de pings ejecutados.
        spikes_count: número de picos detectados (con cooldown aplicado).
        latency_min_ms: latencia mínima observada (None si no hubo muestras).
        latency_max_ms: latencia máxima observada (None si no hubo muestras).
        latency_avg_ms: latencia promedio (None si no hubo muestras).
        jitter_avg_ms: jitter promedio (None si no hubo muestras con jitter).
    """

    id: int | None = None
    game_server_ip: str = ""
    precision_tier: str | None = None
    region_tag: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    samples_count: int = 0
    spikes_count: int = 0
    latency_min_ms: float | None = None
    latency_max_ms: float | None = None
    latency_avg_ms: float | None = None
    jitter_avg_ms: float | None = None

    def __post_init__(self) -> None:
        if not self.game_server_ip:
            raise ValueError("game_server_ip no puede ser vacío")
        if self.started_at is None:
            raise ValueError("started_at no puede ser None")
        if self.ended_at is None:
            raise ValueError("ended_at no puede ser None")
        if self.samples_count < 0:
            raise ValueError("samples_count no puede ser negativo")
        if self.spikes_count < 0:
            raise ValueError("spikes_count no puede ser negativo")
        if self.latency_min_ms is not None and self.latency_min_ms < 0:
            raise ValueError("latency_min_ms no puede ser negativo")
        if self.latency_max_ms is not None and self.latency_max_ms < 0:
            raise ValueError("latency_max_ms no puede ser negativo")
        if self.latency_avg_ms is not None and self.latency_avg_ms < 0:
            raise ValueError("latency_avg_ms no puede ser negativo")
        if self.jitter_avg_ms is not None and self.jitter_avg_ms < 0:
            raise ValueError("jitter_avg_ms no puede ser negativo")
        if (
            self.latency_min_ms is not None
            and self.latency_max_ms is not None
            and self.latency_min_ms > self.latency_max_ms
        ):
            raise ValueError("latency_min_ms no puede ser mayor que latency_max_ms")
        if self.id is not None and self.id <= 0:
            raise ValueError("id debe ser None o un entero positivo")
        if self.region_tag is not None and not self.region_tag:
            raise ValueError("region_tag debe ser None o un str no vacío")
        if self.precision_tier is not None and not self.precision_tier:
            raise ValueError("precision_tier debe ser None o un str no vacío")
