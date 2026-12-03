"""Tests del assessment en vivo de 120 s (Fase 16.1).

Cubren el objetivo central: **no producir veredictos falsos**.

- Un pico aislado no puede ser ``no_ranked``.
- Un baseline ICMP/TCP no se usa: solo sesiones live (misma base).
- Con pocas ventanas no se declara ``estable``.
- Un jugador con RTT alto pero estable no recibe un falso ``riesgo``.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

import pytest

from gnd.application.live_assessment import (
    LiveAssessmentConfig,
    LiveAssessmentSnapshot,
    assess_live_match,
    collect_live_samples,
)
from gnd.models.game_latency import GameLatencySample
from gnd.models.live_assessment import LiveAssessment
from gnd.models.live_match_session import LiveMatchSession


def _sample(
    rtt: float,
    *,
    max_ms: float | None = None,
    jitter: float | None = None,
    loss: float | None = None,
    game_time: int | None = None,
) -> GameLatencySample:
    return GameLatencySample(
        rtt_ms=rtt,
        latency_max_ms=max_ms,
        jitter_ms=jitter,
        packet_loss_pct=loss,
        game_time_ms=game_time,
        observed_at=datetime(2026, 12, 1, 20, 0, 0),
    )


def _samples(
    count: int,
    *,
    rtt: float = 78.0,
    max_ms: float | None = None,
    jitter: float | None = 8.0,
    loss: float | None = 0.0,
) -> list[GameLatencySample]:
    return [
        _sample(
            rtt,
            max_ms=max_ms if max_ms is not None else rtt,
            jitter=jitter,
            loss=loss,
            game_time=i,
        )
        for i in range(count)
    ]


def _session(avg_ms: float, *, samples: int = 60) -> LiveMatchSession:
    return LiveMatchSession(
        game_server_ip="192.207.0.8",
        precision_tier="exact_ip",
        region_tag="NA1",
        started_at=datetime(2026, 11, 29, 20, 0, 0),
        ended_at=datetime(2026, 11, 29, 20, 30, 0),
        samples_count=samples,
        latency_avg_ms=avg_ms,
    )


class TestVeredictos:
    def test_sin_datos(self):
        result = assess_live_match([])
        assert result.verdict == "sin_datos"
        assert result.windows == 0
        assert result.avg_rtt_ms is None
        assert result.reasons

    def test_insuficiente_por_pocas_ventanas(self):
        result = assess_live_match(_samples(2))
        assert result.verdict == "insuficiente"
        assert "mínimo 4" in result.reasons[0]

    def test_insuficiente_por_cobertura_baja(self):
        config = LiveAssessmentConfig(
            min_windows=2, confident_windows=8, min_coverage_ratio=0.8
        )
        result = assess_live_match(_samples(4), config=config)
        assert result.verdict == "insuficiente"
        assert result.coverage_ratio < 0.8

    def test_estable_con_ventanas_suficientes(self):
        result = assess_live_match(_samples(12))
        assert result.verdict == "estable"
        assert result.windows == 12
        assert result.avg_rtt_ms == pytest.approx(78.0)
        assert result.baseline_avg_ms is None

    def test_riesgo_por_rtt_elevado(self):
        result = assess_live_match(_samples(12, rtt=150.0))
        assert result.verdict == "riesgo"
        assert any("RTT promedio 150" in reason for reason in result.reasons)

    def test_no_ranked_por_rtt_sostenido(self):
        result = assess_live_match(_samples(12, rtt=250.0))
        assert result.verdict == "no_ranked"
        assert any("RTT promedio 250" in reason for reason in result.reasons)

    def test_no_ranked_por_packet_loss(self):
        samples = _samples(12, loss=5.0)
        result = assess_live_match(samples)
        assert result.verdict == "no_ranked"
        assert result.median_loss_pct == pytest.approx(5.0)

    def test_no_ranked_por_picos_sostenidos(self):
        samples = _samples(12)
        for sample in samples[:5]:
            samples[samples.index(sample)] = replace(sample, latency_max_ms=300.0)
        result = assess_live_match(samples)
        assert result.verdict == "no_ranked"
        assert result.windows_over_spike_threshold == 5
        assert result.spike_ratio == pytest.approx(5 / 12)


class TestFalsosPositivos:
    def test_pico_aislado_no_es_no_ranked(self):
        samples = _samples(12, rtt=90.0)
        samples[0] = replace(samples[0], rtt_ms=400.0, latency_max_ms=400.0)
        result = assess_live_match(samples)
        assert result.verdict == "riesgo"
        assert result.verdict != "no_ranked"
        assert any("pico severo" in reason for reason in result.reasons)

    def test_baseline_alto_no_dispara_falso_positivo(self):
        prior = [_session(150.0) for _ in range(3)]
        result = assess_live_match(_samples(12, rtt=160.0), prior_sessions=prior)
        assert result.verdict == "estable"
        assert result.baseline_avg_ms == pytest.approx(150.0)
        assert result.baseline_sessions == 3

    def test_baseline_bajo_si_genera_riesgo(self):
        prior = [_session(40.0) for _ in range(3)]
        result = assess_live_match(_samples(12, rtt=140.0), prior_sessions=prior)
        assert result.verdict == "riesgo"
        assert result.baseline_avg_ms == pytest.approx(40.0)

    def test_baseline_insuficiente_no_se_usa(self):
        prior = [_session(40.0), _session(42.0)]
        result = assess_live_match(_samples(12, rtt=140.0), prior_sessions=prior)
        assert result.baseline_avg_ms is None
        assert result.baseline_sessions == 2
        assert result.verdict == "riesgo"  # cae al umbral absoluto

    def test_pocas_ventanas_no_declara_estable(self):
        result = assess_live_match(_samples(5))
        assert result.verdict == "insuficiente"

    def test_pocas_ventanas_con_senal_fuerte_es_riesgo(self):
        result = assess_live_match(_samples(5, rtt=250.0))
        assert result.verdict == "riesgo"
        assert result.verdict != "no_ranked"

    def test_conectividad_false_es_no_ranked(self):
        result = assess_live_match([], connectivity_ok=False)
        assert result.verdict == "no_ranked"
        assert any("sin conectividad" in reason for reason in result.reasons)

    def test_conectividad_none_no_penaliza(self):
        result = assess_live_match(_samples(12), connectivity_ok=None)
        assert result.verdict == "estable"

    def test_deduplica_por_game_time(self):
        sample = _sample(78.0, game_time=1)
        result = assess_live_match([sample, sample, sample])
        assert result.windows == 1


class TestModelo:
    def test_rechaza_verdict_invalido(self):
        result = assess_live_match(_samples(12))
        with pytest.raises(ValueError, match="verdict inválido"):
            replace(result, verdict="perfecto")

    def test_rechaza_coverage_inconsistente(self):
        result = assess_live_match(_samples(12))
        with pytest.raises(ValueError, match="coverage_ratio"):
            replace(result, coverage_ratio=0.5)

    def test_rechaza_spike_ratio_inconsistente(self):
        result = assess_live_match(_samples(12))
        with pytest.raises(ValueError, match="spike_ratio"):
            replace(result, spike_ratio=0.5)

    def test_rechaza_windows_cero_con_metricas(self):
        result = assess_live_match([])
        with pytest.raises(ValueError, match="métricas deben ser None"):
            replace(result, windows=0, avg_rtt_ms=78.0)

    def test_rechaza_reasons_vacio(self):
        result = assess_live_match(_samples(12))
        with pytest.raises(ValueError, match="reasons"):
            replace(result, reasons=())

    def test_config_rechaza_orden_invalido(self):
        with pytest.raises(ValueError, match="rtt_caution_ms"):
            LiveAssessmentConfig(rtt_caution_ms=300.0)

    def test_config_rechaza_tope_menor_que_la_ventana(self):
        with pytest.raises(ValueError, match="max_duration_seconds"):
            LiveAssessmentConfig(duration_seconds=120.0, max_duration_seconds=60.0)

    def test_snapshot_rechaza_recent_mas_grande(self):
        overall = assess_live_match(_samples(4), duration_seconds=40.0)
        recent = assess_live_match(_samples(12))
        with pytest.raises(ValueError, match="más ventanas"):
            LiveAssessmentSnapshot(overall=overall, recent=recent)

    def test_snapshot_veredicto_operativo_es_el_peor(self):
        estable = assess_live_match(_samples(12))
        riesgo = assess_live_match(_samples(12, rtt=150.0))
        assert LiveAssessmentSnapshot(overall=estable, recent=riesgo).verdict == (
            "riesgo"
        )
        assert LiveAssessmentSnapshot(overall=riesgo, recent=estable).verdict == (
            "riesgo"
        )
        assert LiveAssessmentSnapshot(overall=estable).verdict == "estable"


class _Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.t += seconds


class _SequenceSource:
    def __init__(self, samples: list[GameLatencySample]) -> None:
        self._samples = samples
        self.calls = 0

    def latest(self, server_ip: str | None = None) -> GameLatencySample | None:
        if self.calls >= len(self._samples):
            return None
        sample = self._samples[self.calls]
        self.calls += 1
        return sample


class _NoneSource:
    def latest(self, server_ip: str | None = None) -> GameLatencySample | None:
        return None


class _RaisingSource:
    def latest(self, server_ip: str | None = None) -> GameLatencySample | None:
        raise RuntimeError("boom")


class TestCollector:
    def test_dedup_y_deadline(self):
        clock = _Clock()
        source = _SequenceSource(
            [
                _sample(78.0, game_time=1),
                _sample(78.0, game_time=1),
                _sample(80.0, game_time=2),
                _sample(82.0, game_time=3),
            ]
        )
        samples = collect_live_samples(
            source,
            duration_seconds=6.0,
            poll_seconds=2.0,
            sleep=clock.sleep,
            monotonic=clock.now,
        )
        assert [sample.game_time_ms for sample in samples] == [1, 2, 3]

    def test_cancelacion(self):
        clock = _Clock()
        source = _SequenceSource([_sample(78.0, game_time=i) for i in range(10)])
        checks = {"n": 0}

        def cancel() -> bool:
            checks["n"] += 1
            return checks["n"] > 1

        samples = collect_live_samples(
            source,
            duration_seconds=60.0,
            poll_seconds=2.0,
            sleep=clock.sleep,
            monotonic=clock.now,
            cancel=cancel,
        )
        assert len(samples) == 1

    def test_source_none_no_inventa(self):
        clock = _Clock()
        samples = collect_live_samples(
            _NoneSource(),
            duration_seconds=4.0,
            poll_seconds=2.0,
            sleep=clock.sleep,
            monotonic=clock.now,
        )
        assert samples == []

    def test_source_que_lanza_no_propaga(self):
        clock = _Clock()
        samples = collect_live_samples(
            _RaisingSource(),
            duration_seconds=4.0,
            poll_seconds=2.0,
            sleep=clock.sleep,
            monotonic=clock.now,
        )
        assert samples == []

    def test_duracion_invalida(self):
        with pytest.raises(ValueError, match="duration_seconds"):
            collect_live_samples(
                _NoneSource(),
                duration_seconds=0.0,
                sleep=lambda _: None,
                monotonic=lambda: 0.0,
            )


def test_live_assessment_es_inmutable() -> None:
    result = assess_live_match(_samples(12))
    assert isinstance(result, LiveAssessment)
    with pytest.raises((AttributeError, TypeError)):
        result.verdict = "estable"  # type: ignore[misc]
