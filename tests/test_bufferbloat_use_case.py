"""Tests del caso de uso de bufferbloat (R5) con fakes, sin red real.

Un ScriptedPingRunner programable por provider (cola idle→carga→
recuperación) registra si la carga estaba activa en cada ping: así
se prueba el orden de fases sin subprocess ni ookla reales.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime

import pytest

from gnd.application.bufferbloat import BufferbloatUseCase
from gnd.application.run_full_diagnostics import DiagnosticTargets
from gnd.domain.fakes.fake_load_generator import FakeLoadGenerator
from gnd.domain.ports.load_generator import LoadError
from gnd.domain.ports.speed_test_controller import SpeedTestController
from gnd.models.latency_stats import LatencyStats
from gnd.models.probe_result import ProbeOutcomeKind, ProbeResult
from gnd.network.real_load_generator import OoklaLoadGenerator

TS = datetime(2026, 12, 9, 20, 0, 0)
GATEWAY = "192.168.0.1"
INTL_HOST = "auth.riotgames.com"


def _success(provider: str, avg: float, samples: int = 10) -> ProbeResult:
    return ProbeResult(
        target_name="t",
        target_ip=str(avg),
        provider=provider,
        outcome=ProbeOutcomeKind.SUCCESS,
        stats=LatencyStats(
            avg_ms=avg,
            min_ms=max(0.0, avg - 1.0),
            max_ms=avg + 4.0,
            jitter_ms=1.0,
            packet_loss_pct=0.0,
            samples=samples,
        ),
        timestamp=TS,
    )


def _timeout(provider: str) -> ProbeResult:
    return ProbeResult(
        target_name="t",
        target_ip="x",
        provider=provider,
        outcome=ProbeOutcomeKind.TIMEOUT,
        stats=None,
        timestamp=TS,
    )


class ScriptedPingRunner:
    """Devuelve por provider la cola programada; anota carga-activa por ping."""

    def __init__(self, results: dict[str, list[ProbeResult]], load=None) -> None:
        self._queues = {k: deque(v) for k, v in results.items()}
        self._load = load
        self.calls: list[dict] = []

    def ping(
        self, target_ip, target_name, provider, count, timeout_ms, *, family="ipv4"
    ):
        self.calls.append(
            {
                "target_ip": target_ip,
                "target_name": target_name,
                "provider": provider,
                "count": count,
                "timeout_ms": timeout_ms,
                "family": family,
                "load_active": bool(getattr(self._load, "active", False)),
            }
        )
        return self._queues[provider].popleft()


def _targets(**overrides) -> DiagnosticTargets:
    base = dict(
        gateway_ip=GATEWAY,
        google_dns="8.8.8.8",
        cloudflare="1.1.1.1",
        quad9="9.9.9.9",
        game_process_names=set(),
        riot_international=[INTL_HOST],
        riot_cdn_local=["cdn.example"],
    )
    base.update(overrides)
    return DiagnosticTargets(**base)


def _happy_runner(load) -> ScriptedPingRunner:
    # La fase bajo carga consume 2 batches de 5 muestras (avg mergeado:
    # local (40+44)/2=42, internacional (90+100)/2=95).
    return ScriptedPingRunner(
        {
            "local": [
                _success("local", 2.0),
                _success("local", 40.0, samples=5),
                _success("local", 44.0, samples=5),
                _success("local", 3.0),
            ],
            "riot_international": [
                _success("riot_international", 80.0),
                _success("riot_international", 90.0, samples=5),
                _success("riot_international", 100.0, samples=5),
                _success("riot_international", 81.0),
            ],
        },
        load=load,
    )


class TestHappyPath:
    def test_orden_de_fases_y_grado(self):
        load = FakeLoadGenerator(loaded_batches=2)
        ping = _happy_runner(load)
        use_case = BufferbloatUseCase(ping_runner=ping, load_generator=load)

        result = use_case.execute(_targets())

        assert result.grade == "alto"
        assert load.start_calls == 1
        assert load.finish_calls == 1
        assert result.load is not None
        assert result.load.download_mbps == 100.0
        # idle (10) + 2 batches bajo carga (5 c/u) + recuperación (10),
        # con la carga activa solo durante los batches centrales
        assert len(ping.calls) == 8
        by_provider = {}
        for call in ping.calls:
            by_provider.setdefault(call["provider"], []).append(call["load_active"])
        assert by_provider["local"] == [False, True, True, False]
        assert by_provider["riot_international"] == [False, True, True, False]
        assert [c["count"] for c in ping.calls if not c["load_active"]] != []
        assert all(c["count"] == 5 for c in ping.calls if c["load_active"])
        # Nunca el CDN (R1.2) ni IPv6
        assert {c["provider"] for c in ping.calls} == {"local", "riot_international"}
        assert all(c["family"] == "ipv4" for c in ping.calls)

        local = next(t for t in result.targets if t.provider == "local")
        intl = next(t for t in result.targets if t.provider == "riot_international")
        assert local.delta_avg_ms == 40.0
        assert intl.delta_avg_ms == 15.0
        assert local.idle.avg_ms == 2.0
        assert local.loaded.avg_ms == 42.0  # merge de batches 40 y 44
        assert local.loaded.requested_samples == 10  # 2 batches x 5
        assert local.loaded.received_samples == 10
        assert local.recovery.avg_ms == 3.0
        assert any("ookla" in line for line in result.explanation)

    def test_bajo_sin_bufferbloat(self):
        load = FakeLoadGenerator(loaded_batches=2)
        ping = ScriptedPingRunner(
            {
                "local": [
                    _success("local", 2.0),
                    _success("local", 3.0, samples=5),
                    _success("local", 3.0, samples=5),
                    _success("local", 2.0),
                ],
                "riot_international": [
                    _success("riot_international", 80.0),
                    _success("riot_international", 82.0, samples=5),
                    _success("riot_international", 82.0, samples=5),
                    _success("riot_international", 80.0),
                ],
            },
            load=load,
        )
        result = BufferbloatUseCase(ping_runner=ping, load_generator=load).execute(
            _targets()
        )
        assert result.grade == "bajo"


class TestCargaProblemas:
    def test_no_disponible_no_mide_ni_crashea(self):
        load = FakeLoadGenerator(available=False)
        ping = _happy_runner(load)
        result = BufferbloatUseCase(ping_runner=ping, load_generator=load).execute(
            _targets()
        )
        assert result.grade == "sin_datos"
        assert result.load_available is False
        assert result.targets == ()
        assert ping.calls == []

    def test_falla_al_arrancar_grado_sin_datos_e_idle_presente(self):
        load = FakeLoadGenerator(fail_on_start=True)
        ping = _happy_runner(load)
        result = BufferbloatUseCase(ping_runner=ping, load_generator=load).execute(
            _targets()
        )
        assert result.grade == "sin_datos"
        assert result.load is None
        assert load.finish_calls == 0
        local = next(t for t in result.targets if t.provider == "local")
        assert local.idle.avg_ms == 2.0
        assert local.loaded.avg_ms is None
        assert local.recovery.avg_ms is None
        assert any("no arrancó" in line for line in result.explanation)

    def test_falla_durante_la_carga_recupera_despues_y_sin_grado(self):
        load = FakeLoadGenerator(fail_on_finish=True, loaded_batches=2)
        ping = _happy_runner(load)
        result = BufferbloatUseCase(ping_runner=ping, load_generator=load).execute(
            _targets()
        )
        assert result.grade == "sin_datos"
        assert result.load is None
        # La recuperación sí se midió, y con la carga ya inactiva
        assert load.finish_calls == 1
        assert [c["provider"] for c in ping.calls].count("local") == 4
        assert ping.calls[-1]["load_active"] is False


class TestTargets:
    def test_sin_internacional_solo_gateway(self):
        load = FakeLoadGenerator(loaded_batches=2)
        ping = ScriptedPingRunner(
            {
                "local": [
                    _success("local", 2.0),
                    _success("local", 50.0, samples=5),
                    _success("local", 50.0, samples=5),
                    _success("local", 2.0),
                ]
            },
            load=load,
        )
        result = BufferbloatUseCase(ping_runner=ping, load_generator=load).execute(
            _targets(riot_international=[])
        )
        assert [t.provider for t in result.targets] == ["local"]
        assert result.grade == "alto"

    def test_sin_targets_sin_datos(self):
        load = FakeLoadGenerator()
        ping = _happy_runner(load)
        result = BufferbloatUseCase(ping_runner=ping, load_generator=load).execute(
            _targets(gateway_ip="", riot_international=[])
        )
        assert result.grade == "sin_datos"
        assert ping.calls == []

    def test_probe_fallido_bajo_carga_excluido_no_cero(self):
        load = FakeLoadGenerator(loaded_batches=2)
        ping = ScriptedPingRunner(
            {
                "local": [
                    _success("local", 2.0),
                    _success("local", 4.0, samples=5),
                    _success("local", 4.0, samples=5),
                    _success("local", 2.0),
                ],
                "riot_international": [
                    _success("riot_international", 80.0),
                    _timeout("riot_international"),
                    _timeout("riot_international"),
                    _success("riot_international", 80.0),
                ],
            },
            load=load,
        )
        result = BufferbloatUseCase(ping_runner=ping, load_generator=load).execute(
            _targets()
        )
        intl = next(t for t in result.targets if t.provider == "riot_international")
        assert intl.delta_avg_ms is None
        assert result.grade == "bajo"  # solo decide el gateway


class TestAdapterRealOokla:
    """OoklaLoadGenerator sobre un controller fake: sin subprocess."""

    def test_start_finish_devuelve_resultado(self):
        from gnd.domain.fakes.fake_speed_test_controller import (
            FakeSpeedTestController,
        )

        generator = OoklaLoadGenerator(FakeSpeedTestController())
        handle = generator.start()
        result = handle.finish()
        assert result.download_mbps == 100.0
        assert isinstance(generator, OoklaLoadGenerator)
        # el Protocol lo satisface estructuralmente en runtime
        from gnd.domain.ports.load_generator import LoadGenerator

        assert isinstance(generator, LoadGenerator)

    def test_falla_del_controller_se_relanza_en_finish(self):
        from gnd.domain.fakes.fake_speed_test_controller import (
            FakeSpeedTestController,
        )

        generator = OoklaLoadGenerator(FakeSpeedTestController(fail_on_run=True))
        handle = generator.start()
        with pytest.raises(LoadError):
            handle.finish()

    def test_no_disponible_start_lanza(self):
        from gnd.domain.fakes.fake_speed_test_controller import (
            FakeSpeedTestController,
        )

        generator = OoklaLoadGenerator(FakeSpeedTestController(available=False))
        assert generator.available is False
        with pytest.raises(LoadError):
            generator.start()

    def test_slim_protocol_speedtest_sigue_siendolo(self):
        # Regresión de imports: el controller fake cumple su Protocol.
        from gnd.domain.fakes.fake_speed_test_controller import (
            FakeSpeedTestController,
        )

        assert isinstance(FakeSpeedTestController(), SpeedTestController)


class TestBuilder:
    def test_build_bufferbloat_use_case_lee_config(self, monkeypatch):
        from types import SimpleNamespace

        from gnd.composition_root import build_bufferbloat_use_case
        from gnd.config import Bufferbloat as BufferbloatSettings

        fake_settings = SimpleNamespace(
            bufferbloat=BufferbloatSettings(
                enabled=True, samples_per_phase=12, moderate_delta_ms=5.0
            )
        )
        monkeypatch.setattr("gnd.composition_root.get_settings", lambda: fake_settings)
        use_case = build_bufferbloat_use_case(FakeLoadGenerator())
        assert use_case.config.samples_per_phase == 12
        assert use_case.config.moderate_delta_ms == 5.0
        assert use_case.load_available is True
