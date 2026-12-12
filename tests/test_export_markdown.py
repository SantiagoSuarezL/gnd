"""Tests del renderer Markdown (Fase 12b.1).

El renderer es una funcion pura: in (DiagnosticRun) -> out (str). Tests
cubren todos los casos del modelo para garantizar:

- Run minimo (solo campos obligatorios) -> header, veredicto, probes vacios,
  traceroutes vacios, sin secciones opcionales.
- Run con DNS -> seccion DNS aparece.
- Run con interfaz Wi-Fi y Ethernet -> seccion interfaz aparece con campos
  correctos.
- Run con game server activo -> seccion game server aparece.
- Probes con todos los outcome kinds (SUCCESS / FILTERED / UNREACHABLE /
  TIMEOUT) -> tabla los formatea.
- Traceroutes con y sin culprit_hop_index -> marcado correcto del hop
  culpable.
- Caracteres especiales (pipes, backticks) en campos libres se escapan
  para no romper tablas Markdown.
- Invariante: nunca devuelve cadena vacia; el output SIEMPRE contiene
  el header # y el veredicto.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from gnd.export import render_run_to_markdown
from gnd.models.active_game_server import ActiveGameServerInfo
from gnd.models.burst_latency import BurstLatencyStats, BurstPercentileBaseline
from gnd.models.diagnostic_run import DiagnosticRun
from gnd.models.dns_measurement import DnsOutcome, DnsResolution
from gnd.models.historical_baseline import (
    HistoricalBaseline,
    TimeOfDayWindow,
    TimeSlotBaseline,
)
from gnd.models.latency_stats import LatencyStats
from gnd.models.network_interface import InterfaceType, NetworkInterfaceSnapshot
from gnd.models.network_score import NetworkScoreBreakdown, NetworkScoreComponent
from gnd.models.probe_result import ProbeOutcomeKind, ProbeResult
from gnd.models.recommendation import Recommendation
from gnd.models.traceroute import TracerouteHop, TracerouteResult

# ── Factory helpers reutilizables ─────────────────────────────────────


def _stats(
    avg: float = 5.0,
    mn: float = 4.0,
    mx: float = 6.0,
    jitter: float = 1.0,
    loss: float = 0.0,
    samples: int = 10,
) -> LatencyStats:
    return LatencyStats(
        avg_ms=avg,
        min_ms=mn,
        max_ms=mx,
        jitter_ms=jitter,
        packet_loss_pct=loss,
        samples=samples,
    )


def _probe(
    *,
    provider: str = "local",
    target_name: str = "gateway",
    target_ip: str = "10.0.0.1",
    outcome: ProbeOutcomeKind = ProbeOutcomeKind.SUCCESS,
    stats: LatencyStats | None = None,
    family: str = "ipv4",
) -> ProbeResult:
    if stats is None and outcome is ProbeOutcomeKind.SUCCESS:
        stats = _stats()
    return ProbeResult(
        target_name=target_name,
        target_ip=target_ip,
        provider=provider,
        outcome=outcome,
        stats=stats,
        timestamp=datetime.now(),
        family=family,
    )


def _traceroute(
    *,
    provider: str = "google",
    culprit: int | None = None,
    hops_count: int = 3,
    family: str = "ipv4",
) -> TracerouteResult:
    hops = [
        TracerouteHop(
            hop_number=i,
            ip=f"10.0.0.{i}" if i % 2 == 0 else None,
            hostname=f"hop{i}.example" if i % 2 == 0 else None,
            rtt_ms=float(i) if i % 2 == 0 else None,
            responded=(i % 2 == 0),
        )
        for i in range(1, hops_count + 1)
    ]
    return TracerouteResult(
        target_provider=provider,
        hops=hops,
        culprit_hop_index=culprit,
        family=family,
    )


def _rec() -> Recommendation:
    return Recommendation(
        verdict="safe_to_play",
        headline="Todo OK",
        explanation=["Sin anomalías detectadas", "Network Score en rango normal"],
        responsible_component="unknown",
        score=92,
    )


def _run(
    *,
    probes: list[ProbeResult] | None = None,
    traceroutes: list[TracerouteResult] | None = None,
    active_game_server: ActiveGameServerInfo | None = None,
    recommendation: Recommendation | None = None,
    dns_results: tuple[DnsResolution, ...] = (),
    interface_snapshot: NetworkInterfaceSnapshot | None = None,
    started: datetime | None = None,
    finished: datetime | None = None,
) -> DiagnosticRun:
    now = datetime.now()
    return DiagnosticRun(
        run_id="run-test",
        started_at=started or now,
        finished_at=finished or (now + timedelta(seconds=5)),
        probes=probes or [],
        traceroutes=traceroutes or [],
        active_game_server=active_game_server,
        recommendation=recommendation or _rec(),
        dns_results=dns_results,
        interface_snapshot=interface_snapshot,
    )


# ── Invariante basico ──────────────────────────────────────────────


class TestRenderRunInvariante:
    def test_nunca_devuelve_cadena_vacia(self) -> None:
        md = render_run_to_markdown(_run())
        assert md
        assert md.strip()

    def test_empieza_con_header_h1(self) -> None:
        md = render_run_to_markdown(_run())
        assert md.startswith("# GND — Reporte de diagnóstico de red\n")

    def test_contiene_run_id(self) -> None:
        md = render_run_to_markdown(_run())
        assert "`run-test`" in md

    def test_contiene_duracion(self) -> None:
        started = datetime(2026, 7, 28, 12, 0, 0)
        finished = started + timedelta(seconds=7, milliseconds=500)
        md = render_run_to_markdown(_run(started=started, finished=finished))
        assert "7.50 s" in md

    def test_duracion_sub_segundo_formato_ms(self) -> None:
        started = datetime(2026, 7, 28, 12, 0, 0)
        finished = started + timedelta(milliseconds=750)
        md = render_run_to_markdown(_run(started=started, finished=finished))
        assert "750 ms" in md


# ── Seccion Recommendation ──────────────────────────────────────────


class TestRenderRecommendation:
    def test_incluye_score(self) -> None:
        md = render_run_to_markdown(_run())
        # El score vive solo en el Resumen (sin duplicar en Veredicto).
        assert "(score 92/100)" in md
        assert md.count("92/100") == 1

    def test_incluye_veredicto_y_headline(self) -> None:
        md = render_run_to_markdown(_run())
        # Veredicto humano (sin GND el enum crudo no se interpreta).
        assert "**Veredicto:** Seguro para ranked" in md
        assert "safe_to_play" not in md
        assert "- **En una línea:** Todo OK" in md

    def test_sin_duplicacion_resumen_veredicto(self) -> None:
        # Feedback 2026-12-11: Veredicto queda solo para la explicacion
        # numerada; veredicto/score/headline/responsable van una sola vez.
        md = render_run_to_markdown(_run())
        assert md.count("Seguro para ranked") == 1
        assert md.count("Todo OK") == 1
        assert md.count("ninguno (sin problemas detectados)") == 1
        assert "1. Sin anomalías detectadas" in md

    def test_incluye_componente_responsable(self) -> None:
        # R1: unknown + safe_to_play nunca se muestra crudo en export.
        md = render_run_to_markdown(_run())
        assert "**Componente responsable:** ninguno (sin problemas detectados)" in md
        assert "**Componente responsable:** unknown" not in md

    def test_unknown_sin_safe_se_muestra_sin_determinar(self) -> None:
        rec = Recommendation(
            verdict="playable",
            headline="h",
            explanation=["x"],
            responsible_component="unknown",
            score=50,
        )
        md = render_run_to_markdown(_run(recommendation=rec))
        assert "**Componente responsable:** sin determinar" in md
        assert "**Componente responsable:** unknown" not in md

    def test_lista_explanation_numerada(self) -> None:
        md = render_run_to_markdown(_run())
        assert "1. Sin anomalías detectadas" in md
        assert "2. Network Score en rango normal" in md

    @pytest.mark.parametrize(
        "verdict,label",
        [
            ("safe_to_play", "Seguro para ranked"),
            ("playable", "Jugable con precaución"),
            ("not_recommended_ranked", "No recomendado para ranked"),
            ("serious_issue", "Problema serio de conexión"),
        ],
    )
    def test_todos_los_veredictos_se_imprimen(self, verdict: str, label: str) -> None:
        rec = Recommendation(
            verdict=verdict,
            headline="h",
            explanation=["x"],
            responsible_component="unknown",
            score=50,
        )
        md = render_run_to_markdown(_run(recommendation=rec))
        assert f"**Veredicto:** {label}" in md
        assert verdict not in md


# ── Seccion Probes ──────────────────────────────────────────────────


class TestRenderProbes:
    def test_probes_vacios_muestra_mensaje(self) -> None:
        md = render_run_to_markdown(_run(probes=[]))
        assert "_(sin probes en esta corrida)_" in md

    def test_probe_success_tabla_completa(self) -> None:
        p = _probe(
            outcome=ProbeOutcomeKind.SUCCESS,
            stats=_stats(avg=12.3, mn=10.0, mx=15.0, jitter=2.0, loss=0.0),
        )
        md = render_run_to_markdown(_run(probes=[p]))
        assert (
            "| local | ipv4 | OK | 12.3 ms | 10.0 ms | 15.0 ms | 2.0 ms | 0.0% | 10 |"
            in md
        )
        # Sin target: ni el nombre con host ni la IP viajan al reporte.
        assert "gateway" not in md
        assert "10.0.0.1" not in md

    @pytest.mark.parametrize(
        "outcome,expected",
        [
            (ProbeOutcomeKind.FILTERED, "filtrado (ICMP bloqueado)"),
            (ProbeOutcomeKind.UNREACHABLE, "inalcanzable"),
            (ProbeOutcomeKind.TIMEOUT, "timeout"),
        ],
    )
    def test_probe_no_success_outcome_formateado(
        self, outcome: ProbeOutcomeKind, expected: str
    ) -> None:
        p = _probe(outcome=outcome, stats=None)
        md = render_run_to_markdown(_run(probes=[p]))
        # Outcome aparece; latencias ausentes (—) porque stats es None.
        assert f"| local | ipv4 | {expected} |" in md
        assert "| — |" in md

    def test_probe_ipv6_muestra_family(self) -> None:
        p = _probe(family="ipv6", provider="cloudflare")
        md = render_run_to_markdown(_run(probes=[p]))
        assert "| cloudflare | ipv6 |" in md

    def test_tabla_tiene_header_y_separador(self) -> None:
        p = _probe()
        md = render_run_to_markdown(_run(probes=[p]))
        assert (
            "| Provider | Familia | Estado | Avg | Min | Max | "
            "Jitter | Loss | Muestras |" in md
        )
        assert "|---|---|---|---:|---:|---:|---:|---:|---:|" in md

    def test_packet_loss_con_decimales(self) -> None:
        p = _probe(
            outcome=ProbeOutcomeKind.SUCCESS,
            stats=_stats(loss=33.333),
        )
        md = render_run_to_markdown(_run(probes=[p]))
        assert "| 33.3% |" in md


# ── Seccion Traceroutes ─────────────────────────────────────────────


class TestRenderTraceroutes:
    def test_traceroutes_vacios_muestra_mensaje(self) -> None:
        md = render_run_to_markdown(_run(traceroutes=[]))
        assert "_(sin traceroutes en esta corrida)_" in md

    def test_traceroute_sin_culprit_mensaje_correcto(self) -> None:
        t = _traceroute(provider="google", culprit=None, hops_count=2)
        md = render_run_to_markdown(_run(traceroutes=[t]))
        assert "### google (ipv4) — sin hop culpable identificado" in md

    def test_traceroute_con_culprit_marcado(self) -> None:
        # hops_count=3 => indices 0,1,2 → culprit_hop_index=1 (segundo hop).
        t = _traceroute(provider="cloudflare", culprit=1, hops_count=3)
        md = render_run_to_markdown(_run(traceroutes=[t]))
        assert "### cloudflare (ipv4) — **hop culpable:** #2 (RTT 2.0 ms)" in md
        # La fila del culpable va marcada en negrita y sin IP/hostname.
        assert "| **#2** | **2.0 ms** |" in md
        assert "10.0.0.2" not in md
        assert "hop2.example" not in md

    def test_traceroute_ipv6_family_etiqueta(self) -> None:
        t = _traceroute(provider="cloudflare:v6", family="ipv6", hops_count=1)
        md = render_run_to_markdown(_run(traceroutes=[t]))
        assert "### cloudflare:v6 (ipv6)" in md

    def test_hops_no_respondedores_muestran_guion(self) -> None:
        # En _traceroute los hops impares (1, 3, ...) NO responden.
        t = _traceroute(provider="quad9", hops_count=3)
        md = render_run_to_markdown(_run(traceroutes=[t]))
        assert "| 1 | — | — | no |" in md
        assert "| 2 |" in md  # hop 2 sí responde

    def test_tabla_hops_tiene_header(self) -> None:
        t = _traceroute(hops_count=1)
        md = render_run_to_markdown(_run(traceroutes=[t]))
        assert "| Hop | RTT | Δ vs anterior que respondió | Respondió |" in md
        assert "|---:|---:|:---:|---|" in md
        assert "Hostname" not in md

    def test_deltas_negativos_sin_doble_signo(self) -> None:
        # Feedback 2026-12-11: el + manual antepuesto duplicaba el signo
        # en deltas negativos ("+-4.0 ms"). Formato {:+.1f} siempre.
        hops = [
            TracerouteHop(
                hop_number=1, ip=None, hostname=None, rtt_ms=10.0, responded=True
            ),
            TracerouteHop(
                hop_number=2, ip=None, hostname=None, rtt_ms=6.0, responded=True
            ),
            TracerouteHop(
                hop_number=3, ip=None, hostname=None, rtt_ms=9.0, responded=True
            ),
        ]
        t = TracerouteResult(
            target_provider="cloudflare", hops=hops, culprit_hop_index=1
        )
        md = render_run_to_markdown(_run(traceroutes=[t]))
        assert "+-" not in md
        assert "salto -4.0 ms" in md
        assert "| **#2** | **6.0 ms** | **-4.0 ms** | **sí** |" in md
        assert "| 3 | 9.0 ms | +3.0 ms | sí |" in md


# ── Seccion DNS (opcional) ──────────────────────────────────────────


class TestRenderDns:
    def test_sin_dns_no_seccion(self) -> None:
        md = render_run_to_markdown(_run(dns_results=()))
        assert "Resolución DNS" not in md

    def test_con_dns_aparece_seccion_resumen_agregado(self) -> None:
        d = DnsResolution(
            hostname="example.com",
            resolved_ip="1.2.3.4",
            outcome=DnsOutcome.SUCCESS,
            elapsed_ms=42.0,
            family="ipv4",
            error=None,
        )
        md = render_run_to_markdown(_run(dns_results=(d,)))
        assert "## Resolución DNS (resumen)" in md
        assert "OK 1 · timeout 0 · error 0" in md
        assert "promedio 42.0 ms · máximo 42.0 ms" in md
        # Privacidad: ni hostname ni IP resuelta viajan al reporte.
        assert "example.com" not in md
        assert "1.2.3.4" not in md

    def test_dns_con_timeout_cuenta_sin_detalle_sensible(self) -> None:
        d = DnsResolution(
            hostname="slow.example",
            resolved_ip=None,
            outcome=DnsOutcome.TIMEOUT,
            elapsed_ms=None,
            family="ipv4",
            error="getaddrinfo timeout 1000ms",
        )
        md = render_run_to_markdown(_run(dns_results=(d,)))
        assert "OK 0 · timeout 1 · error 0" in md
        assert "slow.example" not in md
        assert "getaddrinfo timeout 1000ms" not in md


# ── Seccion Interfaz (opcional) ────────────────────────────────────


class TestRenderInterface:
    def test_sin_interface_no_seccion(self) -> None:
        md = render_run_to_markdown(_run(interface_snapshot=None))
        assert "## Interfaz de red" not in md

    def test_ethernet_sin_identificadores(self) -> None:
        s = NetworkInterfaceSnapshot(
            type=InterfaceType.ETHERNET,
            name="Ethernet 2",
            is_default_route=True,
            wifi_ssid=None,
            wifi_signal_dbm=None,
            error=None,
        )
        md = render_run_to_markdown(_run(interface_snapshot=s))
        assert "## Interfaz de red" in md
        assert "**Tipo de conexión:** Ethernet" in md
        assert "**Es la ruta por defecto:** sí" in md
        assert "Ethernet 2" not in md  # nombre de interfaz no viaja

    def test_wifi_muestra_senal_pero_no_ssid(self) -> None:
        s = NetworkInterfaceSnapshot(
            type=InterfaceType.WIFI,
            name="Intel AX210",
            is_default_route=True,
            wifi_ssid="Fibertel-1234",
            wifi_signal_dbm=-58.0,
            error=None,
        )
        md = render_run_to_markdown(_run(interface_snapshot=s))
        assert "**Tipo de conexión:** Wi-Fi" in md
        assert "**Señal Wi-Fi:** -58 dBm" in md
        assert "Fibertel-1234" not in md
        assert "Intel AX210" not in md

    def test_wifi_sin_signal_expuesto(self) -> None:
        s = NetworkInterfaceSnapshot(
            type=InterfaceType.WIFI,
            name="Wi-Fi",
            is_default_route=False,
            wifi_ssid="Red",
            wifi_signal_dbm=None,
            error=None,
        )
        md = render_run_to_markdown(_run(interface_snapshot=s))
        assert "Señal Wi-Fi" not in md
        assert "**Es la ruta por defecto:** no" in md

    def test_interface_con_error_no_vuelca_texto(self) -> None:
        s = NetworkInterfaceSnapshot(
            type=InterfaceType.OTHER,
            name="fallback0",
            is_default_route=False,
            wifi_ssid=None,
            wifi_signal_dbm=None,
            error="netsh wlan timeout (3000ms) — defaulting a OTHER",
        )
        md = render_run_to_markdown(_run(interface_snapshot=s))
        assert "**Tipo de conexión:** otra" in md
        assert "Detección de interfaz:** limitada" in md
        assert "netsh wlan timeout" not in md


# ── Seccion Game Server (opcional) ─────────────────────────────────


class TestRenderGameServer:
    def test_sin_game_server_no_seccion(self) -> None:
        md = render_run_to_markdown(_run(active_game_server=None))
        assert "Servidor de partida activo" not in md

    def test_game_server_presente_sin_direccion(self) -> None:
        ags = ActiveGameServerInfo(
            ip="192.64.174.10",
            port=5000,
            protocol="udp",
            detected_via="lcu_gameflow",
            process_name="League of Legends.exe",
            precision_tier="exact_ip",
            region_tag="LA1",
        )
        md = render_run_to_markdown(_run(active_game_server=ags))
        assert "## Servidor de partida activo" in md
        assert "**Protocolo:** udp" in md
        assert "exacta (informada por el cliente del juego)" in md
        assert "**Región:** LA1" in md
        assert "**Proceso del juego:** League of Legends.exe" in md
        # Privacidad: la direccion del servidor no viaja al reporte.
        assert "192.64.174.10" not in md
        assert "5000" not in md
        assert "lcu_gameflow" not in md


# ── Escapado Markdown ──────────────────────────────────────────────


class TestMdEscaping:
    def test_pipe_en_provider_se_escapa(self) -> None:
        # Forzamos provider con pipe — aunque en la práctica no ocurre,
        # el renderer debe sobrevivir sin romper la tabla.
        p = _probe(provider="local|remote")  # type: ignore[arg-type]
        md = render_run_to_markdown(_run(probes=[p]))
        assert "local\\|remote" in md
        # La línea de tabla sigue teniendo exactamente las columnas esperadas
        # (no se "agregan" columnas por el pipe sin escape).
        table_line = next(
            line for line in md.splitlines() if line.startswith("| local\\|remote |")
        )
        # 9 columnas + el pipe escapado dentro de la celda.
        assert table_line.count("|") == 11

    def test_campos_libres_en_linea_no_se_escapan_backticks(self) -> None:
        # Headline es un campo libre en una línea (no en una tabla),
        # así que los backticks son code-inline válido de Markdown —
        # escapanarlos seria ruido (\` en prosa no se interpreta como
        # code-inline). El renderer NO los escapa por decision de diseño:
        # solo se escapana pipes y backticks en CELDAS de tablas (donde
        # romperian columnas). El headline mantiene backticks literales.
        rec = Recommendation(
            verdict="serious_issue",
            headline="Problema `grave` detectado",
            explanation=["x"],
            responsible_component="local",
            score=10,
        )
        md = render_run_to_markdown(_run(recommendation=rec))
        assert "- **En una línea:** Problema `grave` detectado" in md


# ── Integration: run completo con todo ────────────────────────────


class TestRunCompleto:
    def test_run_completo_contiene_todas_las_secciones(self) -> None:
        ags = ActiveGameServerInfo(
            ip="1.2.3.4",
            port=5000,
            protocol="udp",
            detected_via="process_connection_scan",
            process_name="LoL.exe",
        )
        dns = DnsResolution(
            hostname="example.com",
            resolved_ip="5.6.7.8",
            outcome=DnsOutcome.SUCCESS,
            elapsed_ms=30.0,
            family="ipv4",
            error=None,
        )
        iface = NetworkInterfaceSnapshot(
            type=InterfaceType.WIFI,
            name="Wi-Fi",
            is_default_route=True,
            wifi_ssid="MyNet",
            wifi_signal_dbm=-70.0,
            error=None,
        )
        run = _run(
            probes=[_probe()],
            traceroutes=[_traceroute(culprit=1, hops_count=3)],
            active_game_server=ags,
            dns_results=(dns,),
            interface_snapshot=iface,
        )
        md = render_run_to_markdown(run)

        # Todas las secciones presentes en orden.
        assert "# GND — Reporte de diagnóstico de red" in md
        assert "## Resumen" in md
        assert "## Veredicto" in md
        assert "## Probes" in md
        assert "## Traceroutes" in md
        assert "## Resolución DNS" in md
        assert "## Interfaz de red" in md
        assert "## Servidor de partida activo" in md
        assert "## Cómo leer este reporte" in md

        # Orden: header < resumen < veredicto < probes < traceroutes < dns
        # < interfaz < game server < glosario
        idx = lambda name: md.index(name)  # noqa: E731
        assert (
            idx("# GND")
            < idx("## Resumen")
            < idx("## Veredicto")
            < idx("## Probes")
            < idx("## Traceroutes")
            < idx("## Resolución DNS")
            < idx("## Interfaz de red")
            < idx("## Servidor de partida activo")
            < idx("## Cómo leer este reporte")
        )
        # Privacidad integral del run completo.
        for sensitive in ("1.2.3.4", "5.6.7.8", "example.com", "MyNet", "10.0.0."):
            assert sensitive not in md

    def test_run_minimo_sin_secciones_opcionales(self) -> None:
        md = render_run_to_markdown(_run())
        assert "## Probes" in md
        assert "## Traceroutes" in md
        assert "## Resolución DNS" not in md
        assert "## Interfaz de red" not in md
        assert "## Servidor de partida activo" not in md
        # Sin contexto historico no se inventan secciones de comparacion.
        assert "Comparación con tu histórico" not in md
        assert "Desglose del score" not in md
        assert "Burst internacional" not in md

    def test_output_termina_con_newline(self) -> None:
        md = render_run_to_markdown(_run())
        assert md.endswith("\n")
        # Sin trailing whitespace antes del newline.
        assert not md.rstrip().endswith(" ")


# ── Contexto historico opcional (baselines / franja / burst) ────────────


class TestRenderHistoricalContext:
    def test_baseline_anomalo_y_normal(self) -> None:
        probes = [
            _probe(provider="cloudflare", stats=_stats(avg=20.0, mn=18.0, mx=22.0)),
            _probe(provider="google", stats=_stats(avg=12.0, mn=10.0, mx=14.0)),
        ]
        baselines = {
            "cloudflare": HistoricalBaseline("cloudflare", 30, 10.0, 1.0, 20),
            "google": HistoricalBaseline("google", 30, 11.0, 2.0, 20),
        }
        md = render_run_to_markdown(_run(probes=probes), baselines=baselines)
        assert "## Comparación con tu histórico" in md
        # 20 > 10 + 2*1 → anómalo; 12 <= 11 + 2*2 → normal.
        assert (
            "| cloudflare | ipv4 | 20.0 ms | 10.0 ms | 1.0 ms | 20 | 30 días | anómalo |"
            in md
        )  # noqa: E501
        assert (
            "| google | ipv4 | 12.0 ms | 11.0 ms | 2.0 ms | 20 | 30 días | normal |"
            in md
        )

    def test_baseline_sin_historico_no_inventa_valores(self) -> None:
        baselines = {"local": HistoricalBaseline("local", 30, 0.0, 0.0, 0)}
        md = render_run_to_markdown(_run(probes=[_probe()]), baselines=baselines)
        assert "sin histórico suficiente" in md

    def test_time_slot_usa_franja_si_alcanza_minimos(self) -> None:
        window = TimeOfDayWindow(start="19:00", end="22:30")
        slots = {
            "local": TimeSlotBaseline(
                provider="local",
                global_baseline=HistoricalBaseline("local", 30, 5.0, 1.0, 40),
                slot_baseline=HistoricalBaseline("local", 30, 8.0, 1.0, 12),
                window=window,
                in_peak=True,
                distinct_days=6,
                min_samples=10,
                min_days=5,
            )
        }
        md = render_run_to_markdown(_run(), time_slot_baselines=slots)
        assert "## Baseline por franja horaria" in md
        assert "| local | 5.0 ms | 8.0 ms | 12 | 6 | franja |" in md

    def test_time_slot_global_sin_muestras_es_guion_no_cero(self) -> None:
        # Feedback 2026-12-11: con n=0 el avg persistido es 0.0 y se
        # imprimia como falsa latencia cero; debe ser ausencia (—).
        window = TimeOfDayWindow(start="19:00", end="22:30")
        slots = {
            "riot_game_server": TimeSlotBaseline(
                provider="riot_game_server",
                global_baseline=HistoricalBaseline("riot_game_server", 30, 0.0, 0.0, 0),
                slot_baseline=HistoricalBaseline("riot_game_server", 30, 0.0, 0.0, 0),
                window=window,
                in_peak=True,
                distinct_days=0,
                min_samples=10,
                min_days=5,
            )
        }
        md = render_run_to_markdown(_run(), time_slot_baselines=slots)
        assert "| riot_game_server | — | — | 0 | 0 | global (fallback) |" in md
        assert "0.0 ms" not in md

    def test_time_slot_fallback_si_no_alcanza_minimos(self) -> None:
        window = TimeOfDayWindow(start="19:00", end="22:30")
        slots = {
            "local": TimeSlotBaseline(
                provider="local",
                global_baseline=HistoricalBaseline("local", 30, 5.0, 1.0, 40),
                slot_baseline=HistoricalBaseline("local", 30, 8.0, 1.0, 3),
                window=window,
                in_peak=True,
                distinct_days=1,
                min_samples=10,
                min_days=5,
            )
        }
        md = render_run_to_markdown(_run(), time_slot_baselines=slots)
        assert "| local | 5.0 ms | — | 3 | 1 | global (fallback) |" in md

    def test_burst_con_referencia_historica(self) -> None:
        stats = BurstLatencyStats(
            provider="riot_international",
            family="ipv4",
            requested_count=30,
            received_samples=29,
            p95_ms=90.0,
            max_ms=120.0,
            avg_ms=80.0,
        )
        baseline = BurstPercentileBaseline(
            provider="riot_international",
            period_days=30,
            p95_of_max_ms=100.0,
            sample_count=5,
            min_runs=3,
            min_samples_per_run=15,
        )
        md = render_run_to_markdown(_run(), burst_stats=stats, burst_baseline=baseline)
        assert "## Burst internacional" in md
        assert "**p95:** 90.0 ms" in md
        assert "29/30 (ipv4)" in md
        assert "100.0 ms" in md
        assert "(n=5 corridas)" in md

    def test_burst_p95_ausente_no_es_cero(self) -> None:
        stats = BurstLatencyStats(
            provider="riot_international",
            family="ipv4",
            requested_count=30,
            received_samples=4,
            p95_ms=None,
            max_ms=None,
            avg_ms=None,
        )
        md = render_run_to_markdown(_run(), burst_stats=stats)
        assert "**p95:** —" in md
        assert "**p95:** 0" not in md


# ── Desglose del score ──────────────────────────────────────────────────


class TestRenderScoreBreakdown:
    def test_desglose_con_redistribucion(self) -> None:
        breakdown = NetworkScoreBreakdown(
            components=(
                NetworkScoreComponent(
                    "riot_latency", 0.35, 80.0, detail="riot_international"
                ),
                NetworkScoreComponent("packet_loss", 0.25, 100.0),
                NetworkScoreComponent("jitter", 0.20, 100.0),
                NetworkScoreComponent("internet_health", 0.15, None),
                NetworkScoreComponent("local_stability", 0.05, 100.0),
            ),
            total_score=92,
        )
        md = render_run_to_markdown(_run(), score_breakdown=breakdown)
        assert "## Desglose del score" in md
        # Peso efectivo de Riot: 35/85 = 41.2%; internet sin datos: 0.0%.
        # La fuente del componente Riot queda visible (proxy vs game server).
        assert (
            "Latencia a Riot vs baseline (riot_international) | 35% | 80/100 | 41.2%"
            in md
        )  # noqa: E501
        assert "Salud de Internet (DNS públicos) | 15% | — | 0.0%" in md

    def test_sin_desglose_no_seccion(self) -> None:
        md = render_run_to_markdown(_run())
        assert "Desglose del score" not in md


# ── Resumen ejecutivo ───────────────────────────────────────────────────


class TestRenderSummary:
    def test_evidencia_peor_loss_y_jitter(self) -> None:
        probes = [
            _probe(
                provider="cloudflare",
                stats=_stats(avg=20.0, mn=18.0, mx=22.0, jitter=25.0, loss=5.0),
            )
        ]
        md = render_run_to_markdown(_run(probes=probes))
        assert "peor packet loss: cloudflare (ipv4) 5.0%" in md
        assert "peor jitter: cloudflare (ipv4) 25.0 ms" in md

    def test_sin_game_server_declara_proxy(self) -> None:
        md = render_run_to_markdown(_run(probes=[_probe()]))
        assert "Servidor de partida real:** no detectado" in md
        assert "proxy internacional" in md

    def test_alcance_explicito_sin_otras_pruebas(self) -> None:
        md = render_run_to_markdown(_run())
        assert "no incluye partida en vivo" in md
        assert "bufferbloat" in md
