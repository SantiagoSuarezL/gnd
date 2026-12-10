"""Cálculo puro de bufferbloat (R5, report-only experimental).

Funciones agnósticas del juego: reciben ProbeResults ya ejecutados
y devuelven stats por fase, deltas y un grado descriptivo
provisional. Quién ejecuta los pings y cuándo (reposo/carga/
recuperación) es decisión de la capa de aplicación.

El p95 por fase reusa el nearest-rank de R4 (`compute_burst_stats`)
con mínimo de muestras recibidas propio: sin RTTs individuales
plomados el p95 es ausente (nunca derivado del promedio, R4.1),
y con >= ese mínimo el p95 de 10 muestras es el máximo, el cual
además captura las muestras saturadas tras la rampa inicial de
la carga. El grado sale solo del delta de promedios: es el
estadístico comparable entre fases midiendo lo mismo.
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence

from gnd.analysis.burst import compute_burst_stats
from gnd.models.bufferbloat import (
    BufferbloatPhaseStats,
    BufferbloatTargetResult,
)
from gnd.models.latency_stats import LatencyStats
from gnd.models.probe_result import ProbeOutcomeKind, ProbeResult

# Mínimo de RTTs recibidos para presentar un p95 de fase como señal.
PHASE_MIN_SAMPLES_FOR_P95 = 3

_GRADE_SEVERITY = {"sin_datos": 0, "bajo": 1, "moderado": 2, "alto": 3}


def absent_phase_stats(
    provider: str, phase: str, requested: int
) -> BufferbloatPhaseStats:
    """Stats de una fase que no se pudo medir (carga no arrancó, etc.)."""
    return BufferbloatPhaseStats(
        provider=provider,
        phase=phase,
        avg_ms=None,
        p95_ms=None,
        max_ms=None,
        jitter_ms=None,
        packet_loss_pct=None,
        received_samples=0,
        requested_samples=requested,
    )


def compute_phase_stats(
    probe: ProbeResult, phase: str, requested: int
) -> BufferbloatPhaseStats:
    """Stats de una fase desde el probe ya ejecutado.

    Probe no-SUCCESS (stats=None) → todo ausente y 0 recibidas
    (nunca 0 como medición, Regla 4.1). Sin RTTs individuales →
    p95 ausente, pero avg/max sí se reportan.
    """
    burst = compute_burst_stats(
        probe, requested_count=requested, min_samples=PHASE_MIN_SAMPLES_FOR_P95
    )
    stats = probe.stats
    return BufferbloatPhaseStats(
        provider=probe.provider,
        phase=phase,
        avg_ms=burst.avg_ms,
        p95_ms=burst.p95_ms,
        max_ms=burst.max_ms,
        jitter_ms=stats.jitter_ms if stats is not None else None,
        packet_loss_pct=stats.packet_loss_pct if stats is not None else None,
        received_samples=burst.received_samples,
        requested_samples=requested,
    )


def merge_phase_probes(probes: Sequence[ProbeResult]) -> ProbeResult:
    """Fusiona los batches de una fase en un único ProbeResult.

    La fase bajo carga se muestrea en batches hasta que la carga
    termina (R5 validación in-vivo: un batch fijo de 10 s no cubre
    los ~30 s de ookla descarga+subida). Merge honesto:
    - Con RTTs individuales plomados en todos los batches SUCCESS,
      se concatenan y avg/min/max/jitter se recalculan exactos
      (jitter = pstdev, misma definición que el parser de ping).
    - Sin RTTs plomados en alguno, avg/jitter/loss son promedios
      ponderados por muestras recibidas y el p95 queda ausente.
    - Batches no-SUCCESS no aportan stats (Regla 4.1); si ningún
      batch tuvo éxito, se devuelve el primero (todo ausente).
    """
    if not probes:
        raise ValueError("merge_phase_probes requiere al menos un probe")
    first = probes[0]
    successes = [p for p in probes if p.stats is not None]
    if not successes:
        return first
    received = sum(p.stats.samples for p in successes if p.stats is not None)
    if received <= 0:
        return first

    def _weighted(attr: str) -> float:
        total = sum(
            getattr(p.stats, attr) * p.stats.samples  # type: ignore[union-attr]
            for p in successes
        )
        return total / received

    all_plumbed = all(
        p.stats is not None
        and p.stats.rtt_ms
        and len(p.stats.rtt_ms) == p.stats.samples
        for p in successes
    )
    if all_plumbed:
        merged_rtts = tuple(
            rtt for p in successes if p.stats is not None for rtt in p.stats.rtt_ms
        )
        merged_stats = LatencyStats(
            avg_ms=statistics.fmean(merged_rtts),
            min_ms=min(merged_rtts),
            max_ms=max(merged_rtts),
            jitter_ms=statistics.pstdev(merged_rtts) if len(merged_rtts) > 1 else 0.0,
            packet_loss_pct=_weighted("packet_loss_pct"),
            samples=received,
            rtt_ms=merged_rtts,
        )
    else:
        merged_stats = LatencyStats(
            avg_ms=_weighted("avg_ms"),
            min_ms=min(p.stats.min_ms for p in successes if p.stats is not None),
            max_ms=max(p.stats.max_ms for p in successes if p.stats is not None),
            jitter_ms=_weighted("jitter_ms"),
            packet_loss_pct=_weighted("packet_loss_pct"),
            samples=received,
        )
    return ProbeResult(
        target_name=first.target_name,
        target_ip=first.target_ip,
        provider=first.provider,
        outcome=ProbeOutcomeKind.SUCCESS,
        stats=merged_stats,
        timestamp=first.timestamp,
        family=first.family,
    )


def build_target_result(
    *,
    target_name: str,
    target_ip: str,
    idle: ProbeResult,
    loaded: ProbeResult,
    recovery: ProbeResult,
    requested: int,
    requested_loaded: int | None = None,
) -> BufferbloatTargetResult:
    """Arma el resultado de un target desde sus tres probes de fase.

    `requested_loaded` permite que la fase bajo carga tenga otro
    total de muestras pedidas (se muestrea en batches hasta que la
    carga termina); por defecto iguala a `requested`.
    """
    return BufferbloatTargetResult(
        provider=idle.provider,
        target_name=target_name,
        target_ip=target_ip,
        idle=compute_phase_stats(idle, "idle", requested),
        loaded=compute_phase_stats(
            loaded,
            "loaded",
            requested if requested_loaded is None else requested_loaded,
        ),
        recovery=compute_phase_stats(recovery, "recovery", requested),
    )


def classify_delta(
    delta_avg_ms: float | None, *, moderate_delta_ms: float, high_delta_ms: float
) -> str:
    """Grado provisional desde el delta de promedio bajo carga.

    Bordes inclusivos hacia arriba: delta == moderate ya es
    "moderado", delta == high ya es "alto". Delta ausente →
    "sin_datos"; delta negativo (la carga "mejoró" la latencia,
    ruido o ruta distinta) → "bajo".
    """
    if delta_avg_ms is None:
        return "sin_datos"
    if delta_avg_ms < moderate_delta_ms:
        return "bajo"
    if delta_avg_ms < high_delta_ms:
        return "moderado"
    return "alto"


def grade_for_target(
    target: BufferbloatTargetResult, *, moderate_delta_ms: float, high_delta_ms: float
) -> str:
    return classify_delta(
        target.delta_avg_ms,
        moderate_delta_ms=moderate_delta_ms,
        high_delta_ms=high_delta_ms,
    )


def overall_grade(
    targets: tuple[BufferbloatTargetResult, ...],
    *,
    moderate_delta_ms: float,
    high_delta_ms: float,
) -> str:
    """El peor grado entre los targets evaluables; sin datos → sin_datos."""
    grades = [
        grade_for_target(
            t, moderate_delta_ms=moderate_delta_ms, high_delta_ms=high_delta_ms
        )
        for t in targets
    ]
    return max(grades, key=lambda g: _GRADE_SEVERITY[g], default="sin_datos")
