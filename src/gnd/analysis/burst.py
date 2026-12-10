"""Percentiles de cola del burst probe (R4, report-only).

Funciones puras y agnósticas del juego: reciben un `ProbeResult` y
devuelven un `BurstLatencyStats`. Quién selecciona el probe (target
internacional efectivo) es decisión de la capa de aplicación.

Método: nearest-rank (el menor valor tal que al menos el q% de las
muestras es <= ese valor). Con ~30 muestras, el p95 es el 29º valor
ordenado y el p99 el 30º (= máximo): por eso R4 reporta p95/max.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from gnd.models.burst_latency import BurstLatencyStats
from gnd.models.probe_result import ProbeResult

# Mínimo de RTTs individuales recibidos para que un p95 sea presentable
# como señal; debajo, p95=None (ausente, nunca 0 — Regla 4.1/R2.2).
BURST_MIN_SAMPLES = 10
BURST_PERCENTILE = 95.0


def percentile_nearest_rank(values: Sequence[float], percentile: float) -> float | None:
    """Percentil nearest-rank de `values`; None si está vacía."""
    if not (0.0 < percentile <= 100.0):
        raise ValueError(f"percentile debe estar en (0, 100], fue {percentile}")
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(percentile / 100.0 * len(ordered)))
    return ordered[rank - 1]


def compute_burst_stats(
    probe: ProbeResult,
    *,
    requested_count: int,
    min_samples: int = BURST_MIN_SAMPLES,
) -> BurstLatencyStats:
    """Stats de cola de un probe ya ejecutado como burst.

    Probe no-SUCCESS (stats=None) → todo ausente y 0 recibidas.
    Stats sin RTTs individuales plomados (fakes/stubs) → p95 ausente,
    pero max/avg de los agregados sí se reportan.
    """
    if min_samples < 1:
        raise ValueError(f"min_samples debe ser >= 1, fue {min_samples}")
    stats = probe.stats
    if stats is None:
        return BurstLatencyStats(
            provider=probe.provider,
            family=probe.family,
            requested_count=requested_count,
            received_samples=0,
            p95_ms=None,
            max_ms=None,
            avg_ms=None,
        )
    p95_ms = None
    if stats.rtt_ms and len(stats.rtt_ms) >= min_samples:
        p95_ms = percentile_nearest_rank(stats.rtt_ms, BURST_PERCENTILE)
    return BurstLatencyStats(
        provider=probe.provider,
        family=probe.family,
        requested_count=requested_count,
        received_samples=stats.samples,
        p95_ms=p95_ms,
        max_ms=stats.max_ms,
        avg_ms=stats.avg_ms,
    )
