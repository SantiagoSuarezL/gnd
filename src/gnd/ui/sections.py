"""Section widgets para la MainWindow — una subclase por seccion del PRD.

PRD §7: UI oscura con secciones: Current Status (fusiona la antigua
Recommendations: veredicto + explicación + anomalías consolidadas),
Network Tests, Route Analysis, Historical Comparison.

Cada seccion es un ttk.Frame autónomo que expone `update_state(state)`
donde `state` es un dict estructurado que el controller le pasa via la
MainWindow. Las secciones NO conocen el caso de uso ni los adaptadores —
solo consumen los modelos de dominio (DiagnosticRun, ProbeResult, etc.).

Regla fija (2026-07-25): toda anomalia REAL (packet loss, jitter alto,
hop degradado) debe ser VISIBLE en la UI. Current Status consolida
`_format_probe_anomalies` y los hops culpables de los traceroutes del
run (`_format_traceroute_anomalies`) para garantizarlo deterministicamente.
"""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import ttk
from typing import Any

from gnd.models.burst_latency import BurstLatencyStats, BurstPercentileBaseline
from gnd.models.historical_baseline import TimeSlotBaseline
from gnd.models.probe_result import ProbeOutcomeKind, ProbeResult
from gnd.models.recommendation import Recommendation, format_responsible_component
from gnd.models.traceroute import TracerouteResult
from gnd.ui.theme import ACCENT, BG_ALT, BORDER, FG, FONT_MONO, VERDICT_COLORS

# ---------------------------------------------------------------------------
# Helpers de formateo
# ---------------------------------------------------------------------------


_VERDICT_COLORS = dict(VERDICT_COLORS)


_VERDICT_LABELS = {
    "safe_to_play": "● Seguro para ranked",
    "playable": "● Jugable con precaución",
    "not_recommended_ranked": "● No recomendado para ranked",
    "serious_issue": "● Problema serio de conexión",
}


_OUTCOME_LABELS = {
    ProbeOutcomeKind.SUCCESS: "OK",
    ProbeOutcomeKind.FILTERED: "filtrado (ICMP bloqueado)",
    ProbeOutcomeKind.UNREACHABLE: "inalcanzable",
    ProbeOutcomeKind.TIMEOUT: "timeout",
}


def _fmt_ms(v: float | None) -> str:
    return f"{v:.1f} ms" if v is not None else "N/A"


def _fmt_responsible(rec: Recommendation) -> str:
    """Etiqueta honesta del componente responsable.

    Delega en el helper compartido R1: ``unknown`` es el default del
    motor cuando ninguna regla matcheó — mostrarlo crudo se lee como
    bug de la app.
    """
    return format_responsible_component(rec.responsible_component, rec.verdict)


def _format_probe_anomalies(probes: list[ProbeResult]) -> str:
    """Resumen determinista de anomalias en probes (regla fija 2026-07-25).

    Lista todos los probes con packet_loss > 0 o jitter > warning,
    sin importar el provider ni el n. Nunca devuelve cadena vacia.
    """
    lines: list[str] = []
    loss_probes = [
        p for p in probes if p.stats is not None and p.stats.packet_loss_pct > 0.0
    ]
    if loss_probes:
        lines.append(" probes con perdida de paquetes:")
        for p in loss_probes:
            lines.append(
                f"   {p.provider:18s} loss={p.stats.packet_loss_pct:5.1f}%"
                f"  jitter={p.stats.jitter_ms:5.1f}ms"
            )
    jitter_probes = [
        p for p in probes if p.stats is not None and p.stats.jitter_ms > 20.0
    ]
    if jitter_probes:
        lines.append(" probes con jitter alto (>20ms):")
        for p in jitter_probes:
            lines.append(f"   {p.provider:18s} jitter={p.stats.jitter_ms:5.1f}ms")
    if not lines:
        return " sin anomalias en probes."
    return "\n".join(lines)


