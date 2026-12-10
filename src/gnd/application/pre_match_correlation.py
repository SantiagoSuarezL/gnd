"""Correlación histórica pre-partida vs partida real (R2, report-only).

Motivación
==========
El ``Run Diagnostics`` pre-partida (``DiagnosticRun`` + ``Recommendation``)
y el monitor en vivo (``LiveMatchSession``) miden cosas distintas, en
momentos distintos. Hasta ahora nadie los cruzaba: no hay forma de saber si
un mal diagnóstico pre-partida anticipó una mala partida, ni si el salto
internacional o el hop culpable del traceroute se relacionan con los picos
en vivo. Sin ese cruce, cualquier predicción pre-partida (Fase 16) sería
conjetura.

Este módulo hace solo la primera mitad, **report-only**:

1. **Pareo**: cada ``LiveMatchSession`` se cruza con el último
   ``DiagnosticRun`` **terminado** (``finished_at``) dentro de la ventana
   previa a ``session.started_at`` (default 15 min, configurable). Un run
   que termina después de que la partida arrancó no cuenta: no era el
   diagnóstico que el jugador tenía en pantalla al entrar.
2. **Reporte**: cobertura del pareo, la tabla de pares y correlaciones
   simples (Pearson descriptivo) + agregados por veredicto pre-partida,
   franja horaria y hop culpable vs spikes / ``latency_max_ms`` en vivo.

Sin veredicto ni predicción nueva, sin score, sin cambio de schema: lee de
``RunHistoryReader`` + ``LiveMatchSessionRepository`` existentes. El salto
internacional es el probe ``riot_international`` (post-R1) tal cual se
midió — R2 no lo compara contra baseline (eso sería R3/R4); los runs
legacy pre-R1 (``riot_public`` mezclado) figuran con internacional ``None``
porque no se puede separar qué parte era internacional y qué parte CDN.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import timedelta

from gnd.domain.ports.live_match_session_repository import (
    LiveMatchSessionRepository,
)
from gnd.domain.ports.run_history_reader import RunHistoryReader
from gnd.models.diagnostic_run import DiagnosticRun
from gnd.models.live_match_session import LiveMatchSession
from gnd.models.pre_match_correlation import (
    PRE_MATCH_VERDICTS,
    CorrelationGroupStat,
    CorrelationStat,
    PreMatchCorrelationPair,
    PreMatchCorrelationReport,
)
from gnd.models.probe_result import ProbeResult
from gnd.models.traceroute import TracerouteResult

_PROVIDER_INTERNATIONAL = "riot_international"
# El reader histórico filtra por ``started_at`` del run, pero el pareo es por
# ``finished_at``: un run que termina dentro de la ventana pudo empezar
# antes. Se lee con este margen extra previo (el cálculo igual filtra
# exacto por ``finished_at``; el margen solo completa la lectura). Un
# diagnóstico real dura segundos; 1 h es holgado.
_FETCH_MARGIN = timedelta(hours=1)


@dataclass(frozen=True)
class PreMatchCorrelationConfig:
    """Ventana de pareo y cantidad de sesiones a considerar (R2)."""

    window_minutes: float = 15.0
    sessions_limit: int = 50

    def __post_init__(self) -> None:
        if not math.isfinite(self.window_minutes) or self.window_minutes <= 0:
            raise ValueError("window_minutes debe ser finito y > 0")
        if self.sessions_limit < 1:
            raise ValueError("sessions_limit debe ser >= 1")


def _international_probe(run: DiagnosticRun) -> ProbeResult | None:
    """Probe internacional efectivo del run (``None`` si no existe).

    Contrato R1: un endpoint efectivo por ``(provider, family)``. Se
    prefiere IPv4 (la base comparable histórica) y ante duplicados el
    último, mismo criterio que ``recommendations.engine._get_probe``. Un
    probe presente pero no-SUCCESS devuelve stats ``None`` en el par: se
    excluye de correlaciones, no cuenta como 0 (Regla 4.1).
    """
    candidates = [p for p in run.probes if p.provider == _PROVIDER_INTERNATIONAL]
    if not candidates:
        return None
    ipv4 = [p for p in candidates if p.family == "ipv4"]
    pool = ipv4 if ipv4 else candidates
    return pool[-1]


def _international_traceroute(run: DiagnosticRun) -> TracerouteResult | None:
    """Traceroute al internacional (R1 lo selecciona por familia sin CDN)."""
    candidates = [
        t for t in run.traceroutes if t.target_provider == _PROVIDER_INTERNATIONAL
    ]
    if not candidates:
        return None
    ipv4 = [t for t in candidates if t.family == "ipv4"]
    pool = ipv4 if ipv4 else candidates
    return pool[-1]


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Pearson descriptivo; ``None`` con n < 3 o sin varianza en algún eje."""
    n = len(xs)
    if n < 3:
        return None
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True))
    var_x = sum((x - mean_x) ** 2 for x in xs)
    var_y = sum((y - mean_y) ** 2 for y in ys)
    if var_x == 0.0 or var_y == 0.0:
        return None
    value = num / math.sqrt(var_x * var_y)
    return max(-1.0, min(1.0, value))


