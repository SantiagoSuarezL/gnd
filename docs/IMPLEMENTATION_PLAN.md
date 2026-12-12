# IMPLEMENTATION PLAN — Game Network Diagnostics (GND)

**Versión:** 1.0
**Documentos relacionados:** `PRD.md`, `ARCHITECTURE.md`, `TECHNICAL_SPEC.md`

---

## Cómo usar este documento

Cada fase tiene un **Definition of Done** verificable. No se avanza a la fase siguiente sin que la anterior pase sus pruebas. Esto está pensado para ejecutarse con Opencode fase por fase, revisando el resultado antes de continuar.

---

## Fase 0 — Setup del proyecto

**Objetivo:** esqueleto del proyecto, sin lógica de negocio aún.

- Estructura de carpetas según `ARCHITECTURE.md` (`src/network`, `diagnostics`, `analysis`, `recommendations`, `database`, `visualization`, `config`, `models`, `ui`, `tests`, `docs`).
- `pyproject.toml` con Python 3.12+, `ruff`, `black`, `pytest`, `pydantic`, `psutil`.
- Configuración de `ruff` y `black` (line length, reglas activas) documentada en `ENGINEERING_PRINCIPLES.md`.
- CI local mínimo: script que corre `ruff check`, `black --check`, `pytest` en un solo comando.

**Definition of Done:** `pytest` corre (aunque sin tests reales todavía) y `ruff`/`black` no reportan errores sobre el esqueleto vacío.

---

## Fase 1 — Modelos de dominio y protocolos (sin red real)

**Objetivo:** todos los `dataclasses`/modelos de `TECHNICAL_SPEC.md` §1, y los `Protocol` de puertos (`PingRunner`, `TracerouteRunner`, `ConnectionInspector`, `DiagnosticsRepository`) definidos en `models/` y `domain/`.

- Tests unitarios de los modelos (validación de invariantes, ej. `LatencyStats` no permite `packet_loss_pct` fuera de 0–100).
- Implementaciones **fake/in-memory** de cada protocolo, para poder testear capas superiores sin tocar red real todavía.

**Definition of Done:** 100% de cobertura en `models/`, ningún import de `psutil`/`sqlite3`/`subprocess` dentro de `models/` o `domain/`.

---

## Fase 2 — Capa de red real (local + Internet)

**Objetivo:** implementar `PingRunner` real (ping local + Google/Cloudflare/Quad9), con el manejo de errores completo de `TECHNICAL_SPEC.md` §7.

- Implementar el fallback TCP SYN para diferenciar `FILTERED` de `UNREACHABLE`.
- Tests de integración contra targets reales (marcados como `@pytest.mark.integration`, no corren en CI sin red).
- Tests unitarios del parsing de resultados de `ping` (con outputs de ejemplo grabados como fixtures, no dependientes de red real).

**Definition of Done:** diagnóstico local + internet corre end-to-end contra red real sin crashear, incluso desconectando el cable de red a mitad de ejecución (simular con mock de timeout).

---

## Fase 3 — Base de datos y persistencia

**Objetivo:** esquema SQLite completo de `TECHNICAL_SPEC.md` §3, repositorio con Dependency Injection.

- Migraciones simples (versión de esquema en tabla `schema_version`).
- Repositorio implementa el `Protocol DiagnosticsRepository` del dominio.
- Tests con DB SQLite en memoria (`:memory:`).

**Definition of Done:** guardar y recuperar un `DiagnosticRun` completo (con probes y traceroutes anidados) pasa un test de round-trip exacto.

---

## Fase 4 — Análisis histórico y Network Score

**Objetivo:** `analysis/baseline.py` y `analysis/score.py` según `TECHNICAL_SPEC.md` §4.

- Baseline con media + desviación estándar por `provider`.
- Score ponderado 0–100 con la tabla de pesos definida.
- Tests con datasets sintéticos (ej. 30 días de latencias con una anomalía inyectada el día 31 → debe detectarse).

**Definition of Done:** el cálculo de baseline nunca mezcla `riot_public` con `riot_game_server`; test explícito que lo verifica.

---

## Fase 5 — Motor de recomendación

**Objetivo:** implementar las reglas ordenadas de `TECHNICAL_SPEC.md` §5 con explicaciones (`explanation: list[str]`) para cada veredicto.

- Cada regla es una función pura testeable de forma aislada.
- Tests de "todas las combinaciones relevantes" (matriz de escenarios: local malo, ISP malo, solo Cloudflare, solo Riot público, solo Riot game server, packet loss alto, jitter alto, todo bien).

**Definition of Done:** ninguna combinación de inputs produce `safe_to_play` si `packet_loss_pct > packet_loss_critical_pct` (test de invariante, no solo de caso feliz).

---

## Fase 6 — Detección de servidor de partida activo (Riot)

**Objetivo:** implementar `ActiveGameServerDetector` de `TECHNICAL_SPEC.md` §2.2.

- Escaneo de conexiones UDP del proceso vía `psutil`.
- Filtrado de IPs privadas/loopback.
- Confirmación cruzada opcional vía Live Client Data API.
- Manejo explícito de `AccessDenied` con mensaje claro a la UI.

**Definition of Done:** con una partida real de LoL corriendo, el detector encuentra una IP pública distinta de `riot_public` y la clasifica como `riot_game_server`. Sin partida activa, devuelve `None` sin error.

---

## Fase 7 — Traceroute y detección de hop culpable

**Objetivo:** wrapper sobre `tracert`, parsing a `TracerouteResult`, lógica de `culprit_hop_index` de `TECHNICAL_SPEC.md` §2.3.

- Tests con outputs de `tracert` grabados como fixtures (incluyendo hops que no responden, para verificar que no se tratan como error).

**Definition of Done:** dado un traceroute fixture con un salto de +80ms sostenido en el hop 7, el sistema identifica `culprit_hop_index = 7`.

---

## Fase 8 — Monitoreo continuo de ruta (estilo WinMTR)

**Objetivo:** sesiones de monitoreo con múltiples muestras en el tiempo, persistidas y vinculadas a un `run_id`.

**Definition of Done:** una sesión de 60 segundos de monitoreo produce estadísticas agregadas por hop (avg/worst/best/loss/jitter) coherentes con las muestras individuales.

---

## Fase 9 — UI (Current Status, Network Tests, Route Analysis, Historical Comparison, Recommendations)

**Objetivo:** UI dark mode, un clic ejecuta todo, sin bloquear la interfaz durante los sondeos (usar `asyncio` o threads con señales).

**Definition of Done:** el usuario puede ejecutar un diagnóstico completo y ver el resultado sin que la ventana se congele, con las 5 secciones del PRD visibles.

---

## Fase 10 — Visualización

**Objetivo:** gráficos de latencia en el tiempo, packet loss histórico, Cloudflare vs Google, latencia Riot histórica, mejores horas para jugar.

**Definition of Done:** los 5 gráficos del PRD se generan a partir de datos reales de la DB, no de datos de ejemplo hardcodeados.

---

## Fase 11 — Logging estructurado

**Objetivo:** logs JSON por ejecución con start time, tests ejecutados, fallos, excepciones, recomendación, duración.

**Definition of Done:** cada corrida completa produce un log parseable sin intervención manual.

---

## Fase 12 — Features avanzadas (post-v1)

Conjunto heterogéneo de 8 features post-v1 (PRD §7 should-have + nice-to-have,
TECHNICAL_SPEC §8). El alto impacto dispar entre features y el riesgo de mezclar
cambios que se cancelan entre sí motiva subdividir la fase en dos:

- **Fase 12a — Métricas locales + rotación/retención de logs.** Mediciones y
  capas nuevas que encajan en `RunFullDiagnostics.execute()` como etapas
  adicionales. Sin dependencias externas nuevas (solo stdlib + psutil ya
  presente). Riesgo bajo: extiende un orquestador ya probado, sin tocar Protocol
  existentes.
- **Fase 12b — Comparativa, reportes y automatización.** Acciones diferenciales
  e infraestructura de salida. Dependencias externas nuevas y flujos de UI
  externos al run corriente. Riesgo medio/alto: se planifica en detalle al
  cerrar 12a (asumiendo la data extra producida por 12a).

### Fase 12a — Métricas locales + rotación/retención de logs

