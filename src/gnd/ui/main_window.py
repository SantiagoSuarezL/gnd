"""MainWindow — ventana principal dark mode con 5 secciones (PRD §7).

Fase 9 (IMPLEMENTATION_PLAN.md): UI oscura, un clic ejecuta todo, sin
bloquear la interfaz durante los sondeos. Usa tkinter (decision 2026-07-25:
stdlib, sin dependencias externas).

Layout:
- Top bar: titulo + boton "Run Diagnostics" + label de estado.
- Notebook (ttk): una pestana por seccion del PRD (5 en total).
- Status bar: progreso + timestamp de la ultima corrida.

Threading:
- El boton lanza `DiagnosticsController.run_async()`.
- Los callbacks del controller (`on_progress`, `on_result`, `on_error`)
  se agendan al main loop via `self.after(0, ...)` — nunca tocan
  widgets directamente desde el worker thread (tkinter no es thread-safe).
"""

from __future__ import annotations

import logging
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from gnd.application.bufferbloat import BufferbloatUseCase
from gnd.application.live_assessment import LiveAssessmentSnapshot
from gnd.application.live_match_monitor import LiveMatchMonitor, LiveMatchStatus
from gnd.application.pre_match_correlation import PreMatchCorrelationUseCase
from gnd.application.run_full_diagnostics import (
    DiagnosticParams,
    DiagnosticTargets,
    RunFullDiagnostics,
)
from gnd.application.speed_test_comparison import (
    SpeedTestComparisonParams,
    SpeedTestComparisonUseCase,
)
from gnd.application.warp_comparison import WarpComparisonParams, WarpComparisonUseCase
from gnd.config import Bufferbloat as BufferbloatSettings
from gnd.config import Notifications
from gnd.config import SpeedTest as SpeedTestSettings
from gnd.config import WarpComparison as WarpComparisonSettings
from gnd.domain.ports.notifier import DesktopNotifier
from gnd.domain.ports.speed_test_controller import SpeedTestController
from gnd.domain.ports.warp_controller import WarpController
from gnd.export import render_run_to_markdown
from gnd.models.bufferbloat import BufferbloatResult
from gnd.models.burst_latency import BurstLatencyStats, BurstPercentileBaseline
from gnd.models.diagnostic_run import DiagnosticRun
from gnd.models.historical_baseline import HistoricalBaseline, TimeSlotBaseline
from gnd.models.network_score import NetworkScoreBreakdown
from gnd.models.pre_match_correlation import PreMatchCorrelationReport
from gnd.models.speed_test import SpeedTestComparisonResult
from gnd.models.warp_comparison import WarpComparisonResult
from gnd.notifications.run_formatter import build_run_notification
from gnd.reports.scheduler import ReportsScheduler
from gnd.ui.bufferbloat_controller import BufferbloatController
from gnd.ui.bufferbloat_section import BufferbloatSection
from gnd.ui.charts_section import ChartsSection
from gnd.ui.controller import DiagnosticsController
from gnd.ui.live_result_section import LiveResultSection, format_duration
from gnd.ui.pre_match_correlation_section import PreMatchCorrelationSection
from gnd.ui.sections import (
    CurrentStatusSection,
    HistoricalComparisonSection,
    NetworkTestsSection,
    RouteAnalysisSection,
)
from gnd.ui.speed_test_comparison_controller import SpeedTestComparisonController
from gnd.ui.speed_test_comparison_section import SpeedTestComparisonSection
from gnd.ui.theme import (
    ACCENT,
    ACCENT_HOVER,
    BG,
    BG_ALT,
    BG_ELEV,
    BG_HOVER,
    BORDER,
    DANGER,
    FG,
    FG_DIM,
    FG_MUTED,
    FONT_UI,
    SUCCESS,
    WARNING,
)
from gnd.ui.warp_comparison_controller import WarpComparisonController
from gnd.ui.warp_comparison_section import WarpComparisonSection
from gnd.visualization import SeriesDataSource

logger = logging.getLogger(__name__)


# Paleta centralizada en gnd.ui.theme (dark mode moderno).
_BG = BG
_BG_ALT = BG_ALT
_FG = FG
_FG_DIM = FG_DIM
_ACCENT = ACCENT
_BORDER = BORDER
_BG_ELEV = BG_ELEV
_BG_HOVER = BG_HOVER
_FG_MUTED = FG_MUTED
_ACCENT_HOVER = ACCENT_HOVER
_SUCCESS = SUCCESS
_WARNING = WARNING
_DANGER = DANGER
_FONT_UI = FONT_UI


