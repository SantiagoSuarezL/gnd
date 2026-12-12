"""Desglose del Network Score (0-100) en sus componentes ponderados.

El score final (``Recommendation.score``) es un entero opaco si solo se
exporta el total: quien recibe un reporte sin GND no puede auditar por
que el score es 62 y no 80. Este VO hace trazable cada componente
(EP §1.4: todo numero debe ser trazable a una razon):
``analysis.score`` lo construye y deriva el total de el. El campo
``detail`` de cada componente registra la fuente concreta cuando esta
importa para interpretar el numero (p. ej. el componente Riot medido
via el proxy ``riot_international`` en pre-partida).

``score=None`` significa "sin datos para este componente" (su peso se
redistribuye entre los presentes, regla del spec §7) — nunca 0.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["NetworkScoreBreakdown", "NetworkScoreComponent"]


@dataclass(frozen=True)
class NetworkScoreComponent:
    """Un componente del score: nombre estable, peso base y puntaje."""

    name: str
    weight: float
    score: float | None
    detail: str = ""

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("name no puede ser vacío")
        if not (0.0 <= self.weight <= 1.0):
            raise ValueError(f"weight fuera de [0, 1]: fue {self.weight}")
        if self.score is not None and not (0.0 <= self.score <= 100.0):
            raise ValueError(f"score fuera de [0, 100]: fue {self.score}")


@dataclass(frozen=True)
class NetworkScoreBreakdown:
    """Los 5 componentes ponderados y el total entero derivado de ellos."""

    components: tuple[NetworkScoreComponent, ...]
    total_score: int

    def __post_init__(self) -> None:
        if not self.components:
            raise ValueError("components no puede ser vacío")
        if not (0 <= self.total_score <= 100):
            raise ValueError(f"total_score fuera de [0, 100]: fue {self.total_score}")
        names = [c.name for c in self.components]
        if len(names) != len(set(names)):
            raise ValueError(f"nombres de componente duplicados: {names}")
        active = [(c.weight, c.score) for c in self.components if c.score is not None]
        if active:
            total_weight = sum(w for w, _ in active)
            if total_weight <= 0:
                raise ValueError("los componentes activos suman peso 0")
            expected = max(
                0, min(100, round(sum(w * s for w, s in active) / total_weight))
            )
        else:
            expected = 0
        if expected != self.total_score:
            raise ValueError(
                f"total_score={self.total_score} inconsistente con los "
                f"componentes (esperado {expected})"
            )

    @property
    def active_weight(self) -> float:
        """Suma de pesos base de los componentes con datos."""
        return sum(c.weight for c in self.components if c.score is not None)

    def effective_weight(self, component: NetworkScoreComponent) -> float:
        """Peso efectivo tras redistribucion (0 si el componente no tiene datos)."""
        if component.score is None or self.active_weight <= 0:
            return 0.0
        return component.weight / self.active_weight
