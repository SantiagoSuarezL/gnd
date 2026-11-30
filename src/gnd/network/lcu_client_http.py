"""Adapter real de :class:`LcuClient` (Fase 14.0c).

Consulta la LCU API local (``https://127.0.0.1:{port}/lol-gameflow/v1/session``)
usando el ``port`` + ``password`` del ``LockfileData``. Devuelve un
``GameflowSession`` con la vista mínima (phase, region_tag, server_ip,
server_port) o ``None`` si no hay partida / falla la API (EP §1.2).

Seguridad:
- El password del lockfile se usa **solo** para construir el header
  ``Authorization: Basic`` (base64 de ``riot:PASSWORD``). Nunca se
  loguea, ni en claro ni en base64.
- La conexión es siempre a ``127.0.0.1`` (localhost). El adapter
  rechaza cualquier host distinto como defensa en profundidad.
- El certificado self-signed de la LCU se acepta únicamente con
  ``verify=False`` y un contexto SSL sin verificación; el riesgo de MITM
  queda acotado a localhost (un atacante ya tendría que ser un proceso
  local comprometido, fuera de scope).
- Timeout estricto (default 2s) y límite de tamaño de respuesta
  (1 MiB) para evitar bloqueos / consumo excesivo.
"""

from __future__ import annotations

import base64
import json
import logging
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Protocol

from gnd.models.gameflow_session import GameflowSession
from gnd.models.lockfile_data import LockfileData

_MAX_RESPONSE_BYTES = 1_048_576
_DEFAULT_TIMEOUT_S = 2.0
_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost"})


class HttpClient(Protocol):
    """Abstracción de un cliente HTTP GET para tests sin urllib real.

    Devuelve ``(status_code, body_str)``. Lanza excepciones de red/cert
    que el caller captura y convierte a ``None``.
    """

    def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        verify: bool = True,
        timeout_s: float = _DEFAULT_TIMEOUT_S,
    ) -> tuple[int, str]: ...


class RealLcuClient:
    """Adapter real que implementa ``LcuClient``."""

    def __init__(
        self,
        *,
        timeout_s: float = _DEFAULT_TIMEOUT_S,
        http_client: HttpClient | None = None,
    ) -> None:
        self._timeout_s = timeout_s
        if http_client is None:
            self._client = _UrllibClient()
        else:
            self._client = http_client
        self._logger = logging.getLogger("gnd.network.real_lcu_client")

    def get_gameflow_session(self, lockfile: LockfileData) -> GameflowSession | None:
        url = f"https://127.0.0.1:{lockfile.port}/lol-gameflow/v1/session"

        # Defensa en profundidad: solo localhost.
        try:
            parsed = urllib.parse.urlparse(url)
        except ValueError:
            self._log_skip("invalid_url", None)
            return None
        if parsed.hostname not in _ALLOWED_HOSTS:
            self._log_skip("disallowed_host", None)
            return None

        # Basic auth riot:PASSWORD. El password no se loguea nunca.
        token = base64.b64encode(f"riot:{lockfile.password}".encode()).decode("ascii")
        headers = {
            "Authorization": f"Basic {token}",
            "Accept": "application/json",
        }

        try:
            status, body = self._client.get(
                url, headers=headers, verify=False, timeout_s=self._timeout_s
            )
        except Exception as exc:  # noqa: BLE001 - EP §1.2
            self._log_skip("network_error", exc)
            return None

        if status != 200:
            self._log_skip("http_status", None, status=status)
            return None

        try:
            data = json.loads(body)
        except (json.JSONDecodeError, ValueError) as exc:
            self._log_skip("json_decode_error", exc)
            return None

        if not isinstance(data, dict):
            self._log_skip("json_not_object", None)
            return None

        phase = data.get("phase")
        if not isinstance(phase, str) or not phase.strip():
            self._log_skip("missing_phase", None)
            return None
        phase = phase.strip()

        region_tag: str | None = None
        map_data = data.get("map")
        if isinstance(map_data, dict):
            pid = map_data.get("platformId")
            if isinstance(pid, str) and pid.strip():
                region_tag = pid.strip()

        server_ip: str | None = None
        server_port: int | None = None
        game_client = data.get("gameClient")
        if isinstance(game_client, dict):
            ip = game_client.get("serverIp")
            port = game_client.get("serverPort")
            if isinstance(ip, str) and ip.strip():
                try:
                    port_int = int(port) if port is not None else None
                except (TypeError, ValueError):
                    port_int = None
                if port_int is not None and 1 <= port_int <= 65535:
                    server_ip = ip.strip()
                    server_port = port_int
                # Si solo vino uno de los dos, se descarta (consistencia del VO).

        try:
            return GameflowSession(
                phase=phase,
                region_tag=region_tag,
                server_ip=server_ip,
                server_port=server_port,
            )
        except ValueError as exc:
            self._log_skip("invalid_vo", exc)
            return None

    def _log_skip(
        self,
        reason: str,
        exc: BaseException | None = None,
        *,
        status: int | None = None,
    ) -> None:
        extra: dict[str, object] = {"event": "lcu.skip", "reason": reason}
        if status is not None:
            extra["status"] = status
        if exc is not None:
            extra["error"] = type(exc).__name__
        self._logger.warning("LCU no disponible", extra=extra)


class _UrllibClient:
    """Implementación por defecto de ``HttpClient`` usando stdlib urllib.

    Sin dependencias externas. ``verify=False`` requiere un contexto SSL
    sin verificación porque el cert de la LCU en 127.0.0.1 es self-signed.
    """

    def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        verify: bool = True,
        timeout_s: float = _DEFAULT_TIMEOUT_S,
    ) -> tuple[int, str]:
        ctx = ssl.create_default_context()
        if not verify:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE

        req = urllib.request.Request(url)
        if headers:
            for key, value in headers.items():
                req.add_header(key, value)

        with urllib.request.urlopen(  # noqa: S310 - host validado por el caller
            req, timeout=timeout_s, context=ctx
        ) as resp:
            body = resp.read(_MAX_RESPONSE_BYTES).decode("utf-8", errors="replace")
            return (resp.status, body)
