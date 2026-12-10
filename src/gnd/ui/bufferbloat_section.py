"""Sección UI de bufferbloat bajo carga controlada (R5).

Presenta las tres fases (reposo/carga/recuperación) por target, el
delta carga-reposo y el grado experimental provisorio. El formateo
del resultado es una función pura (`format_bufferbloat_result`) en
la línea de `_format_burst_stats` (R4): testeable sin abrir Tk.
"""

from __future__ import annotations

import logging
import tkinter as tk
from tkinter import ttk

from gnd.models.bufferbloat import (
    BufferbloatPhaseStats,
    BufferbloatResult,
)
from gnd.ui.theme import DANGER, FG_DIM, SUCCESS, WARNING

logger = logging.getLogger(__name__)

_GRADE_COLORS = {
    "bajo": SUCCESS,
    "moderado": WARNING,
    "alto": DANGER,
    "sin_datos": FG_DIM,
}


def _fmt_ms(value: float | None) -> str:
    return "--" if value is None else f"{value:.1f}"


def _fmt_signed_ms(value: float | None) -> str:
    return "--" if value is None else f"{value:+.1f}"


def _phase_line(label: str, stats: BufferbloatPhaseStats) -> str:
    loss = "--" if stats.packet_loss_pct is None else f"{stats.packet_loss_pct:.1f}%"
    return (
        f"  {label:<9} avg={_fmt_ms(stats.avg_ms)} ms  "
        f"p95={_fmt_ms(stats.p95_ms)}  max={_fmt_ms(stats.max_ms)}  "
        f"jitter={_fmt_ms(stats.jitter_ms)}  loss={loss}  "
        f"n={stats.received_samples}/{stats.requested_samples}"
    )


def format_bufferbloat_result(result: BufferbloatResult) -> str:
    """Render textual del resultado (función pura, sin IO)."""
    lines = [
        f"Grado (experimental, provisorio): {result.grade.upper()}",
        "",
    ]
    if result.load is not None:
        lines.append(
            f"Carga (ookla): {result.load.download_mbps:.1f} Mbps bajada, "
            f"{result.load.upload_mbps:.1f} Mbps subida"
        )
    elif not result.load_available:
        lines.append("Carga: no disponible (ookla-speedtest no está en PATH)")
    else:
        lines.append("Carga: falló o no se completó (ver explicación)")
    lines.append("")

    if not result.targets:
        lines.append("Sin targets medidos.")
    for target in result.targets:
        lines.append(f"{target.provider} ({target.target_ip})")
        lines.append(_phase_line("reposo", target.idle))
        lines.append(_phase_line("carga", target.loaded))
        lines.append(_phase_line("recuperación", target.recovery))
        lines.append(
            f"  delta carga-reposo: avg={_fmt_signed_ms(target.delta_avg_ms)} ms  "
            f"p95={_fmt_signed_ms(target.delta_p95_ms)} ms"
        )
        lines.append("")

    lines.extend(result.explanation)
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

        self._status_label = ttk.Label(
            self,
            text="Sin resultados aún. Presiona 'Bufferbloat'.",
            foreground=FG_DIM,
        )
        self._status_label.pack(side="top", anchor="w", padx=8)

        self._grade_label = ttk.Label(
            self,
            text="",
            font=("Segoe UI", 14, "bold"),
        )
        self._grade_label.pack(side="top", anchor="w", padx=8, pady=(8, 4))

        self._text = tk.Text(
            self,
            wrap="word",
            state="disabled",
            font=("Consolas", 10),
            borderwidth=0,
        )
        self._text.pack(side="top", fill="both", expand=True, padx=8, pady=(4, 8))

    def update_state(self, state: dict) -> None:
        if state.get("_error"):
            self._status_label.configure(
                text=f"Error: {state['_error']}", foreground=DANGER
            )
            self._grade_label.configure(text="")
            self._set_text("")
            return

        if state.get("is_running"):
            self._status_label.configure(text="Midiendo...", foreground=FG_DIM)
            self._grade_label.configure(text="Midiendo...", foreground=WARNING)
            self._set_text(
                "Reposo -> carga (ookla) -> recuperación.\n"
                "Con 10 muestras por fase y el ping nativo de Windows "
                "(~1 s entre muestras) esto tarda ~1-2 minutos."
            )
            return

        result: BufferbloatResult | None = state.get("result")
        if result is None:
            self._status_label.configure(
                text="Sin resultados aún. Presiona 'Bufferbloat'.",
                foreground=FG_DIM,
            )
            self._grade_label.configure(text="")
            self._set_text("")
            return

        self._status_label.configure(text="Medición completada", foreground=SUCCESS)
        self._grade_label.configure(
            text=result.grade.upper(),
            foreground=_GRADE_COLORS.get(result.grade, FG_DIM),
        )
        self._set_text(format_bufferbloat_result(result))

    def _set_text(self, text: str) -> None:
        self._text.configure(state="normal")
        self._text.delete("1.0", "end")
        self._text.insert("1.0", text)
        self._text.configure(state="disabled")
