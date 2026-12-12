"""Tests de R5: análisis puro, VOs, config y helpers de UI (sin red ni Tk)."""

from __future__ import annotations

import statistics
from datetime import datetime

import pytest

from gnd.analysis.bufferbloat import (
    build_target_result,
    classify_delta,
    compute_phase_stats,
    merge_phase_probes,
    overall_grade,
)
from gnd.application.bufferbloat import BufferbloatConfig
from gnd.config import Bufferbloat as BufferbloatSettings
from gnd.models.bufferbloat import (
    BufferbloatPhaseStats,
    BufferbloatResult,
    BufferbloatTargetResult,
)
from gnd.models.latency_stats import LatencyStats
from gnd.models.probe_result import ProbeOutcomeKind, ProbeResult
from gnd.models.speed_test import SpeedTestResult
from gnd.ui.bufferbloat_section import (
    _load_lines,
    _phase_rows,
    _target_title,
    _visible_explanation,
)

TS = datetime(2026, 12, 9, 20, 0, 0)


def _probe(
    provider: str, avg: float, *, rtts: tuple[float, ...] | None = None
) -> ProbeResult:
    if rtts is not None:
        stats = LatencyStats(
            avg_ms=statistics.fmean(rtts),
            min_ms=min(rtts),
            max_ms=max(rtts),
            jitter_ms=1.0,
            packet_loss_pct=0.0,
            samples=len(rtts),
            rtt_ms=rtts,
        )
    else:
        stats = LatencyStats(
            avg_ms=avg,
            min_ms=max(0.0, avg - 2.0),
            max_ms=avg + 5.0,
            jitter_ms=1.0,
            packet_loss_pct=0.0,
            samples=10,
        )
    return ProbeResult(
        target_name="t",
        target_ip="10.0.0.1",
        provider=provider,
        outcome=ProbeOutcomeKind.SUCCESS,
        stats=stats,
        timestamp=TS,
    )


def _timeout_probe(provider: str) -> ProbeResult:
    return ProbeResult(
        target_name="t",
        target_ip="10.0.0.1",
        provider=provider,
        outcome=ProbeOutcomeKind.TIMEOUT,
        stats=None,
        timestamp=TS,
    )


class TestPhaseStats:
    def test_success_sin_rtts_plomados_p95_ausente_pero_avg_presente(self):
        stats = compute_phase_stats(_probe("local", 3.0), "idle", requested=10)
        assert stats.avg_ms == 3.0
        assert stats.max_ms == 8.0
        assert stats.p95_ms is None
        assert stats.received_samples == 10
        assert stats.avg_ms is not None

    def test_success_con_rtts_plomados_p95_nearest_rank(self):
        rtts = tuple(float(v) for v in range(10, 20))  # 10..19, p95 = máximo
        stats = compute_phase_stats(_probe("local", 0, rtts=rtts), "loaded", 10)
        assert stats.p95_ms == 19.0
        assert stats.avg_ms == statistics.fmean(rtts)

    def test_p95_ausente_con_menos_del_minimo_de_rtts(self):
        stats = compute_phase_stats(
            _probe("local", 0, rtts=(10.0, 12.0)), "loaded", requested=10
        )
        assert stats.p95_ms is None
        assert stats.avg_ms == 11.0

    def test_timeout_todo_ausente_nunca_cero(self):
        stats = compute_phase_stats(_timeout_probe("local"), "idle", requested=10)
        assert stats.avg_ms is None
        assert stats.p95_ms is None
        assert stats.received_samples == 0
        assert stats.avg_ms is None


