"""Fake in-memory de LoadGenerator para tests (R5).

La "carga" es síncrona y sin red: `start()` marca la fuente como
activa y `finish()` la desactiva y devuelve el resultado programado.
Eso permite afirmar en los tests que los pings de la fase "bajo
carga" ocurrieron con la fuente activa y los de recuperación, no.
"""

from __future__ import annotations

from gnd.domain.ports.load_generator import LoadError
from gnd.models.speed_test import SpeedTestResult


class FakeLoadHandle:
    """Handle del FakeLoadGenerator; refleja el estado de su fuente."""

    def __init__(self, generator: FakeLoadGenerator) -> None:
        self._generator = generator

    @property
    def is_running(self) -> bool:
        return self._generator._check_running()

    def finish(self) -> SpeedTestResult:
        return self._generator._finish()


class FakeLoadGenerator:
    """LoadGenerator programable.

    kwargs:
    - result: throughput a devolver en `finish()` (default fijo).
    - fail_on_start: `start()` lanza LoadError.
    - fail_on_finish: `finish()` lanza LoadError (carga que muere
      durante la fase bajo carga).
    - available: valor de la property `available` (default True).
    - loaded_batches: simula una carga que termina sola: tras esa
      cantidad de chequeos de `is_running` (uno por batch de ping
      del caso de uso), el handle pasa a no-running. `None` = la
      carga sigue activa hasta `finish()` (default).

    Atributos para aserciones: `start_calls`, `finish_calls`,
    `active` (True entre start y finish).
    """

    def __init__(
        self,
        *,
        result: SpeedTestResult | None = None,
        fail_on_start: bool = False,
        fail_on_finish: bool = False,
        available: bool = True,
        loaded_batches: int | None = None,
    ) -> None:
        self._result = result or SpeedTestResult(
            latency_ms=15.0,
            jitter_ms=2.0,
            download_mbps=100.0,
            upload_mbps=50.0,
            packet_loss_pct=0.0,
            server_name="Test Server",
            server_country="Test Country",
            isp="Test ISP",
        )
        self._fail_on_start = fail_on_start
        self._fail_on_finish = fail_on_finish
        self._available = available
        self._loaded_batches = loaded_batches
        self._running_checks = 0
        self.start_calls = 0
        self.finish_calls = 0
        self.active = False

    @property
    def available(self) -> bool:
        return self._available

    def start(self) -> FakeLoadHandle:
        self.start_calls += 1
        if not self._available:
            raise LoadError("fake load unavailable")
        if self._fail_on_start:
            raise LoadError("fake start error")
        self.active = True
        return FakeLoadHandle(self)

    def _check_running(self) -> bool:
        if self._loaded_batches is None:
            return self.active
        running = self._running_checks < self._loaded_batches
        self._running_checks += 1
        return running

    def _finish(self) -> SpeedTestResult:
        self.finish_calls += 1
        self.active = False
        if self._fail_on_finish:
            raise LoadError("fake finish error")
        return self._result

    def set_result(self, result: SpeedTestResult) -> None:
        self._result = result
