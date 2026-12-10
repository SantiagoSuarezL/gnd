"""Caso de uso Bufferbloat — latencia bajo carga controlada (R5).

Flujo (opt-in separado, nunca dentro del Run Diagnostics normal):
1. Reposo: ping a gateway + internacional IPv4.
2. Carga: arranca el LoadGenerator (Ookla concurrente) y muestrea
   en batches cortos hasta que la carga termina de verdad (un
   batch fijo de ~10 s no cubre los ~30 s de ookla descarga+
   subida — hallazgo de la validación in-vivo); los batches se
   mergean en una sola fase. Recién después espera su fin
   (`finish()` hace join — la recuperación jamás mide sobre una
   carga todavía viva).
3. Recuperación: ping otra vez con la carga ya cortada.

Report-only experimental: sin DB, sin schema, sin score/motor/
veredicto. El grado sale del delta de promedio carga-reposo con
umbrales configurables y provisorios (analysis.bufferbloat); con
carga fallida o no disponible el grado es `sin_datos` aunque se
hayan medido números, porque sin evidencia de carga real la
comparación no dice nada (falsos negativos: la spec manda validar
antes de confiar).

Contrato R1 aplicable: el internacional efectivo es el primer host
IPv4 configurado del grupo; si el grupo está vacío no hay target
internacional — nunca se sustituye por el CDN local.
"""

from __future__ import annotations

import logging
import math
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime

from gnd.analysis.bufferbloat import (
    absent_phase_stats,
    build_target_result,
    compute_phase_stats,
    grade_for_target,
    merge_phase_probes,
    overall_grade,
)
from gnd.application.run_full_diagnostics import DiagnosticTargets
from gnd.domain.ports.load_generator import LoadGenerator, LoadHandle
from gnd.domain.ports.ping_runner import PingRunner
from gnd.models.bufferbloat import (
    BufferbloatPhaseStats,
    BufferbloatResult,
    BufferbloatTargetResult,
)
from gnd.models.probe_result import ProbeOutcomeKind, ProbeResult
from gnd.models.speed_test import SpeedTestResult

logger = logging.getLogger(__name__)

_PROVIDER_LOCAL = "local"
_PROVIDER_RIOT_INTERNATIONAL = "riot_international"

# (target_name, target_ip, provider)
_TargetSpec = tuple[str, str, str]

# Tope de batches en la fase bajo carga: con batch=mitad de
# samples_per_phase (5 con el default) son ~180 muestras ≈ 3 min,
# holgado sobre cualquier ookla (su propio timeout es 120 s).
_MAX_LOADED_BATCHES = 36


@dataclass(frozen=True)
class BufferbloatConfig:
    """Parámetros de la medición de bufferbloat (validación fail-fast)."""

    samples_per_phase: int = 10
    ping_timeout_ms: int = 1000
    moderate_delta_ms: float = 10.0
    high_delta_ms: float = 30.0

    def __post_init__(self) -> None:
        # Delta de promedios con <3 muestras por fase es ruido, no
        # señal (misma guarda de n mínimo que R2.2).
        if self.samples_per_phase < 3:
            raise ValueError(
                "samples_per_phase debe ser >= 3 para que el delta promedio "
                f"sea señal, fue {self.samples_per_phase}"
            )
        if self.ping_timeout_ms < 1:
            raise ValueError(
                f"ping_timeout_ms debe ser >= 1, fue {self.ping_timeout_ms}"
            )
        for name, value in (
            ("moderate_delta_ms", self.moderate_delta_ms),
            ("high_delta_ms", self.high_delta_ms),
        ):
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} debe ser finito y > 0, fue {value}")
        if not self.moderate_delta_ms < self.high_delta_ms:
            raise ValueError(
                "moderate_delta_ms debe ser < high_delta_ms, fue "
                f"{self.moderate_delta_ms} >= {self.high_delta_ms}"
            )


