"""Tests unitarios de ``network/lockfile_discovery`` (Fase 14.0b).

No tocan filesystem real fuera de ``tmp_path`` ni red. Cubren:
- lectura exitosa desde path explícito,
- archivo inexistente / vacío / con formato inválido,
- error de IO (permisos) no propaga,
- discovery por proceso (monkeypatch),
- el password nunca aparece en los logs.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from gnd.models.lockfile_data import LockfileData
from gnd.network.lockfile_discovery import RealLockfileReader

_VALID_CONTENT = "LeagueClient:4242:51234:secret-token-xyz:remoting-auth-token"


def _write(tmp_path: Path, name: str, content: str) -> Path:
    p = tmp_path / name
    p.write_text(content, encoding="utf-8")
    return p


def test_read_exitoso_desde_path_explicito(tmp_path: Path) -> None:
    p = _write(tmp_path, "lockfile", _VALID_CONTENT)
    reader = RealLockfileReader(candidate_paths=[str(p)], process_names=[])
    data = reader.read()
    assert isinstance(data, LockfileData)
    assert data.process_name == "LeagueClient"
    assert data.pid == 4242
    assert data.port == 51234
    assert data.password == "secret-token-xyz"
    assert data.protocol == "remoting-auth-token"


def test_archivo_inexistente_devuelve_none(
    caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    missing = tmp_path / "nope" / "lockfile"
    reader = RealLockfileReader(candidate_paths=[str(missing)], process_names=[])
    with caplog.at_level(logging.WARNING):
        assert reader.read() is None
    assert any(
        "lockfile.skip" in (r.getMessage() + str(r.__dict__)) for r in caplog.records
    )
    assert any(getattr(r, "reason", None) == "not_found" for r in caplog.records)


def test_archivo_vacio_devuelve_none(
    caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    p = _write(tmp_path, "lockfile", "   \n")
    reader = RealLockfileReader(candidate_paths=[str(p)], process_names=[])
    with caplog.at_level(logging.WARNING):
        assert reader.read() is None
    assert any(getattr(r, "reason", None) == "empty_file" for r in caplog.records)


def test_contenido_invalido_devuelve_none(
    caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    p = _write(tmp_path, "lockfile", "basura:sin:formato")
    reader = RealLockfileReader(candidate_paths=[str(p)], process_names=[])
    with caplog.at_level(logging.WARNING):
        assert reader.read() is None
    assert any(getattr(r, "reason", None) == "parse_error" for r in caplog.records)


def test_error_io_no_propaga(
    caplog: pytest.LogCaptureFixture, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    p = _write(tmp_path, "lockfile", _VALID_CONTENT)

    def _raise(*a: object, **kw: object) -> None:
        raise PermissionError("denied")

    # Forzar fallo de open() monkeypatcheando Path.open
    monkeypatch.setattr(Path, "open", _raise)
    reader = RealLockfileReader(candidate_paths=[str(p)], process_names=[])
    with caplog.at_level(logging.WARNING):
        assert reader.read() is None
    assert any(getattr(r, "reason", None) == "io_error" for r in caplog.records)


def test_password_no_aparece_en_logs(
    caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    p = _write(tmp_path, "lockfile", _VALID_CONTENT)
    reader = RealLockfileReader(candidate_paths=[str(p)], process_names=[])
    with caplog.at_level(logging.DEBUG):
        reader.read()
    joined = " ".join(r.getMessage() + str(r.__dict__) for r in caplog.records)
    assert "secret-token-xyz" not in joined


def test_discovery_por_proceso_encuentra_lockfile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    p = _write(tmp_path, "lockfile", _VALID_CONTENT)
    # Simular un proceso cuyo exe está en el mismo dir que el lockfile.
    reader = RealLockfileReader(
        candidate_paths=[], process_names=["LeagueClientUx.exe"]
    )
    monkeypatch.setattr(
        reader,
        "_discover_from_processes",
        lambda: [p],
    )
    data = reader.read()
    assert data is not None
    assert data.port == 51234


def test_primer_archivo_valido_gana(tmp_path: Path) -> None:
    bad = _write(tmp_path, "bad", "basura")
    good = _write(tmp_path, "good", _VALID_CONTENT)
    reader = RealLockfileReader(candidate_paths=[str(bad), str(good)], process_names=[])
    data = reader.read()
    assert data is not None
    assert data.port == 51234


def test_dedup_de_paths(tmp_path: Path) -> None:
    p = _write(tmp_path, "lockfile", _VALID_CONTENT)
    reader = RealLockfileReader(candidate_paths=[str(p), str(p)], process_names=[])
    data = reader.read()
    assert data is not None


def test_lockfile_de_riot_client_se_salta(tmp_path: Path) -> None:
    """El lockfile de Riot Client (no-LCU) NO debe usarse aunque aparezca primero."""
    riot_client = _write(
        tmp_path, "lockfile", "Riot Client:10160:64149:otro-secreto:remoting-auth-token"
    )
    league = tmp_path / "league"
    league.mkdir()
    lcu = _write(league, "lockfile", _VALID_CONTENT)
    reader = RealLockfileReader(
        candidate_paths=[str(riot_client), str(lcu)], process_names=[]
    )
    data = reader.read()
    assert data is not None
    assert data.process_name == "LeagueClient"
    assert data.port == 51234


def test_solo_lockfile_de_riot_client_devuelve_none(tmp_path: Path) -> None:
    """Si el único lockfile es de Riot Client, no hay LCU -> None."""
    riot_client = _write(
        tmp_path, "lockfile", "Riot Client:10160:64149:otro-secreto:remoting-auth-token"
    )
    reader = RealLockfileReader(candidate_paths=[str(riot_client)], process_names=[])
    assert reader.read() is None


def test_password_de_riot_client_no_aparece_en_logs(
    caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    riot_client = _write(
        tmp_path, "lockfile", "Riot Client:10160:64149:secreto-riot:remoting-auth-token"
    )
    reader = RealLockfileReader(candidate_paths=[str(riot_client)], process_names=[])
    with caplog.at_level(logging.DEBUG):
        reader.read()
    joined = " ".join(r.getMessage() + str(r.__dict__) for r in caplog.records)
    assert "secreto-riot" not in joined


def test_riot_client_no_esta_en_defaults() -> None:
    """Riot Client no se descubre por proceso ni se prueba como candidato."""
    import gnd.network.lockfile_discovery as mod

    assert "RiotClientServices.exe".lower() not in mod._DEFAULT_PROCESS_NAMES
    for p in mod._DEFAULT_CANDIDATE_PATHS:
        assert "riot client" not in p.lower()
        assert "riotclientservices" not in p.lower()


def test_psutil_no_disponible_no_rompe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import builtins

    real_import = builtins.__import__

    def _fake_import(name: str, *a: object, **kw: object) -> object:
        if name == "psutil":
            raise ImportError("no psutil")
        return real_import(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", _fake_import)
    reader = RealLockfileReader(
        candidate_paths=[], process_names=["LeagueClientUx.exe"]
    )
    # sin candidatos → None, sin excepción
    assert reader.read() is None