def _format_traceroute_anomalies(traceroutes: list[TracerouteResult]) -> list[str]:
    """Lineas del hop culpable de cada traceroute del run (si lo hay).

    Reemplaza la rama ``hop_stats`` de la antigua Recommendations, que
    nunca recibia datos de ``_apply_run``: el hop culpable real ya viene
    en ``TracerouteResult.culprit_hop_index`` de la corrida.
    """
    lines: list[str] = []
    for tr in traceroutes or []:
        idx = tr.culprit_hop_index
        if idx is None or not (0 <= idx < len(tr.hops)):
            continue
        hop = tr.hops[idx]
        rtt = f"{hop.rtt_ms:.1f}ms" if hop.rtt_ms is not None else "sin RTT"
        jump = ""
        if hop.rtt_ms is not None:
            prev = next(
                (
                    h
                    for h in reversed(tr.hops[:idx])
                    if h.responded and h.rtt_ms is not None
                ),
                None,
            )
            if prev is not None and prev.rtt_ms is not None:
                jump = (
                    f", salto {hop.rtt_ms - prev.rtt_ms:+.1f}ms"
                    f" vs hop #{prev.hop_number}"
                )
        lines.append(
            f" {tr.target_provider}: hop culpable #{hop.hop_number}"
            f" (RTT {rtt}{jump})"
        )
    return lines


# ---------------------------------------------------------------------------
# Secciones (todas ttk.Frame)
# ---------------------------------------------------------------------------


class SectionFrame(ttk.Frame):
    """Clase base: un frame con titulo y un Text/Label interno.

    Uso: subclass y override `update_state(state)`. El layout basico
    es un header con nombre + scrollable text body.
    """

    def __init__(self, master: tk.Misc, title: str) -> None:
        super().__init__(master, padding=12)
        self._title = title
        self._build()

    def _build(self) -> None:
        header = ttk.Frame(self)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        ttk.Label(header, text=self._title, style="SectionHeader.TLabel").pack(
            side="left"
        )

        ttk.Separator(self, orient="horizontal").grid(
            row=1, column=0, sticky="ew", pady=(0, 6)
        )

        body_frame = ttk.Frame(self)
        body_frame.grid(row=2, column=0, sticky="nsew", pady=(0, 0))
        self.rowconfigure(2, weight=1)
        self.columnconfigure(0, weight=1)
        body_frame.columnconfigure(0, weight=1)
        body_frame.rowconfigure(0, weight=1)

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
        self._body.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

    def _set_body_text(self, text: str) -> None:
        self._body.configure(state="normal")
        self._body.delete("1.0", "end")
        self._body.insert("1.0", text)
        self._body.configure(state="disabled")

    def _color_first_line(self, verdict: str) -> None:
        """Colorea la primera línea (veredicto) según severidad."""
        color = _VERDICT_COLORS.get(verdict)
        if color is None:
            return
        self._body.tag_configure(
            "verdict", foreground=color, font=(FONT_MONO, 10, "bold")
        )
        self._body.tag_add("verdict", "1.0", "1.end")

    def update_state(self, state: Any) -> None:
        raise NotImplementedError


class CurrentStatusSection(SectionFrame):
    """Seccion 1: veredicto + score + responsible + anomalias consolidadas.

    Fusiona la antigua Recommendations (2026-12-11): ambas renderizaban
    el mismo ``Recommendation``; esta seccion absorbe su bloque de
    anomalias de probes y el hop culpable de los traceroutes del run.

    State esperado: dict con 'recommendation' (Recommendation) y
    opcionalmente 'started_at', 'finished_at', 'probes' y 'traceroutes'.
    """

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, "Estado actual")

    def update_state(self, state: Any) -> None:
        rec = state.get("recommendation") if state else None
        if rec is None:
            self._set_body_text(" Ejecute un diagnóstico para ver el estado.")
            return
        lines: list[str] = []
        lines.append(
            _VERDICT_LABELS.get(rec.verdict, f"● {rec.verdict}")
            + f"   (score: {rec.score}/100)"
        )
        if rec.headline and rec.headline.strip():
            lines.append(f" {rec.headline.strip()}")
        lines.append("")
        if "started_at" in state and "finished_at" in state:
            started = state["started_at"]
            finished = state["finished_at"]
            if isinstance(started, datetime) and isinstance(finished, datetime):
                dur = (finished - started).total_seconds()
                lines.append(
                    f" Corrida: {started.strftime('%H:%M:%S')} "
                    f"-> {finished.strftime('%H:%M:%S')} ({dur:.1f}s)"
                )
                lines.append("")
        lines.append(f" Componente responsable: {_fmt_responsible(rec)}")
        lines.append("")
        lines.append(" Explicación:")
        for line in rec.explanation:
            lines.append(f"  - {line}")
        probes = state.get("probes")
        if probes:
            lines.append("")
            lines.append(" Anomalías detectadas (probes):")
            lines.append(_format_probe_anomalies(probes))
        route_anomalies = _format_traceroute_anomalies(state.get("traceroutes") or [])
        if route_anomalies:
            lines.append("")
            lines.append(" Anomalías detectadas (rutas):")
            lines.extend(route_anomalies)
        self._set_body_text("\n".join(lines))
        self._color_first_line(rec.verdict)


