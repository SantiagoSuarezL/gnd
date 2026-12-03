"""Sección "Partida" — cómo salió la ventana evaluada en vivo (Fase A).

Consume un ``LiveAssessment`` (Fase 16.1) y lo presenta con las métricas
reales que midió el propio cliente de LoL. Reglas de presentación:

- Un valor ausente se muestra ``--``: nunca se inventa latencia (EP §1.3).
- El veredicto no es un ``Recommendation``: no hay score y no se muestra.
  El único score de la app sigue siendo ``compute_network_score``.
- Cada número que justifica el veredicto está visible; ``reasons`` es la
  fuente de verdad de "por qué".
"""

from __future__ import annotations

import tkinter as tk
from datetime import datetime

from gnd.application.live_assessment import LiveAssessmentSnapshot
from gnd.models.live_assessment import LiveAssessment
from gnd.ui.sections import SectionFrame
from gnd.ui.theme import DANGER, FG_DIM, SUCCESS, WARNING

_VERDICT_LABELS = {
    "sin_datos": "SIN DATOS",
    "insuficiente": "DATOS INSUFICIENTES",
    "estable": "ESTABLE",
    "riesgo": "RIESGO",
    "no_ranked": "NO JUGAR RANKED",
}

_VERDICT_COLORS = {
    "sin_datos": FG_DIM,
    "insuficiente": FG_DIM,
    "estable": SUCCESS,
    "riesgo": WARNING,
    "no_ranked": DANGER,
}

_EMPTY_HINT = (
    " Sin evaluación todavía.\n\n"
    " Iniciá el monitor en vivo durante una partida y pulsá\n"
    ' "Evaluar partida". La ventana es abierta: suma todas las\n'
    " ventanas hasta que cortes (mínimo 120 s para un veredicto).\n"
    " Usa el RTT que mide el propio juego, no ICMP."
)


def _fmt(value: float | None, unit: str, decimals: int = 1) -> str:
    """Formatea una métrica opcional; ``None`` -> ``--`` (sin inventar)."""
    if value is None:
        return "--"
    return f"{value:.{decimals}f} {unit}".strip()


def _fmt_window(result: LiveAssessment) -> str:
    if result.started_at is None or result.ended_at is None:
        return "--"
    return f"{_fmt_time(result.started_at)} -> {_fmt_time(result.ended_at)}"


def _fmt_time(moment: datetime) -> str:
    return moment.strftime("%H:%M:%S")


def format_duration(seconds: float) -> str:
    """Duración legible: 45 s / 12 min 05 s / 1 h 02 min."""
    total = int(round(seconds))
    if total < 60:
        return f"{total} s"
    minutes, rest = divmod(total, 60)
    if minutes < 60:
        return f"{minutes} min {rest:02d} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min"


def _fmt_baseline(result: LiveAssessment) -> str:
    if result.baseline_avg_ms is not None:
        delta = result.avg_rtt_ms - result.baseline_avg_ms
        pct = (
            f"{delta / result.baseline_avg_ms:+.0%}"
            if result.baseline_avg_ms > 0
            else "--"
        )
        return (
            f"{result.baseline_avg_ms:.0f} ms "
            f"({result.baseline_sessions} sesiones previas, {pct})"
        )
    if result.baseline_sessions > 0:
        return (
            "sin historial suficiente "
            f"({result.baseline_sessions} sesiones; se usaron umbrales absolutos)"
        )
    return "sin sesiones previas (umbrales absolutos)"


def format_live_assessment(
    result: LiveAssessment, recent: LiveAssessment | None = None
) -> str:
    """Renderiza el assessment como texto plano para el panel.

    ``result`` cubre toda la partida observada (ventana abierta). ``recent``
    es el mismo cálculo sobre los últimos 120 s y se muestra aparte cuando
    la partida ya es más larga, para que una racha reciente sea visible.
    """
    coverage = (
        ""
        if result.expected_windows <= result.windows or result.coverage_ratio >= 0.95
        else f" · cobertura {result.coverage_ratio:.0%}"
    )
    title = _VERDICT_LABELS.get(result.verdict, result.verdict.upper())
    if recent is not None and recent.verdict != result.verdict:
        recent_label = _VERDICT_LABELS.get(recent.verdict, recent.verdict.upper())
        title = f"{title} (partida) · {recent_label} (últimos 120 s)"
    lines: list[str] = [
        f" {title}",
        f" {result.windows} ventanas · "
        f"{format_duration(result.duration_seconds)} evaluados{coverage}",
        "",
        f" Ventana observada:    {_fmt_window(result)}",
        "",
    ]

    if result.windows > 0:
        lines.extend(
            [
                f" RTT promedio:         {_fmt(result.avg_rtt_ms, 'ms')}",
                f" RTT máximo:           {_fmt(result.max_rtt_ms, 'ms')}",
                f" Jitter promedio:      {_fmt(result.avg_jitter_ms, 'ms')}",
                f" Pérdida de paquetes:  {_fmt(result.median_loss_pct, '%')}",
                f" Picos:                {result.windows_over_spike_threshold} "
                f"de {result.windows} ventanas",
            ]
        )
        lines.append(f" Baseline en vivo:     {_fmt_baseline(result)}")
        if recent is not None:
            lines.append(f" Últimos 120 s:        {_fmt_recent(recent)}")
    else:
        lines.append(" Métricas:             --  (no hubo ventanas usables)")

    lines.extend(["", " Por qué:"])
    lines.extend(f"  - {reason}" for reason in result.reasons)
    if recent is not None and recent.verdict != result.verdict:
        lines.append("")
        lines.append(" Por qué (últimos 120 s):")
        lines.extend(f"  - {reason}" for reason in recent.reasons[:3])
    return "\n".join(lines)


def _fmt_recent(recent: LiveAssessment) -> str:
    """Resumen de una línea de la ventana reciente."""
    label = _VERDICT_LABELS.get(recent.verdict, recent.verdict.upper())
    if recent.windows == 0:
        return label
    return (
        f"{label} · {_fmt(recent.avg_rtt_ms, 'ms')} "
        f"(máx {_fmt(recent.max_rtt_ms, 'ms')}) · {recent.windows} ventanas"
    )


class LiveResultSection(SectionFrame):
    """Pestaña "Partida": resumen de la última evaluación en vivo."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, "Partida en vivo")

    def update_state(self, state: object) -> None:
        snapshot = state.get("live_snapshot") if isinstance(state, dict) else None
        if not isinstance(snapshot, LiveAssessmentSnapshot):
            self._set_body_text(_EMPTY_HINT)
            return
        self._set_body_text(format_live_assessment(snapshot.overall, snapshot.recent))
        color = _VERDICT_COLORS.get(snapshot.verdict)
        if color is not None:
            self._body.tag_configure("live_verdict", foreground=color)
            self._body.tag_add("live_verdict", "1.0", "1.end")

    def show_error(self, message: str) -> None:
        """Fallo al evaluar: se muestra el motivo, no un veredicto inventado."""
        self._set_body_text(
            " ERROR\n\n"
            f" No se pudo evaluar la partida: {message}\n\n"
            " No se muestra veredicto para no inventar un resultado."
        )
        self._body.tag_configure("live_verdict", foreground=DANGER)
        self._body.tag_add("live_verdict", "1.0", "1.end")