Orden de implementación: un ítem por vez, cada uno con DoD propio y aprobación
antes de pasar al siguiente (no implementar los 4 de corrido).

#### 12a.1 — TimedRotatingFileHandler (rotación + retención, carry-over Fase 11)

**Objetivo:** rotar el JSONL a medianoche y purgar archivos viejos de forma
automática, saldando la limitación v1 documentada de Fase 11.

**Implementación:**
- `logging/configurer.py:build_default_handlers()` swap `FileHandler` ->
  `TimedRotatingFileHandler(when='midnight', backupCount=N, encoding='utf-8')`.
- `config/__init__.py:Logging` gana campo `retention_days: int = 30` (mapea a
  `backupCount`). El nombre base del archivo mantiene `gnd_YYYYMMDD.jsonl`
  (`TimedRotatingFileHandler` rotado agrega `.YYYY-MM-DD_HH-MM-SS` de stdlib;
  el sufijo diario se conserva en el nombre base pre-rotación).
- `JsonFormatter` y `RunContextAdapter` intocados.
- El test existente
  `test_filename_suffix_reflects_now_but_does_not_rotate_at_midnight` invierte
  su aserción: ahora valida que SÍ rota (sintetiza el disparo del rollover vía
  `doRollover()` o mock del clock interno del handler).

**Dependencias nuevas:** ninguna (stdlib `logging.handlers`).
**Choque con protocolos:** ninguno. Swap local en `configurer.py`; el
contrato del handler sigue siendo `logging.Handler`.

**Definition of Done:** un proceso long-running rota el JSONL al cruzar 00:00
(rollover simulable en test); archivos más viejos que `backupCount` se purgan
solos; `ruff+black+vulture` limpio; suite verde.

#### 12a.2 — DNS timing (TECHNICAL_SPEC §8 gap)

**Objetivo:** medir tiempo de resolución DNS por separado, no embebido en ping.
Nueva etapa `dns` en `RunFullDiagnostics.execute()` entre pings (etapa 1) y
traceroutes (etapa 4).

**Implementación:**
- Protocol `DnsResolver` en `domain/ports/dns_resolver.py` + Fake en
  `domain/fakes/`.
- Adaptador real `network/real_dns_resolver.py`: `socket.getaddrinfo` con
  timeout vía `socket.setdefaulttimeout` temporal o patrón equivalente
  (no `asyncio`; stdlib sincrónico, threading-safe).
- Modelo `models/dns_measurement.py` (`DnsResolution` frozen: hostname,
  resolved_ip, elapsed_ms, error, family `AF_INET|AF_INET6`).
- Inyectado por constructor en `RunFullDiagnostics` con default `None`
  (backwards compatible: tests existentes no rompen).
- `config/__init__.py` gana sub-modelo `Dns` (`enabled: bool = True`,
  `hosts: list[str]` default = los hosts de `targets.riot_public` +
  gateway; `timeout_ms: int = 1000`).
- Persistencia: tabla nueva `dns_results` (Regla 9.6 / Protocolo 19 —
  Schema v2: solo añadir, nunca modificar existentes). `DiagnosticsRepository`
  gana método `save_dns_results(run_id, results)` no invasivo.
- `composition_root` añade `dns_resolver=` al wiring.
- Logging: `stage.start dns` / `stage.finish dns` con `n_resolved` /
  `n_failed` (Regla 11.3, Protocolo 34).

**Threading — decisión explícita:**
La nueva etapa DNS corre **serial, NO en el `ThreadPoolExecutor` de pings**
(Regla 9.2), por tres razones:
1. `socket.getaddrinfo` es syscall bloqueante rápida (típicamente <50ms por
   host); el overhead de schedulear N=4-6 hosts en pool vs serial es
   marginal vs el beneficio de simplicidad.
2. Los pings corren ANTES que la resolución DNS (DNSVer unido a pings
   ayuda a interpretar resultados posteriores), prohibiendo
   paralelizarlos juntos sin reordenar el pipeline.
3. Se preserva el patrón que ya usa el esquema actualmente: las etapas
   secuenciales (detect_game_server, baseline, recommendation, persistence)
   corren serial en el worker thread — DNS sigue ese mismo molde.

**Impacto estimado en tiempo total del run:**
N hosts DNS × ~30-80ms c/u (resolución cacheada en OS) = **~150-500ms
adicionales** sobre los ~14s actuales (`run.finish duration_ms` típico de
Fase 9). ≈1-3% de overhead — despreciable. En caso de fail/timeout, cada host
agrega `timeout_ms` (default 1000ms), pero el wrapper defensivo (estilo
`_safe_detect_active_server`) nunca propaga excepción: un host que falla se
registra como `DnsResolution(error=...)` y la corrida continúa.

**Dependencias nuevas:** ninguna (stdlib `socket`).
**Choque con protocolos:**
- Protocolo 1 (separación `models/`/`domain/`): adaptador en `network/`,
  Protocol en `domain/`, modelo en `models/` — ✓.
- Protocolo 6 (DI por constructor): nuevo kwarg con default `None`,
  backwards compatible — ✓.
- Protocolo 19 (Schema v2): tabla nueva, no toca existentes — ✓.
- Protocolo 32 (LoggerAdapter no contextvars): la etapa DNS usa el
  `RunContextAdapter` ya construido al inicio de `execute()`, sin
  propagación global — ✓.

**Definition of Done:** cada corrida con `dns.enabled=True` produce
`DnsResolution` por host configurado, persistidos en `dns_results`;
run log emite `stage.start/finish dns` con `run_id`; un host que falla
no aborta la corrida (queda como `error=...`); `ruff+black+vulture`
limpio; suite verde.

#### 12a.3 — Detección Wi-Fi vs Ethernet + intensidad de señal (PRD §7 should-have)

**Objetivo:** detectar tipo de interfaz activa (Wi-Fi/Ethernet/otra) e
intensidad de señal Wi-Fi (dBm/SSID cuando aplica). Información de contexto
local, persistida en `DiagnosticRun` (no muta el motor de recomendación v1).

**Implementación:**
- Modelo `models/network_interface.py` (`NetworkInterfaceSnapshot` frozen:
  `type: WIFI|ETH|OTHER`, `name`, `is_default_route`, `wifi_ssid?`,
  `wifi_signal_dbm?`).
- Protocol `NetworkInterfaceInspector` en `domain/ports/` + Fake.
- Adaptador real `network/real_interface_inspector.py`:
  - **Detección de SO obligatoria antes de invocar `netsh`** (Protocolo
    distinto, ver abajo): en no-Windows, `netsh` no existe; se evita el
    intento fallido. Reusa el patrón existente
    `if platform.system() == "Windows":` ya aplicado en
    `network/real_ping_runner.py:163` y `real_traceroute_runner.py:313`.
  - Windows: `subprocess` sobre `netsh wlan show interfaces` con **timeout
    explícito** de 3s (configurable en nuevo sub-modelo `Network`), parseo
    con regex para `SSID:` y `Signal:` (convertir % → dBm con fórmula
    estándar `dBm = (quality - 100) / 2 - 100` de Windows). Para tipo
    interfaz, default-route heuristic cross-platform vía `psutil.net_if_addrs()`
    + gateway ya detectado por `composition_root._resolve_gateway_ip`.
  - No-Windows (Linux/macOS): solo reporta `type=OTHER` + `name` (sin
    SSID/signal); no lanza excepción, no invoca `netsh`. Para Linux futuro
    podría usarse `iwconfig`/`nmcli`; queda como limitación documentada.
  - `psutil` import diferido dentro del método (Protocolo 8, replicar
    `active_game_server_detector.py` ya existente).
- Inyectado en `RunFullDiagnostics` con default `None` (BC).
- `config/__init__.py` gana sub-modelo `Network`
  (`inspect_interface: bool = False` default opt-in — usuarios con
  interfaces raras pueden skip; `netsh_timeout_ms: int = 3000`).
- Persistencia: tabla nueva `interface_snapshots` (Schema v2 ✓), nullable
  SSID/signal.
- Etapa nueva en `execute()` serial al final (post-recommendation,
  pre-persistence): `stage.start interface` / `stage.finish interface`.