def _correlation(
    name: str,
    pairs: Sequence[PreMatchCorrelationPair],
    x_of: Callable[[PreMatchCorrelationPair], float | None],
    y_of: Callable[[PreMatchCorrelationPair], float | None],
) -> CorrelationStat:
    points = [
        (x, y)
        for pair in pairs
        if (x := x_of(pair)) is not None and (y := y_of(pair)) is not None
    ]
    return CorrelationStat(
        name=name,
        value=_pearson([p[0] for p in points], [p[1] for p in points]),
        pairs=len(points),
    )


def _summarize(
    label: str, group: Sequence[PreMatchCorrelationPair]
) -> CorrelationGroupStat:
    with_max = [
        p.live_latency_max_ms for p in group if p.live_latency_max_ms is not None
    ]
    return CorrelationGroupStat(
        label=label,
        pairs=len(group),
        avg_live_latency_max_ms=sum(with_max) / len(with_max) if with_max else None,
        avg_live_spikes=sum(p.live_spikes for p in group) / len(group),
        sessions_with_spikes=sum(1 for p in group if p.live_spikes > 0),
    )


def correlate_pre_match(
    sessions: Sequence[LiveMatchSession],
    runs: Sequence[DiagnosticRun],
    config: PreMatchCorrelationConfig | None = None,
) -> PreMatchCorrelationReport:
    """Cruza sesiones en vivo con diagnósticos pre-partida (función pura).

    Pareo: por cada sesión, el run con mayor ``finished_at`` en
    ``[started_at - ventana, started_at]`` (empate: mayor ``started_at``,
    luego ``run_id`` — determinista). Las sesiones sin candidato quedan
    sin par y solo cuentan en la cobertura.
    """
    cfg = config or PreMatchCorrelationConfig()
    window = timedelta(minutes=cfg.window_minutes)

    dated = sorted(
        (s for s in sessions if s.started_at is not None),
        key=lambda s: s.started_at,
    )
    pairs: list[PreMatchCorrelationPair] = []
    for session in dated:
        assert session.started_at is not None  # filtrado arriba
        candidates = [
            r
            for r in runs
            if session.started_at - window <= r.finished_at <= session.started_at
        ]
        if not candidates:
            continue
        run = max(candidates, key=lambda r: (r.finished_at, r.started_at, r.run_id))
        probe = _international_probe(run)
        stats = probe.stats if probe is not None else None
        traceroute = _international_traceroute(run)
        pairs.append(
            PreMatchCorrelationPair(
                session_id=session.id,
                session_started_at=session.started_at,
                run_id=run.run_id,
                run_finished_at=run.finished_at,
                gap_seconds=(session.started_at - run.finished_at).total_seconds(),
                score=run.recommendation.score,
                verdict=run.recommendation.verdict,
                international_avg_ms=stats.avg_ms if stats is not None else None,
                international_loss_pct=(
                    stats.packet_loss_pct if stats is not None else None
                ),
                international_jitter_ms=stats.jitter_ms if stats is not None else None,
                culprit_hop_index=traceroute.culprit_hop_index if traceroute else None,
                has_international_traceroute=traceroute is not None,
                live_spikes=session.spikes_count,
                live_latency_avg_ms=session.latency_avg_ms,
                live_latency_max_ms=session.latency_max_ms,
                session_hour=session.started_at.hour,
            )
        )

    correlations = (
        _correlation(
            "score pre-partida vs latency_max live",
            pairs,
            lambda p: float(p.score),
            lambda p: p.live_latency_max_ms,
        ),
        _correlation(
            "score pre-partida vs spikes live",
            pairs,
            lambda p: float(p.score),
            lambda p: float(p.live_spikes),
        ),
        _correlation(
            "internacional avg vs latency_max live",
            pairs,
            lambda p: p.international_avg_ms,
            lambda p: p.live_latency_max_ms,
        ),
        _correlation(
            "internacional avg vs spikes live",
            pairs,
            lambda p: p.international_avg_ms,
            lambda p: float(p.live_spikes),
        ),
    )

    verdict_groups = tuple(
        _summarize(verdict, [p for p in pairs if p.verdict == verdict])
        for verdict in PRE_MATCH_VERDICTS
        if any(p.verdict == verdict for p in pairs)
    )
    hour_groups = tuple(
        _summarize(f"{hour:02d}:00", [p for p in pairs if p.session_hour == hour])
        for hour in sorted({p.session_hour for p in pairs})
    )
    culprit_groups = tuple(
        _summarize(label, group)
        for label, group in (
            (
                "con hop culpable",
                [
                    p
                    for p in pairs
                    if p.has_international_traceroute
                    and p.culprit_hop_index is not None
                ],
            ),
            (
                "sin hop culpable",
                [
                    p
                    for p in pairs
                    if p.has_international_traceroute and p.culprit_hop_index is None
                ],
            ),
        )
        if group
    )

    return PreMatchCorrelationReport(
        window_minutes=cfg.window_minutes,
        total_sessions=len(sessions),
        pairs=tuple(pairs),
        correlations=correlations,
        verdict_groups=verdict_groups,
        hour_groups=hour_groups,
        culprit_groups=culprit_groups,
    )


