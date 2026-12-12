"""Agregacion pura de muestras de monitoreo en estadisticas por hop.

Logica testeable sin red, sin reloj, sin subprocess (EP §4). La extraccion
en modulo separado sigue el patron de `network.real_traceroute_runner.
detect_culprit_hop` (logica pura expuesta para tests directos).

Agregacion por ``hop_number`` (posicion TTL en la ruta), NO por IP:
- En una misma ruta, el hop en la posicion TTL=N puede mostrar IPs
  distintos entre muestras por ECMP / load balancing en routers
  intermedios. La posicion TTL es estable para el mismo target.
- WinMTR usa el mismo criterio (agrupa por hop_number).

Para el campo ``HopStats.ip`` (informacion, no clave de agregacion) se
usa la MODA de los IPs observados para los hops que respondieron. Si
nunca respondio, ``ip=None``. Lo mismo para ``hostname``.

Jitter (nomenclatura del proyecto, alineada con TECHNICAL_SPEC.md §1):
desviacion estandar de los RTTs que respondieron. Si hay una sola
muestra, jitter=0.0 (no hay variabilidad medible). Si hay 0 muestras,
como todo hop_stats tiene al menos 1 muestra total (invariante del
modelo), success_count==0 -> best/worst/avg=None, jitter=0.0.
"""

from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Iterable

from gnd.models.monitoring import HopStats, MonitoringSample


def aggregate_hops(samples: Iterable[MonitoringSample]) -> list[HopStats]:
    """Agrega muestras en estadisticas por hop_number.

    Args:
        samples: iterable de muestras (mismo hop_number == misma posicion
            TTL en la ruta). El iterable puede contener muestras en
            cualquier orden; el resultado se ordena por hop_number.

    Returns:
        Lista de ``HopStats`` ordenada por hop_number ascendente.
        Una entrada por hop_number observado. Si el iterable es vacio,
        devuelve [] (el caller decide si eso es un error o sesion abortada).
    """
    # Agrupar por hop_number. Para cada hop_number, registramos:
    # - las rtts que respondieron (no None)
    # - cuantas muestras totales observamos (denominador del loss_pct)
    # - IPs y hostnames observados (para MODA en HopStats.ip/hostname)
    #   que llegan del caller via otra estructura; este agregador puro
    #   no tiene acceso a IP/hostname (MonitoringSample no los tiene).
    #   Solucion: la estructuracion de HopStats.ip/hostname la arma el
    #   orquestador (RouteMonitor) que tiene los TracerouteHop.models
    #   con IP. Esta funcion `aggregate_hops` se limita a los campos
    #   que si estan en MonitoringSample: hop_number y rtt_ms.
    grouped: dict[int, list[float | None]] = {}
    for s in samples:
        grouped.setdefault(s.hop_number, []).append(s.rtt_ms)

    result: list[HopStats] = []
    for hop_number in sorted(grouped.keys()):
        rtts_with_none = grouped[hop_number]
        samples_total = len(rtts_with_none)
        successes = [r for r in rtts_with_none if r is not None]
        success_count = len(successes)

        if success_count == 0:
            result.append(
                HopStats(
                    hop_number=hop_number,
                    ip=None,  # el orquestador postprocesa para setear la moda
                    hostname=None,
                    best_ms=None,
                    worst_ms=None,
                    avg_ms=None,
                    jitter_ms=0.0,
                    loss_pct=100.0,
                    samples=samples_total,
                    success_count=0,
                )
            )
            continue

        best = min(successes)
        worst = max(successes)
        avg = statistics.fmean(successes)
        # Jitter = desviacion estandar. Con 1 sample no se puede calcular
        # (statistics.stdev() lanza), y por definicion jitter=0 sin
        # variabilidad observable.
        jitter = statistics.stdev(successes) if success_count > 1 else 0.0
        loss_pct = 100.0 * (samples_total - success_count) / samples_total

        result.append(
            HopStats(
                hop_number=hop_number,
                ip=None,
                hostname=None,
                best_ms=best,
                worst_ms=worst,
                avg_ms=avg,
                jitter_ms=jitter,
                loss_pct=loss_pct,
                samples=samples_total,
                success_count=success_count,
            )
        )

    return result


def fill_ip_hostname_mode(
    stats: list[HopStats],
    per_hop_observations: dict[int, list[tuple[str | None, str | None]]],
) -> list[HopStats]:
    """Rellena ``HopStats.ip``/``hostname`` con la MODA de observaciones.

    El ``RouteMonitor`` orquestador tiene, por cada hop_number, una lista
    de (ip, hostname) observados a lo largo de las muestras (uno por
    muestra donde ese hop respondio). Esta funcion selecciona la
    (ip, hostname) mas frecuente y reconstruye cada ``HopStats``.

    Mantiene la inmutabilidad: como ``HopStats`` es frozen=True, no
    mutamos in place. Creamos copias con dataclasses.replace.

    Args:
        stats: lista de HopStats con ip=None, hostname=None (lo que
            devuelve `aggregate_hops`).
        per_hop_observations: dict hop_number -> lista de (ip, hostname)
            observados cuando respondio. Los (None, None) se ignoran
            (no se observo IP en esa muestra).

    Returns:
        Nueva lista de HopStats con ip/hostname seteados cuando hubo
        observaciones (no None). Si para un hop_number no hay
        observaciones (todas las muestras fueron timeout), ip=None y
        hostname=None se mantienen.
    """
    # Import local para evitar dependency cycle en tests que solo testean
    # aggregate_hops.
    from dataclasses import replace

    result: list[HopStats] = []
    for hs in stats:
        obs = per_hop_observations.get(hs.hop_number, [])
        # Filtrar observaciones con ip None (timeout en ese sample).
        valid = [(ip, hn) for ip, hn in obs if ip is not None]
        if valid:
            # Moda: par (ip, hostname) mas frecuente. Counter sobre tuple
            # hace exactamente esto.
            ip_mode, hostname_mode = Counter(valid).most_common(1)[0][0]
        else:
            ip_mode, hostname_mode = None, None
        result.append(replace(hs, ip=ip_mode, hostname=hostname_mode))
    return result
