"""Adapter real de :class:`LockfileReader` (Fase 14.0b).

Descubre y parsea el ``lockfile`` del cliente de LoL (``LeagueClientUx.exe``)
sin lanzar excepciones al caller (EP §1.2). Estrategia de discovery:

1. Paths explícitos configurables (``candidate_paths``) — primeros.
2. Descubrimiento vía ``psutil``: procesos cuyo nombre esté en
   ``process_names`` → se inspeccionan su directorio de ejecución y cwd,
   buscando ``lockfile`` y ``Config/lockfile`` adyacentes.
3. Defaults comunes del SO (variable de entorno ``LOCALAPPDATA`` + ruta de
   League of Legends). Los lockfiles de Riot Client (no-LCU) se excluyen.

El primer archivo que exista y parsee correctamente gana. Si ninguno
aparece o todos fallan, devuelve ``None`` con log estructurado
(``event="lockfile.skip"`` + ``reason=...``). El password del lockfile
**nunca** se incluye en los logs (Regla de seguridad: secreto de auth LCU).
"""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from pathlib import Path

from gnd.models.lockfile_data import LockfileData

# Sólo el cliente de League (LeagueClient/LeagueClientUx) escribe el lockfile
# de la LCU. `RiotClientServices.exe` (Riot Client) tiene su PROPIO lockfile
# pero NO expone `/lol-gameflow/*` — se excluye de la discovery.
_DEFAULT_PROCESS_NAMES: tuple[str, ...] = (
    "LeagueClientUx.exe",
    "LeagueClient.exe",
)

_DEFAULT_CANDIDATE_PATHS: tuple[str, ...] = (
    r"%LOCALAPPDATA%\Riot Games\League of Legends\Config\lockfile",
)

# Nombres de proceso (campo 1 del lockfile) que NO son la LCU de League.
# Riot Client escribe `Riot Client:PID:PORT:...` en su propio lockfile y
# devuelve 404 en `/lol-gameflow/*`. Se salta para no usar credenciales
# contra el puerto equivocado.
_NON_LCU_PROCESS_NAMES: frozenset[str] = frozenset(
    {"riot client", "riotclientservices"}
)


class RealLockfileReader:
    """Adapter real que implementa ``LockfileReader``.

    No cachea: cada ``read()`` relee el archivo (el cliente puede
    reiniciarse entre corridas). No lanza excepciones (EP §1.2).
    """

    def __init__(
        self,
        *,
        candidate_paths: Sequence[str] | None = None,
        process_names: Sequence[str] | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._candidate_paths = (
            list(candidate_paths)
            if candidate_paths is not None
            else list(_DEFAULT_CANDIDATE_PATHS)
        )
        names = (
            process_names if process_names is not None else list(_DEFAULT_PROCESS_NAMES)
        )
        self._process_names = {str(n).lower() for n in names}
        self._logger = logger or logging.getLogger("gnd.network.real_lockfile_reader")

    # ------------------------------------------------------------------ #
    # LockfileReader contract
    # ------------------------------------------------------------------ #

    def read(self) -> LockfileData | None:
        tried: set[Path] = set()
        candidates: list[Path] = []

        # 1) Paths explícitos / defaults (con expansión de env vars).
        for raw in self._candidate_paths:
            try:
                expanded = os.path.expandvars(str(raw))
            except Exception:  # pragma: no cover - defensivo
                expanded = str(raw)
            if expanded:
                candidates.append(Path(expanded))

        # 2) Descubrimiento vía procesos en ejecución.
        candidates.extend(self._discover_from_processes())

        for path in candidates:
            try:
                resolved = path.expanduser().resolve()
            except (OSError, RuntimeError):
                self._log_skip("path_resolve_error", path, None)
                continue
            if resolved in tried:
                continue
            tried.add(resolved)

            if not self._is_regular_file(resolved):
                continue

            try:
                with resolved.open("r", encoding="utf-8", errors="replace") as fh:
                    raw_content = fh.read()
            except OSError as exc:
                self._log_skip("io_error", resolved, exc)
                continue

            content = raw_content.strip()
            if not content:
                self._log_skip("empty_file", resolved, None)
                continue

            try:
                data = LockfileData.parse(content)
            except ValueError as exc:
                # No incluir el contenido (puede contener el password).
                self._log_skip("parse_error", resolved, exc)
                continue

            if data.process_name.strip().lower() in _NON_LCU_PROCESS_NAMES:
                # Lockfile de Riot Client (no-LCU): no autenticar contra él.
                self._log_skip("non_lcu_process", resolved, None)
                continue

            self._logger.debug(
                "lockfile encontrado",
                extra={
                    "event": "lockfile.found",
                    "path": str(resolved),
                    "process_name": data.process_name,
                    "pid": data.pid,
                    "port": data.port,
                    "protocol": data.protocol,
                },
            )
            return data

        self._logger.warning(
            "lockfile no disponible (LoL no corriendo o no encontrado)",
            extra={"event": "lockfile.skip", "reason": "not_found"},
        )
        return None

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #

    def _discover_from_processes(self) -> list[Path]:
        """Descubre lockfiles a partir de procesos LoL/Riot en ejecución."""
        found: list[Path] = []
        try:
            import psutil  # import diferido (Protocolo 8)
        except ImportError:
            self._logger.debug(
                "psutil no disponible; discovery por proceso deshabilitado",
                extra={"event": "lockfile.skip", "reason": "psutil_unavailable"},
            )
            return found

        try:
            procs = list(psutil.process_iter(["name", "exe", "cwd"]))
        except Exception:  # pragma: no cover - defensivo
            self._logger.debug(
                "error enumerando procesos",
                extra={"event": "lockfile.skip", "reason": "process_enum_error"},
            )
            return found

        for proc in procs:
            try:
                info = proc.info
            except Exception:
                continue
            name = (info.get("name") or "").lower()
            if name not in self._process_names:
                continue

            bases: list[str] = []
            exe = info.get("exe")
            cwd = info.get("cwd")
            if exe:
                bases.append(exe)
            if cwd:
                bases.append(cwd)

            for base in bases:
                try:
                    base_dir = Path(base).parent
                except (TypeError, ValueError):
                    continue
                for candidate in (
                    base_dir / "lockfile",
                    base_dir / "Config" / "lockfile",
                    base_dir.parent / "Config" / "lockfile",
                ):
                    found.append(candidate)

        return found

    @staticmethod
    def _is_regular_file(path: Path) -> bool:
        try:
            return path.is_file()
        except OSError:
            return False

    def _log_skip(self, reason: str, path: object, exc: BaseException | None) -> None:
        extra: dict[str, object] = {"event": "lockfile.skip", "reason": reason}
        if path is not None:
            extra["path"] = str(path)
        if exc is not None:
            extra["error"] = type(exc).__name__
        self._logger.warning("lockfile no leído", extra=extra)
