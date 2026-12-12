"""Sección UI de bufferbloat bajo carga controlada (R5).

Presenta la medición en tres niveles de lectura:
1. Resumen: grado experimental (con su color) y carga lograda (ookla).
2. Una tabla por destino con las tres fases (reposo/carga/recuperación);
   la fila bajo carga va resaltada y las columnas Δ muestran
   fase − reposo, que es la señal del bufferbloat.
3. Explicación: caveats del método y lectura (buffer local vs aguas
   arriba), sin repetir la carga ya mostrada en el resumen.

Los datos que pueblan cada nivel salen de helpers puros
(`_phase_rows`, `_load_lines`, `_visible_explanation`), testeables
sin abrir Tk.
"""

from __future__ import annotations

import logging
import tkinter as tk
from tkinter import ttk

from gnd.models.bufferbloat import BufferbloatResult, BufferbloatTargetResult
from gnd.ui.theme import (
    ACCENT,
    BG_ALT,
    BG_ELEV,
    BORDER,
    DANGER,
    FG,
    FG_DIM,
    FONT_UI,
    SUCCESS,
    WARNING,
)

logger = logging.getLogger(__name__)

_GRADE_COLORS = {
    "bajo": SUCCESS,
    "moderado": WARNING,
    "alto": DANGER,
    "sin_datos": FG_DIM,
}

_GRADE_LABELS = {
    "bajo": "BAJO",
    "moderado": "MODERADO",
    "alto": "ALTO",
    "sin_datos": "SIN DATOS",
}

_GRADE_DESCRIPTIONS = {
    "bajo": "la latencia apenas subió bajo carga",
    "moderado": "la latencia subió bajo carga",
    "alto": "la latencia subió mucho bajo carga",
    "sin_datos": "sin carga válida o sin datos suficientes",
}

_TARGET_TITLES = {
    "local": "Router local",
    "riot_international": "Riot internacional",
}

# Columnas de la tabla por destino: (key, heading, ancho, align).
_COLUMNS: tuple[tuple[str, str, int, str], ...] = (
    ("phase", "Fase", 115, "w"),
    ("avg", "Promedio", 105, "e"),
    ("p95", "p95", 75, "e"),
    ("max", "Máx.", 80, "e"),
    ("jitter", "Jitter", 80, "e"),
    ("loss", "Pérdida", 85, "e"),
    ("samples", "Muestras", 95, "e"),
    ("delta_avg", "Δ prom.", 95, "e"),
    ("delta_p95", "Δ p95", 90, "e"),
)

# Columnas que absorben el excedente de ancho (ventana más ancha que
# el mínimo): se reparte entre la primera y las dos de Δ.
_STRETCH_COLUMNS = ("phase", "delta_avg", "delta_p95")

_EMPTY_HINT = (
    "Todavía no hay una medición.\n\n"
    "Presioná 'Bufferbloat' para medir la latencia en reposo, bajo "
    "carga de red (ookla) y en recuperación. Toma ~1-2 minutos."
)

_RUNNING_HINT = (
    "Reposo → carga (ookla) → recuperación.\n\n"
    "Durante la carga el enlace va saturado: no corras otras "
    "mediciones en paralelo."
)


def _fmt_ms(value: float | None) -> str:
    return "--" if value is None else f"{value:.1f}"


def _fmt_signed_ms(value: float | None) -> str:
    return "--" if value is None else f"{value:+.1f}"


def _delta(current: float | None, base: float | None) -> float | None:
    if current is None or base is None:
        return None
    return current - base


def _target_title(target: BufferbloatTargetResult) -> str:
    """Título legible del destino: rol conocido o el provider crudo."""
    return _TARGET_TITLES.get(target.provider, target.provider)


def _phase_rows(target: BufferbloatTargetResult) -> list[tuple[str, ...]]:
    """Filas (una por fase) para la tabla del destino.

    Δ = fase − reposo: en reposo no aplica (`--`), en carga es la
    señal principal y en recuperación muestra cuánto quedó sin
    absorber. Ausente ≠ 0: sin dato en alguna fase el Δ es `--`.
    """
    rows: list[tuple[str, ...]] = []
    specs = (
        ("reposo", target.idle, None, None),
        ("carga", target.loaded, target.delta_avg_ms, target.delta_p95_ms),
        (
            "recuperación",
            target.recovery,
            target.recovery_delta_avg_ms,
            _delta(target.recovery.p95_ms, target.idle.p95_ms),
        ),
    )
    for label, stats, delta_avg, delta_p95 in specs:
        loss = (
            "--" if stats.packet_loss_pct is None else f"{stats.packet_loss_pct:.1f}%"
        )
        rows.append(
            (
                label,
                _fmt_ms(stats.avg_ms),
                _fmt_ms(stats.p95_ms),
                _fmt_ms(stats.max_ms),
                _fmt_ms(stats.jitter_ms),
                loss,
                f"{stats.received_samples}/{stats.requested_samples}",
                _fmt_signed_ms(delta_avg),
                _fmt_signed_ms(delta_p95),
            )
        )
    return rows


