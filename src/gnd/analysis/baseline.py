"""Calculo de baseline historico por provider.

TECHNICAL_SPEC.md §4.1: la comparacion usa avg + k*stddev (no promedio
simple) para evitar falsos positivos por fluctuacion normal de red.
Regla clave (§3): jamas mezclar providers — riot_international !=
riot_cdn_local != riot_game_server.

Compatibilidad de lectura R1: las filas historicas guardadas con el
provider legacy (``riot_public``) se pueden asignar en lectura al
provider nuevo cuyo grupo de hosts contiene su ``target_ip``
persistido, sin migracion de datos. Quien llama aporta el provider
legacy y los hosts de cada grupo — este modulo no hardcodea
conocimiento de ningun juego.

Baseline por franja horaria (R3, report-only): ``compute_time_slot_baseline``
compara el global contra la franja (ventana pico o su complementaria) que
contiene al run de referencia. La franja solo es efectiva con mínimos de
muestras y días distintos; debajo de eso, efectivo = global. No alimenta
score ni motor en R3 — solo se muestra en Historical Comparison.

Normalizacion del score (§4.2), documentada en codigo (ENGINEERING_PRINCIPLES.md §1.4):
  Cada componente se mapea a un valor 0-100 usando la formula documentada
  en cada funcion normalize_*. El score final es la suma ponderada de estos
  valores normalizados segun la tabla de pesos del spec.
"""

from __future__ import annotations

import sqlite3
import statistics
from collections.abc import Collection
from datetime import datetime, timedelta

from gnd.analysis.burst import BURST_PERCENTILE, percentile_nearest_rank
from gnd.models.burst_latency import BurstPercentileBaseline
from gnd.models.historical_baseline import (
    HistoricalBaseline,
    TimeOfDayWindow,
    TimeSlotBaseline,
)

# k por defecto para la regla avg + k*stddev (TECHNICAL_SPEC.md §4.1).
# Un probe se marca como anomalo si su latencia > avg + DEVIATION_FACTOR * stddev.
DEVIATION_FACTOR: float = 2.0


def compute_baseline(
    conn: sqlite3.Connection,
    provider: str,
    period_days: int = 30,
    *,
    now: datetime | None = None,
    legacy_provider: str | None = None,
    legacy_hosts: Collection[str] | None = None,
) -> HistoricalBaseline:
    """Computa el baseline historico de latencia para un provider.

    Solo usa probes con outcome='SUCCESS' dentro del periodo dado.
    Nunca mezcla providers — TECHNICAL_SPEC.md §3.

    Args:
        conn: conexion SQLite con la tabla probe_results.
        provider: clave del provider ('local', 'google',
            'riot_international', etc.).
        period_days: ventana historica en dias (default 30).
        now: instante de referencia para el calculo del cutoff (inyectable
             para tests deterministas, EP §4).
        legacy_provider: si se aporta junto con ``legacy_hosts``, las
            filas historicas con ese provider cuyo ``target_ip``
            pertenece a ``legacy_hosts`` se incluyen en este baseline
            (compatibilidad de lectura R1, sin migracion ni doble
            conteo: una fila solo puede pertenecer a un grupo).
        legacy_hosts: hosts/targets del grupo nuevo (valores que
            ``target_ip`` guarda en filas historicas — el host original
            pasado al runner). Vacio/None = sin alias legacy.

    Returns:
        HistoricalBaseline con avg_ms, stddev_ms y sample_count.
        Si no hay samples, devuelve zeros (no falla).
    """
    ref = now or datetime.now()
    cutoff = (ref - timedelta(days=period_days)).isoformat()
    rows = _fetch_samples(
        conn,
        provider,
        cutoff,
        legacy_provider=legacy_provider,
        legacy_hosts=legacy_hosts,
    )
    return _baseline_from_samples(provider, period_days, [r[0] for r in rows])