**Detección de SO y timeout (criterio explícito):**
1. `platform.system() == "Windows"` checkeo antes de construir el comando
   `netsh` (no hay subprocess inválido en Linux/macOS — se evita el parseo
   de error y la rama empty de `subprocess.run` que levanta
   `FileNotFoundError`).
2. `subprocess.run(..., timeout=netsh_timeout_ms/1000)` — explícito, default
   3000ms. Si `netsh` cuelga (driver WLAN atascado, raro), no bloquea la
   corrida. `subprocess.TimeoutExpired` capturado, snapshot con
   `type=OTHER, error="netsh timeout"`.
3. Fallback `type=OTHER` en cualquier error; nunca excepción a la UI
   (Protocolo/EP §1.2).

**Dependencias nuevas:** ninguna (`psutil` presente desde Fase 6, stdlib
`subprocess`/`re`/`platform`).
**Choque con protocolos:**
- Protocolo 8 (psutil import diferido): replicar el patrón del
  `active_game_server_detector.py` — ✓.
- Protocolo 19 (Schema v2): tabla nueva con columnas nullable — ✓.
- Protocolo 5 (`frozen=True`): snapshot inmutable, se construye una vez — ✓.

**Definition of Done:** en Windows, `execute()` con `inspect_interface=True`
produce un `NetworkInterfaceSnapshot` con `type` correcto y, si Wi-Fi, SSID +
signal dBm (tolerancia ±5dBm vs lectura manual en Windows); en no-Windows,
`type=OTHER` sin excepción; `netsh` que cuelga por > timeout no aborta la
corrida; `ruff+black+vulture` limpio; suite verde.

#### 12a.4 — Soporte IPv6 (TECHNICAL_SPEC §8 gap)

**Objetivo:** permitir ping y traceroute sobre IPv6 cuando el ISP asigna IPv6.
Opt-in por config; no se ejecuta salvo configuración explícita.

**Implementación:**
- `config/__init__.py:Targets` gana campos `*_ipv6` (default `None` — si
  está, ejecuta probes v6 además del v4).
- `RealPingRunner.ping()` y `RealTracerouteRunner.traceroute()` reciben
  parámetro `family: int = socket.AF_INET` opcional; wrapper OS-appropriate
  `-6`/`-4` (Windows `ping -6`, `tracert -6`; POSIX `ping6`/`traceroute -6`
  dependiendoAvailability).
- `ProbeResult` gana campo `family: str = "ipv4"` (BC — string short, no
  enum, para no disparar Regla 1.1 de imports circulares; default string
  no rompe serialized históricos).
- `RealPingRunner` detecta `:` en `target_ip` para inferir default `'ipv6'`
  si `family=None`.
- `tracert_parser` revisado: traceroute IPv6 usa el MISMO formato de output
  textual que IPv4 en `tracert` Windows; no se anticipa parser nuevo —
  se valida con evidencia empírica (ver DoD).
- No es un orquestador nuevo: son **etapas duplicadas** — si
  `targets.<X>_ipv6` is not None, append a `ping_specs` con `family=ipv6`.
- Persistencia: columna `family` añadida a `probe_results` (Schema v2:
  columna nueva nullable con default `'ipv4'`, no rompe reads existentes).

**Dependencias nuevas:** ninguna (stdlib `socket`; binarios nativos
`ping -6`/`tracert -6`/`ping6`).
**Choque con protocolos:**
- Protocolo 14 (parser dual EN/ES sostenido≠pico): el parser de tracert
  gana test IPv6, pero el formato esperado es el mismo — validar empírico.
- Protocolo 19 (Schema v2): columna nueva con default string — ✓.
- Protocolo 5 (frozen=True): añadir campo con default no rompe inmutabilidad.

**Definition of Done — condición de evidencia empírica (no closes con solo
unit tests de fixtures asumidos):**
Antes de cerrar 12a.4:
1. Correr `ping -6 <ipv6-host>` y `tracert -6 <ipv6-host>` reales en la
   máquina de desarrollo (Windows). Si no hay IPv6 pública disponible
   (ISP sin IPv6), documentar la limitación como "no verificado in-vivo,
   pendiente de entorno con IPv6" Y dejar el feature opt-in desactivado
   por defecto, similar al dictamen de Fase 2 (Riot IP legacy).
2. Capturar outputs reales del `tracert -6` y `ping -6` (al menos un caso
   feliz + un caso timeout) como fixtures textual en `tests/fixtures/`.
3. Verificar que `tracert_parser` los parsea sin modificaciones o, si
   difiere, añadir rama mínima al parser + tests.
4. Reproducir el dictamen Fase 2: pipelines deterministas probados en
   CI, comportamiento en red real verificado manualmente y documentado.

**Riesgo:** si el parser IPv6 difiere del IPv4 (formato distinto del tracert
Windows para hop con hostname IPv6), este item escalará a refactor del
parser, aumentando scope. Por eso se dejó al final dentro de 12a.

### Fase 12b — Comparativa, reportes y automatización

Orden de implementación: un ítem por vez, cada uno con DoD propio y aprobación
antes de pasar al siguiente (mismo molde que 12a). Decisiones tomadas al kickoff
con el producto:

- **Export (PDF/Markdown):** solo Markdown. PDF queda fuera (YAGNI; el usuario
  puede "Print to PDF" desde un visor de Markdown si lo necesita; reportlab
  ~30MB de dep nueva no se justifica para v1.1).
- **Speed test:** `ookla-speedtest` subprocess (binario oficial en PATH, igual
  patrón que `warp-cli` en WARP compare) + FakeSpeedTestRunner para tests.
  Nunca automático, nunca bloqueante — botón bajo demanda.
- **Notificaciones:** `plyer` (lib multiplataforma, abstrae toast nativos Win).
  Suma dep al pyproject.
- **Reportes automáticos:** reusa el renderer de Export (12b.1) para generar
  el contenido; scheduler con `threading.Timer` integrado al controller
  existente (YAGNI APScheduler/Celery).

Ítems (sub-fases 12b.1 → 12b.5):

- ✅ 12b.1 — Export Markdown
- ✅ 12b.2 — Notificaciones de escritorio (plyer)
- [ ] 12b.3 — Reportes semanales/mensuales automáticos (reusa 12b.1)
- [ ] 12b.4 — Comparación con/sin Cloudflare WARP (`warp-cli` subprocess)
- [ ] 12b.5 — Speed test bajo demanda (`ookla-speedtest` subprocess)

#### 12b.1 — Export Markdown

**Objetivo:** el usuario puede exportar la última corrida (`DiagnosticRun`)
a un archivo `.md` autoexplicativo, que contenga: header con metadatos del
run, score + veredicto + headline, explicación del motor de recomendación,
tabla de probes (target/provider/outcome/latencias/loss/jitter/family),
sección de traceroutes (hops por provider + culprit), secciones opcionales
(DNS si `dns_results` no vacío, interfaz de red si `interface_snapshot` no
None, game server activo si `active_game_server` no None).

> **Rediseño del export (2026-12-11):** el `.md` pasó a ser un reporte
> compartible, pensable para leerse sin GND y sin mandar al destinatario
> el contexto de otras pruebas (partida en vivo, WARP, speed test,
> bufferbloat quedan fuera, con nota de alcance explícita). Contiene:
> resumen ejecutivo con la peor evidencia, veredicto humano + desglose
> del score por componente (`NetworkScoreBreakdown`), probes por
> provider/familia, comparación contra el baseline histórico propio
> (R1) y por franja (R3) y burst/percentiles (R4) cuando el caller pasa
> ese contexto (cachés `last_*` del caso de uso vía `MainWindow`), forma
> de cada ruta (RTT por hop, culprit y salto máximo, sin IP/hostname),
> DNS e interfaz agregados sin identificadores, servidor de partida sin
> dirección (protocolo/precisión/región/proceso) y glosario mínimo.
> **Privacidad por diseño:** no se exportan IPs, hostnames, SSID ni
> nombre de interfaz, ni texto de error libre. Las secciones históricas
> se omiten si no hay contexto (p. ej. reportes periódicos sobre runs
> viejos reconstruidos desde DB).

**Implementación:**
- Paquete nuevo `src/gnd/export/`. No toca `RunFullDiagnostics` ni los
  Protocol existentes — Export es presentation puro sobre `DiagnosticRun`
  (modelo ya accesible en cualquier capa).