class NetworkTestsSection(SectionFrame):
    """Seccion 2: tabla de probes (latencia, loss, jitter) + anomalias.

    State esperado: dict con 'probes' (list[ProbeResult]).
    """

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, "Network Tests")

    def update_state(self, state: Any) -> None:
        if not state or "probes" not in state:
            self._set_body_text(" Sin datos de probes.")
            return
        probes: list[ProbeResult] = state["probes"]
        if not probes:
            self._set_body_text(" No se ejecutaron probes.")
            return
        lines: list[str] = []
        header = (
            f" {'provider':18s} {'target':30s} {'estado':10s} "
            f"{'avg':>10s} {'min':>10s} {'max':>10s} "
            f"{'jitter':>10s} {'loss':>8s}"
        )
        lines.append(header)
        lines.append(" " + "-" * (len(header) - 1))
        for p in probes:
            if p.outcome == ProbeOutcomeKind.SUCCESS and p.stats is not None:
                avg = _fmt_ms(p.stats.avg_ms)
                mn = _fmt_ms(p.stats.min_ms)
                mx = _fmt_ms(p.stats.max_ms)
                jit = f"{p.stats.jitter_ms:.1f} ms"
                loss = f"{p.stats.packet_loss_pct:.1f}%"
                state_str = "OK"
            else:
                avg = mn = mx = jit = "N/A"
                loss = "-"
                state_str = _OUTCOME_LABELS.get(p.outcome, p.outcome.name)
            lines.append(
                f" {p.provider:18s} {p.target_name[:30]:30s} "
                f"{state_str:10s} {avg:>10s} {mn:>10s} {mx:>10s} "
                f"{jit:>10s} {loss:>8s}"
            )
        lines.append("")
        lines.append(" Anomalías (regla fija: nunca omitir):")
        lines.append(_format_probe_anomalies(probes))
        self._set_body_text("\n".join(lines))


class RouteAnalysisSection(SectionFrame):
    """Seccion 3: traceroutes + hop culpable + anomalias por hop.

    State esperado: dict con 'traceroutes' (list[TracerouteResult]).
    """

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, "Route Analysis")

    def update_state(self, state: Any) -> None:
        if not state or "traceroutes" not in state or not state["traceroutes"]:
            self._set_body_text(" Sin traceroutes en esta corrida.")
            return
        trs: list[TracerouteResult] = state["traceroutes"]
        lines: list[str] = []
        for tr in trs:
            lines.append(
                f" Traceroute -> {tr.target_provider} "
                f"(culprit hop: "
                f"{tr.culprit_hop_index + 1 if tr.culprit_hop_index is not None else 'N/A'})"  # noqa: E501
            )
            lines.append(f" {'hop':>4s}  {'ip':15s}  {'rtt':>10s}  estado")
            for h in tr.hops:
                ip = h.ip or "?"
                rtt = f"{h.rtt_ms:.1f} ms" if h.rtt_ms is not None else "*"
                status = "respondio" if h.responded else "sin respuesta"
                lines.append(f" {h.hop_number:4d}  {ip:15s}  {rtt:>10s}  {status}")
            lines.append("")
        self._set_body_text("\n".join(lines))


def _format_time_slot_baselines(
    slots: dict[str, TimeSlotBaseline],
) -> list[str]:
    """Lineas R3: global vs franja del run (report-only).

    La franja solo muestra su promedio si cumple los mínimos del VO
    (``uses_time_slot``); si no, ``--`` y fuente ``global (fallback)`` —
    nunca un promedio con n/días insuficientes presentado como señal.
    Sin slots devuelve ``[]`` (la sección queda como antes de R3).
    """
    if not slots:
        return []
    sample = next(iter(slots.values()))
    lines = [
        "",
        f" Baseline por franja ({sample.bucket_label};"
        " report-only, no afecta score/motor):",
        f"  Minimos: n>={sample.min_samples} y dias>={sample.min_days};"
        " debajo de eso, fuente = global.",
        f"  {'provider':18s} {'global':>10s} {'franja':>10s}"
        f" {'n':>6s} {'dias':>5s}  fuente",
        "  " + "-" * 58,
    ]
    for provider in sorted(slots):
        slot = slots[provider]
        franja = f"{slot.slot_baseline.avg_ms:.1f}ms" if slot.uses_time_slot else "--"
        fuente = "franja" if slot.uses_time_slot else "global (fallback)"
        lines.append(
            f"  {provider:18s} {slot.global_baseline.avg_ms:8.1f}ms"
            f" {franja:>10s} {slot.slot_baseline.sample_count:6d}"
            f" {slot.distinct_days:5d}  {fuente}"
        )
    return lines


