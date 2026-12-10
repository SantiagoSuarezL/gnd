"""Adapter real de LoadGenerator: OoklaLoadGenerator (R5).

Reusa el SpeedTestController existente (ookla-speedtest): su
descarga+subida satura el enlace real y el resultado reporta el
throughput efectivamente logrado — la evidencia de que hubo carga
de verdad, no una tasa fija que en un enlace ancho ni siquiera
rozaría el buffer. `start()` corre `run()` en un thread daemon y
`finish()` hace join: la fase de recuperación del caller nunca
mide sobre una carga todavía viva. Si ookla falta, `available`
es False y `start()` lanza LoadError (el wiring no crashea,
Regla 12b.2.1).
"""

from __future__ import annotations

import logging
import threading

from gnd.domain.ports.load_generator import LoadError
from gnd.domain.ports.speed_test_controller import SpeedTestController
from gnd.models.speed_test import SpeedTestResult

logger = logging.getLogger(__name__)


class _OoklaLoadHandle:
    """Handle con thread propio; captura resultado o error de la carga."""

    def __init__(self, controller: SpeedTestController) -> None:
        self._result: SpeedTestResult | None = None
        self._error: Exception | None = None
        self._thread = threading.Thread(
            target=self._run_guarded,
            args=(controller,),
            name="gnd-bufferbloat-load",
            daemon=True,
        )

    def start(self) -> None:
        self._thread.start()

    @property
    def is_running(self) -> bool:
        return self._thread.is_alive()

    def finish(self) -> SpeedTestResult:
        self._thread.join()
        if self._error is not None:
            raise LoadError(
                f"la carga falló: {self._error}", original_error=self._error
            ) from self._error
        if self._result is None:  # defensivo: _run_guarded siempre setea algo
            raise LoadError("la carga terminó sin resultado")
        return self._result

    def _run_guarded(self, controller: SpeedTestController) -> None:
        try:
            self._result = controller.run()
        except Exception as exc:  # noqa: BLE001 — se relanza en finish()
            logger.exception(
                "Carga de bufferbloat falló en background",
                extra={"event": "bufferbloat.load_error"},
            )
            self._error = exc


class OoklaLoadGenerator:
    """LoadGenerator sobre SpeedTestController (un handle por medición)."""

    def __init__(self, speed_test_controller: SpeedTestController) -> None:
        self._controller = speed_test_controller

    @property
    def available(self) -> bool:
        return bool(getattr(self._controller, "available", True))

    def start(self) -> _OoklaLoadHandle:
        if not self.available:
            raise LoadError(
                "ookla-speedtest no encontrado en PATH — carga no disponible"
            )
        handle = _OoklaLoadHandle(self._controller)
        handle.start()
        return handle