- `export/markdown_renderer.py`: función pura
  `render_run_to_markdown(run: DiagnosticRun) -> str`. Sin IO (file write
  es aparte), sin dependencias nuevas (solo stdlib + `models/`). Pure
  function testeable directamente con fakes.
- `export/__init__.py`: re-exports el renderer.
- UI: `MainWindow._last_run: DiagnosticRun | None` almacenado en
  `_apply_run`. Botón "Export Markdown" en la top bar (al lado del
  botón Run). Estado inicial `disabled`; habilitado solo si hay un run
  reciente.
- Click handler: si `_last_run` es None → no-op (botón ya disabled por
  guarda). Si hay, abre `filedialog.asksaveasfilename(defaultextension=".md")`,
  llama al renderer, escribe archivo. Errores capturados y logueados
  (Regla 11.3: `event="export.start"` / `export.finish` / `export.error`
  con `path` en `extra`); состояние bar actualizado con feedback.
- No se persiste nada nuevo en la DB — el export es puramente sobre el
  `DiagnosticRun` ya generado (la DB histórica queda intacta).

**Decisiones de diseño:**
- Renderer como **función libre**, no clase (sin estado). Justificación: no
  hay dep externas que inyectar y el input (`DiagnosticRun`) es inmutable.
  YAGNI un Protocol `RunRenderer` con múltiples implementaciones — solo
  Markdown por ahora.
- Sin stream/writer abstracto: el caller (UI) abre el path y escribe el
  string. Mantener el renderer puramente bidimensional (in: DiagnosticRun,
  out: str) maximiza testabilidad.
- Botón en la top bar (no en una sección) porque export aplica a la corrida
  entera, no a una vista particular.

**Dependencias nuevas:** ninguna (stdlib `pathlib` / `tkinter.filedialog`
en la UI, ya en stack).

**Choque con protocolos:**
- Protocolo 1 (separación `models/`/`domain/`): `export/` importa solo de
  `models/` — no toca `psutil`/`sqlite3`/`subprocess`. OK.
- Protocolo 6 (DI por constructor): N/A — el renderer es función libre,
  no clase con deps.
- Regla 11.3 (eventos estructurados): click handler emite `export.start` /
  `export.finish` / `export.error` con `path` en `extra`.
- Protocolo 25 (vulture): el renderer es reachable desde `MainWindow`, no
  genera falsos positivos.

**Definition of Done:**
- Botón "Export Markdown" presente, disabled hasta que haya un run reciente.
- Click → `asksaveasfilename` → genera `.md` válido en el path elegido.
- El `.md` contiene: header (run_id, timestamps, duración), score + veredicto
  + headline, explanation (lista), tabla de probes (target/provider/outcome/
  latencias/loss/jitter/family), sección traceroutes (hops por provider +
  culprit marcado), secciones opcionales (DNS / interfaz / game server)
  solo si aplican.
- Tests unitarios del renderer cubren: run mínimo, run con DNS, run con
  interfaz Wi-Fi, run con game server, probes con todos los outcome kinds
  (SUCCESS/FILTERED/UNREACHABLE/TIMEOUT), traceroutes con/ sin culprit.
- Test smoke de MainWindow cubre button availability toggle (disabled sin
  run, enabled con run) y llama al renderer con un run fake (sin interaction
  real con filedialog — mock/stub en código o pytest fixture).
- `ruff+black+vulture` limpio. Suite verde (596 + tests nuevos de 12b.1).

#### 12b.2 — Notificaciones de escritorio (plyer)

**Objetivo:** tras cada corrida, GND emite una notificación de escritorio
nativa del OS (Windows toast / Linux Freedesktop / macOS NSUserNotification)
con el veredicto + headline + score del run. Opt-in via config;
falla del backend plyer nunca rompe la corrida/UI (EP §1.2).

**Implementación:**
- Lib nueva: `plyer>=2.1.0` en `pyproject.toml` dependencias (multiplataforma,
  single-facade). Confirmado en runtime: `plyer 2.1.0` instala y
  `notification.notify(title, message, app_name, timeout)` firma OK.
- Config: nuevo sub-modelo `Notifications` en `config/__init__.py`
  (enabled=False default YAGNI v1 / app_name="GND" / timeout_seconds=8 /
  notify_only_on_issues=False).
- Architecture (Clean Architecture estricta):
  - `models/notification.py`: VO `DesktopNotification(title, message)`
    frozen con invariantes (no vacíos). Separa "qué notificar" (formatter
    testeable sin plyer) del "cómo" (adapter).
  - `domain/ports/notifier.py`: Protocol `DesktopNotifier.notify(DesktopNotification)`
    runtime_checkable.
  - `domain/fakes/fake_notifier.py`: `FakeDesktopNotifier.notifications: list`
    para asserts (mismo patrón que FakePingRunner.calls etc.).
  - `notifications/plyer_notifier.py`: adapter `PlyerDesktopNotifier(app_name,
    timeout_seconds)`. Import DEFERIDO de plyer dentro de `__init__`
    (Protocolo 8 generalizado → Regla 12b.2.1): si plyer falta, captura
    `ImportError`, `_available=False`, `.notify()` se vuelve no-op con log
    `event="notification.skip"` + `reason="plyer_unavailable"`. Captura TODO
    `Exception` del backend (`NotImplementedError` sin backend, `OSError`/
    `RuntimeError` backends específicos) y loguea via `event="notification.error"`
    con `error`/`exc_class` en extra (Regla 11.3).
  - `notifications/run_formatter.py`: función pura
    `build_run_notification(run, *, notify_only_on_issues=False) ->
    DesktopNotification | None`. Mapea verdict → label humano ES:
    `safe_to_play → "Listo para jugar"`, `playable → "Jugable"`,
    `not_recommended_ranked → "No recomendado para ranked"`,
    `serious_issue → "Problema serio"`. Title = `"GND — {label}"`;
    message = `"{headline} (Score: {score}/100)"`. Filtrado: si
    `notify_only_on_issues=True` y verdict=safe_to_play → devuelve None
    (Regla 12b.2.2: omitir > toast vacía).
- Wiring (`composition_root.py`): nueva función `build_notifier()` (mismo
  patrón que `build_series_source()` 10 — no rompe la 3-tupla existente).
  Lee `settings.notifications.app_name` + `timeout_seconds`, construye
  `PlyerDesktopNotifier`. `__main__.py` actualizado para inyectar
  `notifier=build_notifier()` + `notify_settings=settings.notifications` en
  MainWindow.
- UI integration (`ui/main_window.py`):
  - `__init__` recibe `notifier: DesktopNotifier | None` y
    `notify_settings: Notifications | None` kwargs opcionales (backwards-
    compat: defaults None — tests existentes sin notif no crashean).
  - `_apply_run` invoca `_maybe_send_notification(run)` al final (no
    blocking — plyer.notify es blando <10ms, corre en main loop, no
    worker thread).
  - `_maybe_send_notification`: no-op si notifier/None; log
    `notification.skip` si `enabled=False`; si formatter devuelve None
    → log `notification.skip` con `reason="verdict_safe_filter"`; si no,
    llama `notifier.notify(n)` envuelto en try/except (defense-in-depth
    contra adapter buggy — el adapter ya captura, pero por si un futuro
    adapter no respeta el contrato).
  - No tocar `RunFullDiagnostics` (notificaciones no son etapa de
    orquestación — son presentation pura, igual que 12b.1 Export).

**Decisiones de diseño:**
- Eventos estructurados (Regla 11.3) con namespace `notification`:
  `notification.start` / `notification.finish` / `notification.error` /
  `notification.skip` (skip = no emitido por filtrado, no por error).
- Mapeo verdict → label humano para que la toast NO muestre las claves
  internas del motor ("safe_to_play" es un key, no UX). Etiquetas ES
  (idioma del producto).
- Filtrado de `notify_only_on_issues` con `verdict=safe_to_play` supuesto
  EXCELENTE. Los demás verdicts (`playable`, `not_recommended_ranked`,
  `serious_issue`) son el "issue" que el usuario quiere ver — notifican
  igual.
