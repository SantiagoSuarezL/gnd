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
from datetime import datetime
from pathlib import Path
from typing import Any

from gnd.domain.ports.lcu_client import LcuClient
from gnd.domain.ports.live_match_session_repository import (
    LiveMatchSessionRepository,
)
from gnd.domain.ports.lockfile_reader import LockfileReader
from gnd.domain.ports.notifier import DesktopNotifier
from gnd.domain.ports.ping_runner import PingRunner
from gnd.models.gameflow_session import GameflowSession
from gnd.models.live_match_session import LiveMatchSession
from gnd.models.notification import DesktopNotification

logger = logging.getLogger(__name__)


@dataclass
class LiveMatchStatus:
    state: str  # "idle" | "monitoring" | "finished"
    game_server_ip: str | None = None
    region_tag: str | None = None
    last_latency_ms: float | None = None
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
    disconnect_after_failures: int = 3  # muestras consecutivas sin respuesta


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
    ) -> None:
        self._lockfile_reader = lockfile_reader
        self._lcu_client = lcu_client
        self._ping = ping_runner
        self._notifier = notifier
        self._repository = repository
        self._config = config or LiveMatchConfig()
        self._on_status = on_status or (lambda s: None)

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

    # ------------------------------------------------------------------ #
    # Loop principal
    # ------------------------------------------------------------------ #

    def _run(self) -> None:
        logger.info("live_match.start", extra={"event": "live_match.start"})
        self._update_status(state="idle")
        consecutive_over = 0
        last_alert_at: float = 0.0
        consecutive_failures = 0
        was_disconnected = False
        latencies: deque[float] = deque(maxlen=self._config.rolling_window_size)
        jitters: deque[float] = deque(maxlen=self._config.rolling_window_size)
        timeline: list[dict[str, Any]] = []
        game_server_ip: str | None = None
        region_tag: str | None = None
        started_at: datetime | None = None
        samples = 0
        spikes = 0

        try:
            while not self._stop_event.is_set():
                # 1) Poll LCU.
                lockfile = self._lockfile_reader.read()
                session: GameflowSession | None = None
                if lockfile is not None:
                    session = self._lcu_client.get_gameflow_session(lockfile)

                phase = session.phase if session is not None else None
                if (
                    phase == "InProgress"
                    and session is not None
                    and session.has_active_game_server()
                ):
                    if game_server_ip is None:
                        game_server_ip = session.server_ip
                        region_tag = session.region_tag
                        started_at = datetime.now()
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

                    # Ping.
                    if game_server_ip is not None:
                        result = self._ping.ping(
                            target_ip=game_server_ip,
                            target_name="riot_game_server",
                            provider="riot_game_server",
                            count=1,
                            timeout_ms=1000,
                        )
                        samples += 1
                        latency = None
                        jitter = None
                        loss = None
                        if result.stats is not None:
                            latency = result.stats.avg_ms
                            jitter = result.stats.jitter_ms
                            loss = result.stats.packet_loss_pct
                        if latency is not None:
                            latencies.append(latency)
                            consecutive_failures = 0
                            if was_disconnected:
                                was_disconnected = False
                                logger.info(
                                    "live_match.reconnected",
                                    extra={"event": "live_match.reconnected"},
                                )
                                self._fire_reconnected(game_server_ip)
                        else:
                            consecutive_failures += 1

                        if jitter is not None:
                            jitters.append(jitter)
                        timeline.append(
                            {
                                "ts": datetime.now().isoformat(),
                                "latency_ms": latency,
                                "jitter_ms": jitter,
                                "packet_loss_pct": loss,
                            }
                        )

                        if (
                            consecutive_failures
                            >= self._config.disconnect_after_failures
                        ):
                            if not was_disconnected:
                                was_disconnected = True
                                logger.warning(
                                    "live_match.disconnect",
                                    extra={
                                        "event": "live_match.disconnect",
                                        "consecutive_failures": consecutive_failures,
                                        "game_server_ip": game_server_ip,
                                    },
                                )
                                self._fire_disconnected(game_server_ip)
                            self._update_status(
                                state="disconnected",
                                game_server_ip=game_server_ip,
                                region_tag=region_tag,
                                last_latency_ms=latency,
                                samples=samples,
                                spikes=spikes,
                                started_at=started_at,
                            )
                        else:
                            self._update_status(
                                state="monitoring",
                                game_server_ip=game_server_ip,
                                region_tag=region_tag,
                                last_latency_ms=latency,
                                samples=samples,
                                spikes=spikes,
                                started_at=started_at,
                            )

                        # Spike detection.
                        if (
                            latency is not None
                            and latency > self._config.spike_threshold_ms
                        ):
                            consecutive_over += 1
                        else:
                            consecutive_over = 0

                        if (
                            consecutive_over >= self._config.spike_min_samples
                            and (time.monotonic() - last_alert_at)
                            >= self._config.alert_cooldown_seconds
                        ):
                            spikes += 1
                            last_alert_at = time.monotonic()
                            self._fire_alert(latency, game_server_ip)
                            logger.warning(
                                "live_match.spike",
                                extra={
                                    "event": "live_match.spike",
                                    "latency_ms": latency,
                                    "threshold_ms": self._config.spike_threshold_ms,
                                    "game_server_ip": game_server_ip,
                                },
                            )
                            self._update_status(
                                state="monitoring",
                                game_server_ip=game_server_ip,
                                region_tag=region_tag,
                                last_latency_ms=latency,
                                samples=samples,
                                spikes=spikes,
                                started_at=started_at,
                            )

                    self._sleep(self._config.ping_interval_seconds)
                else:
                    # Partida terminó o no hay partida.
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
                        was_disconnected = False
                        latencies.clear()
                        jitters.clear()
                        timeline.clear()
                    self._sleep(self._config.poll_interval_seconds)
        except Exception as exc:  # noqa: BLE001
            logger.exception("live_match.error: %r", exc)
        finally:
            logger.info("live_match.stop", extra={"event": "live_match.finish"})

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
                        message=f"Sin respuesta del game server {ip} "
                        f"({self._config.disconnect_after_failures} muestras fallidas)",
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