def _format_burst_stats(
    stats: BurstLatencyStats | None,
    baseline: BurstPercentileBaseline | None,
) -> list[str]:
    """Lineas R4: burst de la corrida actual vs baseline de percentiles.

    Report-only (no afecta score/motor). Sin stats devuelve ``[]``
    (la sección queda como antes de R4). El baseline histórico es el
    p95 de `max_ms` por corrida burst previa: referencia del máximo
    actual, no del p95 actual — la DB no persiste RTTs individuales.
    """
    if stats is None:
        return []
    p95 = f"{stats.p95_ms:.1f}ms" if stats.p95_ms is not None else "--"
    mx = f"{stats.max_ms:.1f}ms" if stats.max_ms is not None else "--"
    avg = f"{stats.avg_ms:.1f}ms" if stats.avg_ms is not None else "--"
    lines = [
        "",
        " Burst internacional (report-only, no afecta score/motor):",
        f"  p95={p95}  max={mx}  avg={avg}"
        f"  n={stats.received_samples}/{stats.requested_count} ({stats.family})",
    ]
    if baseline is not None and baseline.uses_baseline:
        assert baseline.p95_of_max_ms is not None  # garantizado por uses_baseline
        lines.append(
            "  ref. historica de maximos (p95 de max_ms por corrida burst):"
            f" {baseline.p95_of_max_ms:.1f}ms"
            f" (n_corridas={baseline.sample_count})"
        )
    elif baseline is not None:
        lines.append(
            "  ref. historica de maximos: --"
            f" (corridas burst n={baseline.sample_count}"
            f" < min={baseline.min_runs};"
            f" samples/corrida>={baseline.min_samples_per_run})"
        )
    else:
        lines.append("  ref. historica de maximos: -- (sin DB en esta corrida)")
    return lines


class HistoricalComparisonSection(SectionFrame):
    """Seccion 4: comparacion contra baseline historico.

    State esperado: dict con 'baselines' (dict[str, HistoricalBaseline])
    y opcionalmente 'probes' para mostrar actual vs baseline y
    'time_slot_baselines' (R3, dict[str, TimeSlotBaseline]).
    """

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, "Historical Comparison")

    def update_state(self, state: Any) -> None:
        if not state or "baselines" not in state:
            self._set_body_text(
                " Sin baseline histórico. Ejecute varias corridas"
                " para acumular datos."
            )
            return
        baselines: dict[str, Any] = state["baselines"]
        if not baselines:
            self._set_body_text(
                " Sin historico suficiente (se acumula con cada corrida)."
            )
            return
        lines: list[str] = []
        lines.append(f" {'provider':18s} {'avg':>10s} {'stddev':>10s} {'n':>6s}")
        lines.append(" " + "-" * 50)
        for provider in sorted(baselines.keys()):
            b = baselines[provider]
            lines.append(
                f" {provider:18s} {b.avg_ms:8.1f}ms"
                f" {b.stddev_ms:8.1f}ms {b.sample_count:6d}"
            )
        lines.extend(
            _format_time_slot_baselines(state.get("time_slot_baselines") or {})
        )
        lines.extend(
            _format_burst_stats(
                state.get("burst_stats"),
                state.get("burst_baseline"),
            )
        )
        actual_probes = state.get("probes")
        if actual_probes:
            lines.append("")
            lines.append(" Actual vs baseline (anomalia si > avg + 2*stddev):")
            for p in actual_probes:
                if p.stats is None:
                    continue
                b = baselines.get(p.provider)
                if b is None or b.sample_count == 0:
                    continue
                threshold = b.avg_ms + 2.0 * b.stddev_ms
                flag = " (anómalo)" if p.stats.avg_ms > threshold else ""
                lines.append(
                    f"  {p.provider:18s} actual={p.stats.avg_ms:6.1f}ms "
                    f"baseline={b.avg_ms:6.1f}ms{flag}"
                )
        self._set_body_text("\n".join(lines))