- `build_notifier()` function separada en composition_root en vez de
  extender la 3-tupla (`build_run_full_diagnostics`) o añadir un 4to
  elemento — patrón ya establecido con `build_series_source()` (Fase 10).
  No rompe callers existentes.

**Dependencias nuevas:** `plyer>=2.1.0`.

**Choque con protocolos:**
- Protocolo 1 (separación `models/`/`domain/`): `notifications/` importa
  plyer (en adapter) y de `models/` (en formatter). `models/notification.py`
  es puro — no toca psutil/sqlite3/subprocess/plyer. El formatter solo
  importa de `models/`. OK.
- Protocolo 6 (DI por constructor): `PlyerDesktopNotifier(app_name, timeout)`
  inyectado en MainWindow via kwargs. `MainWindow(notifier=..., notify_settings=...)`.
- Protocolo 8 (import diferido y encapsulado): generalizado a toda lib
  externa de infraestructura (Regla 12b.2.1). Plyer importado DENTRO de
  `__init__` del adapter, no top-of-file.
- Regla 11.3 (eventos estructurados): namespace `notification` con
  `event=<estado>` y extras relevantes por rama. `JsonFormatter` omite None
  (Regla 11.2).
- Regla 9.5 (YAGNI): no pre-construir un scheduler de notificaciones
  recurrentes (eso es 12b.3 Reportes). La notif es reactiva al evento
  de terminar un run.
- Protocolo 25 (vulture): todos los módulos son reachable desde
  `composition_root` + `__main__`. Si plyer falta y adapter se vuelve
  no-op, no es dead code (hay tests cubriendo el branch `_available=False`).

**Definition of Done:**
- `Settings.notifications.enabled` por default False; toggle via
  config.toml o env `GND_NOTIFICATIONS__ENABLED=true`.
- Run completo → toast nativa con título "GND — {etiqueta_verdict}" y
  message "{headline} (Score: {score}/100)".
- `notify_only_on_issues=True` suprime notif para `verdict=safe_to_play`
  y NO suprime para los demás verdicts.
- Falla de plyer (`NotImplementedError` backend ausente, `ImportError` lib
  faltante, `OSError`/`RuntimeError` de backends) no rompe ni run ni UI
  — logueado via `event="notification.error"` o `event="notification.skip"`.
- Tests cubren:
  - Formatter: 4 verdicts × 2 estados de `notify_only_on_issues`, formato
    del title/message, boundaries de score (0, 100), VO validation.
  - Adapter: notify exitoso (kwargs a plyer), captura NotImplementedError/
    OSError/RuntimeError/custom Exception sin propagar, eventos start/finish/
    error vía caplog, plyer no disponible (ImportError mockeado → no-op),
    compliance con Protocol DesktopNotifier.
  - Fake: acumulación, orden, compliance con Protocol.
  - MainWindow smoke: `_apply_run` con `enabled=True` dispara 1 notif;
    `enabled=False` no dispara; sin notifier kwarg (backwards-compat) no
    crashea; `notifier=None` + settings seteados no crashea;
    `notify_only_on_issues=True` suprime safe_to_play y NO suprime
    serious_issue (probe con 15% packet_loss produce verdict != safe).
- `ruff+black+vulture` limpio. Suite verde (641 + 46 = 687 unit + 17 deselected).

Reglas transversales que aplican a toda la fase (12a y 12b):

- **Protocolo 1** (separación `models/`/`domain/`): adaptadores reales en
  `network/`, Protocol en `domain/`, modelos en `models/`.
- **Protocolo 6** (DI por constructor): nuevos_kwargs en
  `RunFullDiagnostics` con default `None` (backwards compatible).
- **Protocolo 19** (Schema v2 retro-compat): solo AÑADIR tablas/columnas
  con defaults nullable, nunca modificar existentes.
- **Protocolo 5** (`frozen=True`): añadir campos con default no rompe
  inmutabilidad.
- **Protocolo 8** (psutil import diferido): replicar patrón
  `active_game_server_detector.py` para todo nuevo adaptador que use psutil.
- **Regla 9.1 / `DatabaseConnectionFactory`**: ninguna feature 12a introduce
  cross-thread nuevo. `execute()` pide conn del worker thread existente; las
  nuevas persistencias pasan por `repository.save_run` extendido (que ya pide
  su conn propia).
- **Regla 11.1 / `controller.py` (single-run)**: ninguna feature 12a lanza
  corridas paralelas; el guard `is_running()` del controller sigue válido.
- **Protocolo 25** (vulture obligatorio antes de cerrar): todas las features
  whitelisteada con comentario explicativo en `pyproject.toml` si generan
  falsos positivos (Regla 11.4 — overrides de ABCs/lib estándar).
- **Logging (Reglas 11.3 / 11.2, Protocolos 32-34)**: cada etapa nueva emite
  `stage.start`/`stage.finish` con keys `event`+`stage` y naming
  `<namespace>.<verbo>`. `JsonFormatter` omite `None`.
- **Graphify**: tras cada feature, post-commit (hook activo) reconstruye
  `graphify-out/graph.json`. Verificar `GRAPH_REPORT.md` por god nodes
  introducidos (riesgo: `composition_root` gana 3 imports nuevos en 12a;
  revisitado en cierre).

Dependencias nuevas:

- **Fase 12a:** ninguna externa (solo stdlib + `psutil` ya presente).
- **Fase 12b (potenciales, se confirman al kickoff de 12b):**
  - WARP compare: binario `warp-cli` en PATH (no lib Python); FakeWarpController
    para tests.
  - Speed test: `slicer` (lib) ó subprocess `ookla-speedtest` — decisión
    técnica al kickoff de 12b.
  - Notificaciones: `plyer` (lib multiplataforma) — verificar estado.
  - Export PDF: `reportlab` (preferido sobre `weasyprint` por dependencias
    GTK/Cairo en Windows).
  - Reportes: stdlib `sqlite3` + scheduler (`threading.Timer` o integrado al
    controller existente).

Cada ítem de la fase se planifica como sub-fase independiente cuando se
priorice, siguiendo el mismo formato (objetivo + DoD + dependencias + choques).

---

## Fase 13 — Extensibilidad multi-juego

**Objetivo:** implementar `GameDiagnosticsModule` (Protocol de `ARCHITECTURE.md` §7) para al menos un segundo juego (ej. Valorant), validando que no fue necesario tocar `analysis/`, `recommendations/`, ni `database/`.

**Definition of Done:** agregar un juego nuevo es, en líneas de código, mayormente contenido dentro de `diagnostics/games/<nuevo_juego>.py`.

---

## Fase 14 — Precisión de medición para LoL: IP real del server de partida vía lockfile + LCU

**Objetivo:** completar la detección de IP real del servidor de partida activo
para League of Legends usando el lockfile del cliente y la LCU API
(`gameflowSession.serverIp`), de modo que los ms medidos correspondan al server
real de partida y no al proxy `riot_public`. Es prerequisito para cualquier
monitoreo en vivo (Fase 15).

**Contexto:** Fase 14.0a ya entregó VOs (`GameflowSession`, `LockfileData`),
Protocols (`LockfileReader`, `LcuClient`) y Fakes. La investigación previa
(Regla 14.0a.1) determinó que el tier `regional_edge` (hostname regional → IP)
solo resuelve Riot-direct en NA1/EUW1; el resto es Cloudflare-anycast o
NXDOMAIN. Por eso el alcance se reduce al tier `exact_ip` (IP cruda del LCU),
que funciona en todas las regiones.

**Sub-fases (en orden estricto):**

#### 14.0b — Adapter real `network/lockfile_discovery.py`
- Búsqueda de path configurable (config `lcu.lockfile_paths` con defaults por
  región/SO) + parseo defensivo del lockfile (`name:pid:port:password:protocol`).
- Degrada silenciosamente con log si LoL no está corriendo o el lockfile no
  existe (`event="lockfile.skip"`).
- Import diferido de `psutil`/`pathlib` (Regla 8 / Protocolo 8).
- DoD: adapter devuelve `LockfileData` cuando LoL corre, `None` + log cuando no;
  tests con fixtures de lockfile reales y paths inexistentes.

#### 14.0c — Adapter real `network/lcu_client_http.py`
- `urllib.request` stdlib (sin `requests` dep), Basic auth `riot:PASSWORD`,
  `verify=False` self-signed, timeout 2s, parseo JSON defensivo.