def _provider_condition(
    provider: str,
    legacy_provider: str | None,
    legacy_hosts: Collection[str] | None,
) -> tuple[str, tuple[object, ...]]:
    """Fragmento SQL de provider (+ alias legacy R1) y sus parámetros."""
    hosts = tuple(dict.fromkeys(h for h in (legacy_hosts or ()) if h))
    if legacy_provider and hosts:
        placeholders = ",".join("?" * len(hosts))
        return (
            f"(provider = ? OR (provider = ? AND target_ip IN ({placeholders})))",
            (provider, legacy_provider, *hosts),
        )
    return "(provider = ?)", (provider,)


def _window_condition(
    window: TimeOfDayWindow, *, inside_peak: bool
) -> tuple[str, tuple[str, ...]]:
    """Fragmento SQL ``[start, end)`` (o su complementaria) sobre ``timestamp``."""
    expr = "strftime('%H:%M', timestamp)"
    start, end = window.start, window.end
    if inside_peak:
        if not window.wraps_midnight:
            return f"AND ({expr} >= ? AND {expr} < ?)", (start, end)
        return f"AND ({expr} >= ? OR {expr} < ?)", (start, end)
    if not window.wraps_midnight:
        return f"AND ({expr} < ? OR {expr} >= ?)", (start, end)
    return f"AND ({expr} >= ? AND {expr} < ?)", (end, start)


def _fetch_samples(
    conn: sqlite3.Connection,
    provider: str,
    cutoff: str,
    *,
    legacy_provider: str | None = None,
    legacy_hosts: Collection[str] | None = None,
    window_sql: str = "",
    window_params: Collection[str] = (),
) -> list[tuple[float, str | None]]:
    """Muestras SUCCESS ``(avg_ms, date(timestamp))`` desde el cutoff."""
    condition, condition_params = _provider_condition(
        provider, legacy_provider, legacy_hosts
    )
    rows = conn.execute(
        f"""SELECT avg_ms, date(timestamp) FROM probe_results
           WHERE {condition}
             AND outcome = 'SUCCESS'
             AND timestamp >= ?
             {window_sql}
           ORDER BY timestamp""",
        (*condition_params, cutoff, *window_params),
    ).fetchall()
    return [(float(r[0]), r[1]) for r in rows if r[0] is not None]


def _baseline_from_samples(
    provider: str, period_days: int, samples: list[float]
) -> HistoricalBaseline:
    if not samples:
        return HistoricalBaseline(
            provider=provider,
            period_days=period_days,
            avg_ms=0.0,
            stddev_ms=0.0,
            sample_count=0,
        )
    avg = statistics.mean(samples)
    # stddev requiere al menos 2 samples; con 1 sample, stddev = 0.
    stddev = statistics.stdev(samples) if len(samples) > 1 else 0.0
    return HistoricalBaseline(
        provider=provider,
        period_days=period_days,
        avg_ms=avg,
        stddev_ms=stddev,
        sample_count=len(samples),
    )