class TestMergePhaseProbes:
    def test_merge_con_rtts_recalcula_exacto(self):
        merged = merge_phase_probes(
            [
                _probe("local", 0, rtts=(10.0, 20.0)),
                _probe("local", 0, rtts=(30.0, 40.0)),
            ]
        )
        assert merged.stats is not None
        assert merged.stats.avg_ms == 25.0
        assert merged.stats.min_ms == 10.0
        assert merged.stats.max_ms == 40.0
        assert merged.stats.samples == 4
        assert merged.stats.jitter_ms == statistics.pstdev([10.0, 20.0, 30.0, 40.0])
        assert merged.stats.rtt_ms == (10.0, 20.0, 30.0, 40.0)

    def test_merge_sin_rtts_pondera_y_p95_ausente(self):
        merged = merge_phase_probes([_probe("local", 10.0), _probe("local", 30.0)])
        assert merged.stats is not None
        assert merged.stats.avg_ms == 20.0
        assert merged.stats.samples == 20
        assert merged.stats.rtt_ms == ()

    def test_merge_todo_timeout_devuelve_primero(self):
        merged = merge_phase_probes([_timeout_probe("local"), _timeout_probe("local")])
        assert merged.stats is None
        assert merged.outcome is ProbeOutcomeKind.TIMEOUT

    def test_merge_mixto_ignora_batch_fallido_en_stats(self):
        merged = merge_phase_probes([_probe("local", 10.0), _timeout_probe("local")])
        assert merged.stats is not None
        assert merged.stats.avg_ms == 10.0
        assert merged.stats.samples == 10

    def test_merge_vacio_error(self):
        with pytest.raises(ValueError, match="al menos un probe"):
            merge_phase_probes([])


class TestClassify:
    @pytest.mark.parametrize(
        ("delta", "expected"),
        [
            (None, "sin_datos"),
            (-50.0, "bajo"),
            (0.0, "bajo"),
            (9.9, "bajo"),
            (10.0, "moderado"),
            (29.9, "moderado"),
            (30.0, "alto"),
            (250.0, "alto"),
        ],
    )
    def test_bordes(self, delta, expected):
        assert (
            classify_delta(delta, moderate_delta_ms=10.0, high_delta_ms=30.0)
            == expected
        )


class TestTargetResult:
    def test_deltas_derivados(self):
        target = build_target_result(
            target_name="gateway",
            target_ip="192.168.0.1",
            idle=_probe("local", 2.0),
            loaded=_probe("local", 42.0),
            recovery=_probe("local", 3.0),
            requested=10,
        )
        assert target.delta_avg_ms == 40.0
        assert target.recovery_delta_avg_ms == 1.0
        assert target.delta_p95_ms is None  # sin RTTs plomados

    def test_delta_none_si_una_fase_falla(self):
        target = build_target_result(
            target_name="gateway",
            target_ip="192.168.0.1",
            idle=_probe("local", 2.0),
            loaded=_timeout_probe("local"),
            recovery=_probe("local", 3.0),
            requested=10,
        )
        assert target.delta_avg_ms is None

    def test_overall_es_el_peor_target(self):
        bajo = build_target_result(
            target_name="x",
            target_ip="1.1.1.1",
            idle=_probe("riot_international", 80.0),
            loaded=_probe("riot_international", 85.0),
            recovery=_probe("riot_international", 80.0),
            requested=10,
        )
        alto = build_target_result(
            target_name="gateway",
            target_ip="192.168.0.1",
            idle=_probe("local", 2.0),
            loaded=_probe("local", 90.0),
            recovery=_probe("local", 2.0),
            requested=10,
        )
        assert (
            overall_grade((bajo, alto), moderate_delta_ms=10.0, high_delta_ms=30.0)
            == "alto"
        )
        assert (
            overall_grade((), moderate_delta_ms=10.0, high_delta_ms=30.0) == "sin_datos"
        )