- Endpoint: `GET https://127.0.0.1:{port}/lol-gameflow/v1/session`.
- DoD: devuelve `GameflowSession` con `serverIp`/`phase` cuando hay partida;
  `None` + log en timeout/404/JSON inválido; no propaga excepción (EP §1.2).

#### 14.0d — Integración en `LeagueOfLegendsModule.detect_active_server`
- Cascada: lockfile → LCU → si `serverIp` presente → tier `exact_ip`, sino
  fallback al inspector actual (UDP) con tier `proxy_login`.
- Log eventos estructurados (`game_server.detect` con `precision_tier`,
  `region_tag`, `source`).
- DoD: con partida real devuelve `ActiveGameServerInfo(precision_tier="exact_ip")`;
  sin partida, fallback existente sin error.

#### 14.0e — DB schema v4 + config + wiring
- ALTER TABLE `active_game_servers` ADD COLUMN `precision_tier`/`region_tag`
  (idempotente vía PRAGMA, Regla 39).
- `config.lcu_*` opt-in (paths, timeout, enabled default False).
- `composition_root.build_game_module` extendido para inyectar adapters.
- DoD: migración idempotente; config fail-fast si valor inválido; tests de
  round-trip con nuevas columnas.

#### 14.0f — Integración en `RunFullDiagnostics`
- Specs de probe Riot dinámicas por `precision_tier`; provider sigue siendo
  `riot_game_server` (no rompe baselines).
- UI muestra el tier y una explicación honesta en el motor de recomendación.
- DoD: run completo con partida activa usa la IP real; sin partida, comportamiento
  actual intacto; baselines históricos no se contaminan.

#### 14.0g — Documentación
- `TECHNICAL_SPEC.md` §2.2 v2 + `ARCHITECTURE.md` actualizados; Regla 14.0a.1
  final en `lessons_learned.md`.

#### 14.0h — Validación in-vivo (no bloqueante para cerrar 14.0)
- LoL corriendo con partida activa → confirmar `gameClient.serverIp` aparece y
  el tier `exact_ip` despacha un ping correcto. Revisitar pregunta 4 del plan
  (TCP SYN a 443 sobre game server UDP) con evidencia empírica.

**Dependencias nuevas:** ninguna (stdlib `urllib`, `json`, `pathlib` + `psutil`
ya presente).

**Choque con protocolos:** Protocolo 19 (schema v4 solo ADD COLUMN), Protocolo 6
(DI por constructor, nuevos kwargs con default None), Protocolo 8 (imports
diferidos), EP §1.2 (degradación silenciosa).

**Definition of Done (fase):** con partida real de LoL activa, GND mide latencia
contra la IP real del server y el run log registra `precision_tier=exact_ip`;
sin partida, comportamiento v1 intacto; suite verde; ruff+black+vulture limpio.

---

## Fase 15 — Live Match Monitor (monitoreo en vivo durante la partida)

**Objetivo:** mientras hay una partida en curso, monitorear en tiempo real la
latencia al server real (Fase 14) y detectar picos transitorios (subidas de
400ms que se normalizan), alertando al usuario para que decida si seguir
jugando o dejarlo por ese día. Alcance "Básico" (sin overlay ni correlación con
recursos locales).

**Sub-fases:**

#### 15.1 — Detección de inicio/fin de partida
- Nuevo caso de uso `LiveMatchMonitor` (application) que consulta LCU gameflow
  phase periódicamente (polling configurable, default 5s).
- Estados: `idle` → `in_progress` (inicio) → `finished` (fin).
- Emite eventos estructurados (`live_match.start`, `live_match.finish`).
- DoD: detecta transición a `InProgress` y a `Finished`/`EndOfGame` sin
  falsos positivos; tests con FakeLcuClient programable.

#### 15.2 — Ping continuo durante la partida
- Loop en thread daemon: ping al game server real cada N segundos
  (config `live_match.ping_interval_seconds`, default 2).
- Reusa `RealPingRunner` (o un proceso `ping -t` parseado en streaming para
  reducir overhead — decisión técnica al kickoff).
- Mantiene ventana rolling de últimos M minutos (config
  `live_match.rolling_window_minutes`, default 5).
- DoD: loop corre mientras la partida está activa y se detiene al terminar;
  no bloquea la UI (thread daemon + callback vía queue, patrón `controller.py`).

#### 15.3 — Detección de picos y alertas
- Pico = latencia > `spike_threshold_ms` (default 150) O > 2x baseline del
  server, durante al menos `spike_min_duration_s` (default 2s).
- Cooldown entre alertas (`alert_cooldown_s`, default 30s) para no spamear.
- Alertas: notificación toast (plyer) + sonido (`winsound`, stdlib) + log
  estructurado (`live_match.spike` con latencia, duración, timestamp).
- DoD: picos sintéticos disparan exactamente una alerta por cooldown;
  tests con FakePingRunner que inyecta secuencia con pico.

#### 15.4 — Persistencia del resumen de sesión — **COMPLETADA** (2026-11-30)
- Nueva tabla `live_match_sessions` (id, game_server_ip, precision_tier,
  started_at, ended_at, samples_count, spikes_count, latency_min/max/avg,
  jitter_avg) — Schema v4/v5 (solo ADD, Regla 39).
- Timeline de alta resolución opcional en JSONL (`live_match_YYYYMMDD.jsonl`)
  con timestamp ms + latencia + jitter + loss.
- DoD: al terminar la partida se persiste un resumen consultable desde
  History; tests con DB `:memory:`.

#### 15.5 — UI: indicador "Partida en curso" — **COMPLETADA** (2026-11-30)
- Indicador en la ventana principal (label + última latencia + estado
  OK/PICO) actualizado por el loop.
- Botón "Iniciar/Detener monitoreo manual" para casos donde no se detecta
  la partida automáticamente.
- Sin overlay (fuera de alcance básico).
- DoD: UI muestra latencia en vivo sin congelarse; tests smoke de MainWindow.
- Mejora 15.5.1 (2026-11-30): detección de desconexión (estado `disconnected`
  tras 3 muestras sin respuesta, alerta toast+sonido, recuperación automática).

**Config nueva (`config.toml`):**
```
[live_match]
enabled = false                 # opt-in (YAGNI v1)
ping_interval_seconds = 2
spike_threshold_ms = 150
spike_min_duration_s = 2
alert_cooldown_s = 30
rolling_window_minutes = 5
sound_alert = true
record_timeline = false         # JSONL de alta resolución
```

**Dependencias nuevas:** ninguna (`winsound` y `urllib` son stdlib; `psutil` y
`plyer` ya presentes).

**Choque con protocolos:** Protocolo 19 (schema ADD), Protocolo 6 (DI por
constructor), Protocolo 8 (imports diferidos), Regla 9.1 (DatabaseConnectionFactory
por hilo), Regla 11.1 (single-run guard del controller sigue válido para el
diagnóstico; el live monitor es un loop separado con su propio guard).

**Definition of Done (fase):** con una partida real de LoL, GND detecta el
inicio, monitorea latencia al server real cada 2s, alerta ante picos >150ms
con cooldown, persiste un resumen al terminar la partida; suite verde;
ruff+black+vulture limpio.

---

## Mejoras de Run Diagnostics (post-Fase 15/16.1, pre-Fase 16) — PLAN

Contexto: `Run Diagnostics` (pre-partida) y `Evaluar partida` (Fase 16.1, en vivo)
miden cosas distintas. Esta mejora refuerza el diagnóstico pre-partida sin tocar
el assessment en vivo ni su separación de `Recommendation`/`_rule5`.
Orden de ejecución dentro del plan: **R1 → R2 → R3 → R4 → R5**.

### R1 — Providers Riot separados + helper de `responsible` (prioridad inmediata)

**Problema:** `auth.riotgames.com` (tránsito internacional vía Cloudflare, ~78 ms
desde LATAM) y `lol.secure.dyn.riotcdn.net` (edge/CDN cercano, ~13 ms) comparten
provider `riot_public`. El baseline histórico los promedia y el motor toma el
último probe del provider, así que un deterioro del salto internacional puede
quedar invisible para la Regla 5. Además, export/reportes muestran
`unknown` crudo, a diferencia de la UI.

