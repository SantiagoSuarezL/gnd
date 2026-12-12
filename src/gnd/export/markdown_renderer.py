"""Render de un DiagnosticRun a Markdown (Fase 12b.1).

PRD §7 nice-to-have + IMPLEMENTATION_PLAN.md 12b.1: el usuario puede exportar
la corrida mas reciente a un ``.md`` autoexplicativo para analizarla sin GND
(por ejemplo, enviandosela a otra persona). Sin dependencias externas nuevas
(stdlib ``datetime``; sin ``reportlab`` / ``weasyprint``).

Decision de diseno: funcion pura libre ``render_run_to_markdown(run, ...)``.
El input principal (``DiagnosticRun``) es inmutable (Protocolo 5); el
contexto historico del run (baselines, franja, burst, desglose de score)
viaja como parametros opcionales keyword-only que el caller captura de los
caches del caso de uso en el momento del run — el renderer no consulta DB
ni red. Sin contexto (reportes periodicos sobre runs viejos reconstruidos),
las secciones historicas simplemente se omiten (Regla 11.2: omitir > null).

Privacidad por diseno (redisenio 2026-12-11): el reporte esta pensado para
compartir, asi que omite todo identificador sensible que no aporta al
analisis — IPs y hostnames de probes/traceroutes/DNS, SSID y nombre de la
interfaz, IP/puerto del servidor de partida. Lo que queda es lo interpretable
sin GND: veredicto y score auditables, latencias/loss/jitter por provider,
comparacion contra el historico propio, forma de la ruta (RTT por hop y
salto culprit, sin direcciones) y contexto de medicion no identificatorio.

Reglas transversales respetadas:
  - Protocolo 1 (separacion models/domain): este modulo solo importa de
    ``models/`` — no toca psutil/sqlite3/subprocess.
  - Regla 11.3 (eventos estructurados): el renderer NO loguea; el caller
    (UI) emite export.start/finish/error.
  - Protocolo 4 (explicacion obligatoria): siempre imprime la explanation
    del motor (nunca vacia por invariante del modelo).
"""

from __future__ import annotations

from gnd.models.burst_latency import BurstLatencyStats, BurstPercentileBaseline
from gnd.models.diagnostic_run import DiagnosticRun
from gnd.models.dns_measurement import DnsOutcome
from gnd.models.historical_baseline import HistoricalBaseline, TimeSlotBaseline
from gnd.models.network_interface import InterfaceType
from gnd.models.network_score import NetworkScoreBreakdown
from gnd.models.probe_result import ProbeOutcomeKind
from gnd.models.recommendation import format_responsible_component
from gnd.models.traceroute import TracerouteResult

__all__ = ["render_run_to_markdown"]


_VERDICT_LABELS = {
    "safe_to_play": "Seguro para ranked",
    "playable": "Jugable con precaución",
    "not_recommended_ranked": "No recomendado para ranked",
    "serious_issue": "Problema serio de conexión",
}

_COMPONENT_LABELS = {
    "riot_latency": "Latencia a Riot vs baseline",
    "packet_loss": "Packet loss (peor provider)",
    "jitter": "Jitter (peor provider)",
    "internet_health": "Salud de Internet (DNS públicos)",
    "local_stability": "Estabilidad local (gateway)",
}

_PRECISION_LABELS = {
    "exact_ip": "exacta (informada por el cliente del juego)",
    "proxy_login": "por escaneo de conexiones (precisión limitada)",
}


# ── Helpers de formateo (puros, sin estado) ─────────────────────────────


def _fmt_ms(v: float | None) -> str:
    return f"{v:.1f} ms" if v is not None else "—"


def _fmt_pct(v: float) -> str:
    return f"{v:.1f}%"


def _fmt_outcome(o: ProbeOutcomeKind) -> str:
    return {
        ProbeOutcomeKind.SUCCESS: "OK",
        ProbeOutcomeKind.FILTERED: "filtrado (ICMP bloqueado)",
        ProbeOutcomeKind.UNREACHABLE: "inalcanzable",
        ProbeOutcomeKind.TIMEOUT: "timeout",
    }.get(o, o.name)


def _verdict_label(verdict: str) -> str:
    return _VERDICT_LABELS.get(verdict, verdict)


def _fmt_duration_ms(ms: float) -> str:
    if ms < 1000.0:
        return f"{ms:.0f} ms"
    return f"{ms / 1000.0:.2f} s"


