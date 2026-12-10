"""Módulo de diagnóstico para League of Legends (Fase 13.1 + 14.0d).

Primer implementación de ``GameDiagnosticsModule`` (ARCHITECTURE.md §7).
Envuelve la lógica Riot existente SIN tocarla — es un adapter fino sobre
lo que ya hace el orquestador ``RunFullDiagnostics`` (pre-Fase 13) y sobre
``ActiveGameServerDetector`` (``diagnostics/riot/``).

Fase 14.0d: ``detect_active_server`` ahora intenta primero el tier
``exact_ip`` vía lockfile + LCU (si los adapters están inyectados) y cae
al inspector UDP histórico si no está disponible.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from gnd.domain.ports.connection_inspector import ConnectionInspector
from gnd.models.active_game_server import ActiveGameServerInfo
from gnd.models.game_endpoint import GameEndpoint

if TYPE_CHECKING:
    from gnd.config import GndSettings
    from gnd.domain.ports.lcu_client import LcuClient
    from gnd.domain.ports.lockfile_reader import LockfileReader

logger = logging.getLogger(__name__)


class LeagueOfLegendsModule:
    """Implementación ``GameDiagnosticsModule`` para League of Legends."""

    def __init__(
        self,
        *,
        connection_inspector: ConnectionInspector | None = None,
        lockfile_reader: LockfileReader | None = None,
        lcu_client: LcuClient | None = None,
        settings: GndSettings | None = None,
    ) -> None:
        self._inspector: ConnectionInspector | None = connection_inspector
        self._lockfile_reader: LockfileReader | None = lockfile_reader
        self._lcu_client: LcuClient | None = lcu_client
        self._settings: GndSettings | None = settings

    # --- GameDiagnosticsModule --------------------------------------------

    def public_endpoints(self) -> list[GameEndpoint]:
        settings = self._get_settings()
        if settings is None:
            return []
        # R1: cada grupo declara su provider — ``riot_international``
        # (proxy de las Reglas 4/5) y ``riot_cdn_local`` (senal de
        # peering/CDN, no proxy), en v4 y en v6.
        v4 = [
            GameEndpoint(host=h, provider="riot_international", family="ipv4")
            for h in settings.targets.riot_international
        ] + [
            GameEndpoint(host=h, provider="riot_cdn_local", family="ipv4")
            for h in settings.targets.riot_cdn_local
        ]
        v6 = [
            GameEndpoint(host=h, provider="riot_international", family="ipv6")
            for h in settings.targets.riot_international_ipv6
        ] + [
            GameEndpoint(host=h, provider="riot_cdn_local", family="ipv6")
            for h in settings.targets.riot_cdn_local_ipv6
        ]
        return v4 + v6

    def process_names(self) -> set[str]:
        settings = self._get_settings()
        if settings is None:
            return set()
        return set(settings.game_detection.process_names)

    def detect_active_server(self) -> ActiveGameServerInfo | None:
        # Tier exact_ip (Fase 14).
        if self._lockfile_reader is not None and self._lcu_client is not None:
            try:
                lockfile = self._lockfile_reader.read()
                if lockfile is not None:
                    session = self._lcu_client.get_gameflow_session(lockfile)
                    if session is not None and session.has_active_game_server():
                        assert session.server_ip is not None
                        assert session.server_port is not None
                        logger.info(
                            "game server detectado via LCU (exact_ip)",
                            extra={
                                "event": "game.detect",
                                "game": "league_of_legends",
                                "precision_tier": "exact_ip",
                                "region_tag": session.region_tag,
                            },
                        )
                        return ActiveGameServerInfo(
                            ip=session.server_ip,
                            port=session.server_port,
                            protocol="udp",
                            detected_via="lcu_gameflow",
                            process_name=lockfile.process_name,
                            precision_tier="exact_ip",
                            region_tag=session.region_tag,
                        )
            except Exception as exc:  # noqa: BLE001 - belt-and-suspenders
                logger.warning(
                    "fallo en cascada exact_ip; cayendo al inspector",
                    extra={
                        "event": "game.detect.skip",
                        "reason": "exact_ip_error",
                        "game": "league_of_legends",
                        "error": type(exc).__name__,
                    },
                )

        # Fallback histórico: inspector UDP.
        if self._inspector is None:
            logger.debug(
                "game.detect.skip",
                extra={
                    "event": "game.detect.skip",
                    "reason": "no_connection_inspector",
                    "game": "league_of_legends",
                },
            )
            return None
        return self._inspector.detect_active_game_server(self.process_names())

    def game_server_provider(self) -> str:
        return "riot_game_server"

    # --- Internos ---------------------------------------------------------

    def _get_settings(self) -> GndSettings | None:
        if self._settings is not None:
            return self._settings
        try:
            from gnd.config import get_settings

            return get_settings()
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "No se pudo cargar GndSettings para LeagueOfLegendsModule: %r "
                "— public_endpoints/process_names devolverán vacíos",
                exc,
            )
            return None
