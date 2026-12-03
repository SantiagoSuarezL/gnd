"""Live Match Monitor — monitoreo en vivo durante una partida (Fase 15).

Detecta el inicio/fin de una partida vía LCU gameflow, monitorea la
latencia al servidor real de la partida con pings periódicos y alerta
ante picos transitorios (subidas que se normalizan) para que el usuario
decida si seguir jugando o dejarlo por ese día.

Alcance "Básico" (Fase 15): auto-detect, ping continuo, detección de
picos, alertas (toast + sonido), resumen en memoria. Sin overlay ni
correlación con recursos locales (Fase 16).
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from gnd.application.live_assessment import (
    LiveAssessmentConfig,
    LiveAssessmentSnapshot,
    assess_live_match,
)
from gnd.domain.ports.connectivity_probe import ConnectivityProbe
from gnd.domain.ports.game_latency_source import GameLatencySource
from gnd.domain.ports.lcu_client import LcuClient
from gnd.domain.ports.live_match_session_repository import (
    LiveMatchSessionRepository,
)
from gnd.domain.ports.lockfile_reader import LockfileReader
from gnd.domain.ports.notifier import DesktopNotifier
from gnd.domain.ports.ping_runner import PingRunner
from gnd.models.game_latency import GameLatencySample
from gnd.models.gameflow_session import GameflowSession
from gnd.models.live_assessment import LiveAssessment
from gnd.models.live_match_session import LiveMatchSession
from gnd.models.notification import DesktopNotification
from gnd.models.probe_result import ProbeOutcomeKind

logger = logging.getLogger(__name__)


@dataclass
class LiveMatchStatus:
    state: str  # "idle" | "monitoring" | "disconnected" | "finished"
    game_server_ip: str | None = None
    region_tag: str | None = None
    last_latency_ms: float | None = None
    latency_source: str | None = None
    samples: int = 0
    spikes: int = 0
    started_at: datetime | None = None
    finished_at: datetime | None = None


@dataclass
class LiveMatchConfig:
    poll_interval_seconds: float = 5.0
    ping_interval_seconds: float = 2.0
    spike_threshold_ms: float = 150.0
    spike_min_samples: int = 2  # muestras consecutivas sobre threshold
    alert_cooldown_seconds: float = 30.0
    rolling_window_size: int = 150  # ~5 min a 2s
    sound_alert: bool = True
    record_timeline: bool = False
    logs_dir: Path | None = None
    # Fase A+B (fix `SIN CONECTIVIDAD` falso):
    # `disconnected` se basa en señales de CONECTIVIDAD (sonda independiente
    # + LCU), NO en `stats is None` del ping al game server. `stats is None`
    # (no SUCCESS) sólo excluye la muestra de latencia (Protocolo 2 / 4.1).
    disconnect_after_failures: int = 3  # señales de conectividad seguidas
    recover_after_successes: int = 1  # señales de conectividad para recuperar
    # Si True, un ping ICMP fallido al game server cuenta como fallo de
    # conectividad. Default False: el game server de LoL no responde ICMP.
    use_game_server_icmp_as_connectivity: bool = False


class LiveMatchMonitor:
    """Monitorea una partida en vivo. Corre en un thread daemon."""

    def __init__(
        self,
        *,
        lockfile_reader: LockfileReader,
        lcu_client: LcuClient,
        ping_runner: PingRunner,
        notifier: DesktopNotifier | None = None,
        repository: LiveMatchSessionRepository | None = None,
        config: LiveMatchConfig | None = None,
        on_status: Callable[[LiveMatchStatus], None] | None = None,
        connectivity_probe: ConnectivityProbe | None = None,
        game_latency_source: GameLatencySource | None = None,
        assessment_config: LiveAssessmentConfig | None = None,
    ) -> None:
        self._lockfile_reader = lockfile_reader
        self._lcu_client = lcu_client
        self._ping = ping_runner
        self._notifier = notifier
        self._repository = repository
        self._config = config or LiveMatchConfig()
        self._on_status = on_status or (lambda _: None)
        # Fase A+B: sonda de conectividad independiente (opcional). Si None,
        # sólo se usa señal LCU; `stats is None` no dispara `disconnected`.
        self._connectivity_probe = connectivity_probe
        # Fase 16 / Opción B: RTT real medido por el propio juego (opcional).
        self._game_latency_source = game_latency_source
        # Fase 16.1: assessment de 120 s bajo demanda. El buffer lo llena el
        # loop con ventanas únicas; `assess_recent` NO vuelve a tocar la
        # fuente (evita concurrencia con el tail de archivos). Default None
        # = comportamiento idéntico si no se inyecta.
        self._assessment_config = assessment_config or LiveAssessmentConfig()
        # La evaluación es abierta (hasta que el usuario corte): el buffer
        # cubre toda la partida, con el tope de `max_duration_seconds`.
        buffer_size = max(
            24,
            round(
                self._assessment_config.max_duration_seconds
                / self._assessment_config.window_seconds
            ),
        )
        self._recent_samples: deque[GameLatencySample] = deque(maxlen=buffer_size)
        self._samples_lock = threading.Lock()

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._status = LiveMatchStatus(state="idle")
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # Control público
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, name="gnd-live-match", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
        self._thread = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def status(self) -> LiveMatchStatus:
        with self._lock:
            return self._status

    @property
    def supports_live_assessment(self) -> bool:
        """True si hay RTT del cliente (logs del juego) que evaluar.

        Sin ``GameLatencySource`` la latencia es ICMP: otra base de medición.
        El assessment no la usa, así que el botón se deshabilita en vez de
        mostrar un ``sin_datos`` engañoso.
        """
        return self._game_latency_source is not None

    def assess_match(self) -> LiveAssessmentSnapshot:
        """Evalúa la partida desde la primera ventana hasta la última.

        La ventana es **abierta**: si el usuario no corta a los 120 s, las
        ventanas siguen sumándose hasta que pulse "Evaluar partida". El
        veredicto principal cubre todo lo observado; ``recent`` repite el
        cálculo sobre los últimos ``duration_seconds`` para que una racha
        reciente no quede diluida en el promedio de 20 minutos.

        Usa el buffer que el loop llena con ventanas únicas (no vuelve a
        leer ``GameLatencySource``, así no compite con el tail de archivos).
        El baseline sale de ``LiveMatchSession`` previas — misma base de
        medición — y la conectividad de la señal confirmada del monitor.
        """
        with self._samples_lock:
            buffered = list(self._recent_samples)
        samples = self._within_max_window(buffered)
        duration = self._observed_duration(samples)
        connectivity_ok = self._connectivity_signal()
        prior = self._recent_sessions()
        cfg = self._assessment_config

        overall = assess_live_match(
            samples,
            prior_sessions=prior,
            connectivity_ok=connectivity_ok,
            config=cfg,
            duration_seconds=duration,
        )

        recent: LiveAssessment | None = None
        if duration > cfg.duration_seconds * 1.5:
            tail = self._tail_window(samples, cfg.duration_seconds)
            if tail:
                recent = assess_live_match(
                    tail,
                    prior_sessions=prior,
                    connectivity_ok=connectivity_ok,
                    config=cfg,
                    duration_seconds=cfg.duration_seconds,
                )
        return LiveAssessmentSnapshot(overall=overall, recent=recent)

    def _connectivity_signal(self) -> bool | None:
        """``False`` solo si el monitor confirmó desconexión; ``None`` = no sé."""
        state = self.status.state
        if state == "disconnected":
            return False
        if state in ("monitoring", "finished"):
            return True
        return None

    def _within_max_window(
        self, samples: list[GameLatencySample]
    ) -> list[GameLatencySample]:
        """Recorta al tope defensivo; si todo está viejo, no inventa."""
        if not samples:
            return []
        cfg = self._assessment_config
        cutoff = datetime.now() - timedelta(seconds=cfg.max_duration_seconds)
        timed = [
            sample
            for sample in samples
            if sample.observed_at is not None and sample.observed_at >= cutoff
        ]
        if timed:
            return timed
        if any(sample.observed_at is not None for sample in samples):
            # Hay timestamps pero todos fuera del tope: dato viejo.
            return []
        # Fuente sin `observed_at`: usar las últimas ventanas del tope.
        max_windows = max(1, round(cfg.max_duration_seconds / cfg.window_seconds))
        return samples[-max_windows:]

    def _observed_duration(self, samples: list[GameLatencySample]) -> float:
        """Duración real de lo observado, no la nominal de 120 s.

        Es el mayor entre "ventanas × cadencia" y el span con timestamps:
        así los huecos del log se traducen en cobertura < 100%, y una fuente
        sin timestamps no infla la cobertura por artefacto.
        """
        cfg = self._assessment_config
        if not samples:
            return cfg.duration_seconds
        observed = [
            sample.observed_at for sample in samples if sample.observed_at is not None
        ]
        span = (max(observed) - min(observed)).total_seconds() if observed else 0.0
        duration = max(len(samples) * cfg.window_seconds, span + cfg.window_seconds)
        return min(duration, cfg.max_duration_seconds)

    def _tail_window(
        self, samples: list[GameLatencySample], seconds: float
    ) -> list[GameLatencySample]:
        """Últimas ``seconds`` de ventanas (para el bloque "reciente")."""
        observed = [
            sample.observed_at for sample in samples if sample.observed_at is not None
        ]
        if observed:
            cutoff = max(observed) - timedelta(seconds=seconds)
            # Estrictamente después del corte: una ventana de 120 s con
            # cadencia de 10 s son 12 ventanas, no 13.
            tail = [
                sample
                for sample in samples
                if sample.observed_at is not None and sample.observed_at > cutoff
            ]
            if tail:
                return tail
        count = max(1, round(seconds / self._assessment_config.window_seconds))
        return samples[-count:]

    def _recent_sessions(self) -> list[LiveMatchSession]:
        if self._repository is None:
            return []
        try:
            return self._repository.list_recent(limit=50)
        except Exception as exc:  # noqa: BLE001 — EP §1.2
            logger.warning("live_match.list_recent lanzó: %r -> sin baseline", exc)
            return []

    def assessment_progress(self) -> tuple[int, int, int]:
        """``(ventanas_actuales, minimo, confiable)`` para el botón en vivo."""
        with self._samples_lock:
            windows = len(self._recent_samples)
        cfg = self._assessment_config
        return windows, cfg.min_windows, cfg.confident_windows

    def _append_sample(self, sample: GameLatencySample) -> None:
        with self._samples_lock:
            self._recent_samples.append(sample)

    # ------------------------------------------------------------------ #
    # Loop principal
    # ------------------------------------------------------------------ #

    def _run(self) -> None:
        logger.info("live_match.start", extra={"event": "live_match.start"})
        self._update_status(state="idle")
        consecutive_over = 0
        last_alert_at: float = 0.0
        consecutive_failures = 0  # señales de CONECTIVIDAD seguidas (no latencia)
        consecutive_connectivity_successes = 0
        was_disconnected = False
        latencies: deque[float] = deque(maxlen=self._config.rolling_window_size)
        jitters: deque[float] = deque(maxlen=self._config.rolling_window_size)
        timeline: list[dict[str, Any]] = []
        game_server_ip: str | None = None
        region_tag: str | None = None
        started_at: datetime | None = None
        samples = 0
        spikes = 0
        last_window_key: str | int | None = None

        try:
            while not self._stop_event.is_set():
                # 1) Poll LCU.
                lockfile = self._lockfile_reader.read()
                session: GameflowSession | None = None
                if lockfile is not None:
                    session = self._lcu_client.get_gameflow_session(lockfile)

                # `lcu_ok` = pudimos leer lockfile + gameflow. Si `lcu_ok` es
                # False NO es "partida terminó": es que no llegamos al LCU.
                lcu_ok = lockfile is not None and session is not None
                phase = session.phase if session is not None else None
                match_active = bool(
                    lcu_ok
                    and phase == "InProgress"
                    and session is not None
                    and session.has_active_game_server()
                )
                reconnect_phase = bool(lcu_ok and phase == "Reconnect")
                lcu_match_hint = bool(lcu_ok and phase == "InProgress")
                lcu_lost = game_server_ip is not None and not lcu_ok

                if match_active and session is not None:
                    if game_server_ip is None:
                        game_server_ip = session.server_ip or game_server_ip
                        region_tag = session.region_tag
                        started_at = datetime.now()
                        # No mezclar el assessment con la cola de la partida
                        # anterior: el buffer arranca limpio por partida.
                        with self._samples_lock:
                            self._recent_samples.clear()
                        last_window_key = None
                        self._update_status(
                            state="monitoring",
                            game_server_ip=game_server_ip,
                            region_tag=region_tag,
                            started_at=started_at,
                        )
                        logger.info(
                            "live_match.monitoring_start",
                            extra={
                                "event": "live_match.start",
                                "game_server_ip": game_server_ip,
                                "region_tag": region_tag,
                            },
                        )

                    # Latencia: preferir el RTT real que mide el propio juego
                    # (netlog/netstats). Es el número in-game; el game server
                    # no responde ICMP (`stats is None` NO es desconexión).
                    latency = None
                    jitter = None
                    loss = None
                    outcome = None
                    new_window = False
                    spike_value = None
                    latency_source = None
                    use_icmp_latency = self._game_latency_source is None

                    sample: GameLatencySample | None = None
                    if not use_icmp_latency:
                        sample = self._safe_game_latency(game_server_ip or "")

                    # El ping ICMP se conserva sólo si es la fuente de latencia
                    # o si el flag de conectividad lo exige (en LoL siempre
                    # TIMEOUT: no aporta latencia, sólo `outcome`).
                    if game_server_ip is not None and (
                        use_icmp_latency
                        or self._config.use_game_server_icmp_as_connectivity
                    ):
                        result = self._ping.ping(
                            target_ip=game_server_ip,
                            target_name="riot_game_server",
                            provider="riot_game_server",
                            count=1,
                            timeout_ms=1000,
                        )
                        outcome = result.outcome
                    else:
                        result = None

                    if sample is not None:
                        latency = sample.rtt_ms
                        jitter = sample.jitter_ms
                        loss = sample.packet_loss_pct
                        latency_source = sample.source
                        # El juego escribe una ventana cada ~10 s: sólo se
                        # cuenta/grafica cuando aparece una ventana nueva.
                        # `game.time` identifica la fila; si falta, se usa el
                        # mtime del log (cambia en cada flush).
                        if sample.game_time_ms is not None:
                            window_key: str | int | None = sample.game_time_ms
                        elif sample.observed_at is not None:
                            window_key = sample.observed_at.isoformat()
                        else:
                            window_key = None
                        if window_key is None or window_key != last_window_key:
                            last_window_key = window_key
                            new_window = True
                            samples += 1
                            self._append_sample(sample)
                            latencies.append(latency)
                            if jitter is not None:
                                jitters.append(jitter)
                            spike_value = (
                                sample.latency_max_ms
                                if sample.latency_max_ms is not None
                                else latency
                            )
                            timeline.append(
                                {
                                    "ts": datetime.now().isoformat(),
                                    "latency_ms": latency,
                                    "jitter_ms": jitter,
                                    "packet_loss_pct": loss,
                                    "latency_max_ms": sample.latency_max_ms,
                                    "source": latency_source,
                                }
                            )
                    elif use_icmp_latency:
                        samples += 1
                        new_window = True
                        if result is not None and result.stats is not None:
                            latency = result.stats.avg_ms
                            jitter = result.stats.jitter_ms
                            loss = result.stats.packet_loss_pct
                            latency_source = "icmp"
                            latencies.append(latency)
                            if jitter is not None:
                                jitters.append(jitter)
                            spike_value = latency
                        timeline.append(
                            {
                                "ts": datetime.now().isoformat(),
                                "latency_ms": latency,
                                "jitter_ms": jitter,
                                "packet_loss_pct": loss,
                                "source": latency_source,
                            }
                        )

                    # --- Conectividad (Fase A+B): separada de la latencia ---
                    # Señal 1: ping al game server NO cuenta por defecto.
                    # Señal 2: sonda independiente a target conocido (opcional).
                    # (match_active ya implica `lcu_ok`.)
                    connectivity_ok = self._safe_probe_connected()
                    if self._config.use_game_server_icmp_as_connectivity:
                        connectivity_ok = connectivity_ok and outcome in (
                            ProbeOutcomeKind.SUCCESS,
                            ProbeOutcomeKind.FILTERED,
                        )

                    if connectivity_ok:
                        consecutive_failures = 0
                        consecutive_connectivity_successes += 1
                        if (
                            was_disconnected
                            and consecutive_connectivity_successes
                            >= self._config.recover_after_successes
                        ):
                            was_disconnected = False
                            logger.info(
                                "live_match.reconnected",
                                extra={"event": "live_match.reconnected"},
                            )
                            self._fire_reconnected(game_server_ip or "")
                    else:
                        consecutive_connectivity_successes = 0
                        consecutive_failures += 1
                        if (
                            consecutive_failures
                            >= self._config.disconnect_after_failures
                            and not was_disconnected
                        ):
                            was_disconnected = True
                            logger.warning(
                                "live_match.disconnect",
                                extra={
                                    "event": "live_match.disconnect",
                                    "consecutive_failures": consecutive_failures,
                                    "game_server_ip": game_server_ip,
                                },
                            )
                            self._fire_disconnected(game_server_ip or "")

                    # Spike detection: con logs del juego cada fila ya es un
                    # agregado de ~10 s y `latency_max_ms` captura el pico
                    # transitorio de la ventana, así que alcanza 1 ventana.
                    # Con ICMP se mantiene `spike_min_samples` consecutivas.
                    required_windows = (
                        1 if sample is not None else self._config.spike_min_samples
                    )
                    if (
                        new_window
                        and spike_value is not None
                        and spike_value > self._config.spike_threshold_ms
                    ):
                        consecutive_over += 1
                    elif new_window:
                        consecutive_over = 0

                    if (
                        new_window
                        and spike_value is not None
                        and consecutive_over >= required_windows
                        and (time.monotonic() - last_alert_at)
                        >= self._config.alert_cooldown_seconds
                    ):
                        spikes += 1
                        last_alert_at = time.monotonic()
                        self._fire_alert(spike_value, game_server_ip)
                        logger.warning(
                            "live_match.spike",
                            extra={
                                "event": "live_match.spike",
                                "latency_ms": spike_value,
                                "threshold_ms": self._config.spike_threshold_ms,
                                "game_server_ip": game_server_ip,
                            },
                        )

                    state = "disconnected" if was_disconnected else "monitoring"
                    self._update_status(
                        state=state,
                        game_server_ip=game_server_ip,
                        region_tag=region_tag,
                        last_latency_ms=latency,
                        latency_source=latency_source,
                        samples=samples,
                        spikes=spikes,
                        started_at=started_at,
                    )

                    self._sleep(self._config.ping_interval_seconds)
                elif (
                    reconnect_phase
                    or lcu_lost
                    or (game_server_ip is not None and lcu_match_hint)
                ):
                    # Match no está limpio pero NO se confirmó fin: disconnected,
                    # NO finalizar sesión. `Reconnect`, LCU inalcanzable, o
                    # InProgress sin server todavía (transitorio).
                    consecutive_connectivity_successes = 0
                    consecutive_failures += 1
                    consecutive_over = 0
                    if (
                        consecutive_failures >= self._config.disconnect_after_failures
                        and not was_disconnected
                    ):
                        was_disconnected = True
                        logger.warning(
                            "live_match.disconnect",
                            extra={
                                "event": "live_match.disconnect",
                                "consecutive_failures": consecutive_failures,
                                "game_server_ip": game_server_ip,
                                "reason": (
                                    "reconnect_phase"
                                    if reconnect_phase
                                    else "lcu_lost" if lcu_lost else "no_active_server"
                                ),
                            },
                        )
                        self._fire_disconnected(game_server_ip or "")
                    if game_server_ip is not None:
                        self._update_status(
                            state="disconnected",
                            game_server_ip=game_server_ip,
                            region_tag=region_tag,
                            samples=samples,
                            spikes=spikes,
                            started_at=started_at,
                        )
                    self._sleep(self._config.poll_interval_seconds)
                else:
                    # Partida terminó (LCU responde y no hay match) o no hay partida.
                    if game_server_ip is not None:
                        # Finalizar sesión.
                        finished_at = datetime.now()
                        logger.info(
                            "live_match.finish",
                            extra={
                                "event": "live_match.finish",
                                "samples": samples,
                                "spikes": spikes,
                                "game_server_ip": game_server_ip,
                            },
                        )
                        self._persist_session(
                            game_server_ip=game_server_ip,
                            region_tag=region_tag,
                            started_at=started_at or finished_at,
                            finished_at=finished_at,
                            samples=samples,
                            spikes=spikes,
                            latencies=latencies,
                            jitters=jitters,
                        )
                        if (
                            self._config.record_timeline
                            and self._config.logs_dir is not None
                        ):
                            self._write_timeline(timeline, self._config.logs_dir)
                        self._fire_summary(samples, spikes, game_server_ip)
                        self._update_status(
                            state="finished",
                            game_server_ip=game_server_ip,
                            region_tag=region_tag,
                            samples=samples,
                            spikes=spikes,
                            started_at=started_at,
                            finished_at=finished_at,
                        )
                        # Reset para la próxima partida.
                        game_server_ip = None
                        region_tag = None
                        started_at = None
                        samples = 0
                        spikes = 0
                        consecutive_over = 0
                        consecutive_failures = 0
                        consecutive_connectivity_successes = 0
                        was_disconnected = False
                        last_window_key = None
                        latencies.clear()
                        jitters.clear()
                        timeline.clear()
                    self._sleep(self._config.poll_interval_seconds)
        except Exception as exc:  # noqa: BLE001
            logger.exception("live_match.error: %r", exc)
        finally:
            logger.info("live_match.stop", extra={"event": "live_match.finish"})

    def _safe_probe_connected(self) -> bool:
        """Sonda de conectividad independiente; nunca lanza; default True.

        Sin sonda inyectada, no se puede verificar pérdida externa ⇒ True
        (no inventar `disconnected`). Si la sonda lanza, idem.
        """
        if self._connectivity_probe is None:
            return True
        try:
            return bool(self._connectivity_probe.is_connected())
        except Exception as exc:  # noqa: BLE001 — EP §1.2
            logger.warning("connectivity_probe lanzó: %r -> asumir conectado", exc)
            return True

    def _safe_game_latency(self, ip: str) -> GameLatencySample | None:
        """RTT real del juego; nunca lanza; None = sin muestra fresca."""
        if self._game_latency_source is None:
            return None
        try:
            return self._game_latency_source.latest(ip)
        except Exception as exc:  # noqa: BLE001 — EP §1.2
            logger.warning("game_latency_source lanzó: %r -> sin muestra", exc)
            return None

    def _persist_session(
        self,
        *,
        game_server_ip: str,
        region_tag: str | None,
        started_at: datetime,
        finished_at: datetime,
        samples: int,
        spikes: int,
        latencies: deque[float],
        jitters: deque[float],
    ) -> None:
        if self._repository is None:
            return
        lat_list = list(latencies)
        jit_list = list(jitters)
        session = LiveMatchSession(
            game_server_ip=game_server_ip,
            precision_tier="exact_ip",
            region_tag=region_tag,
            started_at=started_at,
            ended_at=finished_at,
            samples_count=samples,
            spikes_count=spikes,
            latency_min_ms=(min(lat_list) if lat_list else None),
            latency_max_ms=(max(lat_list) if lat_list else None),
            latency_avg_ms=((sum(lat_list) / len(lat_list)) if lat_list else None),
            jitter_avg_ms=((sum(jit_list) / len(jit_list)) if jit_list else None),
        )
        try:
            self._repository.save(session)
        except Exception as exc:  # noqa: BLE001
            logger.exception("live_match.persist_error: %r", exc)

    def _write_timeline(self, entries: list[dict[str, Any]], logs_dir: Path) -> None:
        try:
            logs_dir.mkdir(parents=True, exist_ok=True)
            day = datetime.now().strftime("%Y%m%d")
            path = logs_dir / f"live_match_{day}.jsonl"
            with path.open("a", encoding="utf-8") as fh:
                for entry in entries:
                    fh.write(json.dumps(entry, ensure_ascii=False) + "\\n")
        except Exception as exc:  # noqa: BLE001
            logger.exception("live_match.timeline_error: %r", exc)

    def _fire_disconnected(self, ip: str) -> None:
        if self._config.sound_alert:
            try:
                import winsound

                winsound.MessageBeep(winsound.MB_ICONHAND)
            except Exception:  # noqa: BLE001
                pass
        if self._notifier is not None:
            try:
                self._notifier.notify(
                    DesktopNotification(
                        title="GND — Sin conectividad",
                        message=f"Sin señal de conectividad (server {ip}) "
                        f"({self._config.disconnect_after_failures} señales seguidas)",
                    )
                )
            except Exception:  # noqa: BLE001
                pass

    def _fire_reconnected(self, ip: str) -> None:
        if self._notifier is not None:
            try:
                self._notifier.notify(
                    DesktopNotification(
                        title="GND — Conectividad restaurada",
                        message=f"El game server {ip} volvió a responder",
                    )
                )
            except Exception:  # noqa: BLE001
                pass

    def _sleep(self, seconds: float) -> None:
        self._stop_event.wait(timeout=seconds)

    def _update_status(self, **kwargs: object) -> None:
        with self._lock:
            for key, value in kwargs.items():
                if hasattr(self._status, key):
                    setattr(self._status, key, value)
        self._on_status(self.status)

    def _fire_alert(self, latency: float | None, ip: str) -> None:
        # Sonido.
        if self._config.sound_alert:
            try:
                import winsound

                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            except Exception:  # noqa: BLE001
                pass
        # Toast.
        if self._notifier is not None:
            try:
                self._notifier.notify(
                    DesktopNotification(
                        title="GND — Pico de latencia",
                        message=(
                            f"Latencia {latency} ms en {ip} "
                            f"(umbral {self._config.spike_threshold_ms} ms)"
                        ),
                    )
                )
            except Exception:  # noqa: BLE001
                pass

    def _fire_summary(self, samples: int, spikes: int, ip: str) -> None:
        if self._notifier is not None:
            try:
                self._notifier.notify(
                    DesktopNotification(
                        title="GND — Partida finalizada",
                        message=f"{samples} muestras, {spikes} picos en {ip}",
                    )
                )
            except Exception:  # noqa: BLE001
                pass