def _fmt_dt(dt) -> str:  # type: ignore[no-untyped-def]
    # ISO 8601 sin microsegundos — tight, ordenable lexicograficamente.
    return dt.replace(microsecond=0).isoformat()


def _md_escape(s: str | None) -> str:
    """Escapa pipe y backticks en campos libres para que no rompan tablas."""
    if s is None:
        return ""
    return s.replace("\\", "\\\\").replace("|", "\\|").replace("`", "\\`")


def _culprit_jump(
    tr: TracerouteResult,
) -> tuple[TracerouteResult, object, float | None] | None:  # noqa: E501
    """(traceroute, hop culpable, salto vs hop anterior que respondió)."""
    idx = tr.culprit_hop_index
    if idx is None or not (0 <= idx < len(tr.hops)):
        return None
    hop = tr.hops[idx]
    jump: float | None = None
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
            jump = hop.rtt_ms - prev.rtt_ms
    return (tr, hop, jump)


# ── Seccion: header + alcance ───────────────────────────────────────────


def _render_header(run: DiagnosticRun) -> list[str]:
    duration_ms = (run.finished_at - run.started_at).total_seconds() * 1000.0
    return [
        "# GND — Reporte de diagnóstico de red",
        "",
        f"- **Run ID:** `{run.run_id}`",
        f"- **Inicio:** {_fmt_dt(run.started_at)}",
        f"- **Fin:** {_fmt_dt(run.finished_at)}",
        f"- **Duración:** {_fmt_duration_ms(duration_ms)}",
        "",
        "> **Alcance:** una sola corrida de diagnóstico de red. Este reporte "
        "no incluye partida en vivo, comparación WARP, speed test ni "
        "bufferbloat: cada una de esas pruebas necesita su propio contexto "
        "para interpretarla y no se mezcla acá.",
        "",
    ]


# ── Seccion: resumen ejecutivo (TL;DR) ──────────────────────────────────


def _render_summary(run: DiagnosticRun) -> list[str]:
    rec = run.recommendation
    lines = [
        "## Resumen",
        "",
        f"- **Veredicto:** {_verdict_label(rec.verdict)} " f"(score {rec.score}/100)",
    ]
    headline = rec.headline.strip() if rec.headline else ""
    if headline:
        lines.append(f"- **En una línea:** {headline}")
    lines.append(
        "- **Componente responsable:** "
        f"{format_responsible_component(rec.responsible_component, rec.verdict)}"
    )
    ags = run.active_game_server
    if ags is not None:
        precision = _PRECISION_LABELS.get(ags.precision_tier, ags.precision_tier)
        region = f", región {ags.region_tag}" if ags.region_tag else ""
        lines.append(
            f"- **Servidor de partida real:** detectado "
            f"(precisión {precision}{region})"
        )
    else:
        lines.append(
            "- **Servidor de partida real:** no detectado — la salud de Riot "
            "se estimó con el proxy internacional, no con la IP exacta "
            "del servidor de la partida"
        )

    measured = [p for p in run.probes if p.stats is not None]
    evidence: list[str] = []
    if measured:
        worst_loss = max(measured, key=lambda p: p.stats.packet_loss_pct)  # type: ignore[union-attr]
        if worst_loss.stats is not None and worst_loss.stats.packet_loss_pct > 0:
            evidence.append(
                f"peor packet loss: {_md_escape(worst_loss.provider)} "
                f"({_md_escape(worst_loss.family)}) "
                f"{_fmt_pct(worst_loss.stats.packet_loss_pct)}"
            )
        worst_jitter = max(measured, key=lambda p: p.stats.jitter_ms)  # type: ignore[union-attr]
        if worst_jitter.stats is not None and worst_jitter.stats.jitter_ms > 20.0:
            evidence.append(
                f"peor jitter: {_md_escape(worst_jitter.provider)} "
                f"({_md_escape(worst_jitter.family)}) "
                f"{_fmt_ms(worst_jitter.stats.jitter_ms)}"
            )
    for tr in run.traceroutes:
        culprit = _culprit_jump(tr)
        if culprit is not None:
            _, hop, jump = culprit
            jump_txt = f", salto {jump:+.1f} ms" if jump is not None else ""
            evidence.append(
                f"ruta a {_md_escape(tr.target_provider)}: hop culpable "
                f"#{hop.hop_number} (RTT {_fmt_ms(hop.rtt_ms)}{jump_txt})"
            )
    if evidence:
        lines.append("- **Evidencia principal:** " + "; ".join(evidence) + ".")
    elif measured:
        lines.append(
            "- **Evidencia principal:** sin packet loss ni jitter alto "
            "en los probes medidos."
        )
    lines.append("")
    return lines


