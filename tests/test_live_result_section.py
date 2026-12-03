"""Tests de presentación de la pestaña "Partida" (Fase A).

Reglas que se verifican acá:

- Un dato ausente se muestra ``--``; no se inventa latencia.
- El panel no muestra score: ``LiveAssessment`` no genera score.
- El veredicto y sus razones quedan visibles y trazables.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

from gnd.application.live_assessment import assess_live_match
from gnd.models.game_latency import GameLatencySample
from gnd.models.live_match_session import LiveMatchSession
from gnd.ui.live_result_section import format_live_assessment


def _samples(
    count: int,
    *,
    rtt: float = 100.0,
    max_ms: float | None = None,
    jitter: float | None = 8.0,
    loss: float | None = 0.0,
    start: datetime | None = None,
) -> list[GameLatencySample]:
    base = start or datetime(2026, 12, 3, 16, 42, 58)
    return [
        GameLatencySample(
            rtt_ms=rtt,
            latency_max_ms=max_ms if max_ms is not None else rtt,
            jitter_ms=jitter,
            packet_loss_pct=loss,
            game_time_ms=i,
            observed_at=base + timedelta(seconds=10 * i),
        )
        for i in range(count)
    ]


def _session(avg_ms: float) -> LiveMatchSession:
    return LiveMatchSession(
        game_server_ip="192.207.0.8",
        region_tag="NA1",
        started_at=datetime(2026, 11, 30, 20, 0, 0),
        ended_at=datetime(2026, 11, 30, 20, 30, 0),
        samples_count=60,
        latency_avg_ms=avg_ms,
    )


def test_estable_muestra_metricas_reales_y_ventana() -> None:
    text = format_live_assessment(assess_live_match(_samples(12)))
    assert "ESTABLE" in text
    assert "12 ventanas · 2 min 00 s evaluados" in text
    assert "RTT promedio:" in text
    assert "100.0 ms" in text
    assert "RTT máximo:" in text
    assert "Jitter promedio:" in text
    assert "Pérdida de paquetes:" in text
    assert "0 de 12 ventanas" in text
    assert "16:42:58 -> 16:44:48" in text
    assert "Por qué:" in text


def test_no_muestra_score() -> None:
    """``LiveAssessment`` no genera score: el panel no debe insinuar uno."""
    text = format_live_assessment(assess_live_match(_samples(12)))
    assert "score" not in text.lower()
    assert "/100" not in text


def test_sin_datos_no_inventa_metricas() -> None:
    text = format_live_assessment(assess_live_match([]))
    assert "SIN DATOS" in text
    assert "RTT promedio" not in text
    assert "--  (no hubo ventanas usables)" in text
    assert "0 ventanas · 2 min 00 s evaluados · cobertura 0%" in text


def test_metricas_opcionales_ausentes_son_guion() -> None:
    text = format_live_assessment(
        assess_live_match(_samples(12, jitter=None, loss=None))
    )
    assert "Jitter promedio:      --" in text
    assert "Pérdida de paquetes:  --" in text


def test_baseline_compara_misma_base() -> None:
    prior = [_session(98.0) for _ in range(4)]
    text = format_live_assessment(assess_live_match(_samples(12), prior_sessions=prior))
    assert "98 ms (4 sesiones previas, +2%)" in text


def test_baseline_insuficiente_se_explica() -> None:
    prior = [_session(98.0), _session(99.0)]
    text = format_live_assessment(assess_live_match(_samples(12), prior_sessions=prior))
    assert "sin historial suficiente (2 sesiones" in text
    assert "umbrales absolutos" in text


def test_riesgo_y_no_ranked_tienen_etiqueta_propia() -> None:
    assert "RIESGO" in format_live_assessment(
        assess_live_match(_samples(12, rtt=150.0))
    )
    assert "NO JUGAR RANKED" in format_live_assessment(
        assess_live_match(_samples(12, rtt=260.0))
    )


def test_cobertura_baja_se_declara() -> None:
    text = format_live_assessment(
        assess_live_match(_samples(4), duration_seconds=120.0)
    )
    assert "4 ventanas · 2 min 00 s evaluados · cobertura 33%" in text
    assert "DATOS INSUFICIENTES" in text


def test_ventana_abierta_muestra_la_duracion_real() -> None:
    """Sin corte a los 120 s: la ventana dice cuánto se observó de verdad."""
    samples = _samples(60)
    result = assess_live_match(samples, duration_seconds=result_duration(samples))
    text = format_live_assessment(result)
    assert "60 ventanas · 10 min 00 s evaluados" in text
    assert "60 ventanas" in result.reasons[0]


def test_bloque_ultimos_120_s_cuando_la_partida_es_larga() -> None:
    samples = _samples(60)
    overall = assess_live_match(samples, duration_seconds=result_duration(samples))
    recent = assess_live_match(samples[-12:], duration_seconds=120.0)
    text = format_live_assessment(overall, recent)
    assert "Últimos 120 s:" in text
    assert "ESTABLE · 100.0 ms" in text


def test_racha_reciente_peor_aparece_en_el_titulo() -> None:
    """Una partida buena con un final malo no se muestra como 'estable' a secas."""
    samples = _samples(60)
    tail = [
        replace(sample, rtt_ms=250.0, latency_max_ms=250.0) for sample in samples[-12:]
    ]
    overall = assess_live_match(samples, duration_seconds=600.0)
    recent = assess_live_match(tail, duration_seconds=120.0)
    text = format_live_assessment(overall, recent)
    assert "ESTABLE (partida) · NO JUGAR RANKED (últimos 120 s)" in text
    assert "Por qué (últimos 120 s):" in text
    assert "RTT promedio 250 ms" in text


def result_duration(samples) -> float:  # noqa: ANN001
    """Duración observada, igual que la calcula el monitor."""
    start = samples[0].observed_at
    end = samples[-1].observed_at
    assert start is not None and end is not None
    return (end - start).total_seconds() + 10.0


def test_pico_aislado_muestra_riesgo_no_no_ranked() -> None:
    samples = _samples(12, rtt=90.0)
    samples[0] = replace(samples[0], rtt_ms=400.0, latency_max_ms=400.0)
    text = format_live_assessment(assess_live_match(samples))
    assert "RIESGO" in text
    assert "NO JUGAR RANKED" not in text
