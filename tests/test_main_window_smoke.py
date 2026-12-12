"""Smoke test del MainWindow (sin entrar a mainloop).

DoD Fase 9: el usuario debe poder ejecutar un diagnóstico y ver el
resultado sin que la ventana se congele, con las 5 secciones visibles
y pobladas. Este test simula ese flujo sin display bloqueante.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

skip_no_tk = pytest.mark.skipif(
    not pytest.importorskip("tkinter", reason="tkinter no disponible").__class__,
    reason="Smoke test requiere tkinter",
)


class TestMainWindowSmoke:
    def test_mainwindow_crea_las_5_secciones(self):
        from gnd.application.run_full_diagnostics import (
            DiagnosticParams,
            DiagnosticTargets,
        )
        from gnd.domain.fakes.fake_connection_inspector import (
            FakeConnectionInspector,
        )
        from gnd.domain.fakes.fake_diagnostics_repository import (
            FakeDiagnosticsRepository,
        )
        from gnd.domain.fakes.fake_ping_runner import FakePingRunner
        from gnd.domain.fakes.fake_traceroute_runner import (
            FakeTracerouteRunner,
        )
        from gnd.ui.charts_section import ChartsSection
        from gnd.ui.main_window import MainWindow
        from gnd.ui.sections import (
            CurrentStatusSection,
            HistoricalComparisonSection,
            NetworkTestsSection,
            RouteAnalysisSection,
        )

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

        # Un caso de uso con fakes para que la UI no toque red.
        from gnd.application.run_full_diagnostics import RunFullDiagnostics

        use_case = RunFullDiagnostics(
            ping_runner=FakePingRunner(),
            traceroute_runner=FakeTracerouteRunner(),
            connection_inspector=FakeConnectionInspector(),
            repository=FakeDiagnosticsRepository(),
            db_factory=None,
        )

        window = MainWindow(use_case=use_case, targets=targets, params=params)

        # Las secciones son instancias de las clases esperadas.
        # La antigua Recommendations se fusiono en Current Status
        # (rediseño 2026-12-11): ya no existe pestaña ni atributo.
        assert isinstance(window._sec_current, CurrentStatusSection)
        assert isinstance(window._sec_tests, NetworkTestsSection)
        assert isinstance(window._sec_route, RouteAnalysisSection)
        assert isinstance(window._sec_hist, HistoricalComparisonSection)
        assert not hasattr(window, "_sec_rec")

        # Fase 10: la sexta pestaña ChartsSection también existe.
        assert isinstance(window._sec_charts, ChartsSection)

        # Las secciones son widgets (children del root).
        n_children = len(window._root.winfo_children())
        assert n_children >= 2  # al menos top frame + notebook

        # Cerrar limpiamente (sin mainloop).
        window._root.destroy()

    def test_charts_tab_refresh_renderiza_5_graficos_con_fake_source(self):
        """Fase 10: la pestaña Charts refresh renderiza los 5 gráficos
        con datos sintéticos via FakeSeriesDataSource (sin DB real).

        No valida visualmente los gráficos (eso cubre test_visualization_charts),
        solo que el widget ChartsSection cumple el contrato de refresh.
        """
        import matplotlib

        matplotlib.use("Agg")  # headless, no abre ventana

        from gnd.application.run_full_diagnostics import (
            DiagnosticParams,
            DiagnosticTargets,
            RunFullDiagnostics,
        )
        from gnd.domain.fakes import (
            FakeConnectionInspector,
            FakeDiagnosticsRepository,
            FakePingRunner,
            FakeSeriesDataSource,
            FakeTracerouteRunner,
        )
        from gnd.ui.main_window import MainWindow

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

        window = MainWindow(
            use_case=use_case,
            targets=targets,
            params=params,
            series_source=FakeSeriesDataSource(),
        )

        # Refresh directo: debe renderizar sin excepción y figures se
        # guardan internamente (uno por gráfico).
        window._sec_charts.refresh()
        assert len(window._sec_charts._figures) == 5

        # Refrescar de nuevo debe vaciar la lista previa (no acumular).
        window._sec_charts.refresh()
        assert len(window._sec_charts._figures) == 5

        window._root.destroy()

    def test_apply_run_pobla_todas_las_secciones_sin_excepcion(self):
        from gnd.application.run_full_diagnostics import (
            DiagnosticParams,
            DiagnosticTargets,
            RunFullDiagnostics,
        )
        from gnd.domain.fakes.fake_connection_inspector import (
            FakeConnectionInspector,
        )
        from gnd.domain.fakes.fake_diagnostics_repository import (
            FakeDiagnosticsRepository,
        )
        from gnd.domain.fakes.fake_ping_runner import FakePingRunner
        from gnd.domain.fakes.fake_traceroute_runner import (
            FakeTracerouteRunner,
        )
        from gnd.ui.main_window import MainWindow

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
        window = MainWindow(use_case=use_case, targets=targets, params=params)

        try:
            run = use_case.execute(targets, params)
            # Aplica el resultado como lo haria el callback on_result.
            window._apply_run(run)
            # Si llegamos aca, las 5 secciones se actualizaron sin crashear.
            assert run.recommendation is not None
            assert run.recommendation.verdict
        finally:
            window._root.destroy()

    def test_anomalias_de_probes_y_hops_visibles_en_secciones(self):
        """Regla fija 2026-07-25: anomalias DEBEN aparecer en la UI."""

        from gnd.application.run_full_diagnostics import (
            DiagnosticParams,
            DiagnosticTargets,
            RunFullDiagnostics,
        )
        from gnd.domain.fakes.fake_connection_inspector import (
            FakeConnectionInspector,
        )
        from gnd.domain.fakes.fake_diagnostics_repository import (
            FakeDiagnosticsRepository,
        )
        from gnd.domain.fakes.fake_ping_runner import FakePingRunner
        from gnd.domain.fakes.fake_traceroute_runner import (
            FakeTracerouteRunner,
        )
        from gnd.ui.main_window import MainWindow

        # Probe con packet_loss > 0 — debe aparecer en NetworkTestsSection
        # y en Current Status (fusiono las anomalias de la antigua
        # Recommendations).
        pierdo_rtt_runner = FakePingRunner()
        from gnd.models.latency_stats import LatencyStats
        from gnd.models.probe_result import ProbeOutcomeKind, ProbeResult

        pierdo_rtt_runner.set_result(
            "1.1.1.1",
            ProbeResult(
                target_name="cloudflare",
                target_ip="1.1.1.1",
                provider="cloudflare",
                outcome=ProbeOutcomeKind.SUCCESS,
                stats=LatencyStats(
                    avg_ms=20.0,
                    min_ms=18.0,
                    max_ms=22.0,
                    jitter_ms=2.0,
                    packet_loss_pct=5.0,  # anomalia: > 3% critico
                    samples=4,
                ),
                timestamp=datetime.now(),
            ),
        )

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
            ping_runner=pierdo_rtt_runner,
            traceroute_runner=FakeTracerouteRunner(),
            connection_inspector=FakeConnectionInspector(),
            repository=FakeDiagnosticsRepository(),
            db_factory=None,
        )
        window = MainWindow(use_case=use_case, targets=targets, params=params)
        try:
            run = use_case.execute(targets, params)
            window._apply_run(run)

            # Confirmar que la seccion NetworkTests contiene la string
            # de la anomalia (probe con 5% loss).
            network_tests_text = window._sec_tests._body.get("1.0", "end")
            assert (
                "anoma" in network_tests_text.lower()
                or "perdid" in network_tests_text.lower()
            )

            current_text = window._sec_current._body.get("1.0", "end")
            assert "perdid" in current_text.lower() or "loss" in current_text.lower()
        finally:
            window._root.destroy()

    def test_boton_export_markdown_disabled_inicial_y_enabled_tras_run(self):
        """Fase 12b.1: el botón 'Export Markdown' arranca disabled y se
        habilita solo cuando un run exitoso queda disponible via _apply_run."""
        from gnd.application.run_full_diagnostics import (
            DiagnosticParams,
            DiagnosticTargets,
            RunFullDiagnostics,
        )
        from gnd.domain.fakes.fake_connection_inspector import (
            FakeConnectionInspector,
        )
        from gnd.domain.fakes.fake_diagnostics_repository import (
            FakeDiagnosticsRepository,
        )
        from gnd.domain.fakes.fake_ping_runner import FakePingRunner
        from gnd.domain.fakes.fake_traceroute_runner import (
            FakeTracerouteRunner,
        )
        from gnd.ui.main_window import MainWindow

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
        window = MainWindow(use_case=use_case, targets=targets, params=params)
        try:
            # Inicialmente: botón disabled, _last_run is None.
            assert str(window._export_button.cget("state")) == "disabled"
            assert window._last_run is None

            # Ejecuta un run (sync via use_case, no via controller thread)
            # y aplica el resultado como lo haria el callback on_result.
            run = use_case.execute(targets, params)
            window._apply_run(run)

            # Tras apply_run: botón habilitado, _last_run seteado.
            assert str(window._export_button.cget("state")) == "normal"
            assert window._last_run is run
        finally:
            window._root.destroy()

    def test_handler_export_es_noop_si_no_hay_run(self):
        """Fase 12b.1: si _last_run es None (botón fuerce habilitado via
        teclado o programático), el handler no levanta excepcion — es no-op
        silencioso. Guarde defensiva."""
        from gnd.application.run_full_diagnostics import (
            DiagnosticParams,
            DiagnosticTargets,
            RunFullDiagnostics,
        )
        from gnd.domain.fakes.fake_connection_inspector import (
            FakeConnectionInspector,
        )
        from gnd.domain.fakes.fake_diagnostics_repository import (
            FakeDiagnosticsRepository,
        )
        from gnd.domain.fakes.fake_ping_runner import FakePingRunner
        from gnd.domain.fakes.fake_traceroute_runner import (
            FakeTracerouteRunner,
        )
        from gnd.ui.main_window import MainWindow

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
        window = MainWindow(use_case=use_case, targets=targets, params=params)
        try:
            # Forzamos _last_run = None aunque el botón esté disabled por guarda.
            window._last_run = None
            # Llamar handler directo: debe ser no-op sin excepción.
            window._on_click_export_markdown()
            # Si llegamos acá, el handler no levantó excepción. OK.
        finally:
            window._root.destroy()

    def test_handler_export_escribe_archivo_cuando_filedialog_devuelve_path(
        self, tmp_path
    ):
        """Fase 12b.1: cuando el filedialog devuelve un path válido, el
        handler renderiza el run y escribe el archivo. filedialog se mockea
        via monkeypatch para no abrir dialog real."""
        from gnd.application.run_full_diagnostics import (
            DiagnosticParams,
            DiagnosticTargets,
            RunFullDiagnostics,
        )
        from gnd.domain.fakes.fake_connection_inspector import (
            FakeConnectionInspector,
        )
        from gnd.domain.fakes.fake_diagnostics_repository import (
            FakeDiagnosticsRepository,
        )
        from gnd.domain.fakes.fake_ping_runner import FakePingRunner
        from gnd.domain.fakes.fake_traceroute_runner import (
            FakeTracerouteRunner,
        )
        from gnd.ui.main_window import MainWindow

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
        window = MainWindow(use_case=use_case, targets=targets, params=params)
        try:
            run = use_case.execute(targets, params)
            window._apply_run(run)

            # Patch del filedialog para que devuelva un path en tmp/.
            target_path = tmp_path / "report.md"
            import gnd.ui.main_window as mw

            original = mw.filedialog.asksaveasfilename

            def _fake_dialog(**kwargs):  # noqa: ANN001, ANN202
                return str(target_path)

            mw.filedialog.asksaveasfilename = _fake_dialog  # type: ignore[attr-defined]
            # Suppress the success messagebox (no tk display opuesto).
            messageboxes_shown: list[str] = []
            original_msgbox = mw.messagebox.showinfo

            def _fake_showinfo(
                title, message, **kwargs
            ):  # noqa: ANN001, ANN001, ANN202
                messageboxes_shown.append(f"{title}|{message}")

                class _R:
                    pass

                return _R()

            mw.messagebox.showinfo = _fake_showinfo  # type: ignore[attr-defined]
            try:
                window._on_click_export_markdown()
            finally:
                mw.filedialog.asksaveasfilename = original
                mw.messagebox.showinfo = original_msgbox
            reraise_msg = None
            # Si excepcion, propagarla explicitamente para no enmascarar.

            # Validar el archivo escrito.
            assert target_path.exists()
            content = target_path.read_text(encoding="utf-8")
            assert "# GND — Reporte de diagnóstico de red" in content
            assert f"`{run.run_id}`" in content
            # Privacidad: ninguna IP del entorno del usuario viaja al .md
            # (ni la del gateway LAN ni las de los targets configurados).
            assert "192.168.1.1" not in content
            assert "8.8.8.8" not in content
            assert "1.1.1.1" not in content
            # Confirmation messagebox fue invocado.
            assert any("Export" in m for m in messageboxes_shown) or reraise_msg
        finally:
            window._root.destroy()


def test_apply_live_assessment_actualiza_label():
    """Fase 16.1: el veredicto en vivo se pinta con etiqueta y color."""
    from unittest.mock import Mock

    from gnd.application.live_assessment import (
        LiveAssessmentSnapshot,
        assess_live_match,
    )
    from gnd.models.game_latency import GameLatencySample
    from gnd.ui.main_window import MainWindow
    from gnd.ui.theme import SUCCESS

    samples = [
        GameLatencySample(
            rtt_ms=78.0,
            latency_max_ms=78.0,
            jitter_ms=8.0,
            packet_loss_pct=0.0,
            game_time_ms=i,
            observed_at=datetime.now(),
        )
        for i in range(12)
    ]
    result = assess_live_match(samples)
    snapshot = LiveAssessmentSnapshot(overall=result)
    window = MainWindow(
        use_case=Mock(),
        targets=Mock(),
        params=Mock(),
        live_match_monitor=Mock(is_running=False),
    )
    try:
        window._apply_live_assessment(snapshot)
        text = window._live_assessment_label.cget("text")
        assert "En vivo: ESTABLE" in text
        assert str(window._live_assessment_label.cget("foreground")) == SUCCESS
        # Fase A: el panel "Partida" muestra el detalle y queda seleccionado.
        body = window._sec_live._body.get("1.0", "end")
        assert "ESTABLE" in body
        assert "12 ventanas · 2 min 00 s evaluados" in body
        assert "RTT promedio:" in body
        assert str(window._notebook.select()) == str(window._sec_live)
    finally:
        window._root.destroy()


def test_componente_responsable_no_dice_unknown_cuando_todo_esta_bien():
    """Veredicto seguro: el motor deja 'unknown' porque no hay culpable."""
    from unittest.mock import Mock

    from gnd.models.recommendation import Recommendation
    from gnd.ui.main_window import MainWindow

    rec = Recommendation(
        verdict="safe_to_play",
        headline="Todo normal",
        explanation=["Todos los diagnosticos son normales."],
        responsible_component="unknown",
        score=87,
    )
    window = MainWindow(use_case=Mock(), targets=Mock(), params=Mock())
    try:
        window._sec_current.update_state({"recommendation": rec})
        body = window._sec_current._body.get("1.0", "end")
        assert "ninguno (sin problemas detectados)" in body
        assert "unknown" not in body
    finally:
        window._root.destroy()


def test_progreso_en_vivo_hacia_el_veredicto():
    """Barra live muestra progreso: ventanas, mínimo, confianza, tiempo."""
    from unittest.mock import Mock

    from gnd.application.live_match_monitor import LiveMatchStatus
    from gnd.ui.main_window import MainWindow

    mon = Mock()
    mon.supports_live_assessment = True
    mon.assessment_progress = lambda: (3, 4, 8)
    status = LiveMatchStatus(
        state="monitoring", started_at=datetime.now() - timedelta(minutes=1)
    )
    text = MainWindow._assessment_progress_text(mon, status)
    assert "eval 3 ventanas" in text
    assert "faltan 1 ventana" in text
    assert "1 min" in text

    mon.assessment_progress = lambda: (9, 4, 8)
    text = MainWindow._assessment_progress_text(mon, status)
    assert "veredicto confiable" in text

    mon.supports_live_assessment = False
    assert MainWindow._assessment_progress_text(mon, status) == ""


def test_panel_partida_vacio_y_con_error():
    """Sin evaluación: estado vacío honesto. Con error: no inventa veredicto."""
    from unittest.mock import Mock

    from gnd.ui.main_window import MainWindow

    window = MainWindow(
        use_case=Mock(),
        targets=Mock(),
        params=Mock(),
        live_match_monitor=Mock(is_running=False),
    )
    try:
        empty = window._sec_live._body.get("1.0", "end")
        assert "Sin evaluación todavía" in empty
        window._apply_live_assessment_error("db caída")
        body = window._sec_live._body.get("1.0", "end")
        assert "ERROR" in body
        assert "db caída" in body
        assert "No se muestra veredicto" in body
        assert "ESTABLE" not in body
        assert str(window._notebook.select()) == str(window._sec_live)
    finally:
        window._root.destroy()


def test_boton_assess_solo_activo_con_logs_del_juego():
    """Sin GameLatencySource no hay base comparable: botón deshabilitado."""
    from unittest.mock import Mock

    from gnd.application.live_match_monitor import LiveMatchStatus
    from gnd.ui.main_window import MainWindow

    mon = Mock()
    mon.is_running = True
    mon.supports_live_assessment = False
    mon.status = LiveMatchStatus(state="monitoring")
    mon.assessment_progress = lambda: (0, 4, 8)
    window = MainWindow(
        use_case=Mock(),
        targets=Mock(),
        params=Mock(),
        live_match_monitor=mon,
    )
    try:
        window._poll_live_status()
        assert str(window._assess_button.cget("state")) == "disabled"
        mon.supports_live_assessment = True
        window._poll_live_status()
        assert str(window._assess_button.cget("state")) == "normal"
    finally:
        window._root.destroy()