# ── Seccion: veredicto + explanation ────────────────────────────────────


def _render_recommendation(run: DiagnosticRun) -> list[str]:
    # Solo la explicacion numerada: veredicto/score/resumen/responsable ya
    # estan en el Resumen ejecutivo (duplicarlos aca era ruido, feedback
    # de export 2026-12-11).
    rec = run.recommendation
    lines = [
        "## Veredicto",
        "",
        "### Explicación del motor de recomendación",
        "",
    ]
    # Protocolo 4: explanation nunca es vacia (invariante del modelo).
    for i, line in enumerate(rec.explanation, start=1):
        lines.append(f"{i}. {line}")
    lines.append("")
    return lines


# ── Seccion: desglose del score (opcional, requiere contexto) ───────────


def _render_score_breakdown(
    breakdown: NetworkScoreBreakdown | None,
) -> list[str]:
    if breakdown is None:
        return []
    lines = [
        "## Desglose del score",
        "",
        "| Componente | Peso base | Score | Peso efectivo |",
        "|---|---:|---:|---:|",
    ]
    for comp in breakdown.components:
        label = _COMPONENT_LABELS.get(comp.name, comp.name)
        if comp.detail:
            label = f"{label} ({comp.detail})"
        score_txt = f"{comp.score:.0f}/100" if comp.score is not None else "—"
        effective = breakdown.effective_weight(comp)
        lines.append(
            f"| {_md_escape(label)} | {comp.weight * 100:.0f}% "
            f"| {score_txt} | {effective * 100:.1f}% |"
        )
    lines.append("")
    lines.append(
        "Los componentes sin datos (—) no suman 0: su peso se redistribuye "
        "entre los presentes (peso efectivo). El total es el promedio "
        "ponderado con los pesos efectivos, redondeado."
    )
    lines.append("")
    return lines


# ── Seccion: probes ─────────────────────────────────────────────────────


def _render_probes(run: DiagnosticRun) -> list[str]:
    if not run.probes:
        return ["## Probes", "", "_(sin probes en esta corrida)_", ""]
    lines = ["## Probes", ""]
    lines.append(
        "| Provider | Familia | Estado | Avg | Min | Max | "
        "Jitter | Loss | Muestras |"
    )
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|")
    for p in run.probes:
        stats = p.stats
        lines.append(
            "| "
            f"{_md_escape(p.provider)} | "
            f"{_md_escape(p.family)} | "
            f"{_fmt_outcome(p.outcome)} | "
            f"{_fmt_ms(stats.avg_ms) if stats else '—'} | "
            f"{_fmt_ms(stats.min_ms) if stats else '—'} | "
            f"{_fmt_ms(stats.max_ms) if stats else '—'} | "
            f"{_fmt_ms(stats.jitter_ms) if stats else '—'} | "
            f"{_fmt_pct(stats.packet_loss_pct) if stats else '—'} | "
            f"{stats.samples if stats else '—'} |"
        )
    lines.append("")
    return lines


# ── Seccion: comparacion contra historico (opcional, R1/R3) ─────────────


