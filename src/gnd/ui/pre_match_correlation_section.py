"""Sección "Correlación" — diagnóstico pre-partida vs partida real (R2).

Consume un ``PreMatchCorrelationReport`` y lo presenta como texto plano
trazable. Reglas de presentación (mismo criterio que la pestaña "Partida"):

- Un valor ausente se muestra ``--``: nunca se inventa una medición.
- Es **report-only**: el panel lo dice explícito — no hay veredicto nuevo
  ni predicción; el score de la app sigue siendo el del diagnóstico.
- El botón solo dispara el refresco (lo ejecuta la ``MainWindow`` en un
  worker); esta sección no conoce puertos ni DB.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from gnd.models.pre_match_correlation import (
    CorrelationGroupStat,
    PreMatchCorrelationPair,
    PreMatchCorrelationReport,
)
from gnd.ui.theme import ACCENT, BG_ALT, BORDER, DANGER, FG, FONT_MONO

_EMPTY_HINT = (
    " Sin correlación todavía.\n\n"
    ' Pulsá "Actualizar correlación": GND cruza cada partida monitoreada\n'
    " en vivo con el último diagnóstico terminado en los minutos previos\n"
    " a que arranque. Es solo un reporte descriptivo (R2): no predice\n"
    " nada ni cambia veredictos, hasta validar con datos."
)

_VERDICT_LABELS = {
    "safe_to_play": "safe_to_play",
    "playable": "playable",
    "not_recommended_ranked": "not_recommended_ranked",
    "serious_issue": "serious_issue",
}


def _fmt(value: float | None, unit: str = "", decimals: int = 1) -> str:
    """Formatea una métrica opcional; ``None`` -> ``--`` (sin inventar)."""
    if value is None:
        return "--"
    return f"{value:.{decimals}f}{unit}"


def _fmt_group(group: CorrelationGroupStat) -> str:
    return (
        f"  - {group.label}: n={group.pairs} · "
        f"latency_max prom {_fmt(group.avg_live_latency_max_ms, ' ms')} · "
        f"spikes prom {group.avg_live_spikes:.1f} "
        f"({group.sessions_with_spikes} con spikes)"
    )


def _fmt_pair(pair: PreMatchCorrelationPair) -> str:
    session_ref = f"#{pair.session_id}" if pair.session_id is not None else "s/n"
    gap_min = pair.gap_seconds / 60.0
    if pair.has_international_traceroute:
        hop = (
            f"hop culpable {pair.culprit_hop_index}"
            if pair.culprit_hop_index is not None
            else "sin hop culpable"
        )
    else:
        hop = "sin traceroute intl"
    return (
        f"  - {pair.session_started_at:%Y-%m-%d %H:%M} · sesión {session_ref} · "
        f"diagnóstico {gap_min:.0f} min antes · score {pair.score} "
        f"{_VERDICT_LABELS.get(pair.verdict, pair.verdict)} · "
        f"intl {_fmt(pair.international_avg_ms, ' ms')} "
        f"(loss {_fmt(pair.international_loss_pct, '%')}, "
        f"jitter {_fmt(pair.international_jitter_ms, ' ms')}) · {hop} · "
        f"live: máx {_fmt(pair.live_latency_max_ms, ' ms')}, "
        f"{pair.live_spikes} spikes"
    )


def format_pre_match_correlation(report: PreMatchCorrelationReport) -> str:
    """Renderiza el reporte R2 como texto plano para el panel."""
    window = (
        f"{report.window_minutes:.0f}"
        if float(report.window_minutes).is_integer()
        else str(report.window_minutes)
    )
    lines: list[str] = [
        " CORRELACIÓN PRE-PARTIDA vs PARTIDA REAL (R2, report-only)",
        "",
        f" Cobertura: {report.paired_sessions} de {report.total_sessions} sesiones"
        f" con diagnóstico terminado en los {window} min previos"
        f" ({report.coverage_ratio:.0%};"
        f" {report.unpaired_sessions} sin diagnóstico previo)",
        " Sin veredicto nuevo ni predicción: esto describe, no concluye.",
        "",
    ]

    if report.total_sessions == 0:
        lines.append(" Sin sesiones en vivo persistidas todavía.")
        return "\n".join(lines)
    if not report.pairs:
        lines.append(
            f" Ninguna sesión tuvo un diagnóstico terminado en la ventana"
            f" de {window} min previa: no hay pares para correlacionar."
        )
        return "\n".join(lines)

    lines.append(" Correlaciones (Pearson descriptivo; -- = n < 3 o sin varianza):")
    for stat in report.correlations:
        value = f"{stat.value:+.2f}" if stat.value is not None else "--"
        lines.append(f"  - {stat.name}: {value} (n={stat.pairs})")

    lines.append("")
    lines.append(" Por veredicto del diagnóstico pre-partida:")
    lines.extend(_fmt_group(g) for g in report.verdict_groups)

    lines.append("")
    lines.append(" Por franja horaria de inicio de la partida:")
    lines.extend(_fmt_group(g) for g in report.hour_groups)

    lines.append("")
    lines.append(" Por hop culpable (traceroute al internacional):")
    lines.extend(_fmt_group(g) for g in report.culprit_groups)

    lines.append("")
    lines.append(" Pares (partida -> diagnóstico previo):")
    lines.extend(_fmt_pair(p) for p in report.pairs)
    return "\n".join(lines)


class PreMatchCorrelationSection(ttk.Frame):
    """Pestaña "Correlación": reporte R2 on-demand (patrón Charts/Live)."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        on_refresh: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master, padding=12)
        header = ttk.Frame(self)
        header.pack(side="top", fill="x", pady=(0, 4))
        ttk.Label(
            header,
            text="Correlación pre-partida vs partida (report-only)",
            style="SectionHeader.TLabel",
        ).pack(side="left")
        self._refresh_button = ttk.Button(
            header,
            text="Actualizar correlación",
            command=on_refresh,
            state="normal" if on_refresh is not None else "disabled",
            style="Accent.TButton",
        )
        self._refresh_button.pack(side="right")

        ttk.Separator(self, orient="horizontal").pack(side="top", fill="x", pady=(0, 6))

        body_frame = ttk.Frame(self)
        body_frame.pack(side="top", fill="both", expand=True)
        self._body = tk.Text(
            body_frame,
            height=18,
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
            font=(FONT_MONO, 10),
            padx=10,
            pady=8,
        )
        scrollbar = ttk.Scrollbar(
            body_frame, orient="vertical", command=self._body.yview
        )
        self._body.configure(yscrollcommand=scrollbar.set)
        self._body.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self._set_body_text(_EMPTY_HINT)

    def set_refresh_enabled(self, enabled: bool) -> None:
        self._refresh_button.configure(state="normal" if enabled else "disabled")

    def update_state(self, state: object) -> None:
        report = state.get("pre_match_correlation") if isinstance(state, dict) else None
        if not isinstance(report, PreMatchCorrelationReport):
            self._set_body_text(_EMPTY_HINT)
            return
        self._set_body_text(format_pre_match_correlation(report))

    def show_loading(self) -> None:
        self._set_body_text(
            " Calculando correlación…\n\n"
            " Leyendo las sesiones en vivo y los diagnósticos previos."
        )

    def show_error(self, message: str) -> None:
        """Fallo al correlacionar: se muestra el motivo, no datos inventados."""
        self._set_body_text(
            " ERROR\n\n"
            f" No se pudo calcular la correlación: {message}\n\n"
            " No se muestran pares viejos como si fueran actuales."
        )
        self._body.tag_configure("correlation_error", foreground=DANGER)
        self._body.tag_add("correlation_error", "1.0", "1.end")

    def _set_body_text(self, text: str) -> None:
        self._body.configure(state="normal")
        self._body.delete("1.0", "end")
        self._body.insert("1.0", text)
        self._body.configure(state="disabled")
