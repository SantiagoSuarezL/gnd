"""Assessment en vivo de 120 s — evaluación sin falsos positivos (Fase 16.1).

Motivación
==========
El diagnóstico pre-partida mide con ICMP/TCP y compara contra
``HistoricalBaseline``. El RTT en vivo lo mide el **cliente de LoL**
(netlog/netstats), que es otra base de medición: sumar tick del servidor,
procesamiento del cliente y ventanas de ~10 s. Comparar ambas bases dispara
falsos positivos (p. ej. un RTT de 75 ms contra un baseline de 35 ms activa
``_rule5`` con ``> 2x``).

Este módulo resuelve el problema con tres guardias:

1. **Misma base**: el baseline en vivo se calcula con ``LiveMatchSession``
   previas (también RTT de cliente), nunca con ``HistoricalBaseline``.
2. **Condiciones sostenidas**: un pico aislado no produce ``no_ranked``; se
   exige una proporción de ventanas, no un máximo puntual.
3. **Confianza explícita**: con menos de ``confident_windows`` ventanas no se
   declara ``estable`` ni ``no_ranked``; como mucho ``riesgo``.

No toca ``_rule5``, no crea providers, no calcula score y no persiste nada.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from statistics import median

from gnd.domain.ports.game_latency_source import GameLatencySource
from gnd.models.game_latency import GameLatencySample
from gnd.models.live_assessment import LiveAssessment, LiveAssessmentVerdict
from gnd.models.live_match_session import LiveMatchSession

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LiveAssessmentConfig:
    """Umbrales y garantías de confianza del assessment en vivo.

    Los valores de RTT están calibrados para el RTT **in-game** (cliente),
    no para ICMP. Son un punto de partida conservador: se pueden ajustar
    con el historial real de ``LiveMatchSession`` sin tocar la lógica.
    """

    duration_seconds: float = 120.0  # ventana nominal/mínima
    # La evaluación es abierta: si el usuario no corta a los 120 s, la
    # ventana sigue hasta que pulse "Evaluar partida". Este es el tope
    # defensivo (1 h) para no arrastrar datos de una partida anterior.
    max_duration_seconds: float = 3600.0
    window_seconds: float = 10.0  # cadencia típica de netlog/netstats
    poll_seconds: float = 2.0
    min_windows: int = 4
    confident_windows: int = 8
    min_coverage_ratio: float = 0.5

    # Bandas absolutas de RTT in-game (ms).
    rtt_caution_ms: float = 130.0
    rtt_bad_ms: float = 200.0

    # Jitter (ms). El jitter extremo solo se vuelve no_ranked al duplicar
    # el umbral malo; el umbral malo por sí solo es riesgo.
    jitter_caution_ms: float = 20.0
    jitter_bad_ms: float = 40.0

    # Packet loss (%). Mismos órdenes que el motor pre-partida (1/3).
    loss_caution_pct: float = 1.0
    loss_bad_pct: float = 3.0
    loss_ratio_caution: float = 0.10
    loss_ratio_bad: float = 0.30

    # Picos: proporción de ventanas con peor RTT sobre el umbral. El umbral
    # se eleva con el nivel normal (baseline/promedio) para que un jugador
    # con RTT estable alto no vea "picos" en cada ventana.
    spike_threshold_ms: float = 150.0
    spike_avg_factor: float = 1.5
    spike_ratio_caution: float = 0.15
    spike_ratio_bad: float = 0.30

    # Baseline en vivo (misma base de medición).
    baseline_min_sessions: int = 3
    baseline_caution_factor: float = 1.5
    baseline_bad_factor: float = 2.0

    def __post_init__(self) -> None:
        for name in (
            "duration_seconds",
            "max_duration_seconds",
            "window_seconds",
            "poll_seconds",
        ):
            value = getattr(self, name)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} debe ser finito y > 0")
        if self.max_duration_seconds <= self.duration_seconds:
            raise ValueError("max_duration_seconds debe ser mayor que duration_seconds")
        if not 0 < self.min_windows <= self.confident_windows:
            raise ValueError("se requiere 0 < min_windows <= confident_windows")
        if not 0.0 <= self.min_coverage_ratio <= 1.0:
            raise ValueError("min_coverage_ratio debe estar entre 0 y 1")
        if not 0 < self.rtt_caution_ms < self.rtt_bad_ms:
            raise ValueError("se requiere 0 < rtt_caution_ms < rtt_bad_ms")
        if not 0 <= self.jitter_caution_ms < self.jitter_bad_ms:
            raise ValueError("se requiere 0 <= jitter_caution_ms < jitter_bad_ms")
        if not 0 <= self.loss_caution_pct < self.loss_bad_pct <= 100:
            raise ValueError("se requiere 0 <= loss_caution < loss_bad <= 100")
        if not 0 <= self.loss_ratio_caution < self.loss_ratio_bad <= 1:
            raise ValueError(
                "se requiere 0 <= loss_ratio_caution < loss_ratio_bad <= 1"
            )
        if not math.isfinite(self.spike_threshold_ms) or self.spike_threshold_ms <= 0:
            raise ValueError("spike_threshold_ms debe ser finito y > 0")
        if not math.isfinite(self.spike_avg_factor) or self.spike_avg_factor <= 1:
            raise ValueError("spike_avg_factor debe ser finito y > 1")
        if not 0 <= self.spike_ratio_caution < self.spike_ratio_bad <= 1:
            raise ValueError(
                "se requiere 0 <= spike_ratio_caution < spike_ratio_bad <= 1"
            )
        if self.baseline_min_sessions < 1:
            raise ValueError("baseline_min_sessions debe ser >= 1")
        if not 1 < self.baseline_caution_factor < self.baseline_bad_factor:
            raise ValueError(
                "se requiere 1 < baseline_caution_factor < baseline_bad_factor"
            )


VERDICT_SEVERITY: dict[str, int] = {
    "sin_datos": 0,
    "insuficiente": 1,
    "estable": 2,
    "riesgo": 3,
    "no_ranked": 4,
}


@dataclass(frozen=True)
class LiveAssessmentSnapshot:
    """Resultado de una evaluación abierta de la partida.

    ``overall`` cubre toda la partida observada (desde la primera ventana
    hasta la última) y es el veredicto principal. ``recent`` repite el
    cálculo solo sobre los últimos ``duration_seconds`` cuando la ventana
    ya es más larga que eso, para que una racha reciente no quede diluida
    en el promedio de 20 minutos.
    """

    overall: LiveAssessment
    recent: LiveAssessment | None = None

    @property
    def verdict(self) -> LiveAssessmentVerdict:
        """Veredicto operativo: el peor entre la partida y los últimos 120 s.

        Mostrar "estable" en verde mientras los últimos 120 s están en 190 ms
        sería una falsa tranquilidad: la racha reciente manda para decidir
        si seguir jugando.
        """
        if self.recent is None:
            return self.overall.verdict
        if (
            VERDICT_SEVERITY[self.recent.verdict]
            > VERDICT_SEVERITY[self.overall.verdict]
        ):
            return self.recent.verdict
        return self.overall.verdict

    def __post_init__(self) -> None:
        if not isinstance(self.overall, LiveAssessment):
            raise TypeError("overall debe ser un LiveAssessment")
        if self.recent is not None:
            if not isinstance(self.recent, LiveAssessment):
                raise TypeError("recent debe ser un LiveAssessment o None")
            if self.recent.windows > self.overall.windows:
                raise ValueError("recent no puede tener más ventanas que overall")


def _sample_key(sample: GameLatencySample) -> tuple[object, ...]:
    """Clave de deduplicación: una ventana de juego se lee una sola vez."""
    if sample.game_time_ms is not None:
        return ("game_time", sample.game_time_ms)
    return ("observed", sample.observed_at, sample.rtt_ms)


def _dedupe(samples: Sequence[GameLatencySample]) -> list[GameLatencySample]:
    seen: set[tuple[object, ...]] = set()
    unique: list[GameLatencySample] = []
    for sample in samples:
        key = _sample_key(sample)
        if key in seen:
            continue
        seen.add(key)
        unique.append(sample)
    return unique


def _live_baseline(
    prior_sessions: Sequence[LiveMatchSession],
    min_sessions: int,
) -> tuple[float | None, int]:
    """Mediana de RTT de sesiones previas, en la misma base de medición.

    Solo cuentan sesiones con ``latency_avg_ms`` y muestras > 0. Devuelve
    ``(None, n)`` si no se alcanza ``min_sessions``; ``n`` se informa igual
    para que la UI pueda decir "3 sesiones previas, insuficientes".
    """
    values = [
        session.latency_avg_ms
        for session in prior_sessions
        if session.latency_avg_ms is not None and session.samples_count > 0
    ]
    if len(values) < min_sessions:
        return None, len(values)
    return float(median(values)), len(values)


def _coverage_suffix(windows: int, expected: int, coverage: float) -> str:
    """Menciona la cobertura solo cuando falta algo (huecos del log)."""
    if expected <= windows or coverage >= 0.95:
        return ""
    return f" (cobertura {coverage:.0%} de {expected} esperadas)"


def assess_live_match(
    samples: Sequence[GameLatencySample],
    *,
    prior_sessions: Sequence[LiveMatchSession] = (),
    connectivity_ok: bool | None = None,
    config: LiveAssessmentConfig | None = None,
    duration_seconds: float | None = None,
) -> LiveAssessment:
    """Evalúa una ventana de RTT en vivo sin comparar contra ICMP.

    Args:
        samples: Ventanas recolectadas (se deduplican por ``game_time_ms``).
        prior_sessions: ``LiveMatchSession`` previas para el baseline en vivo.
        connectivity_ok: ``False`` solo si el monitor confirmó desconexión;
            ``None`` = desconocido (no penaliza).
        config: Umbrales; si es None se usan los defaults.
        duration_seconds: Duración real de la ventana (default: config).

    Returns:
        ``LiveAssessment`` trazable. Nunca lanza por datos faltantes: los
        faltantes se representan con ``None`` y un veredicto explícito.
    """
    cfg = config or LiveAssessmentConfig()
    duration = (
        cfg.duration_seconds if duration_seconds is None else float(duration_seconds)
    )
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("duration_seconds debe ser finito y > 0")

    expected = max(1, round(duration / cfg.window_seconds))
    unique = _dedupe(samples)
    windows = len(unique)
    coverage = min(1.0, windows / expected)
    baseline, baseline_sessions = _live_baseline(
        prior_sessions, cfg.baseline_min_sessions
    )

    avg_rtt: float | None = None
    max_rtt: float | None = None
    avg_jitter: float | None = None
    median_loss: float | None = None
    loss_windows = 0
    loss_ratio = 0.0
    spike_windows = 0
    spike_ratio = 0.0
    started_at: datetime | None = None
    ended_at: datetime | None = None

    spike_threshold = cfg.spike_threshold_ms

    if windows:
        rtts = [sample.rtt_ms for sample in unique]
        avg_rtt = sum(rtts) / windows
        max_rtt = max(
            (
                sample.latency_max_ms
                if sample.latency_max_ms is not None
                else sample.rtt_ms
            )
            for sample in unique
        )
        jitters = [
            sample.jitter_ms for sample in unique if sample.jitter_ms is not None
        ]
        if jitters:
            avg_jitter = sum(jitters) / len(jitters)
        losses = [
            sample.packet_loss_pct
            for sample in unique
            if sample.packet_loss_pct is not None
        ]
        if losses:
            median_loss = float(median(losses))
        loss_windows = sum(1 for loss in losses if loss >= cfg.loss_caution_pct)
        loss_ratio = loss_windows / windows
        # Un jugador con RTT estable alto no debe ver "pico" en cada ventana:
        # el umbral sube con el baseline y con el promedio observado.
        if baseline is not None:
            spike_threshold = max(
                spike_threshold, baseline * cfg.baseline_caution_factor
            )
        spike_threshold = max(spike_threshold, avg_rtt * cfg.spike_avg_factor)
        spike_windows = sum(
            1
            for sample in unique
            if (
                sample.latency_max_ms
                if sample.latency_max_ms is not None
                else sample.rtt_ms
            )
            > spike_threshold
        )
        spike_ratio = spike_windows / windows
        observed = [
            sample.observed_at for sample in unique if sample.observed_at is not None
        ]
        if observed:
            started_at, ended_at = min(observed), max(observed)

    caution_rtt = cfg.rtt_caution_ms
    bad_rtt = cfg.rtt_bad_ms
    if baseline is not None:
        caution_rtt = max(caution_rtt, baseline * cfg.baseline_caution_factor)
        bad_rtt = max(bad_rtt, baseline * cfg.baseline_bad_factor)

    hard: list[str] = []
    caution: list[str] = []

    if avg_rtt is not None and avg_rtt >= bad_rtt:
        hard.append(f"RTT promedio {avg_rtt:.0f} ms ≥ {bad_rtt:.0f} ms")
    if loss_ratio >= cfg.loss_ratio_bad or (
        loss_windows >= 2
        and median_loss is not None
        and median_loss >= cfg.loss_bad_pct
    ):
        hard.append(
            f"pérdida de paquetes en {loss_windows}/{windows} ventanas"
            f" (mediana {median_loss:.1f}%)"
            if median_loss is not None
            else f"pérdida de paquetes en {loss_windows}/{windows} ventanas"
        )
    if spike_ratio >= cfg.spike_ratio_bad:
        hard.append(
            f"{spike_windows}/{windows} ventanas con pico > {spike_threshold:.0f} ms"
        )
    if avg_jitter is not None and avg_jitter >= cfg.jitter_bad_ms * 2:
        hard.append(
            f"jitter promedio {avg_jitter:.0f} ms ≥ " f"{cfg.jitter_bad_ms * 2:.0f} ms"
        )

    if avg_rtt is not None and avg_rtt >= caution_rtt:
        caution.append(f"RTT promedio {avg_rtt:.0f} ms ≥ {caution_rtt:.0f} ms")
    if loss_ratio >= cfg.loss_ratio_caution or (
        loss_windows >= 1
        and median_loss is not None
        and median_loss >= cfg.loss_caution_pct
    ):
        caution.append(
            f"pérdida de paquetes en {loss_windows}/{windows} ventanas"
            + (f" (mediana {median_loss:.1f}%)" if median_loss is not None else "")
        )
    if spike_ratio >= cfg.spike_ratio_caution:
        caution.append(
            f"{spike_windows}/{windows} ventanas con pico > {spike_threshold:.0f} ms"
        )
    if avg_jitter is not None and avg_jitter >= cfg.jitter_caution_ms:
        caution.append(
            f"jitter promedio {avg_jitter:.0f} ms ≥ {cfg.jitter_caution_ms:.0f} ms"
        )
    if max_rtt is not None and max_rtt >= bad_rtt * 2:
        # Un pico aislado no es no_ranked, pero tampoco debe pasar como estable.
        caution.append(f"pico severo de {max_rtt:.0f} ms")

    def _build(verdict: LiveAssessmentVerdict, reasons: list[str]) -> LiveAssessment:
        return LiveAssessment(
            verdict=verdict,
            windows=windows,
            expected_windows=expected,
            coverage_ratio=coverage,
            duration_seconds=duration,
            avg_rtt_ms=avg_rtt,
            max_rtt_ms=max_rtt,
            avg_jitter_ms=avg_jitter,
            median_loss_pct=median_loss,
            windows_over_spike_threshold=spike_windows,
            spike_ratio=spike_ratio,
            baseline_avg_ms=baseline,
            baseline_sessions=baseline_sessions,
            reasons=tuple(reasons),
            started_at=started_at,
            ended_at=ended_at,
        )

    context: list[str] = []
    if baseline is not None:
        context.append(
            f"baseline en vivo {baseline:.0f} ms ({baseline_sessions} sesiones)"
        )

    # 1) Desconexión confirmada: es la única señal que gana sin ventanas.
    if connectivity_ok is False:
        return _build(
            "no_ranked",
            ["sin conectividad confirmada durante la ventana", *context],
        )

    # 2) Sin datos frescos: no se inventa latencia.
    if windows == 0:
        return _build(
            "sin_datos",
            ["sin ventanas frescas del cliente de LoL", *context],
        )

    # 3) Menos del mínimo absoluto: no se declara nada, pero se muestran señales.
    if windows < cfg.min_windows:
        reasons = [
            f"{windows} ventanas en {duration:.0f} s; "
            f"mínimo {cfg.min_windows} para evaluar"
            + _coverage_suffix(windows, expected, coverage)
        ]
        if hard:
            reasons.append("señal fuerte: " + "; ".join(hard))
        elif caution:
            reasons.append("señal: " + "; ".join(caution))
        reasons.extend(context)
        return _build("insuficiente", reasons)

    # 4) Ventanas medias o cobertura baja: se puede avisar, pero no declarar
    #    estable/no_ranked. Una señal fuerte sí alcanza para riesgo.
    if windows < cfg.confident_windows or coverage < cfg.min_coverage_ratio:
        note = f"{windows} ventanas en {duration:.0f} s" + _coverage_suffix(
            windows, expected, coverage
        )
        if hard:
            return _build(
                "riesgo",
                [f"señal fuerte; {note}", *hard, *context],
            )
        if caution:
            return _build(
                "riesgo",
                [note, *caution, *context],
            )
        if coverage < cfg.min_coverage_ratio:
            why = f"cobertura {coverage:.0%} < {cfg.min_coverage_ratio:.0%}"
        else:
            missing = cfg.confident_windows - windows
            why = f"faltan {missing} ventanas para {cfg.confident_windows}"
        return _build("insuficiente", [f"{note}; {why}", *context])

    # 5) Ventanas suficientes: veredicto confiable.
    if hard:
        return _build("no_ranked", [*hard, *context])
    if caution:
        return _build("riesgo", [*caution, *context])

    reasons = [
        f"{windows} ventanas en {duration:.0f} s",
        f"RTT promedio {avg_rtt:.0f} ms (máx {max_rtt:.0f} ms)",
    ]
    if avg_jitter is not None:
        reasons.append(f"jitter {avg_jitter:.0f} ms")
    if spike_windows:
        reasons.append(f"{spike_windows} pico(s) aislado(s) > {spike_threshold:.0f} ms")
    if median_loss is not None:
        reasons.append(f"pérdida mediana {median_loss:.1f}%")
    reasons.extend(context)
    return _build("estable", reasons)


def collect_live_samples(
    source: GameLatencySource,
    *,
    duration_seconds: float,
    poll_seconds: float = 2.0,
    server_ip: str | None = None,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
    cancel: Callable[[], bool] | None = None,
) -> list[GameLatencySample]:
    """Recolecta ventanas únicas durante ``duration_seconds``.

    ``GameLatencySource.latest`` hace tail de archivos que se escriben cada
    ~10 s; sondear cada 2 s devuelve la misma ventana varias veces. Por eso
    se deduplica por ``game_time_ms`` (o ``observed_at`` + ``rtt_ms``).

    ``sleep``, ``monotonic`` y ``cancel`` se inyectan para testear el loop
    sin esperas reales. La cancelación se comprueba entre sondeos: con
    ``poll_seconds`` de 2 s el corte es inmediato en términos prácticos.
    """
    if not math.isfinite(duration_seconds) or duration_seconds <= 0:
        raise ValueError("duration_seconds debe ser finito y > 0")
    if not math.isfinite(poll_seconds) or poll_seconds <= 0:
        raise ValueError("poll_seconds debe ser finito y > 0")

    samples: list[GameLatencySample] = []
    seen: set[tuple[object, ...]] = set()
    deadline = monotonic() + duration_seconds

    while True:
        if cancel is not None and cancel():
            break
        try:
            sample = source.latest(server_ip)
        except Exception:  # noqa: BLE001 — EP §1.2: el puerto promete no lanzar
            logger.exception("GameLatencySource.latest lanzó; se ignora la lectura")
            sample = None
        if sample is not None:
            key = _sample_key(sample)
            if key not in seen:
                seen.add(key)
                samples.append(sample)
        remaining = deadline - monotonic()
        if remaining <= 0:
            break
        sleep(min(poll_seconds, remaining))

    return samples