def _render_baselines(
    run: DiagnosticRun,
    baselines: dict[str, HistoricalBaseline] | None,
) -> list[str]:
    if not baselines:
        return []
    lines = [
        "## Comparación con tu histórico",
        "",
        "El baseline es el promedio de tus corridas previas por provider "
        "(sin baseline no hay 'normal' contra el que comparar). Un provider "
        "es **anómalo** si su latencia actual supera baseline + 2×desviación.",
        "",
        "| Provider | Familia | Actual avg | Baseline avg | Desviación | "
        "n | Período | Estado |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for provider in sorted(baselines):
        baseline = baselines[provider]
        candidates = [
            p for p in run.probes if p.provider == provider and p.stats is not None
        ]
        candidates.sort(key=lambda p: p.family)
        if not candidates:
            lines.append(
                f"| {_md_escape(provider)} | — | — | "
                f"{_fmt_ms(baseline.avg_ms) if baseline.sample_count else '—'} | "
                f"{_fmt_ms(baseline.stddev_ms) if baseline.sample_count else '—'} | "
                f"{baseline.sample_count} | {baseline.period_days} días "
                f"| sin medición actual |"
            )
            continue
        for p in candidates:
            assert p.stats is not None
            if baseline.sample_count == 0:
                estado = "sin histórico suficiente"
                base_txt = ("—", "—")
            else:
                threshold = baseline.avg_ms + 2.0 * baseline.stddev_ms
                estado = "anómalo" if p.stats.avg_ms > threshold else "normal"
                base_txt = (
                    _fmt_ms(baseline.avg_ms),
                    _fmt_ms(baseline.stddev_ms),
                )
            lines.append(
                f"| {_md_escape(provider)} | {_md_escape(p.family)} | "
                f"{_fmt_ms(p.stats.avg_ms)} | {base_txt[0]} | {base_txt[1]} | "
                f"{baseline.sample_count} | {baseline.period_days} días "
                f"| {estado} |"
            )
    lines.append("")
    return lines


def _render_time_slot_baselines(
    slots: dict[str, TimeSlotBaseline] | None,
) -> list[str]:
    if not slots:
        return []
    sample = next(iter(slots.values()))
    lines = [
        "## Baseline por franja horaria",
        "",
        f"Comparación global vs franja ({sample.bucket_label}; solo "
        "informativo, no afecta score ni veredicto). La franja solo se "
        "usa si alcanza los mínimos de evidencia; si no, la fuente es "
        "el global.",
        "",
        "| Provider | Global avg | Franja avg | n franja | Días | Fuente |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for provider in sorted(slots):
        slot = slots[provider]
        franja = _fmt_ms(slot.slot_baseline.avg_ms) if slot.uses_time_slot else "—"
        fuente = "franja" if slot.uses_time_slot else "global (fallback)"
        # Sin muestras historicas el avg persistido es 0.0: se muestra —
        # (ausencia de dato), nunca una falsa latencia cero.
        global_txt = (
            _fmt_ms(slot.global_baseline.avg_ms)
            if slot.global_baseline.sample_count
            else "—"
        )
        lines.append(
            f"| {_md_escape(provider)} | "
            f"{global_txt} | {franja} | "
            f"{slot.slot_baseline.sample_count} | {slot.distinct_days} "
            f"| {fuente} |"
        )
    lines.extend(
        [
            "",
            f"Mínimos para usar la franja: n≥{sample.min_samples} muestras "
            f"y ≥{sample.min_days} días distintos.",
            "",
        ]
    )
    return lines


def _render_burst(
    stats: BurstLatencyStats | None,
    baseline: BurstPercentileBaseline | None,
) -> list[str]:
    if stats is None:
        return []
    lines = [
        "## Burst internacional (percentiles de cola)",
        "",
        "Medición con muchas muestras al provider internacional, solo "
        "informativa (no afecta score ni veredicto).",
        "",
        f"- **p95:** {_fmt_ms(stats.p95_ms)} · **máx:** "
        f"{_fmt_ms(stats.max_ms)} · **avg:** {_fmt_ms(stats.avg_ms)}",
        f"- **Muestras recibidas:** {stats.received_samples}/"
        f"{stats.requested_count} ({stats.family})",
    ]
    if baseline is not None and baseline.uses_baseline:
        lines.append(
            "- **Referencia histórica (p95 de máximos por corrida burst "
            f"previa):** {_fmt_ms(baseline.p95_of_max_ms)} "
            f"(n={baseline.sample_count} corridas)"
        )
    elif baseline is not None:
        lines.append(
            f"- **Referencia histórica:** — (corridas burst "
            f"n={baseline.sample_count} < mínimo {baseline.min_runs})"
        )
    lines.append("")
    return lines


# ── Seccion: traceroutes (forma de la ruta, sin IPs ni hostnames) ───────


def _render_traceroutes(run: DiagnosticRun) -> list[str]:
    if not run.traceroutes:
        return ["## Traceroutes", "", "_(sin traceroutes en esta corrida)_", ""]
    lines = ["## Traceroutes", ""]
    for tr in run.traceroutes:
        lines.extend(_render_one_traceroute(tr))
    return lines


def _render_one_traceroute(tr: TracerouteResult) -> list[str]:
    culprit = _culprit_jump(tr)
    if culprit is not None:
        _, hop, jump = culprit
        jump_txt = f", salto {jump:+.1f} ms" if jump is not None else ""
        heading_culprit = (
            f" — **hop culpable:** #{hop.hop_number} "
            f"(RTT {_fmt_ms(hop.rtt_ms)}{jump_txt})"
        )
    else:
        heading_culprit = " — sin hop culpable identificado"
    responded = sum(1 for h in tr.hops if h.responded)
    lines = [
        f"### {_md_escape(tr.target_provider)} ({_md_escape(tr.family)})"
        f"{heading_culprit}",
        "",
        f"- Hops que respondieron: {responded} de {len(tr.hops)}",
    ]

    # Salto maximo entre hops consecutivos que respondieron.
    max_jump: tuple[float, int] | None = None
    prev_rtt: float | None = None
    deltas: list[float | None] = []
    for h in tr.hops:
        if h.responded and h.rtt_ms is not None:
            if prev_rtt is not None:
                delta = h.rtt_ms - prev_rtt
                deltas.append(delta)
                if max_jump is None or delta > max_jump[0]:
                    max_jump = (delta, h.hop_number)
            else:
                deltas.append(None)
            prev_rtt = h.rtt_ms
        else:
            deltas.append(None)
    if max_jump is not None:
        lines.append(
            f"- Mayor cambio de RTT entre hops que respondieron: "
            f"{max_jump[0]:+.1f} ms (hacia el hop #{max_jump[1]})"
        )
    lines.append("")
    lines.append("| Hop | RTT | Δ vs anterior que respondió | Respondió |")
    lines.append("|---:|---:|:---:|---|")
    culprit_idx = tr.culprit_hop_index
    for i, h in enumerate(tr.hops):
        delta = deltas[i] if i < len(deltas) else None
        delta_txt = f"{delta:+.1f} ms" if delta is not None else "—"
        rtt_txt = _fmt_ms(h.rtt_ms)
        resp_txt = "sí" if h.responded else "no"
        if culprit_idx is not None and i == culprit_idx:
            lines.append(
                f"| **#{h.hop_number}** | **{rtt_txt}** | "
                f"**{delta_txt}** | **{resp_txt}** |"
            )
        else:
            lines.append(f"| {h.hop_number} | {rtt_txt} | {delta_txt} | {resp_txt} |")
    lines.append("")
    return lines


# ── Seccion: DNS (resumen agregado, sin hostnames ni IPs) ───────────────


def _render_dns(run: DiagnosticRun) -> list[str]:
    if not run.dns_results:
        return []
    counts = {outcome: 0 for outcome in DnsOutcome}
    elapsed: list[float] = []
    for d in run.dns_results:
        counts[d.outcome] += 1
        if d.elapsed_ms is not None:
            elapsed.append(d.elapsed_ms)
    lines = [
        "## Resolución DNS (resumen)",
        "",
        f"- **Mediciones:** {len(run.dns_results)} · "
        f"OK {counts[DnsOutcome.SUCCESS]} · "
        f"timeout {counts[DnsOutcome.TIMEOUT]} · "
        f"error {counts[DnsOutcome.ERROR]}",
    ]
    if elapsed:
        avg = sum(elapsed) / len(elapsed)
        lines.append(
            f"- **Tiempo de resolución:** promedio {_fmt_ms(avg)} · "
            f"máximo {_fmt_ms(max(elapsed))}"
        )
    lines.append(
        "- No se incluyen hostnames ni IPs resueltas en este reporte: "
        "para diagnosticar un nombre puntual hace falta su medición "
        "específica en otra corrida."
    )
    lines.append("")
    return lines


# ── Seccion: interfaz de red (sin identificadores) ──────────────────────


def _render_interface(run: DiagnosticRun) -> list[str]:
    s = run.interface_snapshot
    if s is None:
        return []
    lines = ["## Interfaz de red", ""]
    lines.append(f"- **Tipo de conexión:** {_fmt_interface_type(s.type)}")
    lines.append(
        f"- **Es la ruta por defecto:** {'sí' if s.is_default_route else 'no'}"
    )
    if s.type is InterfaceType.WIFI and s.wifi_signal_dbm is not None:
        lines.append(f"- **Señal Wi-Fi:** {s.wifi_signal_dbm:.0f} dBm")
    if s.error:
        lines.append("- **Detección de interfaz:** limitada en esta corrida")
    lines.append("")
    return lines


def _fmt_interface_type(t: InterfaceType) -> str:
    return {
        InterfaceType.WIFI: "Wi-Fi",
        InterfaceType.ETHERNET: "Ethernet",
        InterfaceType.OTHER: "otra",
    }.get(t, t.name)


# ── Seccion: game server activo (sin IP ni puerto) ──────────────────────


def _render_game_server(run: DiagnosticRun) -> list[str]:
    ags = run.active_game_server
    if ags is None:
        return []
    lines = ["## Servidor de partida activo", ""]
    lines.append(f"- **Protocolo:** {ags.protocol}")
    precision = _PRECISION_LABELS.get(ags.precision_tier, ags.precision_tier)
    lines.append(f"- **Precisión de detección:** {precision}")
    if ags.region_tag:
        lines.append(f"- **Región:** {ags.region_tag}")
    if ags.process_name:
        lines.append(f"- **Proceso del juego:** {_md_escape(ags.process_name)}")
    lines.append("")
    return lines


# ── Seccion: glosario minimo ────────────────────────────────────────────


def _render_glossary() -> list[str]:
    return [
        "## Cómo leer este reporte",
        "",
        "- **filtrado (ICMP bloqueado):** el destino no responde pings; "
        "no implica que esté caído. **timeout** e **inalcanzable** sí son "
        "fallas de medición/alcance.",
        "- **riot_international** es el proxy de salud de Riot cuando no "
        "se detecta el servidor de partida real; **riot_cdn_local** es "
        "CDN local y no representa la ruta al servidor de la partida.",
        "- **Anómalo** (comparación con histórico): latencia actual mayor "
        "que baseline + 2×desviación estándar de tus propias corridas.",
        "- Un hop intermedio sin respuesta en el traceroute es común "
        "(muchos equipos deprimen ICMP); la señal es el salto de RTT y "
        "la pérdida en los probes finales, no un hop mudo aislado.",
        "- Este reporte es una corrida aislada: sin el histórico propio "
        "(cuando falta la sección de comparación) no se puede distinguir "
        "'lento pero normal para vos' de 'anómalo'.",
        "",
    ]


# ── Funcion publica: orquesta todas las secciones ───────────────────────


def render_run_to_markdown(
    run: DiagnosticRun,
    *,
    baselines: dict[str, HistoricalBaseline] | None = None,
    time_slot_baselines: dict[str, TimeSlotBaseline] | None = None,
    burst_stats: BurstLatencyStats | None = None,
    burst_baseline: BurstPercentileBaseline | None = None,
    score_breakdown: NetworkScoreBreakdown | None = None,
) -> str:
    """Renderiza un ``DiagnosticRun`` a Markdown compartible y auditable.

    El output contiene (en orden): header con alcance explicito, resumen
    ejecutivo con la peor evidencia, veredicto y explicacion del motor,
    desglose del score (si hay contexto), tabla de probes por provider,
    comparacion contra el historico propio y por franja (si hay contexto),
    burst de percentiles (si corrio), forma de cada ruta (RTT por hop, sin
    IPs/hostnames), resumen agregado de DNS, interfaz sin identificadores,
    servidor de partida sin direccion, y un glosario minimo.

    Las secciones que requieren contexto historico se omiten si el caller
    no lo pasa (reportes periodicos sobre runs viejos): omitir > inventar.

    Args:
        run: la corrida a renderizar.
        baselines: baseline historico por provider usado en esta corrida.
        time_slot_baselines: baselines por franja horaria (R3).
        burst_stats / burst_baseline: percentiles burst y su referencia (R4).
        score_breakdown: desglose por componente del ``Recommendation.score``.

    Returns:
        String Markdown multilinea. Nunca devuelve cadena vacia.
    """
    lines: list[str] = []
    lines.extend(_render_header(run))
    lines.extend(_render_summary(run))
    lines.extend(_render_recommendation(run))
    lines.extend(_render_score_breakdown(score_breakdown))
    lines.extend(_render_probes(run))
    lines.extend(_render_baselines(run, baselines))
    lines.extend(_render_time_slot_baselines(time_slot_baselines))
    lines.extend(_render_burst(burst_stats, burst_baseline))
    lines.extend(_render_traceroutes(run))
    lines.extend(_render_dns(run))
    lines.extend(_render_interface(run))
    lines.extend(_render_game_server(run))
    lines.extend(_render_glossary())
    return "\n".join(lines).rstrip() + "\n"
