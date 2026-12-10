"""VOs del burst probe R4 (report-only).

`BurstLatencyStats` describe la corrida actual contra el target
internacional; `BurstPercentileBaseline` es la referencia histórica de
percentiles construida solo desde corridas burst previas. Ninguno
alimenta score ni motor de recomendación (R4 prototipo opt-in).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class BurstLatencyStats:
    """Percentiles de cola de la corrida actual (R4, report-only).

    `p95_ms` es None cuando no hay RTTs individuales plomados o las
    muestras recibidas no alcanzan el mínimo: ausente nunca se muestra
    como 0 (Regla 4.1 / R2.2).
    """

    provider: str
    family: str
    requested_count: int
    received_samples: int
    p95_ms: float | None
    max_ms: float | None
    avg_ms: float | None

    def __post_init__(self) -> None:
        if not self.provider:
            raise ValueError("provider no puede ser vacío")
        if self.family not in ("ipv4", "ipv6"):
            raise ValueError(f"family debe ser 'ipv4' o 'ipv6', no {self.family!r}")
        if self.requested_count < 1:
            raise ValueError(
                f"requested_count debe ser >= 1, fue {self.requested_count}"
            )
        if self.received_samples < 0:
            raise ValueError(
                f"received_samples debe ser >= 0, fue {self.received_samples}"
            )
        for name, value in (
            ("p95_ms", self.p95_ms),
            ("max_ms", self.max_ms),
            ("avg_ms", self.avg_ms),
        ):
            if value is not None and value < 0.0:
                raise ValueError(f"{name} debe ser >= 0, fue {value}")
        if (
            self.p95_ms is not None
            and self.max_ms is not None
            and self.p95_ms > self.max_ms
        ):
            raise ValueError(
                f"p95_ms ({self.p95_ms}) no puede superar max_ms ({self.max_ms})"
            )


@dataclass(frozen=True)
class BurstPercentileBaseline:
    """Baseline histórico de percentiles desde corridas burst (R4).

    La DB no persiste RTTs individuales, así que la distribución
    histórica disponible sin cambio de schema es `max_ms` por corrida
    burst: `p95_of_max_ms` es el percentil 95 (nearest-rank) de esa
    serie y sirve como referencia del máximo actual, no del p95
    actual. `uses_baseline` exige `min_runs` corridas burst; debajo,
    el valor crudo no se presenta como señal (la UI muestra `--`).
    """

    provider: str
    period_days: int
    p95_of_max_ms: float | None
    sample_count: int
    min_runs: int
    min_samples_per_run: int

    def __post_init__(self) -> None:
        if not self.provider:
            raise ValueError("provider no puede ser vacío")
        if self.period_days < 1:
            raise ValueError(f"period_days debe ser >= 1, fue {self.period_days}")
        if self.p95_of_max_ms is not None and self.p95_of_max_ms < 0.0:
            raise ValueError(f"p95_of_max_ms debe ser >= 0, fue {self.p95_of_max_ms}")
        if self.sample_count < 0:
            raise ValueError(f"sample_count debe ser >= 0, fue {self.sample_count}")
        if self.min_runs < 1:
            raise ValueError(f"min_runs debe ser >= 1, fue {self.min_runs}")
        if self.min_samples_per_run < 1:
            raise ValueError(
                f"min_samples_per_run debe ser >= 1, fue {self.min_samples_per_run}"
            )

    @property
    def uses_baseline(self) -> bool:
        return self.p95_of_max_ms is not None and self.sample_count >= self.min_runs
