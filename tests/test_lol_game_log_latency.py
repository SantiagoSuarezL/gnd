"""Tests del adapter ``LolGameLogLatencySource`` (RTT real desde GameLogs).

No tocan el juego real: crean directorios/archivos temporales con el mismo
formato que escribe LoL en ``Logs/GameLogs/<sesión>/``.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

from gnd.network.lol_game_log_latency import (
    DEFAULT_LOG_ROOTS,
    LolGameLogLatencySource,
)

NETSTATS_HEADER = (
    "game.time,network.peer_address,network.peer_port,"
    "network.rtt_average,network.rtt_jitter,network.status\n"
)


def _netlog_row(
    time_ms: int,
    *,
    ping: float = 72.0,
    jitter: float = 4.0,
    loss: float = 0.0,
    low: float = 70.0,
    high: float = 80.0,
) -> str:
    """Fila con las 24 columnas de netlog.txt en el orden real."""
    row = ["0"] * 24
    row[0] = str(time_ms)
    row[1] = "X.X.X.X"
    row[8] = str(ping)  # ping
    row[14] = str(ping)  # Latency in Window
    row[15] = str(loss)  # Packet Loss percentage in Window
    row[16] = str(jitter)  # Jitter in Window
    row[19] = str(low)  # Latency Min in Window
    row[20] = str(high)  # Latency Max in Window
    return ",".join(row)


def _make_session(
    root: Path,
    name: str,
    *,
    rows: list[str] | None = None,
    peer: str = "203.0.113.9",
    rtt_s: float = 0.072,
    now: datetime | None = None,
) -> Path:
    session = root / name
    session.mkdir(parents=True)
    rows = rows if rows is not None else [_netlog_row(12045)]
    netlog = session / f"{name}_netlog.txt"
    body = [
        "2026-01-01T00:00:00: LogOut_File: : logfile started",
        "2026-01-01T00:00:00: [time], [address], [incoming], ...",
        *rows,
    ]
    netlog.write_text("\n".join(body) + "\n", encoding="utf-8")
    netstats = session / f"{name}_netstats.csv"
    netstats.write_text(
        NETSTATS_HEADER
        + f"12.5,{peer},5100,{rtt_s},0.003,Connected\n"
        + f"22.5,{peer},5100,{rtt_s},0.004,Connected\n",
        encoding="utf-8",
    )
    stamp = (now or datetime.now()).timestamp()
    os.utime(netlog, (stamp, stamp))
    os.utime(netstats, (stamp, stamp))
    return session


def test_parses_netlog_sample(tmp_path: Path) -> None:
    _make_session(
        tmp_path,
        "2026-01-01T00-00-00",
        rows=[
            _netlog_row(12045, ping=70.0, jitter=3.0, low=68.0, high=75.0),
            _netlog_row(22079, ping=72.0, jitter=4.0, loss=1.25, low=69.0, high=210.0),
        ],
    )
    source = LolGameLogLatencySource(log_root=tmp_path)
    sample = source.latest("203.0.113.9")
    assert sample is not None
    assert sample.rtt_ms == 72.0
    assert sample.jitter_ms == 4.0
    assert sample.latency_min_ms == 69.0
    assert sample.latency_max_ms == 210.0
    assert sample.packet_loss_pct == 1.25
    assert sample.game_time_ms == 22079
    assert sample.source == "game_log"
    assert sample.observed_at is not None


def test_peer_mismatch_returns_none(tmp_path: Path) -> None:
    _make_session(tmp_path, "2026-01-01T00-00-00", peer="198.51.100.7")
    source = LolGameLogLatencySource(log_root=tmp_path)
    assert source.latest("203.0.113.9") is None


def test_stale_log_returns_none(tmp_path: Path) -> None:
    old = datetime.now() - timedelta(minutes=5)
    _make_session(tmp_path, "2026-01-01T00-00-00", now=old)
    source = LolGameLogLatencySource(log_root=tmp_path, max_age_seconds=15.0)
    assert source.latest("203.0.113.9") is None


def test_incremental_append_returns_new_window(tmp_path: Path) -> None:
    session = _make_session(
        tmp_path,
        "2026-01-01T00-00-00",
        rows=[_netlog_row(12045, ping=70.0)],
    )
    source = LolGameLogLatencySource(log_root=tmp_path)
    first = source.latest("203.0.113.9")
    assert first is not None and first.game_time_ms == 12045

    # Sin líneas nuevas: devuelve la misma ventana (sirve para mostrar).
    again = source.latest("203.0.113.9")
    assert again is not None and again.game_time_ms == 12045

    netlog = session / f"{session.name}_netlog.txt"
    with netlog.open("a", encoding="utf-8") as fh:
        fh.write(_netlog_row(22079, ping=95.0) + "\n")
    stamp = datetime.now().timestamp()
    os.utime(netlog, (stamp, stamp))

    third = source.latest("203.0.113.9")
    assert third is not None
    assert third.game_time_ms == 22079
    assert third.rtt_ms == 95.0


def test_partial_last_line_is_ignored_until_complete(tmp_path: Path) -> None:
    session = _make_session(
        tmp_path,
        "2026-01-01T00-00-00",
        rows=[_netlog_row(12045)],
    )
    netlog = session / f"{session.name}_netlog.txt"
    with netlog.open("a", encoding="utf-8") as fh:
        fh.write(_netlog_row(22079, ping=99.0)[:20])  # sin newline, incompleta
    source = LolGameLogLatencySource(log_root=tmp_path)
    # La incompleta no se parsea como fila nueva; queda la anterior.
    sample = source.latest("203.0.113.9")
    assert sample is not None and sample.game_time_ms == 12045

    with netlog.open("a", encoding="utf-8") as fh:
        fh.write(_netlog_row(22079, ping=99.0)[20:] + "\n")
    stamp = datetime.now().timestamp()
    os.utime(netlog, (stamp, stamp))
    sample2 = source.latest("203.0.113.9")
    assert sample2 is not None and sample2.game_time_ms == 22079


def test_netstats_fallback_without_netlog(tmp_path: Path) -> None:
    session = tmp_path / "2026-01-01T00-00-00"
    session.mkdir()
    netstats = session / f"{session.name}_netstats.csv"
    netstats.write_text(
        NETSTATS_HEADER + "42.0,203.0.113.9,5100,0.0705,0.0031,Connected\n",
        encoding="utf-8",
    )
    os.utime(netstats, (datetime.now().timestamp(),) * 2)
    source = LolGameLogLatencySource(log_root=tmp_path)
    sample = source.latest("203.0.113.9")
    assert sample is not None
    assert round(sample.rtt_ms, 1) == 70.5
    assert sample.jitter_ms is not None and round(sample.jitter_ms, 1) == 3.1
    assert sample.game_time_ms == 42000
    assert sample.source == "game_stats"


def test_picks_older_session_when_newest_peer_differs(tmp_path: Path) -> None:
    # Fresca (dentro de max_age_seconds) pero más vieja que la de otro peer.
    old = datetime.now() - timedelta(seconds=5)
    _make_session(tmp_path, "2026-01-01T00-00-00", rows=[_netlog_row(1000)], now=old)
    _make_session(
        tmp_path, "2026-02-02T00-00-00", rows=[_netlog_row(9000)], peer="198.51.100.7"
    )
    source = LolGameLogLatencySource(log_root=tmp_path)
    sample = source.latest("203.0.113.9")
    assert sample is not None and sample.game_time_ms == 1000


def test_missing_root_returns_none(tmp_path: Path) -> None:
    source = LolGameLogLatencySource(log_root=tmp_path / "no-existe")
    assert source.latest("203.0.113.9") is None


def test_root_pointing_to_file_does_not_raise(tmp_path: Path) -> None:
    bogus = tmp_path / "archivo.txt"
    bogus.write_text("x", encoding="utf-8")
    source = LolGameLogLatencySource(log_root=bogus)
    assert source.latest("203.0.113.9") is None


def test_default_roots_include_official_install() -> None:
    assert any("League of Legends" in root for root in DEFAULT_LOG_ROOTS)
