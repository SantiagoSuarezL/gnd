"""Estadísticas de latencia de un sondeo.

Invariante (TECHNICAL_SPEC.md §1, IMPLEMENTATION_PLAN.md Fase 1):
- packet_loss_pct en [0, 100]
- min_ms <= avg_ms <= max_ms
- samples >= 0
- jitter_ms >= 0
- avg_ms, min_ms, max_ms >= 0
"""

import math
import statistics
from dataclasses import dataclass, field


@dataclass(frozen=True)
class LatencyStats:
    avg_ms: float
    min_ms: float
    max_ms: float
    jitter_ms: float
    packet_loss_pct: float
    samples: int
    # R4: RTTs individuales del sondeo cuando la capa de red los provee
    # (RealPingRunner desde el parser). Vacío = no plomado (fakes/stubs
    # históricos): los percentiles degradan a ausentes, nunca a 0.
    # compare=False: igualdad/hash históricos ignoran la lista; la DB
    # persiste solo los agregados (sin cambio de schema).
    rtt_ms: tuple[float, ...] = field(default=(), compare=False, repr=False)

    def __post_init__(self) -> None:
        if not (0.0 <= self.packet_loss_pct <= 100.0):
            raise ValueError(
                f"packet_loss_pct debe estar en [0, 100], fue {self.packet_loss_pct}"
            )
        if self.samples < 0:
            raise ValueError(f"samples debe ser >= 0, fue {self.samples}")
        if self.jitter_ms < 0.0:
            raise ValueError(f"jitter_ms debe ser >= 0, fue {self.jitter_ms}")
        if self.min_ms < 0.0 or self.avg_ms < 0.0 or self.max_ms < 0.0:
            raise ValueError("latencias (min/avg/max) deben ser >= 0")
        if not (self.min_ms <= self.avg_ms <= self.max_ms):
            raise ValueError(
                f"debe cumplirse min<=avg<=max: min={self.min_ms} "
                f"avg={self.avg_ms} max={self.max_ms}"
            )
        if self.rtt_ms:
            if len(self.rtt_ms) != self.samples:
                raise ValueError(
                    "rtt_ms debe tener tantas muestras como samples: "
                    f"len(rtt_ms)={len(self.rtt_ms)}, samples={self.samples}"
                )
            if any(v < 0.0 for v in self.rtt_ms):
                raise ValueError("rtt_ms no puede contener valores negativos")
            if not (
                math.isclose(min(self.rtt_ms), self.min_ms, rel_tol=1e-9, abs_tol=1e-9)
                and math.isclose(
                    max(self.rtt_ms), self.max_ms, rel_tol=1e-9, abs_tol=1e-9
                )
                and math.isclose(
                    statistics.fmean(self.rtt_ms),
                    self.avg_ms,
                    rel_tol=1e-9,
                    abs_tol=1e-9,
                )
            ):
                raise ValueError(
                    "rtt_ms debe ser consistente con min/avg/max: calculado "
                    f"min={min(self.rtt_ms)} avg={statistics.fmean(self.rtt_ms)} "
                    f"max={max(self.rtt_ms)}, declarado min={self.min_ms} "
                    f"avg={self.avg_ms} max={self.max_ms}"
                )
