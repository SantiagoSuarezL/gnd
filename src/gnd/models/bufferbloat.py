"""VOs de bufferbloat bajo carga controlada (R5, report-only experimental).

Miden la misma señal (ping) en tres fases — reposo, bajo carga y
recuperación — para dos targets (gateway local e internacional) y
reportan cuánto sube la latencia bajo carga. Ningún VO de este módulo
alimenta score ni motor de recomendación, y nada se persiste: el
grado es descriptivo y provisional hasta validar falsos negativos
en vivo (ver docs/IMPLEMENTATION_PLAN.md §R5).
"""

from __future__ import annotations

from dataclasses import dataclass

from gnd.models.speed_test import SpeedTestResult

BUFFERBLOAT_PHASES = ("idle", "loaded", "recovery")
BUFFERBLOAT_GRADES = ("sin_datos", "bajo", "moderado", "alto")


@dataclass(frozen=True)
class BufferbloatPhaseStats:
    """Estadísticas de una fase (reposo/carga/recuperación) de un target.

    Valores `None` = fase no medida o probe no-SUCCESS: ausente nunca
    se representa como 0 (Regla 4.1 / R2.2).
    """

    provider: str
    phase: str
    avg_ms: float | None
    p95_ms: float | None
    max_ms: float | None
    jitter_ms: float | None
    packet_loss_pct: float | None
    received_samples: int
    requested_samples: int

    def __post_init__(self) -> None:
        if not self.provider:
            raise ValueError("provider no puede ser vacío")
        if self.phase not in BUFFERBLOAT_PHASES:
            raise ValueError(
                f"phase debe ser una de {BUFFERBLOAT_PHASES}, fue {self.phase!r}"
            )
        if self.received_samples < 0:
            raise ValueError(
                f"received_samples debe ser >= 0, fue {self.received_samples}"
            )
        if self.requested_samples < 0:
            raise ValueError(
                f"requested_samples debe ser >= 0, fue {self.requested_samples}"
            )
        for name, value in (
            ("avg_ms", self.avg_ms),
            ("p95_ms", self.p95_ms),
            ("max_ms", self.max_ms),
            ("jitter_ms", self.jitter_ms),
            ("packet_loss_pct", self.packet_loss_pct),
        ):
            if value is not None and value < 0.0:
                raise ValueError(f"{name} debe ser >= 0, fue {value}")
        if self.packet_loss_pct is not None and self.packet_loss_pct > 100.0:
            raise ValueError(
                f"packet_loss_pct debe ser <= 100, fue {self.packet_loss_pct}"
            )
        if (
            self.p95_ms is not None
            and self.max_ms is not None
            and self.p95_ms > self.max_ms
        ):
            raise ValueError(
                f"p95_ms ({self.p95_ms}) no puede superar max_ms ({self.max_ms})"
            )


@dataclass(frozen=True)
class BufferbloatTargetResult:
    """Las tres fases de un target, con deltas derivados.

    Los deltas son propiedades calculadas (no campos): solo existen si
    ambas fases tienen datos; en cualquier otro caso son `None`.
    """

    provider: str
    target_name: str
    target_ip: str
    idle: BufferbloatPhaseStats
    loaded: BufferbloatPhaseStats
    recovery: BufferbloatPhaseStats

    def __post_init__(self) -> None:
        if not self.provider:
            raise ValueError("provider no puede ser vacío")
        if not self.target_name:
            raise ValueError("target_name no puede ser vacío")
        if not self.target_ip:
            raise ValueError("target_ip no puede ser vacío")
        for phase_name, stats in (
            ("idle", self.idle),
            ("loaded", self.loaded),
            ("recovery", self.recovery),
        ):
            if stats.provider != self.provider:
                raise ValueError(
                    f"{phase_name}.provider ({stats.provider!r}) debe coincidir "
                    f"con el provider del target ({self.provider!r})"
                )
            if stats.phase != phase_name:
                raise ValueError(
                    f"{phase_name}.phase ({stats.phase!r}) no coincide con su slot"
                )

    @property
    def delta_avg_ms(self) -> float | None:
        """Suba del promedio bajo carga vs reposo (carga - reposo)."""
        if self.idle.avg_ms is None or self.loaded.avg_ms is None:
            return None
        return self.loaded.avg_ms - self.idle.avg_ms

    @property
    def delta_p95_ms(self) -> float | None:
        if self.idle.p95_ms is None or self.loaded.p95_ms is None:
            return None
        return self.loaded.p95_ms - self.idle.p95_ms

    @property
    def recovery_delta_avg_ms(self) -> float | None:
        """Desvío restante tras la carga (recuperación - reposo)."""
        if self.idle.avg_ms is None or self.recovery.avg_ms is None:
            return None
        return self.recovery.avg_ms - self.idle.avg_ms


@dataclass(frozen=True)
class BufferbloatResult:
    """Resultado completo de una medición de bufferbloat (R5).

    `grade` es experimental y descriptivo: se deriva del delta de
    promedio bajo carga (ver analysis.bufferbloat). `sin_datos`
    cubre carga no disponible/fallida o ausencia de pares
    reposo+carga medibles; en ese caso los números igual pueden
    mostrarse, pero no se presenta ningún grado como señal.
    """

    targets: tuple[BufferbloatTargetResult, ...]
    load: SpeedTestResult | None
    load_available: bool
    samples_per_phase: int
    grade: str = "sin_datos"
    explanation: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.grade not in BUFFERBLOAT_GRADES:
            raise ValueError(
                f"grade debe ser una de {BUFFERBLOAT_GRADES}, fue {self.grade!r}"
            )
        if self.samples_per_phase < 1:
            raise ValueError(
                f"samples_per_phase debe ser >= 1, fue {self.samples_per_phase}"
            )
        providers = [t.provider for t in self.targets]
        if len(providers) != len(set(providers)):
            raise ValueError(f"providers duplicados en targets: {providers}")
