"""Puerto LoadGenerator — carga controlada de enlace (R5).

Abstrae "saturar el enlace mientras el caller mide otra cosa": el
caso de uso de bufferbloat arranca la carga, mide pings en paralelo
y después espera el cierre para medir la recuperación. La
implementación concreta (OoklaLoadGenerator sobre el
SpeedTestController existente) vive en network/; este puerto deja
abierta otra fuente de carga sin tocar la aplicación.

Contrato:
- `start()` lanza la carga en background y devuelve un handle; si la
  fuente no está disponible, lanza `LoadError` (no devuelve un
  handle muerto).
- `LoadHandle.finish()` bloquea hasta que la carga termina de
  verdad y devuelve su resultado de throughput; relanza el fallo
  de la carga como `LoadError`. La recuperación solo es válida
  después de `finish()`: sin este join, mediría sobre la cola de
  la carga, no tras ella.
- `LoadHandle.is_running` permite detectar que la carga terminó
  antes de tiempo (a mitad de la fase de medición bajo carga).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from gnd.models.speed_test import SpeedTestResult


class LoadError(Exception):
    """Fallo operacional del generador de carga (arranque o ejecución)."""

    def __init__(self, message: str, original_error: Exception | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.original_error = original_error


@runtime_checkable
class LoadHandle(Protocol):
    """Handle de una carga ya arrancada."""

    @property
    def is_running(self) -> bool:
        """True mientras la carga sigue ejecutándose en background."""
        ...

    def finish(self) -> SpeedTestResult:
        """Espera el fin de la carga y devuelve su resultado.

        Lanza `LoadError` si la carga falló.
        """
        ...


@runtime_checkable
class LoadGenerator(Protocol):
    """Fuente de carga controlada de enlace."""

    @property
    def available(self) -> bool:
        """True si la fuente de carga está instalada/disponible."""
        ...

    def start(self) -> LoadHandle:
        """Arranca la carga en background. Lanza `LoadError` si no puede."""
        ...
