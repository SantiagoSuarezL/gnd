"""Settings de configuracion para GND, validados con Pydantic al arranque.

Ver TECHNICAL_SPEC.md §6 para detalle de campos y valores default.
Carga desde config.toml o variables de entorno. Fallo rapido si mal formado.
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

try:
    from pydantic import BaseModel, Field
    from pydantic_settings import (
        BaseSettings,
        SettingsConfigDict,
        TomlConfigSettingsSource,
    )
except ImportError:
    msg = "pydantic[pydantic-settings] >= 2.0 es requerido. pip install -e '.[dev]'"
    raise RuntimeError(msg) from None


# ---------------------------------------------------------------------------
# Sub-modelos
# ---------------------------------------------------------------------------


class Targets(BaseModel):
    google_dns: str = "8.8.8.8"
    cloudflare: str = "1.1.1.1"
    quad9: str = "9.9.9.9"
    # R1 (Mejoras de Run Diagnostics): los endpoints públicos de Riot se
    # separan por rol — antes compartían el provider ``riot_public``.
    # ``riot_international`` es el proxy de las Reglas 4/5;
    # ``riot_cdn_local`` es solo señal de peering/CDN cercano.
    riot_international: list[str] = Field(
        default_factory=lambda: ["auth.riotgames.com"],
        description=(
            "Hostnames/IPs de infraestructura publica internacional de Riot "
            "(transito via Cloudflare). Riot rota su infra (Cloudflare/"
            "Akamai); usar hostnames en vez de IPs fijas. "
            "RealPingRunner resuelve DNS inline."
        ),
    )
    riot_cdn_local: list[str] = Field(
        default_factory=lambda: ["lol.secure.dyn.riotcdn.net"],
        description=(
            "Hostnames/IPs del edge/CDN cercano de Riot. Senal de "
            "peering/salida local; NO es proxy del game server."
        ),
    )
    # Fase 12a.4: IPv6 opt-in. Si not None, se ejecutan probes v6
    # ademas de los v4. Default None = feature off (backwards compat).
    # Ejemplos: "2606:4700:4700::1111" (Cloudflare DNS IPv6),
    # "2001:4860:4860::8888" (Google DNS IPv6).
    google_dns_ipv6: str | None = None
    cloudflare_ipv6: str | None = None
    quad9_ipv6: str | None = None
    riot_international_ipv6: list[str] = Field(default_factory=list)
    riot_cdn_local_ipv6: list[str] = Field(default_factory=list)


class Probes(BaseModel):
    ping_count: int = 8
    timeout_ms: int = 1000
    traceroute_max_hops: int = 30
    # R4: burst probe opt-in (report-only). Si está activo, el probe al
    # internacional IPv4 efectivo usa burst_count en vez de ping_count
    # (~30s en Windows: intervalo fijo de 1s del ping nativo). No toca
    # score/motor; percentiles en Historical Comparison.
    burst_enabled: bool = False
    burst_count: int = 30


class GameDetection(BaseModel):
    process_names: list[str] = Field(default_factory=lambda: ["League of Legends.exe"])
    lcu_process_names: list[str] = Field(default_factory=lambda: ["LeagueClientUx.exe"])
    poll_interval_seconds: int = 5
    # Fase 13.2b: juego activo para el que se construye el
    # GameDiagnosticsModule. Default "league_of_legends" (backwards-compat
    # total con runs pre-13.2). El composition_root mapea este string a
    # la implementación concreta en diagnostics/games/. Si el usuario
    # quiere diagnosticar Valorant, setea "valorant" (Fase 13.3). Un valor
    # no reconocido crashea al arrancar (fail-fast en config estática, no
    # es runtime de red) — el mapping es exhaustivo en composition_root.
    active_game: str = "league_of_legends"


class LiveMatch(BaseModel):
    """Configuracion del Live Match Monitor (Fase 15).

    `enabled=False` por default (YAGNI, Regla 9.5) — opt-in via
    `GND_LIVE_MATCH__ENABLED=true`. El monitor corre en un thread daemon
    y no bloquea la UI.

    `poll_interval_seconds`: cada cuanto se consulta el LCU gameflow para
    detectar inicio/fin de partida (default 5s).

    `ping_interval_seconds`: cada cuanto se pinea el server real durante
    la partida (default 2s).

    `spike_threshold_ms`: latencia por encima de la cual se considera pico
    (default 150ms).

    `spike_min_samples`: muestras consecutivas sobre el umbral para
    disparar una alerta (default 2).

    `alert_cooldown_seconds`: cooldown entre alertas (default 30s).

    `sound_alert`: si True, emite sonido en cada pico (winsound).

    `record_timeline`: si True, escribe timeline JSONL de alta resolucion
    (Fase 15.4, pendiente).

    Fase A+B (fix `SIN CONECTIVIDAD` falso):
    - `disconnect_after_failures`: N señales de conectividad seguidas antes
      de `disconnected`. Default 3.
    - `recover_after_successes`: N señales de conectividad seguidas para
      volver de `disconnected` a `monitoring`. Default 1.
    - `use_game_server_icmp_as_connectivity`: si True, un ping ICMP fallido
      al game server cuenta como fallo de conectividad. **Default False**:
      el game server de LoL no responde ICMP; `stats is None` NO es
      desconexión (Protocolo 2). La conectividad se evalúa con una sonda
      independiente (`ConnectivityProbe`) + señal LCU.
    - `connectivity_targets`: targets conocidos para la sonda de
      conectividad independiente. Default `("1.1.1.1", "8.8.8.8")`.
    - `connectivity_timeout_ms`: timeout por target de la sonda. Default 1000.

    Fase 16 / Opción B (RTT real in-game):
    - `use_game_log_latency`: si True (default), la latencia mostrada viene
      del RTT que mide el propio cliente de LoL y escribe en
      `Logs/GameLogs/<sesión>/*_netlog.txt` y `*_netstats.csv` (es el mismo
      número que el jugador ve in-game). Si False, se mantiene el ping
      ICMP histórico al game server (que en LoL siempre da TIMEOUT).
    - `game_log_root`: raíz de `GameLogs` a leer. None/"" = autodetección
      (instalación default + proceso del juego).
    - `game_log_stale_seconds`: antigüedad máxima del último flush del log
      para considerarlo muestra válida (el juego escribe cada ~10 s).

    R2 (correlación pre-partida vs partida real, report-only):
    - `pre_match_correlation_window_minutes`: ventana previa al inicio de
      cada partida en la que se busca el último diagnóstico terminado
      (default 15).
    - `pre_match_correlation_sessions_limit`: sesiones en vivo recientes
      a cruzar en cada reporte (default 50, el tope de ``list_recent``).
    """

    enabled: bool = False
    poll_interval_seconds: float = 5.0
    ping_interval_seconds: float = 2.0
    spike_threshold_ms: float = 150.0
    spike_min_samples: int = 2
    alert_cooldown_seconds: float = 30.0
    sound_alert: bool = True
    record_timeline: bool = False
    disconnect_after_failures: int = 3
    recover_after_successes: int = 1
    use_game_server_icmp_as_connectivity: bool = False
    connectivity_targets: tuple[str, ...] = ("1.1.1.1", "8.8.8.8")
    connectivity_timeout_ms: int = 1000
    use_game_log_latency: bool = True
    game_log_root: str | None = None
    game_log_stale_seconds: float = 15.0
    pre_match_correlation_window_minutes: float = 15.0
    pre_match_correlation_sessions_limit: int = 50


class Lcu(BaseModel):
    """Configuracion de la deteccion de IP real del server de partida
    via lockfile + LCU (Fase 14).

    enabled=False por default (YAGNI/opt-in, Regla 9.5). Si se habilita,
    GND intenta leer el lockfile del cliente de LoL y consultar la LCU
    API para obtener la IP real del server de partida (tier exact_ip).
    Si LoL no esta corriendo o el LCU no responde, degrada al path
    historico (inspector UDP) sin crashear (EP parrafo 1.2).

    lockfile_paths: lista de paths a probar (con expansion de env vars).
    Si vacia, se usan los defaults del adapter + discovery por proceso.

    process_names: nombres de proceso LCU a buscar para discovery
    (default LeagueClientUx.exe / RiotClientServices.exe). Si vacio, se
    reusa game_detection.lcu_process_names.

    timeout_seconds: timeout de la consulta HTTP a la LCU (default 2s).
    """

    enabled: bool = False
    lockfile_paths: list[str] = Field(default_factory=list)
    process_names: list[str] = Field(default_factory=list)
    timeout_seconds: float = 2.0


class Thresholds(BaseModel):
    """Umbrales del motor y del baseline.

    R3 (baseline por franja horaria, report-only): ventana pico diaria
    ``[baseline_peak_start, baseline_peak_end)`` en formato HH:MM (cruza
    medianoche si start > end) y mínimos para mostrarla en vez del
    global: ``baseline_time_slot_min_samples`` probes SUCCESS y
    ``baseline_time_slot_min_days`` días distintos en la franja.
    Defaults: 19:00-22:30, n>=10, días>=5. No afecta score/motor.
    """

    packet_loss_warning_pct: float = 1.0
    packet_loss_critical_pct: float = 3.0
    jitter_warning_ms: float = 20.0
    jitter_critical_ms: float = 40.0
    baseline_deviation_factor: float = 2.0
    hop_jump_threshold_ms: float = 40.0
    baseline_peak_start: str = "19:00"
    baseline_peak_end: str = "22:30"
    baseline_time_slot_min_samples: int = 10
    baseline_time_slot_min_days: int = 5


class Database(BaseModel):
    path: str = "%APPDATA%/GND/history.db"


class Logging(BaseModel):
    # Directorio de logs JSONL (Fase 11). %APPDATA% se expande en runtime
    # (ver gnd.logging.configurer._resolve_logs_dir). Un archivo por dia
    # con nombre `gnd_YYYYMMDD.jsonl`.
    logs_dir: str = "%APPDATA%/GND/logs"
    # Nivel del root logger (str pydantic lo valida contra ENUM implicito
    # por typing, aca usamos str para evitar import logging en este modulo
    # de settings — el caller traduce a int con getattr(logging, level)).
    level: str = "INFO"
    # Nivel del handler de consola (stderr). El archivo captura TODO el
    # nivel del root logger; la consola solo warnings+errores por defecto
    # para no saturear la terminal en uso interactivo.
    console_level: str = "WARNING"
    # Cantidad de archivos rotados a retener (Fase 12a.1). Default 30 dias.
    # El `TimedRotatingFileHandler` rota el JSONL a medianoche y purga los
    # mas viejos que `retention_days` en cada rotacion. Map directo al
    # `backupCount` del stdlib.
    retention_days: int = 30


class Dns(BaseModel):
    """Configuracion de la medicion de tiempo de resolucion DNS (Fase 12a.2).

    TECHNICAL_SPEC.md §8 (gap): medir DNS como metrica independiente del ping
    (que en algunos OS embebe la resolucion DNS en su primer sample si
    el objetivo es un hostname).

    `enabled=False` por default para respetar el principio YAGNI en v1
    (Regla 9.5): el probing del pipeline ya hace resolution DNS en
    RealPingRunner; la medicion separada solo aporta valor cuando se
    quiere debuggear un DNS lento separately. Opt-in via config.toml
    o env `GND_DNS__ENABLED=true`.

    `hosts`: lista de hostnames a resolver. Si vacia (default), la
    etapa usa `targets.riot_international` + `targets.riot_cdn_local`
    (+ el hostname del gateway cuando aplique — IP del gateway no es
    hostname). Default sensato: los hosts publicos de Riot (Riot rota
    hostname, util saber si DNS responde lento).

    `timeout_ms`: limite por host. Un host que excede se reporta como
    TIMEOUT y la corrida continua (EP §1.2).
    """

    enabled: bool = False
    hosts: list[str] = Field(
        default_factory=list,
        description=(
            "Hostnames a resolver para medir tiempo DNS. Si vacio, la "
            "etapa DNS usa targets.riot_international + "
            "targets.riot_cdn_local por defecto. Evitar IPs "
            "(no tiene sentido medir DNS sobre una IP literal)."
        ),
    )
    timeout_ms: int = 1000
    # Default: probar IPv4. Si true, tambien probe IPv6 (si el host resuelve).
    include_ipv6: bool = False


class Network(BaseModel):
    """Configuracion de la deteccion de interfaz de red (Fase 12a.3).

    PRD §7 should-have + TECHNICAL_SPEC §8 gap. Snapshot del tipo de
    interfaz activa (Wi-Fi / Ethernet / otros) + SSID + signal dBm cuando
    Wi-Fi. Informacion de contexto local — no entra al motor de
    recomendacion v1, solo se persiste para observabilidad.

    `inspect_interface=False` por default (YAGNI en v1, Regla 9.5) —
    el usuario opt-in via `GND_NETWORK__INSPECT_INTERFACE=true` en
    config.toml o env. Sensible: usuarios con interfaces raras (VPNs,
    bridges) pueden skip.

    `netsh_timeout_ms`: limite del subprocess `netsh wlan show interfaces`
    en Windows. Si el driver WLAN cuelga, no blocka la corrida (EP §1.2).
    """

    inspect_interface: bool = False
    netsh_timeout_ms: int = 3000


class Notifications(BaseModel):
    """Configuracion de notificaciones de escritorio (Fase 12b.2).

    PRD §7 could-have + IMPLEMENTATION_PLAN.md 12b.2: tras cada corrida, GND
    emite una notificacion nativa del OS (Windows toast / Linux Freedesktop /
    macOS NSUserNotification) con el veredicto + headline del run. La
    lib `plyer` (dependencia introducida en 12b.2) abstrae el backend
    multiplataforma.

    `enabled=False` por default (YAGNI en v1, Regla 9.5) — opt-in via
    `GND_NOTIFICATIONS__ENABLED=true` en config.toml o env. Sensible:
    en CI/headless no hay desktop, y no queremos toasts no solicitados
    en el primer arranque.

    `app_name`: nombre de la app mostrado por el OS en la notif (header
    toast en Windows 10+). Default "GND".

    `timeout_seconds`: cuanto tiempo (s) la toast permanece visible antes
    de auto-cerrar. Default 8 (suficiente para leer headline + score).

    `notify_only_on_issues=False`: si True, suprime las notificaciones
    para runs con verdict "safe_to_play" (verdict EXCELENTE segun
    nomenclatura del motor). Util si el usuario quiere ser notificado
    solo cuando algo mueve. El usuario decide.
    """

    enabled: bool = False
    app_name: str = "GND"
    timeout_seconds: int = 8
    notify_only_on_issues: bool = False


class Reports(BaseModel):
    """Configuracion de reportes periodicos automaticos (Fase 12b.3).

    PRD §7 nice-to-have + IMPLEMENTATION_PLAN.md 12b.3: el scheduler
    genera reportes Markdown agregando los `DiagnosticRun` persistidos
    del ultimo periodo (semanal o mensual), reusando el renderer de
    Export (Fase 12b.1) para los top-K runs destacados. El reporte se
    escribe a `reports_dir` sin intervencion del usuario.

    `enabled=False` por default (YAGNI en v1, Regla 9.5) — opt-in via
    `GND_REPORTS__ENABLED=true` en config.toml o env. Sensible: la
    feature consume un hilo daemon y escribe archivos en disco; no
    activarla sin consentimiento explicito del usuario.

    `period`: "weekly" o "monthly". String mapeado a `ReportPeriod` enum
    en `models/report_config.py` (el wiring traduce string -> enum).

    `top_runs`: cuantos runs con menor score se renderizan completos
    (con `render_run_to_markdown` de 12b.1) dentro del reporte. Default
    3. 0 = solo agregado + lista compacta (util para periodos largos).

    `reports_dir`: directorio donde se escriben los archivos. Default
    `%APPDATA%/GND/reports` (expandido en runtime por el writer).

    `notify_on_generated=True`: emitir toast del OS (reusa 12b.2) cuando
    un reporte se genera. Si el usuario prefiere no ver toasts por
    reportes (los archivos estan en disco), puede desactivarlo.

    `notify_only_on_clean_period=False`: si True, suprime la notif de
    reporte cuando TODOS los runs del periodo fueron `safe_to_play`
    (no hubo issues). Mutual con `notify_on_generated`: si este ultimo
    es False, este flag es ignorado. Mismo filtrado que 12b.2.2 pero
    aplicado sobre el agregado del periodo (no sobre un solo run).
    """

    enabled: bool = False
    period: str = "weekly"  # "weekly" | "monthly" (traducido a ReportPeriod)
    top_runs: int = 3
    reports_dir: str = "%APPDATA%/GND/reports"
    notify_on_generated: bool = True
    notify_only_on_clean_period: bool = False


class WarpComparison(BaseModel):
    """Configuracion de la comparacion con/sin Cloudflare WARP (Fase 12b.4).

    IMPLEMENTATION_PLAN.md 12b.4: ejecuta el diagnostico dos veces, una
    con WARP activado y otra con WARP desactivado, y compara los
    resultados para mostrar al usuario el impacto de WARP en su red.

    Requiere `warp-cli` instalado y en PATH (descargable de
    https://developers.cloudflare.com/warp/). Si no esta disponible, el
    boton de UI se deshabilita y el caso de uso devuelve un resultado
    con `warp_controller_available=False` (Regla 12b.2.1: import
    diferido, el wiring nunca crashea por falta del binario).

    `enabled=False` por default (YAGNI en v1, Regla 9.5) — opt-in via
    `GND_WARP_COMPARISON__ENABLED=true`. El usuario debe haber
    instalado warp-cli antes de habilitar esto.

    `restore_original_state=True`: si WARP estaba activo antes de la
    comparacion, se reactiva al terminar. Si False, WARP queda en el
    estado del segundo run (warp_on). Util para tests/debug.

    `timeout_seconds=30`: timeout para `warp-cli connect` (establecer
    tunel puede tardar). `warp-cli status` usa un timeout menor (10s)
    hardcoded en el adapter real.

    `pause_between_runs_seconds=2`: pequana pausa entre los dos runs
    para que la interfaz de red se estabilice tras un connect/disconnect.
    """

    enabled: bool = False
    restore_original_state: bool = True
    timeout_seconds: int = 30
    pause_between_runs_seconds: float = 2.0


class SpeedTest(BaseModel):
    """Configuracion de speed test bajo demanda (Fase 12b.5).

    PRD §7 could-have: ejecuta `ookla-speedtest` CLI bajo demanda y
    muestra los resultados de ancho de banda (download/upload), latencia,
    jitter y packet loss en una nueva pestaña UI.

    Requiere `ookla-speedtest` instalado y en PATH (descargable de
    https://www.speedtest.net/apps/cli). Si no esta disponible, el
    boton de UI se deshabilita y el caso de uso devuelve un resultado
    con `speed_test_controller_available=False` (Regla 12b.2.1: import
    diferido, el wiring nunca crashea por falta del binario).

    `enabled=False` por default (YAGNI en v1, Regla 9.5) — opt-in via
    `GND_SPEED_TEST__ENABLED=true`. El usuario debe haber instalado
    ookla-speedtest antes de habilitar esto.

    `timeout_seconds=120`: timeout para `speedtest --format=json`. Un
    speed test puede durar 30-90s; el timeout debe ser generoso para
    redes lentas. El adapter real captura `subprocess.TimeoutExpired`
    y lanza `SpeedTestError`.

    El speed test se ejecuta DESPUES del diagnostico (no durante) para
    no interferir con los probes (Regla de Oro 12b.5.1).
    """

    enabled: bool = False
    timeout_seconds: int = 120


class Bufferbloat(BaseModel):
    """Configuración de bufferbloat bajo carga controlada (R5).

    Mide reposo → carga (ookla concurrente) → recuperación con pings
    al gateway y al internacional. Report-only experimental: no
    persiste, no toca score/motor/veredicto.

    `enabled=False` por default (mismo patrón opt-in que speed test
    y WARP): el botón y la pestaña solo se habilitan si el usuario
    setea `bufferbloat.enabled=true` en su config. Requiere además
    `ookla-speedtest` en PATH; sin él, la medición devuelve
    `sin_datos` con explicación (nunca crash).

    Los umbrales del grado son provisorios y configurables:
    `moderate_delta_ms`/`high_delta_ms` son el delta de promedio
    (carga - reposo) a partir del cual el grado es moderado/alto.
    `samples_per_phase=10`: muestras de las fases reposo y
    recuperación (con el ping nativo de Windows, ~1s entre
    muestras, ~10s por fase). La fase bajo carga se muestrea en
    batches de la mitad hasta que la carga termina (ookla dura
    ~30s descarga+subida: un batch fijo quedaría corto, hallazgo
    de la validación in-vivo de R5). Total típico: ~1-2 minutos.
    """

    enabled: bool = False
    samples_per_phase: int = 10
    ping_timeout_ms: int = 1000
    moderate_delta_ms: float = 10.0
    high_delta_ms: float = 30.0


# ---------------------------------------------------------------------------
# Settings raiz
# ---------------------------------------------------------------------------


class GndSettings(BaseSettings):
    targets: Targets = Targets()
    probes: Probes = Probes()
    game_detection: GameDetection = GameDetection()
    lcu: Lcu = Lcu()
    live_match: LiveMatch = LiveMatch()
    thresholds: Thresholds = Thresholds()
    database: Database = Database()
    logging: Logging = Logging()
    dns: Dns = Dns()
    network: Network = Network()
    notifications: Notifications = Notifications()
    reports: Reports = Reports()
    warp_comparison: WarpComparison = WarpComparison()
    speed_test: SpeedTest = SpeedTest()
    bufferbloat: Bufferbloat = Bufferbloat()

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="GND_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        # pydantic-settings v2 no carga TOML automaticamente: hay que añadir
        # explicitamente `TomlConfigSettingsSource`. El path del toml_file se
        # lee de `settings_cls.model_config['toml_file']` (seteado por
        # `load()` via subclass dinamica — ver `load()` abajo).
        # Orden de precedencia: init kwargs > .env > env vars > toml > secrets.
        return (
            init_settings,
            dotenv_settings,
            env_settings,
            TomlConfigSettingsSource(settings_cls),
            file_secret_settings,
        )

    @classmethod
    def load(cls, path: str | Path | None = None) -> GndSettings:
        if path is None:
            # busca config.toml en el directorio de trabajo
            candidate = Path.cwd() / "config.toml"
            if candidate.exists():
                path = candidate
        if path is None:
            return cls()
        # pydantic-settings v2 rechaza `_toml_file=` como kwarg extra. La forma
        # idiomatica de pasar runtime el path del toml_file es crear una
        # subclass dinamica con el `model_config` pisado — `TomlConfigSettingsSource`
        # lee `model_config.get('toml_file')` al instanciarse.
        cfg = SettingsConfigDict(
            env_prefix="GND_",
            env_nested_delimiter="__",
            extra="ignore",
            toml_file=str(path),
        )
        Dyn = type("GndSettingsLoaded", (cls,), {"model_config": cfg})
        return Dyn()


# Singleton de settings (cargado una vez al arrancar, usado globalmente).
_settings: GndSettings | None = None


def get_settings() -> GndSettings:
    global _settings
    if _settings is None:
        _settings = GndSettings.load()
    return _settings
