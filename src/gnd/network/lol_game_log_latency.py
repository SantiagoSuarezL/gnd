"""Adapter real ``GameLatencySource``: RTT del propio cliente de LoL.

El game server no responde ICMP ni TCP-443, pero el cliente del juego mide
el RTT de sus paquetes confiables y lo escribe en:

- ``Logs/GameLogs/<sesión>/<sesión>_netlog.txt`` (texto, fila cada ~10 s):
  ``ping`` (col 8), ``Latency in Window`` (14), ``Packet Loss percentage in
  Window`` (15), ``Jitter in Window`` (16), ``Latency Min/Max in Window``
  (19/20).
- ``Logs/GameLogs/<sesión>/<sesión>_netstats.csv`` (CSV con header, fila
  cada ~10 s): ``network.rtt_average`` y ``network.rtt_jitter`` en segundos,
  ``network.peer_address``/``network.peer_port``.

Es exactamente el número que el jugador ve in-game (el mismo que decide
entrar o no a ranked). El adapter lee incrementalmente (tail) y descarta
filas incompletas mientras el juego escribe.

Reglas:
- Nunca lanza (EP §1.2): cualquier error de IO/parseo → log + ``None``.
- No inventa latencia: sin logs, sin partida, peer distinto o dato viejo
  (> ``max_age_seconds``) → ``None``.
- Solo lectura de archivos; no toca el proceso del juego ni inyecta paquetes.
"""

from __future__ import annotations

import csv
import logging
import os
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from gnd.models.game_latency import GameLatencySample

logger = logging.getLogger(__name__)

# Instalación default (launcher oficial) + fallback por usuario.
DEFAULT_LOG_ROOTS: tuple[str, ...] = (
    r"C:\Riot Games\League of Legends\Logs\GameLogs",
    "%LOCALAPPDATA%/Riot Games/League of Legends/Logs/GameLogs",
)

# Columnas de netlog.txt (1/29/2017). Solo se usan las que importan.
_NETLOG_TIME = 0
_NETLOG_PING = 8
_NETLOG_LATENCY_WINDOW = 14
_NETLOG_LOSS_WINDOW_PCT = 15
_NETLOG_JITTER_WINDOW = 16
_NETLOG_LATENCY_MIN_WINDOW = 19
_NETLOG_LATENCY_MAX_WINDOW = 20
_NETLOG_MIN_COLUMNS = 21
_SESSION_SUFFIXES = ("_netlog.txt", "_netstats.csv")


