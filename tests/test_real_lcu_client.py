"""Tests unitarios de ``network/lcu_client_http`` (Fase 14.0c).

No tocan red ni LCU real. Inyecto un ``HttpClient`` falso.
"""

from __future__ import annotations

import base64
import json
import logging

import pytest

from gnd.models.gameflow_session import GameflowSession
from gnd.models.lockfile_data import LockfileData
from gnd.network.lcu_client_http import RealLcuClient


def _lockfile() -> LockfileData:
    return LockfileData(
        process_name="LeagueClient",
        pid=4242,
        port=51234,
        password="secret-token-xyz",
        protocol="remoting-auth-token",
    )


class _StubClient:
    def __init__(
        self,
        status: int = 200,
        body: str = "",
        exc: BaseException | None = None,
        capture: dict | None = None,
    ) -> None:
        self._status = status
        self._body = body
        self._exc = exc
        self._capture = capture if capture is not None else {}

    def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        verify: bool = True,
        timeout_s: float = 2.0,
    ) -> tuple[int, str]:
        self._capture["url"] = url
        self._capture["headers"] = headers
        self._capture["verify"] = verify
        self._capture["timeout_s"] = timeout_s
        if self._exc is not None:
            raise self._exc
        return (self._status, self._body)


def test_success_in_progress_con_server_ip() -> None:
    body = json.dumps(
        {
            "phase": "InProgress",
            "map": {"platformId": "NA1"},
            "gameClient": {"serverIp": "203.0.113.9", "serverPort": 5100},
        }
    )
    client = _StubClient(status=200, body=body)
    lc = RealLcuClient(http_client=client)
    session = lc.get_gameflow_session(_lockfile())
    assert isinstance(session, GameflowSession)
    assert session.phase == "InProgress"
    assert session.region_tag == "NA1"
    assert session.server_ip == "203.0.113.9"
    assert session.server_port == 5100
    assert session.has_active_game_server() is True


def test_status_no_200_devuelve_none(caplog: pytest.LogCaptureFixture) -> None:
    client = _StubClient(status=404, body="{}")
    lc = RealLcuClient(http_client=client)
    with caplog.at_level(logging.WARNING):
        assert lc.get_gameflow_session(_lockfile()) is None
    assert any(getattr(r, "reason", None) == "http_status" for r in caplog.records)


def test_excepcion_red_devuelve_none(caplog: pytest.LogCaptureFixture) -> None:
    client = _StubClient(exc=ConnectionError("refused"))
    lc = RealLcuClient(http_client=client)
    with caplog.at_level(logging.WARNING):
        assert lc.get_gameflow_session(_lockfile()) is None
    assert any(getattr(r, "reason", None) == "network_error" for r in caplog.records)


def test_json_malformado_devuelve_none(caplog: pytest.LogCaptureFixture) -> None:
    client = _StubClient(status=200, body="{not json")
    lc = RealLcuClient(http_client=client)
    with caplog.at_level(logging.WARNING):
        assert lc.get_gameflow_session(_lockfile()) is None
    assert any(
        getattr(r, "reason", None) == "json_decode_error" for r in caplog.records
    )


def test_json_no_objeto_devuelve_none(caplog: pytest.LogCaptureFixture) -> None:
    client = _StubClient(status=200, body=json.dumps([1, 2, 3]))
    lc = RealLcuClient(http_client=client)
    with caplog.at_level(logging.WARNING):
        assert lc.get_gameflow_session(_lockfile()) is None
    assert any(getattr(r, "reason", None) == "json_not_object" for r in caplog.records)


def test_phase_faltante_devuelve_none(caplog: pytest.LogCaptureFixture) -> None:
    client = _StubClient(status=200, body=json.dumps({"map": {}}))
    lc = RealLcuClient(http_client=client)
    with caplog.at_level(logging.WARNING):
        assert lc.get_gameflow_session(_lockfile()) is None
    assert any(getattr(r, "reason", None) == "missing_phase" for r in caplog.records)


def test_lobby_sin_game_client_devuelve_session_sin_server() -> None:
    body = json.dumps({"phase": "Lobby", "map": {"platformId": "EUW1"}})
    client = _StubClient(status=200, body=body)
    lc = RealLcuClient(http_client=client)
    session = lc.get_gameflow_session(_lockfile())
    assert session is not None
    assert session.phase == "Lobby"
    assert session.region_tag == "EUW1"
    assert session.server_ip is None
    assert session.server_port is None
    assert session.has_active_game_server() is False


def test_server_ip_inconsistente_se_descarta() -> None:
    body = json.dumps(
        {
            "phase": "InProgress",
            "gameClient": {"serverIp": "203.0.113.9"},  # sin port
        }
    )
    client = _StubClient(status=200, body=body)
    lc = RealLcuClient(http_client=client)
    session = lc.get_gameflow_session(_lockfile())
    assert session is not None
    assert session.server_ip is None
    assert session.server_port is None


def test_verify_false_y_basic_auth_enviados() -> None:
    capture: dict = {}
    client = _StubClient(
        status=200, body=json.dumps({"phase": "Lobby"}), capture=capture
    )
    lc = RealLcuClient(http_client=client)
    lc.get_gameflow_session(_lockfile())
    assert capture["verify"] is False
    headers = capture["headers"]
    assert headers is not None
    assert headers["Authorization"].startswith("Basic ")
    decoded = base64.b64decode(headers["Authorization"].split(" ", 1)[1]).decode()
    assert decoded == "riot:secret-token-xyz"
    assert "secret-token-xyz" not in str(
        capture
    )  # password no en captura excepto header (esperado)


def test_password_no_aparece_en_logs(caplog: pytest.LogCaptureFixture) -> None:
    client = _StubClient(exc=ConnectionError("refused"))
    lc = RealLcuClient(http_client=client)
    with caplog.at_level(logging.DEBUG):
        lc.get_gameflow_session(_lockfile())
    joined = " ".join(r.getMessage() + str(r.__dict__) for r in caplog.records)
    assert "secret-token-xyz" not in joined


def test_url_usa_puerto_del_lockfile() -> None:
    capture: dict = {}
    client = _StubClient(
        status=200, body=json.dumps({"phase": "Lobby"}), capture=capture
    )
    lc = RealLcuClient(http_client=client)
    lc.get_gameflow_session(_lockfile())
    assert capture["url"] == "https://127.0.0.1:51234/lol-gameflow/v1/session"


def test_timeout_se_propaga_al_cliente() -> None:
    capture: dict = {}
    client = _StubClient(
        status=200, body=json.dumps({"phase": "Lobby"}), capture=capture
    )
    lc = RealLcuClient(timeout_s=1.25, http_client=client)
    lc.get_gameflow_session(_lockfile())
    assert capture["timeout_s"] == 1.25