def apply_dark_theme(root: tk.Tk) -> ttk.Style:
    """Aplica un tema dark moderno a ttk via ``ttk.Style``.

    Mantiene la compatibilidad con el nombre histórico usado por tests y
    composition_root. Centraliza la paleta en ``gnd.ui.theme``.
    """
    root.configure(background=_BG)
    style = ttk.Style(root)
    style.theme_use("clam")

    # Base
    style.configure("TFrame", background=_BG, foreground=_FG)
    style.configure("TLabel", background=_BG, foreground=_FG, font=(_FONT_UI, 10))
    style.configure("TLabelframe", background=_BG, foreground=_FG, bordercolor=_BORDER)
    style.configure("TLabelframe.Label", background=_BG, foreground=_FG_DIM)

    # Botones
    style.configure(
        "TButton",
        background=_BG_ELEV,
        foreground=_FG,
        borderwidth=0,
        relief="flat",
        padding=(12, 6),
        font=(_FONT_UI, 10),
    )
    style.map(
        "TButton",
        background=[
            ("active", _ACCENT),
            ("pressed", _ACCENT),
            ("disabled", _BG_ALT),
        ],
        foreground=[("disabled", _FG_MUTED)],
    )
    style.configure(
        "Accent.TButton",
        background=_ACCENT,
        foreground="#ffffff",
        font=(_FONT_UI, 10, "bold"),
        padding=(14, 7),
    )
    style.map(
        "Accent.TButton",
        background=[("active", _ACCENT_HOVER), ("pressed", _ACCENT_HOVER)],
    )
    style.configure(
        "Secondary.TButton",
        background=_BG_ELEV,
        foreground=_FG,
        padding=(12, 6),
    )

    # Notebook (tabs)
    style.configure("TNotebook", background=_BG, borderwidth=0, tabmargins=(2, 2, 2, 0))
    style.configure(
        "TNotebook.Tab",
        background=_BG_ALT,
        foreground=_FG_DIM,
        padding=(14, 8),
        font=(_FONT_UI, 10),
        borderwidth=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", _BG_ELEV), ("active", _BG_HOVER)],
        foreground=[("selected", _FG), ("active", _FG)],
        expand=[("selected", [1, 1, 1, 0])],
    )

    # Entry / Combobox / Treeview / Scrollbar
    style.configure(
        "TEntry",
        fieldbackground=_BG_ELEV,
        foreground=_FG,
        insertcolor=_FG,
        bordercolor=_BORDER,
    )
    style.configure(
        "TCombobox",
        fieldbackground=_BG_ELEV,
        background=_BG_ELEV,
        foreground=_FG,
        arrowcolor=_FG_DIM,
        bordercolor=_BORDER,
    )
    style.configure(
        "Treeview",
        background=_BG_ALT,
        foreground=_FG,
        fieldbackground=_BG_ALT,
        bordercolor=_BORDER,
        rowheight=24,
        font=(_FONT_UI, 10),
    )
    style.configure(
        "Treeview.Heading",
        background=_BG_ELEV,
        foreground=_FG_DIM,
        font=(_FONT_UI, 10, "bold"),
        bordercolor=_BORDER,
        relief="flat",
    )
    style.map("Treeview", background=[("selected", _ACCENT)])
    style.configure(
        "Vertical.TScrollbar",
        background=_BG_ELEV,
        troughcolor=_BG_ALT,
        bordercolor=_BORDER,
        arrowcolor=_FG_DIM,
    )
    style.configure(
        "Horizontal.TScrollbar",
        background=_BG_ELEV,
        troughcolor=_BG_ALT,
        bordercolor=_BORDER,
        arrowcolor=_FG_DIM,
    )

    # Separadores y frames auxiliares
    style.configure("TSeparator", background=_BORDER)

    # Estilos semánticos de texto
    style.configure("SectionHeader.TLabel", font=(_FONT_UI, 12, "bold"), foreground=_FG)
    style.configure("Title.TLabel", font=(_FONT_UI, 16, "bold"), foreground=_FG)
    style.configure("Subtitle.TLabel", font=(_FONT_UI, 10), foreground=_FG_DIM)
    style.configure("Status.TLabel", font=(_FONT_UI, 10), foreground=_FG_DIM)
    style.configure("Muted.TLabel", font=(_FONT_UI, 10), foreground=_FG_MUTED)

    return style