class _FileTail:
    """Lector incremental de un archivo de texto que crece (tail robusto).

    Mantiene offset en bytes y un buffer para la última línea incompleta.
    Si el archivo se trunca o se recrea (size < offset), reinicia.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self._offset = 0
        self._buffer = ""

    def reset(self) -> None:
        self._offset = 0
        self._buffer = ""

    def drain(self) -> list[str]:
        """Devuelve las líneas nuevas completas (sin la última parcial)."""
        try:
            size = self.path.stat().st_size
        except OSError:
            return []
        if size < self._offset:
            self.reset()
        if size == self._offset:
            return []
        try:
            with self.path.open("rb") as fh:
                fh.seek(self._offset)
                chunk = fh.read()
        except OSError:
            return []
        if not chunk:
            return []
        self._offset += len(chunk)
        text = self._buffer + chunk.decode("utf-8", errors="replace")
        lines = text.splitlines()
        if text.endswith(("\n", "\r")):
            self._buffer = ""
        else:
            self._buffer = lines.pop() if lines else ""
        return [line for line in lines if line.strip()]


class _CsvTail:
    """Tail de un CSV con header (netstats.csv)."""

    def __init__(self, path: Path) -> None:
        self._tail = _FileTail(path)
        self._header: list[str] | None = None
        self.last_row: dict[str, str] | None = None

    def reset(self) -> None:
        self._tail.reset()
        self._header = None
        self.last_row = None

    def drain(self) -> None:
        for line in self._tail.drain():
            try:
                values = next(csv.reader([line]))
            except (csv.Error, StopIteration):
                continue
            if self._header is None:
                self._header = [v.strip() for v in values]
                continue
            if len(values) != len(self._header):
                # Línea parcial/corrupta: el juego todavía está escribiendo.
                continue
            self.last_row = dict(zip(self._header, values, strict=False))


def _to_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if parsed != parsed or parsed in (float("inf"), float("-inf")):  # NaN/inf
        return None
    return parsed


def _to_int(value: str | None) -> int | None:
    parsed = _to_float(value)
    if parsed is None:
        return None
    return int(parsed)


class LolGameLogLatencySource:
    """``GameLatencySource`` sobre los logs de red del cliente de LoL."""

    def __init__(
        self,
        *,
        log_root: str | Path | None = None,
        max_age_seconds: float = 15.0,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._explicit_root = Path(log_root) if log_root else None
        self._max_age_seconds = float(max_age_seconds)
        self._now = now
        self._bound_dir: Path | None = None
        self._bound_ip: str | None = None
        self._netlog_tail: _FileTail | None = None
        self._netstats_tail: _CsvTail | None = None
        self._last_netlog_sample: GameLatencySample | None = None
        self._proc_root: Path | None = None

    # ------------------------------------------------------------------ #
    # Contrato público
    # ------------------------------------------------------------------ #

    def latest(self, server_ip: str | None = None) -> GameLatencySample | None:
        """Última muestra fresca, o ``None``. Nunca lanza (EP §1.2)."""
        try:
            return self._latest(server_ip)
        except Exception as exc:  # noqa: BLE001 — EP §1.2
            logger.warning("game_latency.error: %r", exc)
            return None

    # ------------------------------------------------------------------ #
    # Interno
    # ------------------------------------------------------------------ #

    def _latest(self, server_ip: str | None) -> GameLatencySample | None:
        self._maybe_rebind(server_ip)
        if self._bound_dir is None:
            return None
        if self._netlog_tail is not None:
            for line in self._netlog_tail.drain():
                parsed = self._sample_from_netlog(line)
                if parsed is not None:
                    self._last_netlog_sample = parsed
        if self._netstats_tail is not None:
            self._netstats_tail.drain()

        if self._last_netlog_sample is not None:
            sample = self._last_netlog_sample
            source_path = self._session_file("_netlog.txt")
        else:
            sample = self._sample_from_netstats()
            source_path = self._session_file("_netstats.csv")
        if sample is None or source_path is None:
            return None

        mtime = self._mtime(source_path)
        if mtime is None:
            return None
        age = (self._now() - mtime).total_seconds()
        # `age < -5` cubre relojes desincronizados sin aceptar datos futuros.
        if age > self._max_age_seconds or age < -5.0:
            return None
        return replace(sample, observed_at=mtime)

    def _maybe_rebind(self, server_ip: str | None) -> None:
        if (
            self._bound_dir is not None
            and self._bound_dir.is_dir()
            and self._bound_ip == server_ip
            and not self._bound_is_stale()
        ):
            return
        candidate = self._scan(server_ip)
        if candidate is None:
            if self._bound_dir is not None and not self._bound_dir.is_dir():
                self._reset_binding()
            return
        if candidate != self._bound_dir:
            self._bind(candidate, server_ip)

    def _bound_is_stale(self) -> bool:
        path = self._session_file("_netlog.txt") or self._session_file("_netstats.csv")
        if path is None:
            return True
        mtime = self._mtime(path)
        if mtime is None:
            return True
        return (self._now() - mtime).total_seconds() > self._max_age_seconds

    def _bind(self, directory: Path, server_ip: str | None) -> None:
        self._bound_dir = directory
        self._bound_ip = server_ip
        netlog = self._session_file("_netlog.txt")
        netstats = self._session_file("_netstats.csv")
        self._netlog_tail = _FileTail(netlog) if netlog is not None else None
        self._netstats_tail = _CsvTail(netstats) if netstats is not None else None
        self._last_netlog_sample = None
        logger.info(
            "game_latency.bind",
            extra={
                "event": "game_latency.bind",
                "session": directory.name,
                "server_ip": server_ip,
            },
        )

    def _reset_binding(self) -> None:
        self._bound_dir = None
        self._bound_ip = None
        self._netlog_tail = None
        self._netstats_tail = None
        self._last_netlog_sample = None

    def _session_file(self, suffix: str) -> Path | None:
        if self._bound_dir is None:
            return None
        path = self._bound_dir / f"{self._bound_dir.name}{suffix}"
        return path if path.is_file() else None

    def _scan(self, server_ip: str | None) -> Path | None:
        candidates: list[Path] = []
        for root in self._roots():
            try:
                entries = list(root.iterdir())
            except OSError:
                continue
            for entry in entries:
                if not entry.is_dir():
                    continue
                if any(
                    (entry / f"{entry.name}{sfx}").is_file()
                    for sfx in _SESSION_SUFFIXES
                ):
                    candidates.append(entry)
        if not candidates:
            return None
        candidates.sort(key=self._dir_mtime, reverse=True)
        if server_ip is None:
            return candidates[0]
        for directory in candidates:
            netstats = directory / f"{directory.name}_netstats.csv"
            peer = self._peek_peer(netstats)
            if peer is None or peer == server_ip:
                return directory
        return None

    def _roots(self) -> list[Path]:
        if self._explicit_root is not None:
            return [self._explicit_root]
        roots: list[Path] = []
        for raw in DEFAULT_LOG_ROOTS:
            path = Path(os.path.expandvars(raw)).expanduser()
            if path.is_dir():
                roots.append(path)
        if not roots:
            proc_root = self._process_log_root()
            if proc_root is not None:
                roots.append(proc_root)
        return roots

    def _process_log_root(self) -> Path | None:
        """Deriva ``Logs/GameLogs`` desde el exe del juego (opcional, diferido)."""
        if self._proc_root is not None:
            return self._proc_root
        try:  # Regla 12b.2.1: import diferido, nunca crashea el wiring.
            import psutil
        except ImportError:
            return None
        try:
            for proc in psutil.process_iter(["name", "exe"]):
                name = (proc.info.get("name") or "").lower()
                if name != "league of legends.exe":
                    continue
                exe = proc.info.get("exe")
                if not exe:
                    continue
                # <install>/Game/League of Legends.exe -> <install>/Logs/GameLogs
                candidate = Path(exe).parent.parent / "Logs" / "GameLogs"
                if candidate.is_dir():
                    self._proc_root = candidate
                    return candidate
        except Exception:  # noqa: BLE001 — psutil es best-effort
            return None
        return None

    def _peek_peer(self, path: Path) -> str | None:
        """Peer address de la última fila del netstats.csv (para desambiguar)."""
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        lines = [line for line in text.splitlines() if line.strip()]
        if len(lines) < 2:
            return None
        try:
            header = next(csv.reader([lines[0]]))
        except (csv.Error, StopIteration):
            return None
        try:
            index = header.index("network.peer_address")
        except ValueError:
            return None
        for line in reversed(lines[1:]):
            try:
                values = next(csv.reader([line]))
            except (csv.Error, StopIteration):
                continue
            if len(values) != len(header):
                continue
            return values[index].strip() or None
        return None

    def _sample_from_netlog(self, line: str) -> GameLatencySample | None:
        parts = line.split(",")
        if len(parts) < _NETLOG_MIN_COLUMNS:
            return None
        game_time = _to_int(parts[_NETLOG_TIME])
        if game_time is None:
            return None
        ping = _to_float(parts[_NETLOG_PING])
        latency_window = _to_float(parts[_NETLOG_LATENCY_WINDOW])
        rtt = max(ping or 0.0, latency_window or 0.0)
        if rtt <= 0.0:
            return None
        jitter = _to_float(parts[_NETLOG_JITTER_WINDOW])
        loss = _to_float(parts[_NETLOG_LOSS_WINDOW_PCT])
        low = _to_float(parts[_NETLOG_LATENCY_MIN_WINDOW])
        high = _to_float(parts[_NETLOG_LATENCY_MAX_WINDOW])
        low, high = self._safe_bounds(low, high, rtt)
        return GameLatencySample(
            rtt_ms=rtt,
            jitter_ms=jitter,
            latency_min_ms=low,
            latency_max_ms=high,
            packet_loss_pct=loss,
            game_time_ms=game_time,
            source="game_log",
        )

    def _sample_from_netstats(self) -> GameLatencySample | None:
        if self._netstats_tail is None or self._netstats_tail.last_row is None:
            return None
        row = self._netstats_tail.last_row
        status = (row.get("network.status") or "").strip().lower()
        if status and status != "connected":
            return None
        rtt_s = _to_float(row.get("network.rtt_average"))
        if rtt_s is None or rtt_s <= 0.0:
            return None
        jitter_s = _to_float(row.get("network.rtt_jitter"))
        game_time_s = _to_float(row.get("game.time"))
        return GameLatencySample(
            rtt_ms=rtt_s * 1000.0,
            jitter_ms=(jitter_s * 1000.0) if jitter_s is not None else None,
            game_time_ms=(
                int(game_time_s * 1000.0) if game_time_s is not None else None
            ),
            source="game_stats",
        )

    @staticmethod
    def _safe_bounds(
        low: float | None, high: float | None, rtt: float
    ) -> tuple[float | None, float | None]:
        """Descarta min/max incoherentes en vez de romper el VO inmutable."""
        if low is not None and low < 0:
            low = None
        if high is not None and high < 0:
            high = None
        if low is not None and high is not None and low > high:
            return None, None
        if high is not None and high < rtt:
            high = rtt
        if low is not None and low > rtt:
            low = None
        return low, high

    @staticmethod
    def _mtime(path: Path) -> datetime | None:
        try:
            return datetime.fromtimestamp(path.stat().st_mtime)
        except OSError:
            return None

    @staticmethod
    def _dir_mtime(path: Path) -> float:
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0
