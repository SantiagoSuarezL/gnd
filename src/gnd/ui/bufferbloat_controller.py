"""Controller para bufferbloat bajo demanda (R5).

Mismo patrón que SpeedTestComparisonController: ejecuta el caso de
uso en un thread daemon (reposo + carga ookla + recuperación,
~1-2 minutos) y notifica vía callbacks, que la UI agenda en el main
loop con `root.after`. EP §1.2: ninguna excepción llega a la UI.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from gnd.application.bufferbloat import BufferbloatUseCase
from gnd.application.run_full_diagnostics import DiagnosticTargets
from gnd.models.bufferbloat import BufferbloatResult

logger = logging.getLogger(__name__)

ResultCallback = Callable[[BufferbloatResult], None]
ErrorCallback = Callable[[str], None]


class BufferbloatController:
    """Orquesta la medición de bufferbloat en un thread daemon."""

    def __init__(
        self,
        *,
        use_case: BufferbloatUseCase,
        targets: DiagnosticTargets,
        on_result: ResultCallback,
        on_error: ErrorCallback,
    ) -> None:
        self._use_case = use_case
        self._targets = targets
        self._on_result = on_result
        self._on_error = on_error
        self._thread: threading.Thread | None = None

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def run_async(self) -> None:
        """Lanza la medición en un thread daemon. No bloquea."""
        if self.is_running():
            logger.warning("run_async llamado con una medición en curso — ignorado")
            return
        self._thread = threading.Thread(
            target=self._worker,
            name="gnd-bufferbloat",
            daemon=True,
        )
        self._thread.start()

    def _worker(self) -> None:
        try:
            result = self._use_case.execute(self._targets)
            self._on_result(result)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Bufferbloat controller worker falló")
            self._on_error(f"Error inesperado en bufferbloat: {exc!r}")