class MainWindow:
    """Ventana principal. Orquesta la UI y delega trabajo al controller.

    MVC ligero: MainWindow = View+Controller (UI), DiagnosticsController =
    Controller (worker), RunFullDiagnostics = Model/UseCase. La MainWindow
    no conoce implementaciones concretas de los Protocol — solo el caso
    de uso ya construido (composition_root).
    """

    def __init__(
        self,
        *,
        use_case: RunFullDiagnostics,
        targets: DiagnosticTargets,
        params: DiagnosticParams,
        series_source: SeriesDataSource | None = None,
        notifier: DesktopNotifier | None = None,
        notify_settings: Notifications | None = None,
        report_scheduler: ReportsScheduler | None = None,
        warp_controller: WarpController | None = None,
        warp_comparison: WarpComparisonUseCase | None = None,
        warp_settings: WarpComparisonSettings | None = None,
        speed_test_controller: SpeedTestController | None = None,
        speed_test_comparison: SpeedTestComparisonUseCase | None = None,
        speed_test_settings: SpeedTestSettings | None = None,
        live_match_monitor: LiveMatchMonitor | None = None,
        pre_match_correlation: PreMatchCorrelationUseCase | None = None,
        bufferbloat_use_case: BufferbloatUseCase | None = None,
        bufferbloat_settings: BufferbloatSettings | None = None,
    ) -> None:
        self._use_case = use_case
        self._targets = targets
        self._params = params
        self._series_source = series_source
        # Fase 12b.1: el botón "Export Markdown" se habilita solo cuando hay
        # un run reciente disponible. None hasta el primer run exitoso.
        self._last_run: DiagnosticRun | None = None
        # Contexto del ultimo run para el export (mismos caches que lee
        # _apply_run): baselines/franja/burst/desglose de score. Sin esto
        # el .md pierde la referencia historica que el destinatario
        # necesita para interpretar los numeros sin GND.
        self._last_baselines: dict[str, HistoricalBaseline] = {}
        self._last_time_slot_baselines: dict[str, TimeSlotBaseline] = {}
        self._last_burst_stats: BurstLatencyStats | None = None
        self._last_burst_baseline: BurstPercentileBaseline | None = None
        self._last_score_breakdown: NetworkScoreBreakdown | None = None
        # Fase 12b.2: notifier de escritorio inyectado ( composition_root
        # pasa ``PlyerDesktopNotifier`` en prod; tests pasan
        # ``FakeDesktopNotifier``). ``None`` = feature desactivada —
        # `_maybe_send_notification` se vuelve no-op si el notifier falta
        # o si ``notify_settings`` no esta seteada con ``enabled=True``.
        # Backwards-compat: callers existentes (tests de 12b.1) llaman
        # ``MainWindow(use_case=..., targets=..., params=...)`` sin estos
        # kwargs — notificaciones deshabilitadas en ese caso.
        self._notifier = notifier
        self._notify_settings = notify_settings
        # Fase 12b.3: scheduler de reportes periodicos. None en tests
        # backwards-compat y cuando ``settings.reports.enabled=False``
        # (composition_root solo construye el scheduler si enabled=True).
        # El scheduler se arranca en ``run()`` y se detiene al cerrar la
        # ventana (WM_DELETE_WINDOW protocol hook).
        self._report_scheduler = report_scheduler
        # Fase 12b.4: comparación WARP on/off. None = feature desactivada
        # (settings.warp_comparison.enabled=False o caller no pasó kwargs).
        # El RealWarpController se construye siempre en composition_root
        # (cheap check de PATH); el WarpComparisonUseCase solo si el usuario
        # habilitó la feature (opt-in). Backwards-compat: callers pre-12b.4
        # siguen funcionando sin estos kwargs.
        self._warp_controller = warp_controller
        self._warp_comparison = warp_comparison
        self._warp_settings = warp_settings
        self._last_warp_result: WarpComparisonResult | None = None
        # Fase 12b.5: speed test bajo demanda. None = feature desactivada
        # (settings.speed_test.enabled=False o caller no pasó kwargs).
        # El RealSpeedTestController se construye siempre en composition_root
        # (cheap check de PATH); el SpeedTestComparisonUseCase solo si el
        # usuario habilitó la feature (opt-in). Backwards-compat: callers
        # pre-12b.5 siguen funcionando sin estos kwargs.
        self._speed_test_controller = speed_test_controller
        self._speed_test_comparison = speed_test_comparison
        self._speed_test_settings = speed_test_settings
        self._last_speed_test_result: SpeedTestComparisonResult | None = None
        # Fase 15.5: monitor en vivo. None = feature desactivada (sin wiring).
        self._live_match_monitor = live_match_monitor
        # Fase 16.1: assessment de 120 s bajo demanda (botón en la barra live).
        self._assessment_in_flight = False
        # R2: correlación histórica on-demand desde la pestaña Correlación.
        # None = feature desactivada (tests/backwards-compat): la pestaña
        # existe pero su botón queda deshabilitado.
        self._pre_match_correlation = pre_match_correlation
        self._correlation_in_flight = False
        # R5: bufferbloat bajo carga controlada (report-only experimental).
        # None = feature desactivada (settings.bufferbloat.enabled=False o
        # caller no pasó kwargs): botón deshabilitado, pestaña vacía.
        self._bufferbloat_use_case = bufferbloat_use_case
        self._bufferbloat_settings = bufferbloat_settings
        self._last_bufferbloat_result: BufferbloatResult | None = None
        self._controller = DiagnosticsController(
            use_case=use_case,
            targets=targets,
            params=params,
            on_progress=self._on_progress,
            on_result=self._on_result,
            on_error=self._on_error,
        )
        # Controller de comparación WARP (solo si use_case está inyectado).
        # Mismo patrón: thread daemon + callbacks al main loop.
        self._warp_controller_thread: WarpComparisonController | None = None
        if warp_comparison is not None and warp_settings is not None:
            self._warp_controller_thread = WarpComparisonController(
                use_case=warp_comparison,
                targets=targets,
                diagnostic_params=params,
                warp_params=WarpComparisonParams(
                    diagnostic_params=params,
                    restore_original_state=warp_settings.restore_original_state,
                ),
                on_progress=self._on_warp_progress,
                on_result=self._on_warp_result,
                on_error=self._on_warp_error,
            )
        # Controller de speed test (solo si use_case está inyectado).
        # Mismo patrón: thread daemon + callbacks al main loop.
        self._speed_test_controller_thread: SpeedTestComparisonController | None = None
        if speed_test_comparison is not None and speed_test_settings is not None:
            self._speed_test_controller_thread = SpeedTestComparisonController(
                use_case=speed_test_comparison,
                targets=targets,
                diagnostic_params=params,
                speed_test_params=SpeedTestComparisonParams(
                    diagnostic_params=params,
                ),
                on_progress=self._on_speed_test_progress,
                on_result=self._on_speed_test_result,
                on_error=self._on_speed_test_error,
            )
        # Controller de bufferbloat (solo si el caso de uso está inyectado).
        self._bufferbloat_controller_thread: BufferbloatController | None = None
        if bufferbloat_use_case is not None:
            self._bufferbloat_controller_thread = BufferbloatController(
                use_case=bufferbloat_use_case,
                targets=targets,
                on_result=self._on_bufferbloat_result,
                on_error=self._on_bufferbloat_error,
            )

        self._root = tk.Tk()
        self._root.title("Game Network Diagnostics")
        self._root.geometry("1100x720")
        self._root.minsize(820, 560)
        apply_dark_theme(self._root)

        self._build_layout()

    def _build_layout(self) -> None:
        # Top bar: titulo + boton run + estado
        # --- Top bar: identidad + acciones principales ---
        top = ttk.Frame(self._root, padding=(16, 12))
        top.pack(side="top", fill="x")

        # Identidad (izquierda)
        identity = ttk.Frame(top)
        identity.pack(side="left", fill="y")
        ttk.Label(identity, text="Game Network Diagnostics", style="Title.TLabel").pack(
            anchor="w"
        )
        ttk.Label(
            identity,
            text="Diagnóstico de red pre-partida para League of Legends",
            style="Subtitle.TLabel",
        ).pack(anchor="w")

        # Acciones (derecha)
        actions = ttk.Frame(top)
        actions.pack(side="right", fill="y")

        self._status_label = ttk.Label(actions, text="Listo.", style="Status.TLabel")
        self._status_label.pack(anchor="e", pady=(0, 6))

        buttons_row = ttk.Frame(actions)
        buttons_row.pack(anchor="e")

        self._speed_test_button = ttk.Button(
            buttons_row,
            text="Speed Test",
            command=self._on_click_speed_test,
            state="disabled",
            style="Secondary.TButton",
        )
        self._speed_test_button.pack(side="right", padx=(6, 0))

        self._bufferbloat_button = ttk.Button(
            buttons_row,
            text="Bufferbloat",
            command=self._on_click_bufferbloat,
            state="disabled",
            style="Secondary.TButton",
        )
        self._bufferbloat_button.pack(side="right", padx=(6, 0))

        self._warp_button = ttk.Button(
            buttons_row,
            text="WARP Compare",
            command=self._on_click_warp_comparison,
            state="disabled",
            style="Secondary.TButton",
        )
        self._warp_button.pack(side="right", padx=(6, 0))

        self._export_button = ttk.Button(
            buttons_row,
            text="Export Markdown",
            command=self._on_click_export_markdown,
            state="disabled",
            style="Secondary.TButton",
        )
        self._export_button.pack(side="right", padx=(6, 0))

        self._run_button = ttk.Button(
            buttons_row,
            text="Run Diagnostics",
            command=self._on_click_run,
            style="Accent.TButton",
        )
        self._run_button.pack(side="right", padx=(6, 0))

        # Barra de monitoreo en vivo (debajo del header, discreta)
        live_bar = ttk.Frame(self._root, padding=(16, 0, 16, 10))
        live_bar.pack(side="top", fill="x")
        live_row = ttk.Frame(live_bar)
        live_row.pack(fill="x")
        self._live_status_label = ttk.Label(
            live_row, text="Live: idle", style="Muted.TLabel"
        )
        self._live_status_label.pack(side="left")
        self._live_toggle_button = ttk.Button(
            live_row,
            text="Start Live Monitor",
            command=self._on_click_live_toggle,
            state="normal" if self._live_match_monitor is not None else "disabled",
            style="Secondary.TButton",
        )
        self._live_toggle_button.pack(side="left", padx=(10, 0))
        self._assess_button = ttk.Button(
            live_row,
            text="Evaluar partida",
            command=self._on_click_assess_live,
            state="disabled",
            style="Secondary.TButton",
        )
        self._assess_button.pack(side="left", padx=(6, 0))
        self._live_assessment_label = ttk.Label(
            live_bar,
            text="",
            style="Muted.TLabel",
            wraplength=980,
        )
        self._live_assessment_label.pack(anchor="w", pady=(4, 0))

        # Separador sutil
        ttk.Separator(self._root, orient="horizontal").pack(
            side="top", fill="x", padx=0
        )

        # Notebook con las secciones
        self._notebook = ttk.Notebook(self._root)
        self._notebook.pack(side="top", fill="both", expand=True, padx=12, pady=(8, 4))

        self._sec_current = CurrentStatusSection(self._notebook)
        self._notebook.add(self._sec_current, text="Current Status")
        self._sec_live = LiveResultSection(self._notebook)
        self._notebook.add(self._sec_live, text="Partida")
        self._sec_correlation = PreMatchCorrelationSection(
            self._notebook, on_refresh=self._on_click_correlation
        )
        if self._pre_match_correlation is None:
            self._sec_correlation.set_refresh_enabled(False)
        self._notebook.add(self._sec_correlation, text="Correlación")
        self._sec_tests = NetworkTestsSection(self._notebook)
        self._notebook.add(self._sec_tests, text="Network Tests")
        self._sec_route = RouteAnalysisSection(self._notebook)
        self._notebook.add(self._sec_route, text="Route Analysis")
        self._sec_hist = HistoricalComparisonSection(self._notebook)
        self._notebook.add(self._sec_hist, text="Historical Comparison")
        self._sec_charts = ChartsSection(self._notebook)
        self._notebook.add(self._sec_charts, text="Charts")
        self._sec_warp = WarpComparisonSection(self._notebook)
        self._notebook.add(self._sec_warp, text="WARP Compare")
        self._sec_speed_test = SpeedTestComparisonSection(self._notebook)
        self._notebook.add(self._sec_speed_test, text="Speed Test")
        self._sec_bufferbloat = BufferbloatSection(self._notebook)
        self._notebook.add(self._sec_bufferbloat, text="Bufferbloat")
        if self._series_source is not None:
            self._sec_charts.set_source(self._series_source)

        # Inicialmente vacias
        for sec in (
            self._sec_current,
            self._sec_live,
            self._sec_correlation,
            self._sec_tests,
            self._sec_route,
            self._sec_hist,
            self._sec_warp,
            self._sec_speed_test,
            self._sec_bufferbloat,
        ):
            sec.update_state({})

        # Habilitar botón WARP si feature está disponible
        self._update_warp_button_state()
        # Habilitar botón Speed Test si feature está disponible
        self._update_speed_test_button_state()
        # Habilitar botón Bufferbloat si feature está disponible
        self._update_bufferbloat_button_state()

        # Atajos de teclado (F5 = correr, Ctrl+E = exportar)
        self._root.bind("<F5>", lambda _event: self._on_click_run())
        self._root.bind("<Control-e>", lambda _event: self._on_click_export_markdown())

    # --- Boton callback ---

    def _on_click_run(self) -> None:
        if self._controller.is_running():
            return
        self._run_button.configure(state="disabled")
        self._status_label.configure(text="Ejecutando diagnóstico...")
        self._controller.run_async()

    # --- Controller callbacks (ejecutados desde worker thread) ---
    # Estos metodos se invocan desde el thread del controller, por lo que
    # solo agendamos UI updates via `self._root.after(0, ...)`.

    def _on_progress(self, stage: str) -> None:
        self._root.after(
            0, lambda: self._status_label.configure(text=f"Etapa: {stage}")
        )

    def _on_result(self, run: DiagnosticRun) -> None:
        self._root.after(0, lambda: self._apply_run(run))

    def _on_error(self, msg: str) -> None:
        self._root.after(0, lambda: self._apply_error(msg))

    # --- Fase 15.5: monitoreo en vivo ---
    def _on_click_live_toggle(self) -> None:
        mon = self._live_match_monitor
        if mon is None:
            return
        if mon.is_running:
            mon.stop()
            self._live_toggle_button.configure(text="Start Live Monitor")
            self._live_status_label.configure(text="Live: stopped", foreground=_FG_DIM)
            self._assess_button.configure(state="disabled")
        else:
            mon.start()
            self._live_toggle_button.configure(text="Stop Live Monitor")
            self._live_assessment_label.configure(text="")
            self._poll_live_status()

    def _poll_live_status(self) -> None:
        mon = self._live_match_monitor
        if mon is None or not mon.is_running:
            return
        try:
            status = mon.status
            text = self._format_live_status(status)
            progress = self._assessment_progress_text(mon, status)
            if progress:
                text = f"{text} · {progress}"
            color = self._live_status_color(status)
            self._live_status_label.configure(text=text, foreground=color)
            if not self._assessment_in_flight:
                self._assess_button.configure(
                    state=(
                        "normal"
                        if mon.supports_live_assessment
                        and status.state in ("monitoring", "disconnected", "finished")
                        else "disabled"
                    )
                )
            if status.state == "finished":
                self._live_toggle_button.configure(text="Start Live Monitor")
                return  # detener polling; monitor ya terminó
        except Exception:  # noqa: BLE001
            logger.exception("Falla leyendo status del live monitor")
            return
        self._root.after(1000, self._poll_live_status)

    # --- Fase 16.1 / Fase A: evaluación abierta de la partida ---
    def _on_click_assess_live(self) -> None:
        mon = self._live_match_monitor
        if mon is None or self._assessment_in_flight:
            return
        self._assessment_in_flight = True
        self._assess_button.configure(state="disabled")
        self._live_assessment_label.configure(
            text="En vivo: evaluando…", foreground=_FG_DIM
        )
        threading.Thread(
            target=self._run_live_assessment,
            args=(mon,),
            name="gnd-live-assess",
            daemon=True,
        ).start()

    def _run_live_assessment(self, mon: LiveMatchMonitor) -> None:
        """Worker: el cálculo es puro; la DB solo se lee para el baseline."""
        try:
            snapshot = mon.assess_match()
        except Exception as exc:  # noqa: BLE001 — EP §1.2
            logger.exception("Falla evaluando la partida en vivo")
            msg = str(exc)
            self._root.after(0, lambda: self._apply_live_assessment_error(msg))
            return
        self._root.after(0, lambda: self._apply_live_assessment(snapshot))

    def _apply_live_assessment(self, snapshot: LiveAssessmentSnapshot) -> None:
        self._assessment_in_flight = False
        self._live_assessment_label.configure(
            text=self._format_live_assessment(snapshot),
            foreground=self._live_assessment_color(snapshot),
        )
        self._sec_live.update_state({"live_snapshot": snapshot})
        # El veredicto completo vive en la pestaña: mostrarla de una.
        self._notebook.select(self._sec_live)
        if self._live_match_monitor is not None:
            self._assess_button.configure(state="normal")

    def _apply_live_assessment_error(self, msg: str) -> None:
        self._assessment_in_flight = False
        self._live_assessment_label.configure(
            text=f"En vivo: error · {msg}", foreground=_DANGER
        )
        self._sec_live.show_error(msg)
        self._notebook.select(self._sec_live)
        if self._live_match_monitor is not None:
            self._assess_button.configure(state="normal")

    # --- R2: correlación histórica pre-partida vs partida real ---

    def _on_click_correlation(self) -> None:
        use_case = self._pre_match_correlation
        if use_case is None or self._correlation_in_flight:
            return
        self._correlation_in_flight = True
        self._sec_correlation.set_refresh_enabled(False)
        self._sec_correlation.show_loading()
        threading.Thread(
            target=self._run_correlation,
            name="gnd-pre-match-correlation",
            daemon=True,
        ).start()

    def _run_correlation(self) -> None:
        """Worker: la lectura histórica + el cálculo van fuera del main loop."""
        use_case = self._pre_match_correlation
        if use_case is None:  # pragma: no cover - guard en _on_click_correlation
            return
        try:
            report = use_case.execute()
        except Exception as exc:  # noqa: BLE001 — EP §1.2
            logger.exception("Falla calculando la correlación R2")
            msg = str(exc)
            self._root.after(0, lambda: self._apply_correlation_error(msg))
            return
        self._root.after(0, lambda: self._apply_correlation(report))

    def _apply_correlation(self, report: PreMatchCorrelationReport) -> None:
        self._correlation_in_flight = False
        self._sec_correlation.update_state({"pre_match_correlation": report})
        self._sec_correlation.set_refresh_enabled(
            self._pre_match_correlation is not None
        )

    def _apply_correlation_error(self, msg: str) -> None:
        self._correlation_in_flight = False
        self._sec_correlation.show_error(msg)
        self._sec_correlation.set_refresh_enabled(
            self._pre_match_correlation is not None
        )

    @staticmethod
    def _format_live_assessment(snapshot: LiveAssessmentSnapshot) -> str:
        result = snapshot.overall
        label = {
            "sin_datos": "SIN DATOS",
            "insuficiente": "DATOS INSUFICIENTES",
            "estable": "ESTABLE",
            "riesgo": "RIESGO",
            "no_ranked": "NO JUGAR RANKED",
        }.get(snapshot.verdict, snapshot.verdict.upper())
        minutes = result.duration_seconds / 60.0
        span = (
            f"{minutes:.0f} min" if minutes >= 1 else f"{result.duration_seconds:.0f} s"
        )
        text = f"En vivo: {label} · {result.windows} ventanas en {span}"
        if result.windows == 0:
            text = f"En vivo: {label} · 0 ventanas"
        if snapshot.recent is not None and snapshot.recent.verdict != result.verdict:
            recent_label = {
                "sin_datos": "sin datos",
                "insuficiente": "insuficiente",
                "estable": "estable",
                "riesgo": "riesgo",
                "no_ranked": "no ranked",
            }.get(snapshot.recent.verdict, snapshot.recent.verdict)
            text += f" (últimos 120 s: {recent_label})"
        # En la barra, la primera razón suele repetir "N ventanas en D s":
        # mostrar la primera que agregue información real. Si el veredicto
        # operativo viene de la racha reciente, citar esa racha.
        source = result
        if (
            snapshot.recent is not None
            and snapshot.recent.verdict == snapshot.verdict
            and snapshot.verdict != result.verdict
        ):
            source = snapshot.recent
        skip = f"{source.windows} ventanas"
        details = [reason for reason in source.reasons if not reason.startswith(skip)]
        detail = (details or source.reasons or [""])[0]
        return f"{text} · {detail}".strip(" ·")

    @staticmethod
    def _live_assessment_color(snapshot: LiveAssessmentSnapshot) -> str:
        verdict = snapshot.verdict
        if verdict == "no_ranked":
            return _DANGER
        if verdict == "riesgo":
            return _WARNING
        if verdict == "estable":
            return _SUCCESS
        return _FG_DIM

    @staticmethod
    def _assessment_progress_text(
        mon: LiveMatchMonitor, status: LiveMatchStatus
    ) -> str:
        """Progreso hacia un veredicto: ventanas, mínimo, tiempo en partida.

        Vacío si no hay RTT del juego (nada comparable que evaluar) o si no
        estamos en partida. Nunca inventa ventanas.
        """
        if not mon.supports_live_assessment:
            return ""
        if status.state not in ("monitoring", "finished"):
            return ""
        windows, min_windows, confident_windows = mon.assessment_progress()
        if windows < min_windows:
            missing = min_windows - windows
            noun = "ventana" if missing == 1 else "ventanas"
            stage = f"faltan {missing} {noun}"
        elif windows < confident_windows:
            stage = f"mínimo ok · veredicto confiable en {confident_windows}"
        else:
            stage = "veredicto confiable"
        parts = [f"eval {windows} ventanas · {stage}"]
        if status.started_at is not None and status.state == "monitoring":
            elapsed = (datetime.now() - status.started_at).total_seconds()
            parts.append(format_duration(max(0.0, elapsed)))
        return " · ".join(parts)

    @staticmethod
    def _format_live_status(status: LiveMatchStatus) -> str:
        if status.state == "idle":
            return "Live: idle (esperando partida)"
        if status.state == "monitoring":
            lat = status.last_latency_ms
            if lat is None:
                lat_txt = "--"
            elif status.latency_source in ("game_log", "game_stats"):
                lat_txt = f"{lat:.0f} ms in-game"
            else:
                lat_txt = f"{lat:.0f} ms"
            return (
                f"Live: {lat_txt} · {status.samples} muestras · "
                f"{status.spikes} picos"
            )
        if status.state == "disconnected":
            return (
                f"Live: SIN CONECTIVIDAD · {status.samples} muestras · "
                f"{status.spikes} picos"
            )
        if status.state == "finished":
            return (
                f"Live: finalizado · {status.samples} muestras · "
                f"{status.spikes} picos"
            )
        return f"Live: {status.state}"

    @staticmethod
    def _live_status_color(status: LiveMatchStatus) -> str:
        """Color del indicador live según severidad (feedback visual rápido)."""
        if status.state == "disconnected":
            return _DANGER
        if status.state == "monitoring":
            return _WARNING if status.spikes > 0 else _SUCCESS
        return _FG_DIM

    # --- Aplicacion de resultados en el main loop ---

    def _apply_run(self, run: DiagnosticRun) -> None:
        """Aplica el resultado del run a todas las secciones (main loop)."""
        # Fase 12b.1: guardamos el run para que el botón "Export Markdown"
        # pueda acceder al último sin pedirlo de nuevo al use_case.
        self._last_run = run
        self._export_button.configure(state="normal")

        # Baselines ya computados en Etapa 5 del use_case (execute()) en
        # el worker thread. Los reutilizamos aca (main loop) SIN pedir
        # una nueva conn — Regla de Oro 9.1. Antes de Fase 9 fix, esto
        # llamaba compute_baseline(db) donde db era la conn del worker
        # thread -> nuevo ProgrammingError cross-thread cuando la UI
        # trata de leer. Ahora el use_case expone ``last_baselines``.
        baselines: dict[str, object] = dict(
            getattr(self._use_case, "last_baselines", {}) or {}
        )
        # R3: franja horaria del run (report-only), mismo cache sin DB.
        time_slot_baselines: dict[str, object] = dict(
            getattr(self._use_case, "last_time_slot_baselines", {}) or {}
        )
        # R4: burst del run (report-only), mismo cache sin DB.
        burst_stats = getattr(self._use_case, "last_burst_stats", None)
        burst_baseline = getattr(self._use_case, "last_burst_baseline", None)
        score_breakdown = getattr(self._use_case, "last_score_breakdown", None)

        # Snapshot para el export: viaja con el run, sin re-consultar DB.
        self._last_baselines = {
            k: v for k, v in baselines.items() if isinstance(v, HistoricalBaseline)
        }
        self._last_time_slot_baselines = {
            k: v
            for k, v in time_slot_baselines.items()
            if isinstance(v, TimeSlotBaseline)
        }
        self._last_burst_stats = (
            burst_stats if isinstance(burst_stats, BurstLatencyStats) else None
        )
        self._last_burst_baseline = (
            burst_baseline
            if isinstance(burst_baseline, BurstPercentileBaseline)
            else None
        )
        self._last_score_breakdown = (
            score_breakdown
            if isinstance(score_breakdown, NetworkScoreBreakdown)
            else None
        )

        current_state = {
            "recommendation": run.recommendation,
            "started_at": run.started_at,
            "finished_at": run.finished_at,
            "probes": run.probes,
            "traceroutes": run.traceroutes,
        }
        tests_state = {"probes": run.probes}
        route_state = {"traceroutes": run.traceroutes}
        hist_state = {
            "baselines": baselines,
            "time_slot_baselines": time_slot_baselines,
            "burst_stats": burst_stats,
            "burst_baseline": burst_baseline,
            "probes": run.probes,
        }
        self._sec_current.update_state(current_state)
        self._sec_tests.update_state(tests_state)
        self._sec_route.update_state(route_state)
        self._sec_hist.update_state(hist_state)

        # Charts: auto-refresh para que los nuevos datos del run aparezcan
        # en los gráficos sin que el usuario tenga que tocar "Refresh".
        # El refresh es sync (queries rápidas) y solo si hay source seteada.
        if self._series_source is not None:
            try:
                self._sec_charts.refresh()
            except Exception:  # noqa: BLE001 — no romper la UI por un chart
                logger.exception("Falla refrescando charts tras run")

        self._run_button.configure(state="normal")
        ts = datetime.now().strftime("%H:%M:%S")
        self._status_label.configure(text=f"Listo (últ. corrida: {ts}).")

        # Fase 15.5: arranca el monitor en vivo automáticamente tras un run
        # (si está inyectado). El monitor auto-detecta la partida vía LCU;
        # si ya está corriendo, no se duplica (guard interno).
        if (
            self._live_match_monitor is not None
            and not self._live_match_monitor.is_running
        ):
            try:
                self._live_match_monitor.start()
                self._live_toggle_button.configure(text="Stop Live Monitor")
                self._poll_live_status()
            except Exception:  # noqa: BLE001 — EP §1.2
                logger.exception("Falla arrancando live monitor tras run")

        # Fase 12b.2: notificación de escritorio (toast) al terminar el run.
        # El filtrado (enabled/notify_only_on_issues) vive en `notify_settings`,
        # el envío en `notifier`. Si el notifier falta (None) o settings no
        # pide notificar, no-op silencioso. No blockea la UI: plyer.notify es
        # blando (<10ms) y corre en el main loop (no en worker thread).
        self._maybe_send_notification(run)

    def _maybe_send_notification(self, run: DiagnosticRun) -> None:
        """Envía una notificación de escritorio al terminar el run (Fase 12b.2).

        Reglas:
        - Si ``notifier`` o ``notify_settings`` es None → no-op (feature
          deshabilitada en config o wiring de test sin notifier).
        - Si ``notify_settings.enabled=False`` → no-op con log skip
          (explicíto, no ruido silencioso — confirma feature off).
        - Llama al formatter para construir la ``DesktopNotification``;
          si devuelve ``None`` (``notify_only_on_issues=True`` +
          verdict EXCELENTE) → no-op con ``event="notification.skip"``.
        - Si el notifier lanza (defensa-in-depth — el adapter ya captura,
          pero por si un adapter buggy lo deja escapar) → captura y
          loguea (EP §1.2: la notif nunca rompe el run/UI).
        """
        if self._notifier is None or self._notify_settings is None:
            return

        if not self._notify_settings.enabled:
            logger.info(
                "Notificación omitida (feature deshabilitada)",
                extra={
                    "event": "notification.skip",
                    "reason": "settings_disabled",
                },
            )
            return

        notification = build_run_notification(
            run,
            notify_only_on_issues=self._notify_settings.notify_only_on_issues,
        )
        if notification is None:
            logger.info(
                "Notificación omitida (verdict EXCELENTE + notify_only_on_issues)",
                extra={
                    "event": "notification.skip",
                    "reason": "verdict_safe_filter",
                    "verdict": run.recommendation.verdict,
                },
            )
            return

        try:
            self._notifier.notify(notification)
        except Exception as exc:  # noqa: BLE001 — defense-in-depth (adapter)
            logger.exception(
                "Notifier levantó excepción (debería captura en adapter)",
                extra={
                    "event": "notification.error",
                    "error": str(exc),
                    "exc_class": type(exc).__name__,
                },
            )

    def _apply_error(self, msg: str) -> None:
        self._run_button.configure(state="normal")
        self._status_label.configure(text=f"Error: {msg}")
        # Fase 12b.1: no habilitamos export ante un run fallido — el
        # `_last_run` queda con el anterior exitoso (o None). Si el usuario
        # quiere exportar el último exitoso, lo puede hacer.
        # Mostrar en seccion Current Status tambien
        self._sec_current.update_state(
            {
                "recommendation": None,
                "_error": msg,
            }
        )

    # --- Export Markdown (Fase 12b.1) ---

    def _on_click_export_markdown(self) -> None:
        """Exporta el último run a Markdown.

        Pide path al user via filedialog, llama al renderer (puro) y
        escribe el archivo. Cualquier falla (IO, path inválido, renderer)
        se loguea con event=export.error y se notifica via messagebox.
        Regla 11.3: eventos export.start / export.finish / export.error
        con `path` en extra. Regla 11.2: si `_last_run` es None (botón
        wurde disabled pero invocado via teclado/acceso programático), es
        no-op silencioso (omitemos el log del caso None — ruido).
        """
        run = self._last_run
        if run is None:
            # No debería ocurrir: el botón está disabled. Pero por guarda,
            # no hacer nada (sin log — sería ruido).
            return

        # Sugerir filename con run_id + timestamp para sobre-escritura
        # implicita entre runs del mismo día.
        suggested = f"gnd_{run.started_at.strftime('%Y%m%d_%H%M%S')}.md"
        path_str = filedialog.asksaveasfilename(
            title="Exportar a Markdown",
            defaultextension=".md",
            initialfile=suggested,
            filetypes=[("Markdown", "*.md"), ("Todos los archivos", "*.*")],
        )
        # Cancel del dialog → string vacío.
        if not path_str:
            return

        path = Path(path_str)
        logger.info(
            "Export Markdown iniciado",
            extra={"event": "export.start", "path": str(path)},
        )
        try:
            content = render_run_to_markdown(
                run,
                baselines=self._last_baselines or None,
                time_slot_baselines=self._last_time_slot_baselines or None,
                burst_stats=self._last_burst_stats,
                burst_baseline=self._last_burst_baseline,
                score_breakdown=self._last_score_breakdown,
            )
            path.write_text(content, encoding="utf-8")
        except OSError as exc:
            logger.exception(
                "Export Markdown falló (IO)",
                extra={"event": "export.error", "path": str(path)},
            )
            messagebox.showerror(
                "Error al exportar",
                f"No se pudo escribir el archivo:\n{path}\n\n{exc}",
            )
            return
        except Exception as exc:  # noqa: BLE001 — no romper la UI por un export
            logger.exception(
                "Export Markdown falló (renderer)",
                extra={"event": "export.error", "path": str(path)},
            )
            messagebox.showerror(
                "Error al exportar",
                f"Error inesperado generando el reporte:\n\n{exc!r}",
            )
            return

        logger.info(
            "Export Markdown completado",
            extra={"event": "export.finish", "path": str(path)},
        )
        self._status_label.configure(text=f"Exportado: {path.name}")
        messagebox.showinfo(
            "Export completado",
            f"Reporte guardado en:\n{path}",
        )

    # --- WARP Comparison (Fase 12b.4) ---

    def _update_warp_button_state(self) -> None:
        """Habilita el botón WARP si la feature está disponible."""
        if self._warp_controller is None or self._warp_settings is None:
            self._warp_button.configure(state="disabled")
            return
        if not self._warp_settings.enabled:
            self._warp_button.configure(state="disabled")
            return
        if not getattr(self._warp_controller, "available", True):
            # RealWarpController expone `available` (False si warp-cli no está en PATH).
            # Fake no tiene este atributo → getattr default True.
            self._warp_button.configure(state="disabled")
            self._status_label.configure(
                text="warp-cli no encontrado — comparación WARP deshabilitada"
            )
            return
        self._warp_button.configure(state="normal")

    def _update_speed_test_button_state(self) -> None:
        """Habilita el botón Speed Test si la feature está disponible."""
        if self._speed_test_controller is None or self._speed_test_settings is None:
            self._speed_test_button.configure(state="disabled")
            return
        if not self._speed_test_settings.enabled:
            self._speed_test_button.configure(state="disabled")
            return
        if not getattr(self._speed_test_controller, "available", True):
            self._speed_test_button.configure(state="disabled")
            self._status_label.configure(
                text="speedtest no encontrado — speed test deshabilitado"
            )
            return
        self._speed_test_button.configure(state="normal")

    def _update_bufferbloat_button_state(self) -> None:
        """Habilita el botón Bufferbloat si la feature está disponible."""
        if self._bufferbloat_use_case is None or self._bufferbloat_settings is None:
            self._bufferbloat_button.configure(state="disabled")
            return
        if not self._bufferbloat_settings.enabled:
            self._bufferbloat_button.configure(state="disabled")
            return
        if not getattr(self._bufferbloat_use_case, "load_available", True):
            self._bufferbloat_button.configure(state="disabled")
            self._status_label.configure(
                text="ookla no encontrado — bufferbloat deshabilitado"
            )
            return
        self._bufferbloat_button.configure(state="normal")

    def _on_click_warp_comparison(self) -> None:
        """Lanza la comparación WARP on/off en thread daemon."""
        if self._warp_controller_thread is None:
            return
        if self._warp_controller_thread.is_running():
            return
        if self._controller.is_running():
            messagebox.showwarning(
                "Diagnóstico en curso",
                "Espera a que termine el diagnóstico actual antes de comparar WARP.",
            )
            return
        self._warp_button.configure(state="disabled")
        self._run_button.configure(state="disabled")
        self._status_label.configure(text="Comparando WARP off vs on...")
        self._sec_warp.update_state({"is_running": True})
        self._warp_controller_thread.run_async()

    def _on_warp_progress(self, stage: str) -> None:
        """Callback de progreso de la comparación WARP (thread controller)."""
        self._root.after(
            0,
            lambda: self._status_label.configure(text=f"WARP: {stage}"),
        )

    def _on_warp_result(self, result: WarpComparisonResult) -> None:
        """Callback de resultado de la comparación WARP."""
        self._root.after(0, lambda: self._apply_warp_result(result))

    def _on_warp_error(self, msg: str) -> None:
        """Callback de error de la comparación WARP."""
        self._root.after(0, lambda: self._apply_warp_error(msg))

    def _apply_warp_result(self, result: WarpComparisonResult) -> None:
        """Aplica el resultado de la comparación WARP a la sección (main loop)."""
        self._last_warp_result = result
        self._sec_warp.update_state({"result": result})
        self._run_button.configure(state="normal")
        self._update_warp_button_state()
        verdict_str = result.overall_verdict.upper()
        self._status_label.configure(text=f"WARP compare: {verdict_str}")

    def _apply_warp_error(self, msg: str) -> None:
        """Aplica error de comparación WARP a la sección (main loop)."""
        self._sec_warp.update_state({"_error": msg})
        self._run_button.configure(state="normal")
        self._update_warp_button_state()
        self._status_label.configure(text=f"WARP compare error: {msg}")

    # --- Speed Test (Fase 12b.5) ---

    def _on_click_speed_test(self) -> None:
        """Lanza el speed test en thread daemon."""
        if self._speed_test_controller_thread is None:
            return
        if self._speed_test_controller_thread.is_running():
            return
        if self._controller.is_running():
            messagebox.showwarning(
                "Diagnóstico en curso",
                "Espera a que termine el diagnóstico antes de "
                "ejecutar el speed test.",
            )
            return
        self._speed_test_button.configure(state="disabled")
        self._run_button.configure(state="disabled")
        self._status_label.configure(text="Ejecutando speed test...")
        self._sec_speed_test.update_state({"is_running": True})
        self._speed_test_controller_thread.run_async()

    def _on_speed_test_progress(self, stage: str) -> None:
        """Callback de progreso del speed test (thread controller)."""
        self._root.after(
            0,
            lambda: self._status_label.configure(text=f"Speed test: {stage}"),
        )

    def _on_speed_test_result(self, result: SpeedTestComparisonResult) -> None:
        """Callback de resultado del speed test."""
        self._root.after(0, lambda: self._apply_speed_test_result(result))

    def _on_speed_test_error(self, msg: str) -> None:
        """Callback de error del speed test."""
        self._root.after(0, lambda: self._apply_speed_test_error(msg))

    def _apply_speed_test_result(self, result: SpeedTestComparisonResult) -> None:
        """Aplica el resultado del speed test a la sección (main loop)."""
        self._last_speed_test_result = result
        self._sec_speed_test.update_state({"result": result})
        self._run_button.configure(state="normal")
        self._update_speed_test_button_state()
        verdict_str = result.overall_verdict.upper()
        self._status_label.configure(text=f"Speed test: {verdict_str}")

    def _apply_speed_test_error(self, msg: str) -> None:
        """Aplica error de speed test a la sección (main loop)."""
        self._sec_speed_test.update_state({"_error": msg})
        self._run_button.configure(state="normal")
        self._update_speed_test_button_state()
        self._status_label.configure(text=f"Speed test error: {msg}")

    # --- Bufferbloat (R5) ---

    def _on_click_bufferbloat(self) -> None:
        """Lanza la medición de bufferbloat en thread daemon.

        Se bloquea si hay otra medición invasiva en curso
        (diagnóstico, WARP o speed test): correr en simultáneo
        cargaría el enlace y contaminaría las fases.
        """
        if self._bufferbloat_controller_thread is None:
            return
        if self._bufferbloat_controller_thread.is_running():
            return
        busy = (
            self._controller.is_running()
            or (
                self._speed_test_controller_thread is not None
                and self._speed_test_controller_thread.is_running()
            )
            or (
                self._warp_controller_thread is not None
                and self._warp_controller_thread.is_running()
            )
        )
        if busy:
            messagebox.showwarning(
                "Otra medición en curso",
                "Espera a que termine la medición actual antes de "
                "medir bufferbloat.",
            )
            return
        self._bufferbloat_button.configure(state="disabled")
        self._run_button.configure(state="disabled")
        self._status_label.configure(text="Midiendo bufferbloat...")
        self._sec_bufferbloat.update_state({"is_running": True})
        self._bufferbloat_controller_thread.run_async()

    def _on_bufferbloat_result(self, result: BufferbloatResult) -> None:
        """Callback de resultado de bufferbloat (thread controller)."""
        self._root.after(0, lambda: self._apply_bufferbloat_result(result))

    def _on_bufferbloat_error(self, msg: str) -> None:
        """Callback de error de bufferbloat (thread controller)."""
        self._root.after(0, lambda: self._apply_bufferbloat_error(msg))

    def _apply_bufferbloat_result(self, result: BufferbloatResult) -> None:
        """Aplica el resultado de bufferbloat a la sección (main loop)."""
        self._last_bufferbloat_result = result
        self._sec_bufferbloat.update_state({"result": result})
        self._run_button.configure(state="normal")
        self._update_bufferbloat_button_state()
        self._status_label.configure(text=f"Bufferbloat: {result.grade.upper()}")

    def _apply_bufferbloat_error(self, msg: str) -> None:
        """Aplica error de bufferbloat a la sección (main loop)."""
        self._sec_bufferbloat.update_state({"_error": msg})
        self._run_button.configure(state="normal")
        self._update_bufferbloat_button_state()
        self._status_label.configure(text=f"Bufferbloat error: {msg}")

    # --- Loop ---

    def close(self) -> None:
        """Hook de cierre: detiene el scheduler y destruye la ventana.

        Registrado como protocol ``WM_DELETE_WINDOW`` en ``run()`` y
        también invocable programáticamente desde tests / scripts que
        quieran cerrar limpio. EP §1.2: si ``stop`` levanta excepción,
        la captura para no impedir el ``destroy()`` (el scheduler está
        en un hilo daemon — su cancelación fallida no debe blockar el
        shutdown del proceso).
        """
        if self._report_scheduler is not None:
            try:
                self._report_scheduler.stop()
            except Exception:  # noqa: BLE001
                logger.exception("Falla deteniendo scheduler de reportes")
        if self._live_match_monitor is not None:
            try:
                self._live_match_monitor.stop()
            except Exception:  # noqa: BLE001
                logger.exception("Falla deteniendo live monitor")
        self._root.destroy()

    def run(self) -> None:
        # Fase 12b.3: arranca el scheduler de reportes si está inyectado
        # (composition_root solo lo pasa cuando settings.reports.enabled=True).
        # El scheduler abre un hilo daemon; no blocka el mainloop de tkinter.
        if self._report_scheduler is not None:
            try:
                self._report_scheduler.start()
                logger.info(
                    "Scheduler de reportes arrancado por MainWindow",
                    extra={"event": "report.scheduler_start"},
                )
            except Exception:  # noqa: BLE001 — EP §1.2: la UI arranca igual
                logger.exception("Falla arrancando scheduler de reportes (UI continúa)")

        if self._live_match_monitor is not None:
            try:
                self._live_match_monitor.start()
                self._live_toggle_button.configure(text="Stop Live Monitor")
                self._poll_live_status()
                logger.info(
                    "Live monitor arrancado por MainWindow",
                    extra={"event": "live_match.start"},
                )
            except Exception:  # noqa: BLE001 — EP §1.2: la UI arranca igual
                logger.exception("Falla arrancando live monitor (UI continúa)")

        # Hook de cierre: detener el scheduler (cancela timer daemon)
        # antes de destruir el root tkinter. Sin esto, el hilo daemon
        # podría intentar escribir tras el mainloop salir — stderr noise.
        self._root.protocol("WM_DELETE_WINDOW", self.close)
        self._root.mainloop()