def _load_lines(result: BufferbloatResult) -> tuple[str, str]:
    """(bajada, subida) del panel resumen; ausente = `--`, nunca 0."""
    if result.load is not None:
        return (
            f"Bajada  {result.load.download_mbps:.1f} Mbps",
            f"Subida  {result.load.upload_mbps:.1f} Mbps",
        )
    if not result.load_available:
        return ("No disponible", "")
    return ("No se completó", "")


def _visible_explanation(result: BufferbloatResult) -> str:
    """Explicación sin la línea de carga: ya está en el panel resumen."""
    lines = [
        line
        for line in result.explanation
        if not line.startswith("Carga lograda (ookla):")
    ]
    return "\n".join(lines)


class BufferbloatSection(ttk.Frame):
    """Sección que renderiza la medición de bufferbloat.

    Estado esperado (`update_state`):
        "result": BufferbloatResult | None
        "is_running": bool
        "_error": str | None
    """

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent, padding=12)
        self._build_layout()
        self.update_state({})

    def _build_layout(self) -> None:
        header = ttk.Label(
            self,
            text="Bufferbloat",
            style="SectionHeader.TLabel",
        )
        header.pack(side="top", anchor="w", padx=8, pady=(8, 4))

        subtitle = ttk.Label(
            self,
            text=(
                "Cuánto sube la latencia cuando el enlace está saturado "
                "con carga sostenida (ookla)."
            ),
            foreground=FG_DIM,
            style="Subtitle.TLabel",
        )
        subtitle.pack(side="top", anchor="w", padx=8)

        ttk.Separator(self, orient="horizontal").pack(
            side="top", fill="x", padx=8, pady=(8, 6)
        )

        self._status_label = ttk.Label(
            self,
            text="",
            foreground=FG_DIM,
        )
        self._status_label.pack(side="top", anchor="w", padx=8)

        self._build_summary()
        self._show_summary(False)

        self._caption_label = ttk.Label(
            self,
            text="Valores en ms, salvo Pérdida (%). Δ = fase − reposo.",
            foreground=FG_DIM,
            style="Muted.TLabel",
        )

        self._targets_frame = ttk.Frame(self)
        self._targets_frame.pack(side="top", fill="both", expand=True, padx=8)

        self._build_explanation()

    def _build_summary(self) -> None:
        self._summary = tk.Frame(
            self,
            background=BG_ALT,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        # Izquierda: grado + descriptor en lenguaje llano.
        self._grade_label = tk.Label(
            self._summary,
            text="",
            background=BG_ALT,
            font=(FONT_UI, 16, "bold"),
        )
        self._grade_label.pack(side="left", padx=(14, 10), pady=(10, 2))
        self._grade_desc_label = tk.Label(
            self._summary,
            text="",
            background=BG_ALT,
            foreground=FG_DIM,
            font=(FONT_UI, 9),
        )
        self._grade_desc_label.pack(side="left", padx=(0, 12), pady=(10, 2))
        self._experimental_label = tk.Label(
            self._summary,
            text="experimental · provisorio",
            background=BG_ALT,
            foreground=FG_DIM,
            font=(FONT_UI, 8),
        )
        self._experimental_label.pack(side="left", padx=(0, 8), pady=(10, 2))

        # Derecha: carga lograda (ookla), dos renglones alineados.
        load_frame = tk.Frame(self._summary, background=BG_ALT)
        load_frame.pack(side="right", padx=(12, 14), pady=(6, 8))
        tk.Label(
            load_frame,
            text="CARGA LOGRADA (OOKLA)",
            background=BG_ALT,
            foreground=FG_DIM,
            font=(FONT_UI, 8, "bold"),
        ).pack(anchor="e")
        self._load_down_label = tk.Label(
            load_frame,
            text="",
            background=BG_ALT,
            foreground=FG,
            font=(FONT_UI, 10, "bold"),
        )
        self._load_down_label.pack(anchor="e")
        self._load_up_label = tk.Label(
            load_frame,
            text="",
            background=BG_ALT,
            foreground=FG,
            font=(FONT_UI, 10, "bold"),
        )
        self._load_up_label.pack(anchor="e")

    def _build_explanation(self) -> None:
        frame = ttk.Frame(self)
        frame.pack(side="top", fill="x", padx=8, pady=(4, 8))
        ttk.Label(
            frame,
            text="Lectura",
            style="SectionHeader.TLabel",
            font=(FONT_UI, 10, "bold"),
        ).pack(side="top", anchor="w", pady=(0, 4))
        self._explanation_text = tk.Text(
            frame,
            height=5,
            wrap="word",
            state="disabled",
            background=BG_ALT,
            foreground=FG,
            insertbackground=FG,
            selectbackground=ACCENT,
            selectforeground="#ffffff",
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            font=(FONT_UI, 10),
            padx=10,
            pady=8,
        )
        scrollbar = ttk.Scrollbar(
            frame, orient="vertical", command=self._explanation_text.yview
        )
        self._explanation_text.configure(yscrollcommand=scrollbar.set)
        self._explanation_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _show_summary(self, visible: bool) -> None:
        is_packed = self._summary.winfo_manager() == "pack"
        if visible and not is_packed:
            self._summary.pack(
                side="top", fill="x", padx=8, pady=(8, 4), before=self._targets_frame
            )
        elif not visible and is_packed:
            self._summary.pack_forget()

    def _show_caption(self, visible: bool) -> None:
        is_packed = self._caption_label.winfo_manager() == "pack"
        if visible and not is_packed:
            self._caption_label.pack(
                side="top",
                anchor="w",
                padx=8,
                pady=(4, 2),
                before=self._targets_frame,
            )
        elif not visible and is_packed:
            self._caption_label.pack_forget()

    def update_state(self, state: dict) -> None:
        if state.get("_error"):
            self._status_label.configure(
                text=f"Error: {state['_error']}", foreground=DANGER
            )
            self._show_summary(False)
            self._show_caption(False)
            self._clear_targets()
            self._set_explanation(
                "No se pudo completar la medición. Revisá que ookla "
                "esté disponible y que no haya otra medición en curso, "
                "y volvé a intentarlo."
            )
            return

        if state.get("is_running"):
            self._status_label.configure(
                text="Midiendo... (reposo → carga → recuperación)",
                foreground=FG_DIM,
            )
            self._show_summary(False)
            self._show_caption(False)
            self._clear_targets()
            self._set_explanation(_RUNNING_HINT)
            return

        result: BufferbloatResult | None = state.get("result")
        if result is None:
            self._status_label.configure(
                text="Sin resultados aún. Presioná 'Bufferbloat' para medir.",
                foreground=FG_DIM,
            )
            self._show_summary(False)
            self._show_caption(False)
            self._clear_targets()
            self._set_explanation(_EMPTY_HINT)
            return

        self._render_result(result)

    def _render_result(self, result: BufferbloatResult) -> None:
        self._status_label.configure(text="Medición completada", foreground=SUCCESS)
        color = _GRADE_COLORS.get(result.grade, FG_DIM)
        self._grade_label.configure(
            text=f"● {_GRADE_LABELS.get(result.grade, result.grade.upper())}",
            foreground=color,
        )
        self._grade_desc_label.configure(
            text=_GRADE_DESCRIPTIONS.get(result.grade, ""),
        )
        download_line, upload_line = _load_lines(result)
        load_color = FG if result.load is not None else WARNING
        self._load_down_label.configure(text=download_line, foreground=load_color)
        self._load_up_label.configure(text=upload_line, foreground=load_color)
        self._show_summary(True)
        self._set_explanation(_visible_explanation(result))
        self._render_targets(result)

    def _render_targets(self, result: BufferbloatResult) -> None:
        self._clear_targets()
        if not result.targets:
            self._show_caption(False)
            ttk.Label(
                self._targets_frame,
                text="Sin targets medidos.",
                foreground=FG_DIM,
            ).pack(side="top", anchor="w", padx=4, pady=(8, 4))
            return
        self._show_caption(True)
        for target in result.targets:
            self._build_target_block(target)

    def _build_target_block(self, target: BufferbloatTargetResult) -> None:
        header = ttk.Frame(self._targets_frame)
        header.pack(side="top", fill="x", pady=(10, 4))
        ttk.Label(
            header,
            text=_target_title(target),
            font=(FONT_UI, 11, "bold"),
        ).pack(side="left")
        ttk.Label(
            header,
            text=f"  {target.target_ip} · {target.provider}",
            foreground=FG_DIM,
            font=(FONT_UI, 9),
        ).pack(side="left")

        tree = ttk.Treeview(
            self._targets_frame,
            columns=[key for key, _, _, _ in _COLUMNS],
            show="headings",
            height=3,
        )
        for key, heading, width, anchor in _COLUMNS:
            tree.heading(key, text=heading, anchor=anchor)
            tree.column(
                key,
                width=width,
                anchor=anchor,
                stretch=(key in _STRETCH_COLUMNS),
            )
        tree.tag_configure("loaded", background=BG_ELEV)
        for row in _phase_rows(target):
            tags = ("loaded",) if row[0] == "carga" else ()
            tree.insert("", "end", values=row, tags=tags)
        tree.pack(side="top", fill="x")

    def _clear_targets(self) -> None:
        for child in self._targets_frame.winfo_children():
            child.destroy()

    def _set_explanation(self, text: str) -> None:
        self._explanation_text.configure(state="normal")
        self._explanation_text.delete("1.0", "end")
        self._explanation_text.insert("1.0", text)
        self._explanation_text.configure(state="disabled")
