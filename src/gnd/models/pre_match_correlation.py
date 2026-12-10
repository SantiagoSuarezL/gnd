"""Value Objects de la correlación histórica pre-partida vs partida real (R2).

R2 es **report-only**: cruza cada ``LiveMatchSession`` persistida con el
último ``DiagnosticRun`` terminado en la ventana previa a que arranque la
partida, y describe esa asociación (cobertura, pares, correlaciones simples
y agregados por grupo). No emite veredicto nuevo, no calcula score y no
predice: hasta validar con datos, esto alimenta el diseño de la Fase 16.

Deliberado:
- Sin veredicto ni score propios (el único score sigue siendo
  ``compute_network_score``; el veredicto pre-partida sigue siendo
  ``Recommendation``). Aquí el score/veredicto del run pareado son datos
  observados, no una conclusión nueva.
- Un valor ausente es ``None`` y se muestra ``--``: nunca se inventa una
  medición (EP §1.3). Las correlaciones solo existen con ``n >= 3`` pares
  usables y varianza en ambos ejes.
- Inmutable (Protocolo 5).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

# Veredictos válidos de ``Recommendation`` (TECHNICAL_SPEC §5). Se duplican
# acá como tupla cerrada para validar el par sin importar el motor.
PRE_MATCH_VERDICTS: tuple[str, ...] = (
    "safe_to_play",
    "playable",
    "not_recommended_ranked",
    "serious_issue",
)


def _check_optional_metric(
    name: str, value: float | None, *, maximum: float | None = None
) -> None:
    if value is None:
        return
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} debe ser finito y >= 0, fue {value!r}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} debe ser <= {maximum}, fue {value!r}")


@dataclass(frozen=True)
class PreMatchCorrelationPair:
    """Un ``LiveMatchSession`` pareado con su ``DiagnosticRun`` pre-partida.

    El pareo (R2) elige el último run con ``finished_at`` en
    ``[session_started_at - ventana, session_started_at]``. Los campos
    ``international_*`` vienen del probe ``riot_international`` del run
    (``None`` si el run no lo midió o no fue SUCCESS — se excluye, no se
    cuenta como 0). ``culprit_hop_index`` viene del traceroute a
    ``riot_international`` (``None`` si no hubo traceroute o no identificó
    hop culpable; distinguir esos dos casos es ``has_international_traceroute``).
    """

    session_id: int | None
    session_started_at: datetime
    run_id: str
    run_finished_at: datetime
    gap_seconds: float
    score: int
    verdict: str
    international_avg_ms: float | None
    international_loss_pct: float | None
    international_jitter_ms: float | None
    culprit_hop_index: int | None
    has_international_traceroute: bool
    live_spikes: int
    live_latency_avg_ms: float | None
    live_latency_max_ms: float | None
    session_hour: int

    def __post_init__(self) -> None:
        if not self.run_id:
            raise ValueError("run_id no puede ser vacío")
        if self.session_id is not None and self.session_id <= 0:
            raise ValueError("session_id debe ser None o un entero positivo")
        if self.run_finished_at > self.session_started_at:
            raise ValueError(
                "el run pareado debe terminar antes de que arranque la sesión"
            )
        expected_gap = (self.session_started_at - self.run_finished_at).total_seconds()
        if not math.isfinite(self.gap_seconds) or not math.isclose(
            self.gap_seconds, expected_gap, abs_tol=1e-6
        ):
            raise ValueError(
                "gap_seconds no coincide con session_started_at - run_finished_at"
            )
        if not (0 <= self.score <= 100):
            raise ValueError(f"score debe estar en [0, 100], fue {self.score}")
        if self.verdict not in PRE_MATCH_VERDICTS:
            raise ValueError(f"verdict inválido: {self.verdict!r}")
        _check_optional_metric("international_avg_ms", self.international_avg_ms)
        _check_optional_metric(
            "international_loss_pct", self.international_loss_pct, maximum=100.0
        )
        _check_optional_metric("international_jitter_ms", self.international_jitter_ms)
        if self.culprit_hop_index is not None:
            if self.culprit_hop_index < 0:
                raise ValueError("culprit_hop_index no puede ser negativo")
            if not self.has_international_traceroute:
                raise ValueError("culprit_hop_index requiere traceroute internacional")
        if self.live_spikes < 0:
            raise ValueError("live_spikes no puede ser negativo")
        _check_optional_metric("live_latency_avg_ms", self.live_latency_avg_ms)
        _check_optional_metric("live_latency_max_ms", self.live_latency_max_ms)
        if (
            self.live_latency_avg_ms is not None
            and self.live_latency_max_ms is not None
            and self.live_latency_avg_ms > self.live_latency_max_ms + 1e-9
        ):
            raise ValueError("live_latency_avg_ms no puede superar live_latency_max_ms")
        if not (0 <= self.session_hour <= 23):
            raise ValueError(
                f"session_hour debe estar en [0, 23], fue {self.session_hour}"
            )
        if self.session_hour != self.session_started_at.hour:
            raise ValueError("session_hour no coincide con session_started_at.hour")


@dataclass(frozen=True)
class CorrelationStat:
    """Una correlación de Pearson descriptiva (``value=None`` = no calculable).

    ``value`` solo está presente con al menos 3 pares usables (ambos ejes
    presentes) y varianza en ambos: con ``n=2`` Pearson es siempre ±1 y
    vendería certeza falsa.
    """

    name: str
    value: float | None
    pairs: int

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("name no puede ser vacío")
        if self.pairs < 0:
            raise ValueError("pairs no puede ser negativo")
        if self.value is not None:
            if not math.isfinite(self.value) or not (-1.0 <= self.value <= 1.0):
                raise ValueError(f"value debe estar en [-1, 1], fue {self.value!r}")
            if self.pairs < 3:
                raise ValueError("una correlación presente requiere al menos 3 pares")


@dataclass(frozen=True)
class CorrelationGroupStat:
    """Agregado descriptivo de un grupo de pares (veredicto, franja, hop)."""

    label: str
    pairs: int
    avg_live_latency_max_ms: float | None
    avg_live_spikes: float
    sessions_with_spikes: int

    def __post_init__(self) -> None:
        if not self.label:
            raise ValueError("label no puede ser vacío")
        if self.pairs < 1:
            raise ValueError("un grupo presente requiere al menos 1 par")
        _check_optional_metric("avg_live_latency_max_ms", self.avg_live_latency_max_ms)
        if not math.isfinite(self.avg_live_spikes) or self.avg_live_spikes < 0:
            raise ValueError("avg_live_spikes debe ser finito y >= 0")
        if not (0 <= self.sessions_with_spikes <= self.pairs):
            raise ValueError("sessions_with_spikes debe estar en [0, pairs]")


@dataclass(frozen=True)
class PreMatchCorrelationReport:
    """Reporte R2 completo: cobertura + pares + correlaciones + grupos.

    ``pairs`` va ordenado por ``session_started_at`` ascendente.
    ``total_sessions`` cuenta todas las sesiones consideradas (pareadas o
    no); la cobertura es ``len(pairs) / total_sessions``.
    """

    window_minutes: float
    total_sessions: int
    pairs: tuple[PreMatchCorrelationPair, ...]
    correlations: tuple[CorrelationStat, ...]
    verdict_groups: tuple[CorrelationGroupStat, ...]
    hour_groups: tuple[CorrelationGroupStat, ...]
    culprit_groups: tuple[CorrelationGroupStat, ...]

    @property
    def paired_sessions(self) -> int:
        return len(self.pairs)

    @property
    def unpaired_sessions(self) -> int:
        return self.total_sessions - len(self.pairs)

    @property
    def coverage_ratio(self) -> float:
        if self.total_sessions == 0:
            return 0.0
        return len(self.pairs) / self.total_sessions

    def __post_init__(self) -> None:
        if not math.isfinite(self.window_minutes) or self.window_minutes <= 0:
            raise ValueError("window_minutes debe ser finito y > 0")
        if self.total_sessions < 0:
            raise ValueError("total_sessions no puede ser negativo")
        if len(self.pairs) > self.total_sessions:
            raise ValueError("no puede haber más pares que sesiones totales")
        starts = [p.session_started_at for p in self.pairs]
        if starts != sorted(starts):
            raise ValueError("pairs debe estar ordenado por session_started_at")
        names = [c.name for c in self.correlations]
        if len(names) != len(set(names)):
            raise ValueError("los nombres de correlación deben ser únicos")
        for stat in self.correlations:
            if stat.pairs > len(self.pairs):
                raise ValueError(
                    "una correlación no puede usar más pares que el reporte"
                )
