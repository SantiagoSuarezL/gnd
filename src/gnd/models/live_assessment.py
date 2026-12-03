"""Value Objects del assessment en vivo de 120 s (Fase 16.1).

Este assessment es **deliberadamente distinto** de ``Recommendation``:

- ``Recommendation`` responde al diagnóstico **pre-partida** y lo produce
  ``evaluate_recommendation`` (reglas 1-5 + restricciones 6-8).
- ``LiveAssessment`` responde "¿cómo están los últimos 120 s de la partida?"
  usando el RTT que mide el **propio cliente de LoL**.

La separación evita el falso positivo clásico: comparar un RTT medido por el
cliente (netlog/netstats) contra un baseline ICMP/TCP y disparar ``_rule5``
porque son bases de medición distintas. Aquí solo se compara RTT de cliente
contra RTT de cliente (baseline de ``LiveMatchSession``).

``LiveAssessment`` **no genera score** y nunca alimenta
``compute_network_score``. Inmutable (Protocolo 5).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

LiveAssessmentVerdict = Literal[
    "sin_datos",
    "insuficiente",
    "estable",
    "riesgo",
    "no_ranked",
]

LIVE_ASSESSMENT_VERDICTS: frozenset[str] = frozenset(
    {"sin_datos", "insuficiente", "estable", "riesgo", "no_ranked"}
)


@dataclass(frozen=True)
class LiveAssessment:
    """Resultado trazable de evaluar una ventana de RTT en vivo.

    Atributos:
        verdict: Veredicto acotado a la ventana observada.
            - ``sin_datos``: no hubo ventanas frescas del cliente.
            - ``insuficiente``: hay datos pero no alcanzan para un veredicto
              confiable.
            - ``estable``: la ventana no muestra señales de riesgo.
            - ``riesgo``: hay señales de inestabilidad, pero no suficientes
              (o no lo bastante sostenidas) para un ``no_ranked``.
            - ``no_ranked``: señal sostenida de que la partida no es apta
              para ranked (RTT alto sostenido, pérdida sostenida o
              desconexión confirmada).
        windows: Ventanas únicas (~10 s) usadas en el cálculo.
        expected_windows: Ventanas que deberían existir según la duración
            observada (``duration_seconds / window_seconds``). Si el log
            tuvo huecos, ``windows < expected_windows``.
        coverage_ratio: ``min(1.0, windows / expected_windows)``.
        duration_seconds: Duración real observada. La ventana es abierta:
            puede ser 120 s o los 20 minutos que duró la partida.
        avg_rtt_ms: RTT promedio de las ventanas (None si no hay ventanas).
        max_rtt_ms: Peor RTT de ventana observado (None si no hay ventanas).
        avg_jitter_ms: Jitter promedio de las ventanas que lo reportaron.
        median_loss_pct: Mediana de packet loss de las ventanas que lo
            reportaron (None si ninguna lo reportó).
        windows_over_spike_threshold: Ventanas cuyo peor RTT superó el
            umbral de pico.
        spike_ratio: ``windows_over_spike_threshold / windows``.
        baseline_avg_ms: Mediana de ``latency_avg_ms`` de sesiones previas
            (misma base de medición), o None si no hay suficientes.
        baseline_sessions: Cantidad de sesiones previas con datos usadas
            para intentar el baseline (aunque no alcancen el mínimo).
        reasons: Explicaciones trazables del veredicto (EP §1.4). Nunca
            vacío; cada string incluye el número que justifica la decisión.
        started_at: Primer ``observed_at`` de las ventanas usadas.
        ended_at: Último ``observed_at`` de las ventanas usadas.
    """

    verdict: LiveAssessmentVerdict
    windows: int
    expected_windows: int
    coverage_ratio: float
    duration_seconds: float
    avg_rtt_ms: float | None
    max_rtt_ms: float | None
    avg_jitter_ms: float | None
    median_loss_pct: float | None
    windows_over_spike_threshold: int
    spike_ratio: float
    baseline_avg_ms: float | None
    baseline_sessions: int
    reasons: tuple[str, ...]
    started_at: datetime | None = None
    ended_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.verdict not in LIVE_ASSESSMENT_VERDICTS:
            raise ValueError(f"verdict inválido: {self.verdict!r}")
        if self.windows < 0:
            raise ValueError("windows no puede ser negativo")
        if self.expected_windows < 1:
            raise ValueError("expected_windows debe ser >= 1")
        if not 0.0 <= self.coverage_ratio <= 1.0:
            raise ValueError("coverage_ratio debe estar entre 0 y 1")
        if not math.isfinite(self.duration_seconds) or self.duration_seconds <= 0:
            raise ValueError("duration_seconds debe ser finito y > 0")
        expected_coverage = min(1.0, self.windows / self.expected_windows)
        if not math.isclose(self.coverage_ratio, expected_coverage, abs_tol=1e-9):
            raise ValueError(
                "coverage_ratio no coincide con windows / expected_windows"
            )
        if not 0 <= self.windows_over_spike_threshold <= self.windows:
            raise ValueError(
                "windows_over_spike_threshold debe estar entre 0 y windows"
            )
        if not 0.0 <= self.spike_ratio <= 1.0:
            raise ValueError("spike_ratio debe estar entre 0 y 1")
        expected_spike_ratio = (
            self.windows_over_spike_threshold / self.windows if self.windows else 0.0
        )
        if not math.isclose(self.spike_ratio, expected_spike_ratio, abs_tol=1e-9):
            raise ValueError("spike_ratio no coincide con el conteo de ventanas")
        if self.baseline_sessions < 0:
            raise ValueError("baseline_sessions no puede ser negativo")
        if self.baseline_avg_ms is not None:
            if self.baseline_sessions <= 0:
                raise ValueError("baseline_avg_ms requiere al menos una sesión previa")
            if not math.isfinite(self.baseline_avg_ms) or self.baseline_avg_ms <= 0:
                raise ValueError("baseline_avg_ms debe ser finito y > 0")
        if self.windows == 0:
            if self.verdict not in ("sin_datos", "no_ranked"):
                raise ValueError(
                    "sin ventanas, el veredicto debe ser sin_datos o no_ranked"
                )
            if any(
                value is not None
                for value in (
                    self.avg_rtt_ms,
                    self.max_rtt_ms,
                    self.avg_jitter_ms,
                    self.median_loss_pct,
                )
            ):
                raise ValueError("sin ventanas, las métricas deben ser None")
        else:
            if self.avg_rtt_ms is None or self.max_rtt_ms is None:
                raise ValueError(
                    "con ventanas, avg_rtt_ms y max_rtt_ms son obligatorios"
                )
            if self.verdict == "sin_datos":
                raise ValueError("sin_datos requiere windows == 0")
            if (
                self.verdict in ("estable", "riesgo", "insuficiente")
                and self.windows == 0
            ):
                raise ValueError(f"{self.verdict} requiere windows > 0")
        for name in ("avg_rtt_ms", "max_rtt_ms", "avg_jitter_ms"):
            value = getattr(self, name)
            if value is not None and (not math.isfinite(value) or value < 0):
                raise ValueError(f"{name} debe ser finito y >= 0")
        if self.avg_rtt_ms is not None and self.max_rtt_ms is not None:
            if self.avg_rtt_ms > self.max_rtt_ms + 1e-9:
                raise ValueError("avg_rtt_ms no puede ser mayor que max_rtt_ms")
        if self.median_loss_pct is not None and not (
            math.isfinite(self.median_loss_pct) and 0.0 <= self.median_loss_pct <= 100.0
        ):
            raise ValueError("median_loss_pct debe estar entre 0 y 100")
        if not self.reasons:
            raise ValueError("reasons no puede estar vacío")
        if any(not isinstance(reason, str) or not reason for reason in self.reasons):
            raise ValueError("cada reason debe ser un string no vacío")
        if self.started_at is not None and self.ended_at is not None:
            if self.started_at > self.ended_at:
                raise ValueError("started_at no puede ser posterior a ended_at")