class TestValidaciones:
    def test_phase_invalida(self):
        with pytest.raises(ValueError, match="phase"):
            BufferbloatPhaseStats(
                provider="local",
                phase="turbo",
                avg_ms=1.0,
                p95_ms=None,
                max_ms=1.0,
                jitter_ms=0.0,
                packet_loss_pct=0.0,
                received_samples=1,
                requested_samples=1,
            )

    def test_p95_mayor_que_max(self):
        with pytest.raises(ValueError, match="p95_ms"):
            BufferbloatPhaseStats(
                provider="local",
                phase="idle",
                avg_ms=1.0,
                p95_ms=9.0,
                max_ms=5.0,
                jitter_ms=0.0,
                packet_loss_pct=0.0,
                received_samples=1,
                requested_samples=1,
            )

    def test_grade_invalido_y_providers_duplicados(self):
        target = build_target_result(
            target_name="gateway",
            target_ip="192.168.0.1",
            idle=_probe("local", 2.0),
            loaded=_probe("local", 3.0),
            recovery=_probe("local", 2.0),
            requested=10,
        )
        with pytest.raises(ValueError, match="grade"):
            BufferbloatResult(
                targets=(target,),
                load=None,
                load_available=True,
                samples_per_phase=10,
                grade="catastrofico",
            )
        with pytest.raises(ValueError, match="duplicados"):
            BufferbloatResult(
                targets=(target, target),
                load=None,
                load_available=True,
                samples_per_phase=10,
                grade="bajo",
            )

    def test_target_con_fases_cruzadas(self):
        stats = compute_phase_stats(_probe("local", 2.0), "loaded", requested=10)
        with pytest.raises(ValueError, match="idle"):
            BufferbloatTargetResult(
                provider="local",
                target_name="gateway",
                target_ip="192.168.0.1",
                idle=stats,
                loaded=stats,
                recovery=stats,
            )


class TestConfig:
    def test_defaults_apagados(self):
        settings = BufferbloatSettings()
        assert settings.enabled is False
        assert settings.samples_per_phase == 10
        assert settings.moderate_delta_ms == 10.0
        assert settings.high_delta_ms == 30.0

    def test_config_requiere_minimo_3_muestras(self):
        with pytest.raises(ValueError, match="samples_per_phase"):
            BufferbloatConfig(samples_per_phase=2)

    def test_config_umbrales_ordenados(self):
        with pytest.raises(ValueError, match="moderate_delta_ms"):
            BufferbloatConfig(moderate_delta_ms=30.0, high_delta_ms=10.0)


def _result_para_formatter() -> BufferbloatResult:
    target = build_target_result(
        target_name="gateway",
        target_ip="192.168.0.1",
        idle=_probe("local", 2.0),
        loaded=_probe("local", 42.0, rtts=tuple(40.0 + i for i in range(10))),
        recovery=_probe("local", 3.0),
        requested=10,
    )
    load = SpeedTestResult(
        latency_ms=15.0,
        jitter_ms=2.0,
        download_mbps=100.0,
        upload_mbps=50.0,
        packet_loss_pct=0.0,
        server_name="S",
        server_country="C",
        isp="ISP",
    )
    return BufferbloatResult(
        targets=(target,),
        load=load,
        load_available=True,
        samples_per_phase=10,
        grade="alto",
        explanation=("línea de explicación",),
    )


class TestSectionRows:
    """Helpers puros de la UI estructurada (tabla por destino)."""

    def test_titulo_legible_para_provider_conocido_y_crudo_para_otro(self):
        target = _result_para_formatter().targets[0]
        assert _target_title(target) == "Router local"

    def test_filas_delta_vs_reposo_y_ausente_como_guion(self):
        rows = _phase_rows(_result_para_formatter().targets[0])
        assert [r[0] for r in rows] == ["reposo", "carga", "recuperación"]
        # reposo: Δ no aplica; carga: 44.5-2.0; recuperación: 3.0-2.0.
        assert rows[0][7:] == ("--", "--")
        assert rows[1][7] == "+42.5"
        assert rows[2][7] == "+1.0"
        # Sin p95 en reposo (sin RTTs plomados) el Δ p95 es ausente, no 0.
        assert rows[1][8] == "--"
        assert rows[1][6] == "10/10"

    def test_carga_en_dos_renglones_y_ausente_sin_inventar(self):
        result = _result_para_formatter()
        assert _load_lines(result) == (
            "Bajada  100.0 Mbps",
            "Subida  50.0 Mbps",
        )
        sin_carga = BufferbloatResult(
            targets=(), load=None, load_available=False, samples_per_phase=10
        )
        assert _load_lines(sin_carga) == ("No disponible", "")

    def test_explicacion_visible_no_repite_la_carga_del_resumen(self):
        result = _result_para_formatter()
        visible = _visible_explanation(result)
        assert "Carga lograda" not in visible
        assert "línea de explicación" in visible