def compute_time_slot_baseline(
    conn: sqlite3.Connection,
    provider: str,
    *,
    period_days: int = 30,
    window: TimeOfDayWindow,
    reference: datetime,
    global_baseline: HistoricalBaseline | None = None,
    min_samples: int = 10,
    min_days: int = 5,
    legacy_provider: str | None = None,
    legacy_hosts: Collection[str] | None = None,
) -> TimeSlotBaseline:
    """Baseline de la franja que contiene a ``reference`` vs global (R3).

    La franja es la ventana pico ``[window.start, window.end)`` si
    ``reference`` cae en ella, o su complementaria en caso contrario.
    Solo incluye probes ``SUCCESS`` (nunca ceros por medición fallida,
    Regla 4.1) dentro de ``period_days`` contados desde ``reference``,
    con el mismo alias legacy R1 que ``compute_baseline``. Devuelve el
    VO crudo: ``uses_time_slot`` aplica los
    mínimos (``min_samples`` muestras y ``min_days`` días distintos);
    si no se aporta ``global_baseline`` se calcula con la misma
    referencia para que ambos compartan período.
    """
    if min_samples < 1:
        raise ValueError(f"min_samples debe ser >= 1, fue {min_samples}")
    if min_days < 1:
        raise ValueError(f"min_days debe ser >= 1, fue {min_days}")
    if global_baseline is None:
        global_baseline = compute_baseline(
            conn,
            provider,
            period_days,
            now=reference,
            legacy_provider=legacy_provider,
            legacy_hosts=legacy_hosts,
        )
    cutoff = (reference - timedelta(days=period_days)).isoformat()
    in_peak = window.contains_moment(reference)
    window_sql, window_params = _window_condition(window, inside_peak=in_peak)
    rows = _fetch_samples(
        conn,
        provider,
        cutoff,
        legacy_provider=legacy_provider,
        legacy_hosts=legacy_hosts,
        window_sql=window_sql,
        window_params=window_params,
    )
    slot_baseline = _baseline_from_samples(provider, period_days, [r[0] for r in rows])
    distinct_days = len({day for _avg, day in rows if day is not None})
    return TimeSlotBaseline(
        provider=provider,
        global_baseline=global_baseline,
        slot_baseline=slot_baseline,
        window=window,
        in_peak=in_peak,
        distinct_days=distinct_days,
        min_samples=min_samples,
        min_days=min_days,
    )


def compute_burst_percentile_baseline(
    conn: sqlite3.Connection,
    provider: str,
    *,
    period_days: int = 30,
    now: datetime | None = None,
    family: str = "ipv4",
    min_samples_per_run: int,
    min_runs: int = 3,
    legacy_provider: str | None = None,
    legacy_hosts: Collection[str] | None = None,
) -> BurstPercentileBaseline:
    """Baseline de percentiles R4 solo desde corridas burst previas.

    La DB solo persiste agregados por probe, así que la serie histórica
    es `max_ms` por corrida. Solo cuentan filas SUCCESS de la familia
    pedida con `samples >= min_samples_per_run` (descarta los probes
    normales de ping_count, que no son ráfagas), con el mismo alias
    legacy R1 que `compute_baseline`. Devuelve el VO crudo:
    `uses_baseline` aplica `min_runs`; el p95 de la serie es
    nearest-rank y referencia al máximo actual, nunca al promedio.
    """
    if min_samples_per_run < 1:
        raise ValueError(
            f"min_samples_per_run debe ser >= 1, fue {min_samples_per_run}"
        )
    if min_runs < 1:
        raise ValueError(f"min_runs debe ser >= 1, fue {min_runs}")
    ref = now or datetime.now()
    cutoff = (ref - timedelta(days=period_days)).isoformat()
    condition, condition_params = _provider_condition(
        provider, legacy_provider, legacy_hosts
    )
    rows = conn.execute(
        f"""SELECT max_ms FROM probe_results
           WHERE {condition}
             AND outcome = 'SUCCESS'
             AND family = ?
             AND samples >= ?
             AND timestamp >= ?
           ORDER BY timestamp""",
        (*condition_params, family, min_samples_per_run, cutoff),
    ).fetchall()
    maxima = [float(r[0]) for r in rows if r[0] is not None]
    return BurstPercentileBaseline(
        provider=provider,
        period_days=period_days,
        p95_of_max_ms=percentile_nearest_rank(maxima, BURST_PERCENTILE),
        sample_count=len(maxima),
        min_runs=min_runs,
        min_samples_per_run=min_samples_per_run,
    )


def is_anomaly(
    latency_ms: float,
    baseline: HistoricalBaseline,
    *,
    factor: float = DEVIATION_FACTOR,
) -> bool:
    """Determina si una latencia es anomala segun la regla avg + k*stddev.

    Un valor se marca como anomalo si:
        latency_ms > baseline.avg_ms + (factor * baseline.stddev_ms)

    Si baseline.sample_count == 0, siempre retorna False (sin datos = sin
    juicio, no anomalía).
    """
    if baseline.sample_count == 0:
        return False
    threshold = baseline.avg_ms + (factor * baseline.stddev_ms)
    return latency_ms > threshold