**Alcance:**

1. Providers explícitos, sin tocar `RealPingRunner` ni `riot_game_server`:
   - `riot_international` → `auth.riotgames.com`
   - `riot_cdn_local` → `lol.secure.dyn.riotcdn.net`
   - `riot_game_server` → intacto (`exact_ip` vía LCU, Fase 14).
2. Config (`targets`): campos nuevos `riot_cdn_local`, `riot_international`,
   `riot_cdn_local_ipv6`, `riot_international_ipv6` (rename limpio; los defaults
   reproducen los hosts actuales — el `config.toml` del repo no sobrescribe
   `[targets]`). `LeagueOfLegendsModule.public_endpoints()` declara el provider
   correcto por host/familia; `DiagnosticTargets`, fallback sin módulo y etapa
   DNS consumen la misma división.
3. Consumidores a actualizar en el mismo cambio:
   - detector anti-telemetría (unión de ambos grupos de hosts para exclusión);
   - `ValorantModule` lee la unión bajo `valorant_public` (comportamiento
     observable sin cambio; su división queda fuera de R1);
   - visualización: default histórico Riot pasa a `riot_international`.
4. Baseline retrocompatible **en lectura, sin migración de datos**: al pedir el
   baseline de `riot_international`/`riot_cdn_local` se incluyen filas legacy
   `provider="riot_public"` cuyo `target_ip` (host original persistido) pertenece
   al grupo nuevo. Alias genérico en el cálculo (la capa de aplicación aporta
   provider legacy + hosts; `analysis/` no hardcodea conocimiento de LoL).
   Aplica también a las lecturas visuales por provider.
5. Motor y traceroute sin dependencia del orden entre providers:
   - Reglas 4/5 evalúan `riot_international` (o `riot_game_server` si tiene
     stats) contra su baseline propio. `riot_cdn_local` no es proxy: se
     persiste, se muestra y tiene baseline/Historical Comparison, pero no
     dispara Regla 4/5 en R1.
   - Traceroute de juego selecciona explícitamente `riot_international` por
     familia; si no está configurado, no se sustituye por el CDN.
   - Contrato R1: un endpoint efectivo por `(provider, family)` en los proxies
     Riot. Un futuro segundo target internacional bajo el mismo provider
     exigirá selección por target/rol.
6. Helper puro compartido
   `format_responsible_component(component, verdict=None)` junto a
   `RESPONSIBLE_COMPONENTS` en `models/recommendation.py`:
   `unknown + safe_to_play → "ninguno (sin problemas detectados)"`;
   otro `unknown → "sin determinar"`; conocidos sin cambio. Lo consumen
   `ui/sections.py`, `export/markdown_renderer.py` y `reports/composer.py`
   (en el composer se normaliza **cada run con su veredicto antes** de contar
   el agregado). El valor canónico en DB sigue siendo `unknown`.
7. Segundo target de Miami fuera del ASN de Cloudflare: **fuera de R1** hasta
   verificar empíricamente DNS/ASN/ruta/respuesta (Regla de Oro 14.0a.1).

**Definition of Done (R1):**

- Con endpoints en orden invertido, la Regla 5 sigue usando el internacional;
  internacional >2× su baseline dispara aunque el CDN esté perfecto; solo-CDN
  degradado no dispara Regla 5.
- Baseline mixto legacy+new sin doble conteo ni mezcla de hosts; filas viejas
  exportadas siguen mostrando `riot_public` (fidelidad histórica).
- Traceroute Riot va al internacional aunque el CDN figure primero.
- UI, export Markdown y agregado de reportes nunca muestran `unknown` crudo.
- Tras los tests: grep de `riot_public` en `src/` + revisión de la whitelist
  `[tool.vulture]` en `pyproject.toml` — no contiene literales del provider
  hoy, pero hay que confirmar que el rename no deje símbolos huérfanos ni
  falsos positivos nuevos. Solo se agregan entradas a la whitelist si son
  falsos positivos genuinos (Protocolo 35); código muerto real se borra.
- Suite verde; `ruff`, `black --check` y `vulture` (repo completo) limpios.

### R2 — Correlación histórica pre-partida vs partida real (report-only) — IMPLEMENTADO

**Problema:** el diagnóstico pre-partida y la partida en vivo miden cosas
distintas y nunca se cruzaban: sin ese cruce, cualquier predicción
pre-partida (Fase 16) sería conjetura.

**Alcance implementado (2026-12-09):**

1. **Pareo**: cada `LiveMatchSession` (hasta
   `config.live_match.pre_match_correlation_sessions_limit`, default 50) se
   cruza con el último `DiagnosticRun` **terminado** (`finished_at`) en la
   ventana previa a `session.started_at` —
   `config.live_match.pre_match_correlation_window_minutes` (default 15). Un
   run que termina después del inicio de la partida no cuenta. Lectura con
   los puertos existentes (`RunHistoryReader.get_runs_in_period` +
   `LiveMatchSessionRepository.list_recent`), **sin cambio de schema**; el
   reader filtra por `started_at`, así que la lectura lleva 1 h de margen
   previo y el cálculo filtra exacto por `finished_at`.
2. **Reporte** (`models/pre_match_correlation.py` +
   `application/pre_match_correlation.py`, función pura
   `correlate_pre_match` + `PreMatchCorrelationUseCase`): cobertura
   (pareadas/total), tabla de pares (score/veredicto, probe
   `riot_international`, hop culpable del traceroute internacional, franja
   horaria de inicio vs spikes/`latency_max_ms`/`latency_avg_ms` live),
   correlaciones de Pearson descriptivas (score e internacional vs
   `latency_max`/spikes; solo con n ≥ 3 y varianza) y agregados por veredicto,
   por franja horaria y por presencia de hop culpable.
3. **Internacional**: probe `riot_international` post-R1 (IPv4 preferido;
   el último ante duplicados, como el motor). Runs legacy `riot_public`
   figuran con internacional `None` (no se puede separar de la CDN). Probe
   no-SUCCESS = `None`, excluido de correlaciones (nunca 0).
4. **Superficie**: pestaña UI "Correlación" on-demand (worker + `root.after`,
   patrón Fase 16.1). **Sin veredicto ni predicción nueva, sin score**: el
   reporte describe; recién con datos se evalúa Fase 16.

**Verificación:** tests nuevos del cálculo, el use case (fakes) y el
formatter/wiring (25); suite unitaria completa verde; ruff/black/vulture
limpios. Sin tests de integración nuevos (R2 no toca la capa de red).

### R3 — Baseline por franja horaria (primero report-only) — IMPLEMENTADO

**Problema:** el baseline global promedia todo el día; una franja pico
(19:00–22:30) sistemáticamente peor queda diluida en el promedio y la
comparación histórica no distingue "malo para esta hora" de "malo en
general". Antecedente visual: `best_hours_to_play`.

**Alcance implementado (2026-12-09):**

1. **Ventana y mínimos configurables** (`config.thresholds`):
   `baseline_peak_start`/`baseline_peak_end` (default `19:00`/`22:30`,
   formato `HH:MM`, ventana `[start, end)`; cruza medianoche si
   start > end), `baseline_time_slot_min_samples` (default 10) y
   `baseline_time_slot_min_days` (default 5). Fail-fast en
   `DiagnosticParams` si la ventana o los mínimos son inválidos.
2. **Cálculo** (`analysis/baseline.py::compute_time_slot_baseline` +
   VOs `TimeOfDayWindow`/`TimeSlotBaseline` en
   `models/historical_baseline.py`): por provider, baseline de la franja
   que contiene al run (pico o su complementaria) vs global del mismo
   período, solo probes `SUCCESS` (nunca 0 por medición fallida, Regla
   4.1), con el alias legacy R1, y conteo de días distintos. La franja
   es efectiva solo si cumple ambos mínimos; si no, efectivo = global.
3. **Superficie**: bloque "Baseline por franja" en Historical
   Comparison (todos los providers, tras cada run): global vs franja
   (avg, n, días, fuente `franja`/`global (fallback)`); franja
   insuficiente se muestra `--`, nunca como señal. Etapa 5 de
   `RunFullDiagnostics` lo cachea en `last_time_slot_baselines` (misma
   conexión que el global) y `MainWindow` lo pasa en el state, sin
   reabrir DB. **Sin cambio de schema; score, motor y anomalía
   (`avg + 2σ` sobre el global) intactos.** Recién con datos
   suficientes se evalúa uso en score/motor.

