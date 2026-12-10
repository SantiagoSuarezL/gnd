"""Tests de presentación de la pestaña "Correlación" (R2).

Reglas que se verifican acá:
- Report-only explícito: sin veredicto/predicción nuevos.
- Un dato ausente se muestra ``--``; no se inventa latencia.
- Sin sesiones o sin pares, el panel lo dice (no finge correlación).
"""

from __future__ import annotations

from datetime import datetime

import pytest

from gnd.application.pre_match_correlation import correlate_pre_match
from gnd.models.live_match_session import LiveMatchSession
from gnd.models.pre_match_correlation import PreMatchCorrelationReport
from gnd.ui.pre_match_correlation_section import format_pre_match_correlation
from tests.test_pre_match_correlation import _dataset


def _report() -> PreMatchCorrelationReport:
    sessions, runs = _dataset(4)
    report = correlate_pre_match(sessions, runs)
    assert isinstance(report, PreMatchCorrelationReport)
    return report


def test_muestra_cobertura_y_report_only() -> None:
    text = format_pre_match_correlation(_report())
    assert "Cobertura: 4 de 4 sesiones" in text
    assert "report-only" in text
    assert "Sin veredicto nuevo ni predicción" in text


def test_muestra_correlaciones_y_pares() -> None:
    text = format_pre_match_correlation(_report())
    assert "score pre-partida vs latency_max live: -1.00 (n=4)" in text
    assert "internacional avg vs latency_max live: +1.00 (n=4)" in text
    assert "score 100 safe_to_play" in text
    assert "hop culpable 0" in text
    assert "live: máx 100.0 ms" in text


def test_valor_ausente_se_muestra_guiones() -> None:
    sessions, runs = _dataset(4)
    # Sin probe internacional: intl debe verse --, nunca 0 inventado.
    for run in runs:
        run.probes.clear()
    text = format_pre_match_correlation(correlate_pre_match(sessions, runs))
    assert "intl -- (loss --, jitter --)" in text
    assert "internacional avg vs latency_max live: -- (n=0)" in text


def test_sin_sesiones_lo_dice() -> None:
    text = format_pre_match_correlation(correlate_pre_match([], []))
    assert "Cobertura: 0 de 0 sesiones" in text
    assert "Sin sesiones en vivo persistidas todavía." in text


def test_sin_pares_lo_dice() -> None:
    session = LiveMatchSession(
        game_server_ip="192.207.0.8",
        started_at=datetime(2026, 12, 9, 20, 0),
        ended_at=datetime(2026, 12, 9, 20, 20),
    )
    text = format_pre_match_correlation(correlate_pre_match([session], []))
    assert "Cobertura: 0 de 1 sesiones" in text
    assert "Ninguna sesión tuvo un diagnóstico terminado" in text


def test_main_window_crea_pestana_correlacion_y_aplica_reporte() -> None:
    pytest.importorskip("tkinter")
    from gnd.application.pre_match_correlation import PreMatchCorrelationUseCase
    from gnd.application.run_full_diagnostics import (
        DiagnosticParams,
        DiagnosticTargets,
        RunFullDiagnostics,
    )
    from gnd.domain.fakes.fake_connection_inspector import FakeConnectionInspector
    from gnd.domain.fakes.fake_diagnostics_repository import FakeDiagnosticsRepository
    from gnd.domain.fakes.fake_live_match_session_repository import (
        FakeLiveMatchSessionRepository,
    )
    from gnd.domain.fakes.fake_ping_runner import FakePingRunner
    from gnd.domain.fakes.fake_run_history_reader import FakeRunHistoryReader
    from gnd.domain.fakes.fake_traceroute_runner import FakeTracerouteRunner
    from gnd.ui.main_window import MainWindow
    from gnd.ui.pre_match_correlation_section import PreMatchCorrelationSection

    targets = DiagnosticTargets(
        gateway_ip="192.168.1.1",
        google_dns="8.8.8.8",
        cloudflare="1.1.1.1",
        quad9="9.9.9.9",
        riot_international=["auth.riotgames.com"],
        game_process_names={"League of Legends.exe"},
    )
    params = DiagnosticParams(
        ping_count=4,
        ping_timeout_ms=1000,
        traceroute_max_hops=10,
        traceroute_timeout_ms=1000,
        baseline_period_days=30,
        packet_loss_warning_pct=1.0,
        packet_loss_critical_pct=3.0,
        jitter_warning_ms=20.0,
        jitter_critical_ms=40.0,
    )
    use_case = RunFullDiagnostics(
        ping_runner=FakePingRunner(),
        traceroute_runner=FakeTracerouteRunner(),
        connection_inspector=FakeConnectionInspector(),
        repository=FakeDiagnosticsRepository(),
        db_factory=None,
    )
    correlation = PreMatchCorrelationUseCase(
        run_history_reader=FakeRunHistoryReader(runs=[]),
        live_session_repository=FakeLiveMatchSessionRepository(),
    )
    window = MainWindow(
        use_case=use_case,
        targets=targets,
        params=params,
        pre_match_correlation=correlation,
    )
    try:
        assert isinstance(window._sec_correlation, PreMatchCorrelationSection)
        window._apply_correlation(_report())
        body = window._sec_correlation._body.get("1.0", "end")
        assert "Cobertura: 4 de 4 sesiones" in body
        # Tras aplicar, el botón vuelve a quedar habilitado.
        assert str(window._sec_correlation._refresh_button.cget("state")) == "normal"
    finally:
        window._root.destroy()
