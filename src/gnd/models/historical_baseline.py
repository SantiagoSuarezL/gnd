"""Baseline histórica por provider para comparación estadística.

TECHNICAL_SPEC.md §4.1: la comparación usa avg + k*stddev (no promedio
simple) para evitar falsos positivos por fluctuación normal de red.
Regla clave (§3): jamás mezclar providers — riot_international !=
riot_cdn_local != riot_game_server.
"""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class HistoricalBaseline:
    provider: str
    period_days: int
    avg_ms: float
    stddev_ms: float
    sample_count: int

    def __post_init__(self) -> None:
        if not self.provider:
            raise ValueError("provider no puede ser vacío")
        if self.period_days < 1:
            raise ValueError(f"period_days debe ser >= 1, fue {self.period_days}")
        if self.avg_ms < 0.0:
            raise ValueError(f"avg_ms debe ser >= 0, fue {self.avg_ms}")
        if self.stddev_ms < 0.0:
            raise ValueError(f"stddev_ms debe ser >= 0, fue {self.stddev_ms}")
        if self.sample_count < 0:
            raise ValueError(f"sample_count debe ser >= 0, fue {self.sample_count}")
        # Un solo sample => stddev tiene que ser 0 (sin dispersión).
        if self.sample_count <= 1 and self.stddev_ms != 0.0:
            raise ValueError(
                f"stddev_ms debe ser 0 si sample_count<=1, fue {self.stddev_ms}"
            )


def _validate_hhmm(value: str, field_name: str) -> str:
    """Valida formato estricto ``HH:MM`` (00-23:00-59, con cero a izquierda)."""
    try:
        parsed = datetime.strptime(value, "%H:%M")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} debe ser HH:MM, fue {value!r}") from exc
    if parsed.strftime("%H:%M") != value:
        raise ValueError(
            f"{field_name} debe ser HH:MM con cero a izquierda, fue {value!r}"
        )
    return value


@dataclass(frozen=True)
class TimeOfDayWindow:
    """Ventana pico diaria ``[start, end)`` en hora local (R3).

    Si ``start > end`` la ventana cruza medianoche (p. ej. 22:00-02:00).
    El borde final es exclusivo: una muestra a las 22:30 con ventana
    19:00-22:30 pertenece a la franja complementaria.
    """

    start: str
    end: str

    def __post_init__(self) -> None:
        _validate_hhmm(self.start, "start")
        _validate_hhmm(self.end, "end")
        if self.start == self.end:
            raise ValueError("start y end de la ventana pico no pueden ser iguales")

    @property
    def label(self) -> str:
        return f"{self.start}-{self.end}"

    @property
    def wraps_midnight(self) -> bool:
        return self.start > self.end

    def contains_moment(self, moment: datetime) -> bool:
        current = moment.strftime("%H:%M")
        if not self.wraps_midnight:
            return self.start <= current < self.end
        return current >= self.start or current < self.end


@dataclass(frozen=True)
class TimeSlotBaseline:
    """Baseline global vs franja del run actual (R3, report-only).

    ``slot_baseline`` es el baseline crudo de la franja (pico o su
    complementaria) que contiene al run de referencia. ``uses_time_slot``
    es True solo si cumple ``min_samples`` y ``min_days`` (días
    distintos); si no, la franja no se presenta como señal (la UI muestra
    el global como fuente y el valor de franja como ausente).
    """

    provider: str
    global_baseline: HistoricalBaseline
    slot_baseline: HistoricalBaseline
    window: TimeOfDayWindow
    in_peak: bool
    distinct_days: int
    min_samples: int
    min_days: int

    def __post_init__(self) -> None:
        if not self.provider:
            raise ValueError("provider no puede ser vacío")
        if self.global_baseline.provider != self.provider:
            raise ValueError("global_baseline.provider debe coincidir con provider")
        if self.slot_baseline.provider != self.provider:
            raise ValueError("slot_baseline.provider debe coincidir con provider")
        if self.global_baseline.period_days != self.slot_baseline.period_days:
            raise ValueError("global y slot deben compartir period_days")
        if self.distinct_days < 0:
            raise ValueError(f"distinct_days debe ser >= 0, fue {self.distinct_days}")
        if self.min_samples < 1:
            raise ValueError(f"min_samples debe ser >= 1, fue {self.min_samples}")
        if self.min_days < 1:
            raise ValueError(f"min_days debe ser >= 1, fue {self.min_days}")

    @property
    def uses_time_slot(self) -> bool:
        return (
            self.slot_baseline.sample_count >= self.min_samples
            and self.distinct_days >= self.min_days
        )

    @property
    def bucket_label(self) -> str:
        if self.in_peak:
            return f"pico {self.window.label}"
        return f"fuera de pico ({self.window.label})"