**Verificación:** tests nuevos de ventana (bordes/medianoche), cálculo
(pico/off-peak, fallback por n y por días, bordes exactos, no-SUCCESS,
alias legacy, global intacto), validaciones VO/params/config y
formatter (15+ casos); suite completa verde; ruff/black/vulture limpios.

### R4 — Burst probe y percentiles de cola (prototipo opt-in) — IMPLEMENTADO

**Problema:** el probe normal (8 muestras) ve el promedio pero no la cola:
un pico sostenido de 1-2 s dentro de la ventana queda diluido en `avg` y el
`max` de 8 muestras es demasiado ruidoso como señal.

**Alcance implementado (2026-12-09):**

1. **Mecánica opt-in** (`config.probes.burst_enabled=False`,
   `burst_count=30`): el probe `riot_international` IPv4 efectivo (R1)
   reemplaza su count por `burst_count` dentro del pool paralelo — sin
   probe extra ni provider nuevo (una sola fila persistida, `samples~30`;
   motor/score usan su `avg` como hoy). Sin internacional IPv4 no hay
   burst: nunca se sustituye por el CDN ni por IPv6. Limitación Windows:
   el `ping` nativo no acepta intervalo de 150 ms (fijo ~1 s), así que el
   burst de 30 tarda ~30 s — por eso es opt-in de prototipo.
2. **Percentiles reales de la corrida** (nearest-rank; p95 = 29º de 30,
   p99 ≈ máximo): `RealPingRunner` ploma los RTTs individuales al nuevo
   campo `LatencyStats.rtt_ms` (default vacío, `compare=False`; la DB
   sigue guardando solo agregados — **sin cambio de schema**) y
   `analysis/burst.compute_burst_stats` calcula p95/max en memoria.
   Sin RTTs plomados o con <10 muestras recibidas, p95 es ausente
   (`--`), nunca 0.
3. **Baseline de percentiles, nunca de promedios**: distribución de
   `max_ms` solo de corridas burst previas (SUCCESS, IPv4,
   `samples >= burst_count//2`, alias legacy R1,
   `compute_burst_percentile_baseline`), p95 nearest-rank de la serie;
   utilizable con n≥3 corridas mostrando n. Es referencia del máximo
   actual (la DB no persiste RTTs individuales), no del p95 actual.
4. **Superficie**: bloque "Burst internacional" en Historical Comparison
   vía cachés `last_burst_stats`/`last_burst_baseline` de Etapa 5
   (patrón R3, sin reabrir DB). **Sin cambio de veredicto**: el burst no
   entra a baselines de score/motor hasta validar con R2.

**Verificación:** tests nuevos de percentiles, plumbing del runner real,
stats ausentes con guarda, baseline solo-burst (exclusiones por
samples/familia/provider/outcome/período, alias legacy, guarda n≥3),
validaciones de params/config, formatter y `execute()` e2e con DB real
(count reemplazado, un solo probe, cachés pobladas); suite completa
verde; ruff/black/vulture limpios.

### R5 — Bufferbloat bajo carga controlada (experimental, separado) — IMPLEMENTADO

**Problema:** el diagnóstico normal mide la red en reposo; si el
router/ISP acumula buffer bajo carga (bufferbloat), la latencia en
partida se dispara aunque el reposo se vea perfecto. R5 mide esa
suba de forma aislada y opt-in, sin contaminar el run normal.

**Alcance implementado (2026-12-09) — decisiones cerradas con el usuario:**

1. **Fuente de carga: ookla concurrente.** Un puerto nuevo
   (`domain/ports/load_generator.py::LoadGenerator`/`LoadHandle`)
   abstrae la carga; el adapter real (`OoklaLoadGenerator`) reusa el
   `SpeedTestController` existente corriendo en background mientras
   se mide la fase bajo carga, y `finish()` hace join antes de
   medir la recuperación. Ookla satura el enlace real (no una tasa
   fija baja que en enlaces anchos ni rozaría el buffer: el falso
   negativo que la spec mandataba validar) y su throughput
   alcanzado se muestra como evidencia de que hubo carga de verdad.
   Sin binario en PATH: resultado `sin_datos` con explicación,
   nunca crash (Regla 12b.2.1).
2. **Medición:** ping al gateway (`local`) y al `riot_international`
   IPv4 efectivo (primer host del grupo; sin grupo no hay target —
   nunca sustitución por el CDN, R1.2), 10 muestras por target en
   reposo/recuperación (configurable), en paralelo dentro de cada
   fase. Fases: reposo → carga → recuperación. La fase bajo carga
   se muestrea en batches cortos (mitad de `samples_per_phase`)
   **hasta que la carga termina** y se mergea en una sola fase:
   corrección tras la validación in-vivo (un batch fijo de ~10 s
   cubría solo el arranque de la descarga de ookla; la subida y su
   cola drenando contaminaban la recuperación — medido: recovery
   avg=235 ms con la carga ya cortada). El último batch puede
   incluir muestras posteriores al fin de la carga (cola
   drenando); eso se avisa en la explicación. La rampa inicial de
   ookla queda incluida en las primeras muestras bajo carga.
3. **Grado experimental provisorio, report-only:** por target, delta
   de promedio carga−reposo (nunca 0 por fase fallida, Regla 4.1;
   p95 por fase nearest-rank reutilizando R4, ausente sin RTTs
   plomados). Umbrales configurables (`config.bufferbloat`,
   default moderado ≥10 ms / alto ≥30 ms de delta). El grado global
   es el peor target; con carga fallida/no disponible es
   `sin_datos` aunque haya números. La UI distingue origen local
   (gateway: Wi-Fi/router) vs aguas arriba (internacional: ISP/ruta)
   y avisa si la latencia no volvió al reposo tras cortar la carga.
4. **Superficie separada:** botón "Bufferbloat" + pestaña on-demand
   (`config.bufferbloat.enabled`, default apagado), controller en
   thread daemon (patrón Speed Test). **Sin persistencia, sin
   cambio de schema; score, motor, baselines y veredicto intactos.**
   Durante la medición se bloquea si hay otra medición invasiva en
   curso (diagnóstico/WARP/speed test), porque competiría por el
   mismo enlace que se pretende saturar de forma controlada.

**Verificación:** tests nuevos de análisis puro (stats por fase,
p95/ausencias, bordes de clasificación, overall), VOs/config/
formatter, caso de uso con fakes (orden de fases con la carga
activa solo en la central, sin CDN, carga no disponible/fallida al
arrancar y durante, recuperación tras el join, targets ausentes),
adapter real sobre controller fake y wiring del builder;
suite completa y ruff/black/vulture (ver session_log al cierre).
**Pendiente de validación in-vivo:** ensayar contra una carga real
conocida y revisar falsos negativos antes de confiar en el grado;
recién con eso se evalúa persistencia o uso en score/motor.

---

## Fase 16 — (Futuro, fuera de alcance básico)

Reservada para mejoras posteriores, a priorizar cuando Fase 15 esté cerrada:
- Correlación con recursos locales en picos (CPU/GPU/RAM/red via `psutil`,
  top procesos, ancho de banda, Wi-Fi RSSI/canal en tiempo real).
- Overlay always-on-top con métricas en vivo.
- Predicción pre-partida: probabilidad de picos basada en baseline + jitter.
- Tecnologías opcionales: `pynvml` (GPU NVIDIA), `pywin32` (ventanas/topmost),
  `icmplib` (ping raw de alta frecuencia, requiere admin en Windows).

---

## Estrategia de testing transversal

- **Unitarios:** dominio, análisis, motor de recomendación — sin red ni disco real, 100% mockeado vía los `Protocol`.
- **Integración:** capa de red real, marcada aparte, no bloqueante para desarrollo offline.
- **Fixtures grabadas:** outputs reales de `ping`/`tracert` guardados como texto para tests deterministas y reproducibles sin depender de la red del momento.
- **Invariantes de negocio como tests explícitos:** ej. "nunca `safe_to_play` con packet loss crítico" — estos son los tests que más valor aportan y deben escribirse antes que los de caso feliz.