class PreMatchCorrelationUseCase:
    """Lee sesiones en vivo + corridas históricas y produce el reporte R2.

    La lectura de runs usa el rango que cubre a todas las sesiones
    consideradas más la ventana de pareo (con margen por el filtro del
    reader, que es por ``started_at``). Sin sesiones no hay nada que leer.
    No captura excepciones de los puertos: la UI (worker) decide cómo
    mostrar el fallo (EP §1.2 en el borde, como el assessment en vivo).
    """

    def __init__(
        self,
        *,
        run_history_reader: RunHistoryReader,
        live_session_repository: LiveMatchSessionRepository,
        config: PreMatchCorrelationConfig | None = None,
    ) -> None:
        self._reader = run_history_reader
        self._repository = live_session_repository
        self._config = config or PreMatchCorrelationConfig()

    @property
    def config(self) -> PreMatchCorrelationConfig:
        return self._config

    def execute(self) -> PreMatchCorrelationReport:
        sessions = self._repository.list_recent(limit=self._config.sessions_limit)
        dated = [s for s in sessions if s.started_at is not None]
        if not dated:
            return correlate_pre_match(sessions, [], self._config)
        window = timedelta(minutes=self._config.window_minutes)
        fetch_start = (
            min(s.started_at for s in dated if s.started_at is not None)
            - window
            - _FETCH_MARGIN
        )
        last_start = max(s.started_at for s in dated if s.started_at is not None)
        # Half-open [start, end) por started_at del run: +1 s cubre un run
        # de duración cero que termina justo al arrancar la última sesión.
        fetch_end = last_start + timedelta(seconds=1)
        runs = self._reader.get_runs_in_period(fetch_start, fetch_end)
        return correlate_pre_match(sessions, runs, self._config)
