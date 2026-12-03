"""Value Object ``GameLatencySample`` — RTT medido por el propio juego.

El game server de LoL no responde ICMP ni TCP-443 y su transporte UDP es
propietario (ENet-like, ofuscado). Pero el **cliente del juego** sí mide el
RTT de sus paquetes confiables y lo persiste en disco:

- ``Logs/GameLogs/<sesión>/*_netlog.txt``: columnas ``ping``,
  ``Latency in Window``, ``Jitter in Window``, ``Latency Max in Window`` y
  ``Packet Loss percentage in Window`` (una fila cada ~10 s).
- ``Logs/GameLogs/<sesión>/*_netstats.csv``: ``network.rtt_average`` y
  ``network.rtt_jitter`` (en segundos).

Ese es el número que el jugador ve in-game: es la fuente de verdad para
mostrar ``rtt_ms`` durante el Live Match Monitor. Este VO lo normaliza a
milisegundos y conserva los agregados de la ventana (min/max/loss) para
detección de picos. Inmutable (Protocolo 5).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class GameLatencySample:
    """Una muestra de RTT real reportada por el cliente del juego.

    Atributos:
        rtt_ms: RTT promedio de la ventana, en milisegundos (> 0).
        jitter_ms: jitter de la ventana, en ms (None si no se reportó).
        latency_min_ms: latencia mínima de la ventana (None si no se reportó).
        latency_max_ms: latencia máxima de la ventana. Es la señal clave para
            detectar picos transitorios: un pico de 300 ms dentro de una
            ventana de 10 s aparece acá aunque el promedio suba poco.
        packet_loss_pct: pérdida de paquetes confiables en la ventana (0-100).
        game_time_ms: tiempo de juego del reporte (identifica la fila; sirve
            para deduplicar lecturas del mismo archivo).
        observed_at: wall-clock del último flush del archivo (frescura).
        source: origen de la muestra (``"game_log"``).
    """

    rtt_ms: float
    jitter_ms: float | None = None
    latency_min_ms: float | None = None
    latency_max_ms: float | None = None
    packet_loss_pct: float | None = None
    game_time_ms: int | None = None
    observed_at: datetime | None = None
    source: str = "game_log"

    def __post_init__(self) -> None:
        if not math.isfinite(self.rtt_ms) or self.rtt_ms <= 0:
            raise ValueError("rtt_ms debe ser finito y > 0")
        for name in ("jitter_ms", "latency_min_ms", "latency_max_ms"):
            value = getattr(self, name)
            if value is not None and (not math.isfinite(value) or value < 0):
                raise ValueError(f"{name} debe ser finito y >= 0")
        if (
            self.latency_min_ms is not None
            and self.latency_max_ms is not None
            and self.latency_min_ms > self.latency_max_ms
        ):
            raise ValueError("latency_min_ms no puede ser mayor que latency_max_ms")
        if self.packet_loss_pct is not None and not (
            0.0 <= self.packet_loss_pct <= 100.0
        ):
            raise ValueError("packet_loss_pct debe estar entre 0 y 100")
        if self.game_time_ms is not None and self.game_time_ms < 0:
            raise ValueError("game_time_ms no puede ser negativo")
        if not self.source:
            raise ValueError("source no puede ser vacío")