class BufferbloatUseCase:
    """Orquesta reposo → carga → recuperación. DI completa por Protocol.

    EP §1.2: ningún fallo de ping individual ni de la carga se
    propaga — se refleja en el resultado (`sin_datos` + explicación).
    """

    def __init__(
        self,
        *,
        ping_runner: PingRunner,
        load_generator: LoadGenerator,
        config: BufferbloatConfig | None = None,
    ) -> None:
        self._ping = ping_runner
        self._load = load_generator
        self._config = config or BufferbloatConfig()

    @property
    def load_available(self) -> bool:
        return bool(getattr(self._load, "available", True))

    @property
    def config(self) -> BufferbloatConfig:
        return self._config

    def execute(self, targets: DiagnosticTargets) -> BufferbloatResult:
        cfg = self._config
        specs = self._resolve_specs(targets)
        logger.info(
            "Bufferbloat: medición iniciada",
            extra={"event": "bufferbloat.start", "targets": len(specs)},
        )
        if not specs:
            return BufferbloatResult(
                targets=(),
                load=None,
                load_available=self.load_available,
                samples_per_phase=cfg.samples_per_phase,
                grade="sin_datos",
                explanation=(
                    "Sin targets configurados (gateway ni internacional IPv4).",
                ),
            )
        if not self.load_available:
            return BufferbloatResult(
                targets=(),
                load=None,
                load_available=False,
                samples_per_phase=cfg.samples_per_phase,
                grade="sin_datos",
                explanation=(
                    "ookla-speedtest no encontrado en PATH: sin fuente de "
                    "carga no hay medición válida. Instálalo desde "
                    "https://www.speedtest.net/apps/cli",
                ),
            )

        started = time.perf_counter()
        idle_probes = self._ping_all(specs)

        load_result: SpeedTestResult | None = None
        load_error: str | None = None
        ended_during_loaded = False
        loaded_probes: dict[str, ProbeResult] = {}
        handle: LoadHandle | None = None
        try:
            handle = self._load.start()
        except Exception as exc:  # noqa: BLE001 — EP §1.2, se refleja en el resultado
            logger.exception(
                "Bufferbloat: la carga no arrancó",
                extra={"event": "bufferbloat.load_start_error"},
            )
            load_error = f"la carga no arrancó ({exc})"

        recovery_probes: dict[str, ProbeResult] = {}
        loaded_requested: dict[str, int] = {}
        if handle is not None:
            try:
                loaded_probes, loaded_requested = self._sample_loaded(specs, handle)
                ended_during_loaded = bool(loaded_probes) and not handle.is_running
            finally:
                try:
                    load_result = handle.finish()
                except Exception as exc:  # noqa: BLE001 — ídem
                    logger.exception(
                        "Bufferbloat: la carga falló durante la medición",
                        extra={"event": "bufferbloat.load_error"},
                    )
                    load_error = f"la carga falló ({exc})"
            # Recién acá la carga está cortada (finish hizo join).
            recovery_probes = self._ping_all(specs)

        target_results = tuple(
            self._build_target(
                spec, idle_probes, loaded_probes, recovery_probes, loaded_requested
            )
            for spec in specs
        )
        grade = "sin_datos"
        if load_result is not None:
            grade = overall_grade(
                target_results,
                moderate_delta_ms=cfg.moderate_delta_ms,
                high_delta_ms=cfg.high_delta_ms,
            )
        explanation = self._build_explanation(
            target_results,
            load_result=load_result,
            load_error=load_error,
            ended_during_loaded=ended_during_loaded,
        )
        duration_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "Bufferbloat: medición completada",
            extra={
                "event": "bufferbloat.finish",
                "grade": grade,
                "duration_ms": round(duration_ms, 2),
                "load_ok": load_result is not None,
            },
        )
        return BufferbloatResult(
            targets=target_results,
            load=load_result,
            load_available=True,
            samples_per_phase=cfg.samples_per_phase,
            grade=grade,
            explanation=explanation,
        )

    def _resolve_specs(self, targets: DiagnosticTargets) -> list[_TargetSpec]:
        specs: list[_TargetSpec] = []
        if targets.gateway_ip:
            specs.append(("gateway", targets.gateway_ip, _PROVIDER_LOCAL))
        if targets.riot_international:
            host = targets.riot_international[0]
            specs.append(
                (
                    f"{_PROVIDER_RIOT_INTERNATIONAL}:{host}",
                    host,
                    _PROVIDER_RIOT_INTERNATIONAL,
                )
            )
        return specs

    def _sample_loaded(
        self, specs: list[_TargetSpec], handle: LoadHandle
    ) -> tuple[dict[str, ProbeResult], dict[str, int]]:
        """Muestrea batches cortos mientras la carga siga activa.

        Devuelve los probes mergeados por provider y el total de
        muestras pedidas en la fase. Si la carga ya terminó al
        primer chequeo, no hay batches (fase ausente): mejor
        ausente que medir en reposo disfrazado de carga.
        """
        batch_count = max(1, self._config.samples_per_phase // 2)
        batches: dict[str, list[ProbeResult]] = {
            provider: [] for _, _, provider in specs
        }
        requested: dict[str, int] = {provider: 0 for _, _, provider in specs}
        done = 0
        while handle.is_running and done < _MAX_LOADED_BATCHES:
            batch = self._ping_all(specs, count=batch_count)
            done += 1
            for provider, probe in batch.items():
                batches[provider].append(probe)
                requested[provider] += batch_count
        merged = {
            provider: merge_phase_probes(probes)
            for provider, probes in batches.items()
            if probes
        }
        return merged, requested

    def _ping_all(
        self, specs: list[_TargetSpec], count: int | None = None
    ) -> dict[str, ProbeResult]:
        """Ping a todos los targets en paralelo (mismo patrón que el run normal)."""
        cfg = self._config
        ping_count = cfg.samples_per_phase if count is None else count

        def _ping(spec: _TargetSpec) -> ProbeResult:
            target_name, target_ip, provider = spec
            try:
                return self._ping.ping(
                    target_ip,
                    target_name,
                    provider,
                    ping_count,
                    cfg.ping_timeout_ms,
                    family="ipv4",
                )
            except Exception:  # noqa: BLE001 — un target caído no aborta la fase
                logger.exception(
                    "Bufferbloat: ping falló inesperadamente",
                    extra={
                        "event": "bufferbloat.ping_error",
                        "provider": provider,
                    },
                )
                return ProbeResult(
                    target_name=target_name,
                    target_ip=target_ip,
                    provider=provider,
                    outcome=ProbeOutcomeKind.TIMEOUT,
                    stats=None,
                    timestamp=datetime.now(),
                )

        with ThreadPoolExecutor(max_workers=len(specs)) as pool:
            results = list(pool.map(_ping, specs))
        return {probe.provider: probe for probe in results}

    def _build_target(
        self,
        spec: _TargetSpec,
        idle_probes: dict[str, ProbeResult],
        loaded_probes: dict[str, ProbeResult],
        recovery_probes: dict[str, ProbeResult],
        loaded_requested: dict[str, int] | None = None,
    ) -> BufferbloatTargetResult:
        target_name, target_ip, provider = spec
        requested = self._config.samples_per_phase
        idle_probe = idle_probes.get(provider)
        loaded_probe = loaded_probes.get(provider)
        recovery_probe = recovery_probes.get(provider)
        if (
            idle_probe is not None
            and loaded_probe is not None
            and recovery_probe is not None
        ):
            return build_target_result(
                target_name=target_name,
                target_ip=target_ip,
                idle=idle_probe,
                loaded=loaded_probe,
                recovery=recovery_probe,
                requested=requested,
                requested_loaded=(loaded_requested or {}).get(provider, requested),
            )

        phase_requested = {
            "idle": requested,
            "loaded": (loaded_requested or {}).get(provider, 0),
            "recovery": requested,
        }

        def _phase(
            probes: dict[str, ProbeResult], phase_name: str
        ) -> BufferbloatPhaseStats:
            probe = probes.get(provider)
            phase_total = phase_requested[phase_name]
            if probe is None:
                # Fase no medida (la carga no arrancó): ausente explícito.
                return absent_phase_stats(provider, phase_name, phase_total)
            return compute_phase_stats(probe, phase_name, phase_total)

        return BufferbloatTargetResult(
            provider=provider,
            target_name=target_name,
            target_ip=target_ip,
            idle=_phase(idle_probes, "idle"),
            loaded=_phase(loaded_probes, "loaded"),
            recovery=_phase(recovery_probes, "recovery"),
        )

    def _build_explanation(
        self,
        target_results: tuple[BufferbloatTargetResult, ...],
        *,
        load_result: SpeedTestResult | None,
        load_error: str | None,
        ended_during_loaded: bool,
    ) -> tuple[str, ...]:
        cfg = self._config
        lines: list[str] = [
            "Experimental: grado provisorio desde el delta de promedio "
            f"bajo carga (moderado >= {cfg.moderate_delta_ms:.0f} ms, "
            f"alto >= {cfg.high_delta_ms:.0f} ms). Un resultado bajo no "
            "descarta bufferbloat si la carga no saturó el enlace."
        ]
        if load_error is not None:
            lines.append(
                f"Sin grado: {load_error}. Los números medidos se "
                "muestran, pero sin carga válida la comparación no vale."
            )
            return tuple(lines)
        if load_result is not None:
            lines.append(
                f"Carga lograda (ookla): {load_result.download_mbps:.1f} Mbps "
                f"de bajada, {load_result.upload_mbps:.1f} Mbps de subida."
            )
        if ended_during_loaded:
            lines.append(
                "La carga terminó durante el último batch bajo carga: "
                "sus últimas muestras pueden ser ya de recuperación "
                "(cola drenando)."
            )
        for target in target_results:
            grade = grade_for_target(
                target,
                moderate_delta_ms=cfg.moderate_delta_ms,
                high_delta_ms=cfg.high_delta_ms,
            )
            delta = target.delta_avg_ms
            if grade in ("moderado", "alto") and delta is not None:
                origin = (
                    "buffer local (gateway: Wi-Fi/router)"
                    if target.provider == _PROVIDER_LOCAL
                    else "buffer aguas arriba (internacional: ISP/ruta)"
                )
                lines.append(
                    f"{target.provider}: +{delta:.1f} ms bajo carga "
                    f"({grade}) — {origin}."
                )
            recovery_delta = target.recovery_delta_avg_ms
            if recovery_delta is not None and recovery_delta >= cfg.moderate_delta_ms:
                lines.append(
                    f"{target.provider}: tras cortar la carga sigue "
                    f"+{recovery_delta:.1f} ms sobre el reposo en la "
                    "ventana medida (no se recuperó)."
                )
        return tuple(lines)
