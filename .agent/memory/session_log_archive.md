# Session Log — ARCHIVO

> Detalle completo de sesiones ya resumidas en `session_log.md` (HISTORIAL RELEVANTE).
> No se lee automáticamente al inicio de sesión. Consultar solo si hace falta
> el detalle exacto de archivos/tests/decisiones de una fase vieja.

---

## Sesión Fase 15.4 + 15.5 + mejora 15.5.1 (2026-11-30)

**Contexto:** cerrar la Fase 15 (Live Match Monitor) con persistencia del
resumen de sesión, UI con indicador "Partida en curso" + botón manual, cableado
automático tras `Run Diagnostics`, y detección de caída de conectividad.

**Implementado:**
- 15.4: modelo `LiveMatchSession` (frozen) + port `LiveMatchSessionRepository`
  + Fake + adapter `SqliteLiveMatchSessionRepository` + tabla `live_match_sessions`
  (schema v5) + builder `build_live_match_session_repository()`. El monitor
  persiste al finalizar la partida (samples, spikes, latencia min/max/avg,
  jitter avg, tier, región). Timeline JSONL opcional (`record_timeline`).
- 15.5: `MainWindow` gana kwarg `live_match_monitor` (backwards-compat). Top bar:
  label `Live: ...` + botón Start/Stop. Arranque automático en `run()` y tras
  cada run exitoso; polling 1s; parada en `close()`. Botón vuelve a
  "Start Live Monitor" al terminar.
- 15.5.1: detección de desconexión — estado `disconnected` tras N muestras
  consecutivas sin respuesta (default 3), alerta toast+sonido, recuperación
  automática con toast "Conectividad restaurada". UI muestra
  `Live: SIN CONECTIVIDAD`.
- Wiring en `__main__.py`: `build_live_match_monitor()` (solo si LCU enabled +
  juego LoL), inyectado en MainWindow.
- Tests: `test_sqlite_live_match_session_repository.py` (4),
  `test_live_match_monitor_persistence.py` (2). Vulture whitelist actualizada.
- Suite final: **1025 unit + 17 integration**, ruff+black+vulture limpios.

**Pendiente:** Fase 16 (correlación recursos, overlay, predicción, timeline UI).
TECHNICAL_SPEC §2.2 v2 (doc opcional). 4 commits locales sin pushear.

---

## Sesión Fase 14 (14.0b-g) + Fase 15 (15.1-15.3) + fixes de producción (2026-11-29/30)

**Contexto:** completar detección de IP real del server de LoL (Fase 14) y
Live Match Monitor básico (Fase 15), corregir bugs encontrados en pruebas
reales (traceroute encoding, lockfile protocol, hops vacíos).

**Implementado:**
- 14.0b: `RealLockfileReader` (discovery paths/procesos/defaults, password no logueado). 10 tests.
- 14.0c: `RealLcuClient` (urllib, Basic auth, TLS self-signed localhost, timeout 2s). 12 tests.
- 14.0d: cascada `exact_ip` en `LeagueOfLegendsModule.detect_active_server` (lockfile→LCU→tier exact_ip, sino fallback inspector). 7 tests.
- 14.0e: schema v4 (`precision_tier`/`region_tag`), config `lcu.*` opt-in, wiring en composition_root.
- 14.0f/g: logs precision_tier/region_tag, docs roadmap/plan actualizados.
- 15.1-15.3: `LiveMatchMonitor` (auto-detect partida, ping continuo, picos, alertas toast+sonido, cooldown). 3 tests.
- Fixes producción: encoding `errors="replace"` en ping/traceroute (byte 0xa0), guard `hops` vacíos en run_full_diagnostics e history reader, protocolos `https`/`http` en `LockfileData`, UI error "hops no puede ser vacío" resuelto.
- Config: `lcu.*` y `live_match.*` (opt-in). Vulture whitelist actualizada. Suite: 1019 unit + 17 integration, ruff+black+vulture+pip-audit limpios.

**Pendiente en esa sesión:** 14.0h (validación in-vivo con partida real), 15.4 (persistencia resumen), 15.5 (UI monitor), cableado LiveMatchMonitor a UI.

---

## Sesión Post-Fase 13 (sesión 4) — Validación in-vivo WARP Comparison: APROBADA Y CERRADA (2026-07-30)

**Contexto:** re-corrida del botón "Run WARP Comparison" con
warp-cli 2026.6.850.0 tras los fixes de la sesión 3 (Reglas
12b.4.4 polling + 12b.4.5 providers fallidos). Objetivo: cerrar el
pendiente de validación in-vivo con éxito antes de evaluar Fase 14+.

**Resultado:** los 3 puntos de validación del pendiente sesión 3
pasaron limpios, sin warnings/state_timeout en el log:

1. **Restore fiel OK (Regla 12b.4.3):** `warp-cli settings list`
   corrido antes y después de la comparación — idéntico
   (`Mode: Warp`, `tunnel protocol: MASQUE`). El adapter restauró
   modo+protocolo correctamente, no cayó al fallback ni al default
   ciego. Antes del fix sesión 2 el restore perdía el modo elegido.

2. **Columna Status "FAILED" OK (Regla 12b.4.5):** la fila `local`
   (gateway 172.16.0.1) falló en ambas corridas (off y on) — timeouts
   reales contra ese gateway, puntuales de la red, no bug de GND —
   y la tabla lo marcó como `FAILED` en la columna nueva, con
   `delta=None`/`delta_pct=None` mostrados como "-" (NO como -100%
   falso mejora). Bug 2 sesión 3 confirmado resuelto en UI real,
   no solo en tests.

   Log puntual: 2 entradas `event="ping.timeout" target=172.16.0.1
   provider="local"` (una por corrida) — esperadas y correctas,
   reflejan realidad de red, no defecto de orquestación.

3. **Race condition resuelta (Regla 12b.4.4):** sin `WARP enable no
   conectó: connecting` en el log, sin `state_timeout` verdict.
   El poll `_wait_for_warp_state(connected, timeout=15s)` esperó
   efectivamente la transición async del daemon antes de medir.

**Comportamiento de red confirmado (discusión de diseño #4, ya en
`observations.md`):** `riot_public` y `cloudflare` mejoraron con
WARP; `google` y `quad9` empeoraron (tráfico rutado por el túnel).
Coincide con experiencia real previa reportada por el usuario
(`90ms→65-70ms` en riot_public). El score global ponderado puede
degradarse artificialmente bajo VPN — decisión: quedarse con
comportamiento actual (Option 1), re-discutir si WARP se vuelve
feature de uso frecuente.

**No se tocaron archivos de código ni de tests en esta sesión** —
es sesión de validación pura. El estado previo de la suite (943
unit + 17 integration, ruff+black+vulture limpio) queda igual.

**Cierre formal:**
- Fase 12b (Comparativa, reportes y automatización) — APROBADA Y
  CERRADA en in-vivo, todas sus sub-fases (12b.1-12b.5) validadas
  en producción en esta máquina (warp-cli 2026.6.850.0,
  ookla-speedtest, plyer, matplotlib).
- Fase 13 (Extensibilidad multi-juego) — ya estaba aprobada por
  tests + validación estática de DoD; no había pendiente in-vivo
  (LoL y Valorant son juegos instalados en otra máquina/usuario,
  su validación in-vivo es opcional y no bloquea).
- Próxima fase: 14+ (TBD al cierre de esta sesión). No quedan
  pendientes críticos en Fase 12 ni en Fase 13. La observación
  de ponderación bajo VPN (`observations.md`) queda abierta como
  decisión de diseño futura, no bloqueante.

---

## Sesión Post-Fase 13 (sesión 3) — WARP in-vivo: 2 bugs críticos race + provider fallido (2026-07-30)

**Contexto:** validación in-vivo real con warp-cli 2026.6.850.0.
Usuario tocó el botón "Run WARP Comparison" después de habilitar
`[warp_comparison]` en `config.toml` y encontró dos bugs serios.

**Bug 1 — Race condition `enable`/`diagnostic` (Regla 12b.4.4):**
el log mostraba `WARP enable no conectó: connecting` (DOS veces en
corridas distintas), seguido de pings que fallan con `DNS resolution
failed` y `timeout` hacia riot_public y gateway local. El use case
arrancaba las mediciones ANTES de que warp-cli termine de transicionar
a `connected` — agarraba la interfaz de red en un estado intermedio
no listo. Root cause: `warp-cli connect` NO bloquea hasta conectar,
solo manda el signal al daemon y devuelve; el daemon transiciona
async a `connecting`→`connected` en 1-3s. El `time.sleep(1.0)` ciego
era insuficiente y el `if not status.connected: warn` continuaba
de todas formas midiendo contra red rota.

**Bug 2 — Provider con medición fallida reportado como mejora (Regla 12b.4.5):**
cuando un provider fallaba completamente (DNS resolution failed,
outcome=UNREACHABLE/TIMEOUT), el reporte mostraba `avg_latency_ms=0.0`
y calculaba `Δ%=-100%` dando falsa impresión de "mejoró a cero" cuando
en realidad era fallo total de medición. Root cause:
`_compute_provider_deltas` con `avg_metric` retornaba `0.0` cuando
todos los probes del lado eran non-SUCCESS (vals=[], default 0.0),
violando Regla 4.1 ("probes faltantes se excluyen, no cuentan como 0").
Mismo root cause que bug 1: corrida bajo WARP con daemon en estado
intermedio → pings timeout-ean → falla total → 0.0 reportado como mejora.

**Discusión de diseño #4 (no es bug — anotado):** Google y Quad9
empeoran bajo WARP porque todo el tráfico se enruta por el túnel.
El score global pondera igual providers de DNS genéricos que el
target de juego (riot_public). El usuario explícitamente abrió la
discusión de si ponderar distinto bajo VPN. Decisión: no fixear,
anotar en `observations.md` para discutir en fase futura si WARP se
vuelve feature de uso frecuente.

**Confirmado con usuario:** cuando la medición SÍ corre bien
(`riot_public 82.2ms→63.2ms, -23.1%`), coincide con su experiencia
real reportada (`90ms→65-70ms` con WARP) → lógica de comparación OK,
solo timing de arranque y manejo de fallos son el problema.

**Archivos modificados:**
- `src/gnd/application/warp_comparison.py`: nuevos Protocols `Sleeper`
  + `PerfClock` (mismo patrón que RouteMonitor Regla 8.3); defaults
  `_DefaultSleeper`/`_DefaultPerfClock` para producción; `__init__`
  acepta `sleeper=None, perf_clock=None`. `WarpComparisonParams` +3
  fields: `enable_timeout_s=15.0`, `disable_timeout_s=10.0`,
  `poll_interval_s=0.5`. `_run_with_warp_state` reescrito: tras
  enable/disable, llama `_wait_for_warp_state(target_state, timeout,
  poll_interval_s)` que hace poll hasta match o timeout. `execute()`
  refactor: catch `WarpError` y devuelve `_build_state_timeout_result(exc)`
  con verdict="state_timeout" (NO propaga excepción). Nuevo helper
  `_append_failed_note` anexa providers con medición fallida al
  explanation. `_compute_provider_deltas` reescrito: filter_success
  excluye non-SUCCESS; si un lado no tiene SUCCESS, ese lado=None y
  status="failed_off"|"failed_on"|"failed_both". `_determine_verdict`
  acepta `failed_providers` y los anexa al explanation. `warp_target_state`
  en extras (evita clash con LogRecord attribute `target_state`).
- `src/gnd/models/warp_comparison.py`: `WarpComparisonDelta` extended:
  `warp_off_value: float | None`, `warp_on_value: float | None`,
  `delta: float | None`, `delta_pct: float | None` (ya era),
  `status: str = "ok"`. Backwards-compat (todos los fields nuevos
  opcionales o con default).
- `src/gnd/ui/warp_comparison_section.py`: nueva columna `status`
  en el Treeview (90px, anchor=center). Filas con `status != "ok"`
  muestran "FAILED" en la columna. Valores None → "-" en off/on/delta/pct.
  `verdict_colors["state_timeout"] = "#ce9178"` (orange). Si verdict
  es `state_timeout`, status_label muestra "Comparación abortada: WARP
  no transicionó al estado objetivo" en lugar de "Comparación
  completada".

**Archivos nuevos:** `tests/test_warp_comparison_use_case.py`:
- `class TestWarpStatePolling`: 4 tests (race enable OK, race enable
  timeout abort, race disable OK, race disable timeout abort).
- `class TestWarpComparisonFailedProviders`: 3 tests (provider falla
  solo en on → no se cuenta como mejora, falla en ambas → exclude del
  verdict, falla solo en off → table marca failed_off).
- Helpers `_FakeSleeper`, `_FakePerfClock`, `_ProgrammableStatusWarpController`,
  `_ProgrammableTransitionSleeper`, `_failed_probe`.

**Suite:** 936 → 943 unit (+7 tests nuevos: 4 polling + 3 failed providers),
17 integration. ruff+black+vulture (0 warnings) limpio.
Tests UI WARP/SpeedTest aislados: 20/20 (lesson 12b.4.2 sigue igual).

**Pendiente validación in-vivo post-fix:** usuario debe correr el botón
real con WARP prendido en modo UDP=WireGuard para confirmar que:
1) El poll detecta correctamente la transición a `connected` antes
   de medir (sin timeouts/DNS failed falsos). 2) El restore vuelve
   a `WireGuard` (no MASQUE default). 3) Si un provider falla, aparece
   como "FAILED" en la tabla (no -100%). Si WARP no transiciona en
   15s, verdict muestra "STATE_TIMEOUT" en naranja.

---

## Sesión Post-Fase 13 (sesión 1) — Habilitación real de Speed Test + fixes de producción (2026-07-30)

**Contexto:** usuario intenta habilitar `SpeedTest` vía `config.toml` y
descubre 1 bug bloqueante + 2 bugs visuales en la pantalla Speed Test. Esta
sesión NO es una fase nueva del roadmap — es cierre de deuda técnica
detectada en producción.

**Bug A — `config.toml` no cargaba (pre-Fase 13, oculto 13 fases):**
`GndSettings.load()` usaba `_env_file=path` pero `config.toml` es TOML, no
`.env`. En pydantic-settings v2, TOML no se carga automáticamente — requiere
`TomlConfigSettingsSource` vía `settings_customise_sources` + subclass dinámica
en `load()` (rechazo de `_toml_file=` como kwarg extra).

**Bug B — Badge "IMPROVED" enmascaraba latencia +684%**
(`speed_test_comparison.py:_determine_verdict`): el `_determine_verdict`
solo miraba `score >= 80` → "improved", ignorando los deltas de
latencia/jitter/loss entre gateway y speed test. Si latencia empeoraba
+684% pero el score del diagnóstico era alto (86), el badge decía
"IMPROVED". El "baseline = speed_test_result, comparison = speed_test_result"
(ambos SpeedTestResult, sin score del diagnóstico) era también incorrecto.

**Bug C — Template con variable cruzada**
(`speed_test_comparison_section.py:_score_label`): el template usaba
`result.baseline.server_name` (nombre del servidor de speed test, ej.
"Movistar Colombia") donde debería ir el score numérico del diagnóstico.
Mostraba `Diagnóstico: score=Movistar Colombia` en lugar de
`score=86/100, verdict=safe_to_play`.

**Archivos nuevos creados:**
- `config.toml` (raíz del repo): `[speed_test] enabled=true timeout_seconds=120`.
- `tests/test_config_toml_loading.py`: 10 tests de regresión. Escribe
  `config.toml` físico a `tmp_path` (no mocks), valida carga de secciones
  anidadas (speed_test, warp_comparison, notifications, logging, database,
  targets), sección ausente → defaults, TOML vacío → no rompe,
  lista TOML → list[str], y precedencia env vars > TOML.

**Archivos modificados:**
- `src/gnd/config/__init__.py`: import `TomlConfigSettingsSource` + override
  `settings_customise_sources` (orden: init > .env > env vars > toml > secrets)
  + `load()` crea subclass dinámica con `model_config['toml_file']` seteado
  (forma idiomática de pasar runtime el path sin `_toml_file=` rejections).
- `src/gnd/models/speed_test.py`: agrego dos fields al VO
  `SpeedTestComparisonResult`: `diagnostic_score: int | None` y
  `diagnostic_verdict: str | None` (None en path unavailable).
- `src/gnd/application/speed_test_comparison.py`: `execute` ya no construye
  `now = clock or datetime` residual; `_compute_comparison` ahora alimenta
  `diagnostic_score`/`diagnostic_verdict` desde `run.recommendation` en el
  resultado; `_determine_verdict` reescrito para priorizar anomalías de deltas
  lower-is-better (latency/jitter/loss vs gateway con thresholds >5ms/>5ms/>0.5pp)
  sobre el score absoluto del diagnóstico — si las métricas de red empeoran,
  el veredicto es "degraded" sin importar el score (bug B core fix).
  `_build_unavailable_result()` pierde params `started_at`/`finished_at`
  no usados (código muerto real desde Fase 12b.5, detectado por vulture).
- `src/gnd/application/warp_comparison.py`: mismo cleanup del parámetro
  muerto en `_build_unavailable_result` (mismo bug pre-existente, sin
  afectar el flujo execute).
- `src/gnd/ui/speed_test_comparison_section.py`: template de
  `_score_label` usa `result.diagnostic_score`/`diagnostic_verdict` en lugar
  de `result.baseline.server_name` (bug C fix); show vacío si los campos son
  None (path unavailable).
- `src/gnd/composition_root.py`: corrige bug de wiring `RealWarpController`:
  `timeout_seconds=settings.warp_comparison.timeout_seconds` (que no existe)
  → `enable_timeout_s=settings.warp_comparison.timeout_seconds` (param del
  adapter que matchea con "timeout para warp-cli connect" según docstring
  del config). Bug reportado por el usuario al arranque de sesión.
- `tests/test_speed_test_comparison_use_case.py`: 5 tests de regresión
  nuevos: `test_bug1_score_alto_con_latencia_empeorada_es_degraded_no_improved`
  (reproduce bug B exacto del usuario), jitter empeorado, packet loss
  empeorado, transporte de diag_score/verdict, caso unavailable None.
- `tests/test_speed_test_comparison_section.py`: 2 tests de regresión nuevos:
  `test_bug2_score_label_muestra_score_no_server_name` (valida template
  fixed) + `test_bug2_score_label_vacio_si_diagnostic_score_es_none`.
- `tests/test_warp_comparison_section.py` + `tests/test_speed_test_comparison_section.py`:
  `# FLAKYKNOWN (lesson 12b.4.2)` en module docstrings para documentar el
  flake de `tk.Tk()` bajo suite completa (NO es bug del producto).
- `pyproject.toml`: whitelist vulture + documentación:
  `SpeedTestComparisonUseCase`/`SpeedTestComparisonSection` (clases
  instanciadas por composition_root/MainWindow, falsos positivos),
  `settings_customise_sources` (override de pydantic-settings,
  patrón Regla 11.4), con comentarios explicativos en cada uno.
- `.agent/memory/lessons_learned.md`: agrego entrada "lesson 12b.4.2"
  con síntoma/causa raíz/decisión/workaround del flake tkinter.
- `.agent/memory/PROTOCOLO_SALIDA.md` (nuevo): protocolo de cierre de
  sesión con 5 puntos (run verificación + test de regresión obligatorio +
  rotación memoria + validar feature real + resumen usuario).

**Validación in-vivo real:**
- `config.toml` carga correctamente verificado en runtime.
- Speed test e2e real ejecutado 2 veces con `ookla-speedtest` real (25s y 32s):
  download=863-877 Mbps, upload=54 Mbps, latency=11ms, jitter=2ms,
  packet_loss=0%, server=Movistar (Colombia), ISP=Telmex Colombia.
- Botón "Run Speed Test" se habilita al arrancar (simulado
  `_update_speed_test_button_state`: `enabled=True` + `available=True`
  → state=`normal`).
- Baseline Cloudflare real extraído de `history.db`: sample_count=13,
  avg=63.21ms, stddev=22.90ms, threshold(+2σ)=109ms — latencia 70-80ms
  del usuario está 30ms por debajo del threshold, NO es anomalía.

**Suite:** 896 → 920 unit (+24 tests nuevos), 17 integration.
ruff + black + vulture (0 warnings) limpios. Tests UI aislados pasan (20/20).
31 tests UI con `tk.Tk()` real se deseleccionan en suite completa por
flake pre-existente (lesson 12b.4.2), pero pasan consistentemente aislados.

---

## AVISO — contenido histórico perdido (2026-07-30, sesión 2)

> Durante la sesión 2 (Habilitación WARP), al rotar la memoria mueva la
> sesión 1 al archive, se produjo un accidente de scripting de PowerShell
> que destruyó el contenido completo del archivo `session_log_archive.md`
> previo a esa sesión. Este archivo contenía detalle completo de las
> sesiones Fase 2 → Fase 12b.5 (~600 líneas), comprimido en `session_log.md`
> en "HISTORIAL RELEVANTE" (1-2 líneas por sesión).
>
> Lo que quedó intacto: el "HISTORIAL RELEVANTE" en `session_log.md`
> (resumen 1-2 líneas por fase, todavía navegable). Las Reglas de Oro
> completas por fase se preservaron todas en `lessons_learned.md` y
> `lessons_learned_archive.md` (esos archivos N0 fueron afectados).
>
> Lo que se perdió: el detalle extendido archivo por archivo, test por
> test, decisiones de implementación por sesión, que vivía solo acá. Es
> información de "debug arqueológico" — solo se consultaba con grep bajo
> demanda si una tarea tocaba una fase vieja.
>
> Recomendación: si una tarea futura toca un módulo de fase vieja
> (2-12b.5), no hay archive detallado que greppear — confiar en
> `lessons_learned_archive.md` (reglas) + el código actual + los tests
> actuales para reconstruir el contexto. No reificar el archive (YAGNI);
> si una consulta necesita el detalle, reconstruír ad-hoc con `git log`
> sobre los archivos tocados.
>
> Bug de scripting que lo causó: en PowerShell 5.1,
> `Add-Content -Encoding utf8` puede agregar contenido con codificación
> incompatible con caracteres no-ASCII preexistentes en el archivo,
> corrompiendo bytes adyacentes. La recuperación intentada con
> `[System.IO.File]::ReadAllText` + `IndexOf` truncó mal el contenido.
> **Lesson para el agente: realizar ediciones a archivos ASCII-heavy
> con el tool `edit`, no con `Add-Content` desde PowerShell.** El tool
> `edit` y `write` manejan UTF-8 consistente.

---

## Sesiones posteriores (resumen en `session_log.md` HISTORIAL RELEVANTE)

> Detalle completo de Fase 2 → Fase 12b.5 perdido (ver aviso arriba).
> Resumen de cada fase en `session_log.md` "HISTORIAL RELEVANTE":
>
> - Fase 2 — Capa de red: PingRunner + fallback TCP SYN + parser cross-platform.
> - Verif. Fase 2 Windows: TIMEOUT host inalcanzable real, no bug.
> - Pre-Fase 3: fix check.ps1 (stderr PowerShell), DNS resolution, config Pydantic.
> - Fix score: probes faltantes se excluyen del promedio, no como 0.
> - Fase 5: motor de recomendación 7 reglas + 2 constraints + baselines.
> - Fase 6: ActiveGameServerDetector psutil + filtrado IPs + anti-telemetría.
> - Fase 7: Traceroute + culprit hop. Parser dual EN/ES.
> - Fase 8: Monitoreo WinMTR. Agregación por hop_number, wall-clock duration.
> - Fase 9: UI threading SQLite factory, Historical Comparison real.
> - Fix crítico post-Fase 9: anomalías baseline degradan veredicto.
> - Fase 10: 5 gráficos PRD §10 matplotlib embebido. Auto-zoom Y en packet_loss.
> - Fase 11: Logging JSON estructurado. FileHandler JSONL + StreamHandler.
> - Fase 12a: rotación JSONL (12a.1), DNS timing (12a.2), Wi-Fi/Ethernet
>   (12a.3), IPv6 opt-in (12a.4).
> - Fase 12b.1: Export Markdown renderer función pura.
> - Fase 12b.2: Notificaciones de escritorio (plyer).
> - Fase 12b.3: Reportes semanales/mensuales automáticos.
> - Fase 12b.4: Comparación con/sin Cloudflare WARP.
> - Fase 12b.5: Speed test bajo demanda (ookla-speedtest).
> - Fase 13: Extensibilidad multi-juego (GameDiagnosticsModule + LoL + Valorant).
>
> Detalle completo por sesión se reconstruye con `git log -p -- src/gnd/<modulo>`
> si hace falta explorar la historia de un cambio puntual.

---

## Sesión Post-Fase 13 (sesión 2) — Habilitación WARP + fix bug restore modo/protocolo (2026-07-30)

**Contexto:** usuario va a usar el botón real Run WARP Comparison con warp-cli 2026.6.850.0 ya instalado. Pide confirmar dos cosas antes de tocar: (1) si WARP ya está prendido en modo UDP (=WireGuard) y se olvidó apagarlo, el restore debe volver a modo UDP, no a on genérico ni apagarlo; (2) en qué modo conecta warp-cli connect sin estado previo. Sospecha fundada: el código de Fase 12b.4 no modelaba modo — solo connected=True/False.

**Investigación empírica del CLI:** el usuario corrió warp-cli --help/status/settings list/mode --help/	unnel protocol --help/	unnel protocol set --help y compartió outputs crudos. Hallazgos: status solo acepta --no-paginate/-h (NO --output-format=json — el adapter Fase 12b.4 usaba este flag inexistente y crasheaba silenciosamente por try/except, devolviendo status degradado SIEMPRE, feature entera rota). settings list expone multiline Mode: <warp|proxy|doh|...> y WARP tunnel protocol: <MASQUE|WireGuard>. mode <m> setea modo general. 	unnel protocol set <MASQUE|WireGuard> setea protocolo del túnel (case-sensitive exacto: WireGuard, no wireguard). connect no acepta --mode — usa el protocolo ya configurado en settings. **'UDP' en la app = 	unnel_protocol=WireGuard** (legacy), MASQUE = HTTP/3 (default 2026.6.x).

**Decisión (Opción 2 elegida por el usuario):** fix completo del adapter (guardar+replicar modo/protocolo) + fail-safe de red. Si el adapter NO detecta el modo/protocolo original (None — CLI cambia formato, parseo falla), el use case NO restaura a ciego (dejaría WARP en MASQUE default perdiendo el modo elegido). Aplica fail-safe: deja WARP apagado + loguea warp_comparison.restore_skip_mode_unknown + adjunta mensaje legible al WarpComparisonResult para que la UI lo muestre.

**Archivos modificados:** src/gnd/domain/ports/warp_controller.py (WarpStatus VO +2 fields opcionales mode/tunnel_protocol, Protocol +2 métodos set_mode/set_tunnel_protocol). src/gnd/network/real_warp_controller.py (fix bug --output-format=json inexistente → status --no-paginate texto plano parseado con regex _STATUS_RE; nuevo método _read_settings() corre warp-cli settings list parseado con _MODE_RE+_PROTO_RE; métodos nuevos set_mode+set_tunnel_protocol; eliminé _WarpCliOutput/_parse_status_json código muerto). src/gnd/application/warp_comparison.py (_restore_original_state reescrito: replica mode+protocol si detectados, fail-safe si no; execute() refactoriado para adjuntar warning al result via dataclasses.replace post-finally). src/gnd/models/warp_comparison.py (WarpComparisonResult VO +1 field opcional estore_warning). src/gnd/domain/fakes/fake_warp_controller.py (+4 kwargs constructor +2 métodos públicos set_mode/set_tunnel_protocol + helpers). src/gnd/ui/warp_comparison_section.py (muestra [!] <warning> al final del explanation_text si restore_warning). pyproject.toml (whitelist vulture ampliada).

**Archivos nuevos:** 	ests/test_real_warp_controller.py (13 tests mockeando subprocess con _SubprocessSpy). 	ests/test_warp_comparison_use_case.py (+3 tests de regresión: replica WireGuard en restore, fail-safe protocol None, fail-safe mode None). Actualizado 	est_restaura_estado_original_on con mode+protocol detectados. 	ests/test_fake_warp_controller.py (+6 tests cubriendo mode/protocol/set_*/fail_on_set_*).

**Scripts nuevos:** scripts/verify_warp_controller_in_vivo.py (verificación SOLO LECTURA — valida que el adapter parsea correctamente el estado actual del warp-cli real sin mutar nada; usuario lo corre antes del botón real).

**Suite:** 920 → 936 unit (+22 neto en archivos warp), 17 integration. ruff+black+vulture (0 warnings) limpio. Tests UI WARP/SpeedTest aislados: 20/20.

**Incidente de memoria (auto-provocado):** durante la rotación de session_log al archive, Add-Content de PowerShell 5.1 corrompió session_log_archive.md (encoding UTF-8 inconsistente con caracteres no-ASCII preexistentes). La reparación con [System.IO.File]::ReadAllText + IndexOf truncó accidentalmente ~600 líneas del detail de Fase 2-12b.5 (irrecuperable: .agent/ está en .gitignore por diseño, no hay commits/stash/reflog que respalden). Lesson: editar archivos de memoria SÓLO con tool edit/write, NUNCA con cmdlets PowerShell. Salvaguarda añadida al PROTOCOLO_SALIDA.md, PROTOCOLO_INICIO.md y aviso permanente al INDEX.md.

---

## Fase 14.0a — Protocols + VOs + Fakes para detección de IP real LoL vía lockfile+LCU (2026-07-30)

**Contexto:** empieza Fase 14 (precisión de medición para LoL
específicamente). En vez de pinguear solo el proxy genérico
`auth.riotgames.com`/`lol.secure.dyn.riotcdn.net`, leer el lockfile
del cliente de LoL, autenticar contra la LCU API local, y obtener la
**IP cruda del servidor de partida real** desde `gameClient.serverIp`
cuando hay partida activa.

**Investigación previa (pedida por el usuario, sin tocar código):**

1. **Lockfile** (ubicación: `%PROGRAMFILES%\Riot Games\League of
   Legends\lockfile` default Windows; formato 5 campos separados por
   `:`: `LeagueClient:PID:PORT:PASSWORD:PROTOCOL`). LCU API:
   `https://127.0.0.1:PORT` con auth basic `riot:PASSWORD`, cert
   self-signed.
2. **Endpoints LCU** investigados: `GET /lol-gameflow/v1/session` es
   el correcto. Campo clave: `map.platformId` (región, ej. `"LA1"`,
   `"NA1"`) y `gameClient.serverIp`/`serverPort` (IP cruda del server
   durante `InProgress`).
3. **Mapping región→hostname regional** verificado empíricamente con
   `Resolve-DnsName` contra 22 candidatos de patrones
   `<svc>.<platformId>.lol.riotgames.com` y `<svc>.<short>.lol.riotgames.com`.
   **Resultado desfavorable**: de las ~14 regiones conocidas, solo
   **NA1 (`lq.na.lol.riotgames.com`, `chat.na1.lol.riotgames.com`) y
   EUW1 (`lq.eu.lol.riotgames.com`)** resuelven a IPs Riot-direct
   (66.151.54.141, 216.133.234.21, 64.7.194.21). Las demás regiones
   (LA1/LA2/BR1/TR1/RU/KR etc.) resuelven a Cloudflare 104.16.x —
   **mismo proxy genérico que ya teníamos**, no aporta nada. Y las
   cortas (opece, JP1, OC1) son NXDOMAIN. Los 3 IPs Riot-direct no
   responden ICMP — esperado para relays, el fallback TCP SYN a 443
   del `RealPingRunner` (Regla 2.1) está diseñado para esto.

   Dado que el usuario juega en **LAN (LA1)** y el mapping empírico no
   aporta ningún hostname útil para LA1, se acota el alcance: **solo
   tier `exact_ip`** se implementa en 14.0a-g. El tier `regional_edge`
   (ping a hostname regional Riot-direct) queda pausado para una
   futura Fase 14.0b si la comunidad descubre más hostnames.

**Decisión de diseño clave (Opción 3):** implementar SOLO el tier
`exact_ip` (IP cruda del LCU cuando partida InProgress). Esto funciona
para TODAS las regiones (usa la IP del servidor real, no requiere
mapping) y es el mayor salto de precisión posible sin Npcap. Coste
estimado ~50-60 tests nuevos vs ~110 del plan original con
`regional_edge` incluido.

**Pregunta 4 del plan original — pausada:** como hacer TCP SYN (puerto
443) contra la IP cruda de `gameClient.serverIp` (que es server UDP
de gameplay) puede ser falso negativo si no hay nada escuchando en 443.
No se decide en 14.0a — se valida en 14.0h (in-vivo con LoL corriendo)
o queda como riesgo conocido.

**Archivos nuevos creados (14.0a):**
- `src/gnd/models/gameflow_session.py`: VO `GameflowSession(phase,
  region_tag, server_ip, server_port)`. Vista mínima del JSON del LCU
  (NO duplicar schema completo solo campos que usamos — Riot llama al
  LCU "no oficialmente soportado", schema puede cambiar entre patches).
  Invariante: server_ip y server_port van juntos (ambos o ninguno).
  Helper `has_active_game_server()` → True si ambos poblados.
- `src/gnd/models/lockfile_data.py`: VO `LockfileData(process_name,
  pid, port, password, protocol)` + classmethod `parse(raw: str)`.
  Validación: protocol solo `remoting-auth-token` o `ssl`; formato
  5 campos sep `:`; pid/port numéricos.
- `src/gnd/domain/ports/lockfile_reader.py`: Protocol
  `LockfileReader.read() -> LockfileData | None`. EP §1.2: el adapter
  nunca lanza al caller; cualquier fallo (file not found, parse error,
  permission) devuelve None con log.
- `src/gnd/domain/ports/lcu_client.py`: Protocol
  `LcuClient.get_gameflow_session(lockfile) -> GameflowSession | None`.
  Interface Segregation: SOLO expone el endpoint que GND usa (no
  `request(method, path)` genérico que permitiría mutar estado del
  cliente).
- `src/gnd/domain/fakes/fake_lockfile_reader.py`: `FakeLockfileReader`
  programable con `set_result` + contador `read_calls`.
- `src/gnd/domain/fakes/fake_lcu_client.py`: `FakeLcuClient` idem +
  registra el lockfile recibido en `get_session_calls`.

**Archivos modificados:**
- `src/gnd/models/active_game_server.py`: `ActiveGameServerInfo`
  extendido con `precision_tier: str = "proxy_login"` y
  `region_tag: str | None = None`. `detected_via` ahora permite
  `"lcu_gameflow"` (además de los 2 valores ya válidos). Todos los
  fields nuevos con default → **backwards-compat total**: callers
  pre-Fase 14 siguen funcionando sin tocar. `PRECISION_TIERS`
  frozenset = `{"exact_ip", "proxy_login"}`.
- `pyproject.toml`: whitelist vulture extendida con 14 entradas para
  los Protocols/Fakes/VOs nuevos (falsos positivos legítimos en
  14.0a — se consumirán en 14.0b/c/d/f).

**Tests nuevos (50):**
- `tests/test_lockfile_data.py` (15): parser feliz, invariantes
  (process_name vacío, pid<=0, port fuera de rango, password vacío,
  protocol desconocido), parser rechaza campos extra/faltantes,
  pid/port no numéricos, round-trip estructural.
- `tests/test_gameflow_session.py` (9): 3 casos (Lobby sin server,
  ChampSelect con region_tag, InProgress con server), invariantes
  (phase vacío, region_tag vacío, server_ip vacío, port fuera de
  rango, inconsistencia ip/port), helper has_active_game_server.
- `tests/test_active_game_server.py` +6 tests (clase
  `TestActiveGameServerInfoFase14a`): defaults backwards-compat,
  detected_via lcu_gameflow aceptado, precision_tier desconocido
  rechaza, region_tag vacío rechaza, proxy_login+region_tag=None OK.
- `tests/test_fakes_phase14a.py` (11): comportamiento de los 2 fakes
  (default None, programar, reset, conta calls) + Protocol
  runtime_checkable reconoce fakes y rechaza objetos no-compatibles.

**Suite:** 950 → 1000 unit (+50 nuevos), 17 integration.
ruff+black+vulture (0 warnings) limpio. Flake tkinter 12b.4.2 sigue
intermitente bajo suite completa (pasa aislados) — documentado, no
fixeado.

**Próxima sub-fase:** 14.0b — adapter real `network/lockfile_discovery.py`
(búsqueda de path configurable + parseo defensivo), degradación
silenciosa con log estructurado si LoL no está corriendo.
Sin tocar domain/models.

---

## Sesión Post-Fase 14.0a — Empaquetado Windows: launcher VBS + acceso directo escritorio + CREATE_NO_WINDOW (2026-08-02)

**Contexto:** empaquetar GND como app de Windows usable sin terminal. Evaluadas 3 opciones (PyInstaller `--onefile`, `--onedir`, y `.vbs` + venv local). Decisión: Opción C (.vbs + venv local). Suite: 1007 unit + 17 integration. 4 commits locales SIN pushear.

**Launcher (`launch_gnd.vbs`):** WSH puro, sin cmd. Deriva repo root relativo a `ScriptFullName`, valida venv, `wsh.Run "pythonw.exe" -m gnd, 0, False`. `config.toml` se lee vía `Path.cwd()` → repo root.

**Acceso directo (`scripts/install_shortcut.ps1`):** idempotente, `GND.lnk` en Desktop. Se ejecutó y verificó.

**Bug de producción fixeado:** ventanas cmd visibles desde pythonw.exe por subprocess sin creationflags. Fix: helper `src/gnd/network/_subprocess_helpers.py` con `subprocess_kwargs()` → CREATE_NO_WINDOW. Aplicado en 5 adapters reales.

**Config:** `config.toml` y `gnd_console_debug.log` agregados a `.gitignore`.

**Lecciones:** NUNCA `Stop-Process -Name "wscript"`. Protocolo Crítico 48: subprocesses Windows SIEMPRE con CREATE_NO_WINDOW. Proyecto en pausa hasta 14.0b.

---

### Rediseño UI/UX dark mode (2026-11-30)

**Contexto:** la UI tkinter se veía anticuada. Se cargaron skills de diseño
(`impeccable`, `emil-design-eng`) y se aplicaron sus principios adaptados a
desktop/tkinter (jerarquía, espaciado, color, consistencia, estados).

**Implementado:**
- `src/gnd/ui/theme.py` (nuevo): paleta centralizada (fondo `#0d1117`, acento
  `#2f81f7`, semánticos success/warning/danger, fuentes UI/mono, colores de
  veredicto y de estados de comparación).
- `ui/main_window.py`: tema ttk ampliado (botones primario/secundario, tabs,
  Treeview, scrollbars, separadores, labels semánticos), header rediseñado
  (título + subtítulo, acciones agrupadas, barra live separada), ventana
  `1100x720` (mínimo `820x560`), atajos F5 y Ctrl+E, indicador live coloreado
  según estado (verde/amarillo/rojo).
- `ui/sections.py`: header con separador, body con scrollbar, borde y padding,
  primera línea del veredicto coloreada por severidad.
- `ui/charts_section.py`, `ui/warp_comparison_section.py`,
  `ui/speed_test_comparison_section.py`: paleta y padding sincronizados.
- `visualization/charts.py`: paleta de gráficos alineada con el tema.
- Sin cambios de lógica ni contratos; backwards-compat con tests existentes.

**Verificación:** `pytest` 1025 passed (17 integration deselected);
ruff+black+vulture limpios; instanciación real de `MainWindow` + `_apply_run`
con fakes sin errores Tk. No se corrió integración (solo UI).

**Pendiente:** validar visualmente en pantalla real; opcional traducir pestañas
al español. Fase 16 sigue pendiente.

---

### Fase A+B+C — fix `SIN CONECTIVIDAD` falso (live) + `responsible=riot` falso (2026-11-30)

**Diagnóstico raíz (verificado en vivo en partida PRACTICETOOL + logs + graphify):**
game server LoL `192.207.0.8` (LCU `gameClient.serverIp`, `serverPort=7004`,
`region_tag=null`) **no responde ICMP ni TCP-443**; `RealPingRunner` →
`outcome=TIMEOUT stats=None`. Ping in-game ~66ms = RTT UDP Riot, **no expuesto
por API local** (LCU sin campo ping; LCD `https://127.0.0.1:2999` sin `ping`;
`gameClient` sin latencia). `stats=None` ≠ desconexión (Protocolo 2 / Regla 5.1).

**Fase A+B (`SIN CONECTIVIDAD` falso en `src/gnd/application/live_match_monitor.py`):**
- `stats is None` NO incrementa fallos; muestra excluida (`Live: --`); `FILTERED` no cuenta.
- `disconnected` = señales de CONECTIVIDAD (`disconnect_after_failures`, default 3) + histéresis `recover_after_successes`; recuperación `_fire_reconnected`.
- `session is None`/lockfile no leído con match → `disconnected` (no `finished`); `phase=="Reconnect"`→`disconnected`; `phase=="InProgress"` sin server→`disconnected`; `finished` sólo con LCU ok sin match. `LiveMatchStatus.state` +`disconnected`.
- `use_game_server_icmp_as_connectivity` default **False**. `disconnected` no se pisa con spike.
- Nuevo puerto `ConnectivityProbe`, adapter `RealConnectivityProbe` (reusa `PingRunner`, targets `1.1.1.1/8.8.8.8`, `SUCCESS`+`FILTERED`→ok, nunca lanza), `FakeConnectivityProbe`, kwarg `connectivity_probe`, wiring `composition_root`.
- `LiveMatchConfig`/`LiveMatch` += `disconnect_after_failures`, `recover_after_successes`, `use_game_server_icmp_as_connectivity`, `connectivity_targets`, `connectivity_timeout_ms`.
- **No implementa ping in-game fiel** (`Live: --`, sin spike sin `stats`). Opción B (Npcap UDP / Fase 16) pendiente; honesto, no se promete 66ms.

**Fase C (`responsible=riot` falso en `src/gnd/recommendations/engine.py` `_rule4_riot_degraded`):**
- `_is_degraded = not _is_healthy` trataba `riot_game_server` `TIMEOUT stats=None` (no medible) como server Riot degradado. Nuevo `_is_unmeasured` (`stats is None and outcome==TIMEOUT`); `riot_server_degraded = present and _is_degraded and not _is_unmeasured`. **No** `_is_unmeasured` para `FILTERED` (tests existentes `_filtered` intactos) ni `UNREACHABLE`.
- `riot_public`, `_rule5` (`stats is not None`), `_constraint8`, `_is_anomaly`, score, `_is_healthy`, `_is_degraded` intactos. Verificado construido: `riot_game_server TIMEOUT` + internet sana → `responsible=unknown`, `verdict=safe_to_play`. Verdad `SIN CONECTIVIDAD` no tocada por C; **A+B no toca `_rule4`.**

**Tests de regresión (6):** `test_recommendation_engine.py` (`_timeout riot_game_server` no→riot; `FILTERED` backwards-compat), `test_live_match_monitor.py` (`stats=None` no→disconnected; `FILTERED` no cuenta; disconnected+recovered vía sonda).

**Verificación:** `pytest tests/ -q` **1031 passed, 17 deselected**; `pytest tests/ -m integration -q` **17 passed**; `ruff check`+`black --check` limpios; `vulture src/gnd --min-confidence 60` limpio. `ruff --fix`+`black` aplicados. Flujos reales (no mocks): LCU `get_gameflow_session`, `ping`, `RealPingRunner`, `RealConnectivityProbe.is_connected()=True`, `evaluate_recommendation`. No se tocó `RealPingRunner`.

**No commits** (no autorizado). No memoria Opción B. Fase 16 pendiente. `_update_status` muta mismo `LiveMatchStatus` (preexistente; no tocado).

---

## Sesión 2026-11-30 — fix lockfile LCU + análisis UDP/ENet + revisión Opción B (detalle verbatim)

### Sesión 2026-11-30 — fix lockfile LCU (Riot Client vs LeagueClient) + análisis riguroso protocolo UDP LoL + revisión Opción B

**Sin Opción B implementada. Sin commits. Suite tras fix: 1035 unit + 17 integration.**

**1) Bug real arreglado (autorizado): `RealLockfileReader` elegía el lockfile EQUIVOCADO.**
- En esta máquina hay DOS lockfiles: `%LOCALAPPDATA%\Riot Games\Riot Client\Config\lockfile`
  (**Riot Client**, `RiotClientServices.exe`, proceso `"Riot Client"`) y `C:\Riot Games\League of Legends\lockfile`
  (**LeagueClient**, `LeagueClient.exe` + `LeagueClientUx.exe`, proceso `"LeagueClient"`). Hay TRES procesos de
  League en `C:\Riot Games\League of Legends\` (`LeagueClient.exe`, `LeagueClientUx.exe`, `LeagueClientUxRender.exe`)
  + game `...\Game\League of Legends.exe`. Usuario: distingue cliente (tienda/runas/campeones) vs game (in-partida/objetos/mapa).
- Riot Client **NO es LCU**: hit `GET /lol-gameflow/v1/session` → **404**; LCU real vive en el puerto del **LeagueClient** lockfile.
- Root cause: `_DEFAULT_CANDIDATE_PATHS` ponía Riot Client **primero** + `RiotClientServices.exe` en `_DEFAULT_PROCESS_NAMES`;
  no se filtraba por `process_name`. `read()` devolvía Riot Client → LCU 404 → `phase=None` → `detect_active_server`/`LiveMatchMonitor` sin match.
- **Fix mínimo en `src/gnd/network/lockfile_discovery.py`:** sacar `RiotClientServices.exe`; sacar ruta Riot Client;
  `_NON_LCU_PROCESS_NAMES={"riot client","riotclientservices"}` → **saltar lockfile no-LCU** tras parse (`lockfile.skip reason="non_lcu_process"`);
  password **nunca** logueado. Backwards-compat.
- **Regresión +4 tests** en `tests/test_real_lockfile_reader.py`. Verificado EN VIVO (solo lectura): `read()`→`LeagueClient` port 63204;
  end-to-end `RealLcuClient.get_gameflow_session`→`phase=InProgress, serverIp=192.207.0.8, serverPort=7246` (hoy `7113`; dinámico); `region=None` (no bloqueante).
- **Verificación PROTOCOLO_SALIDA:** `pytest tests/ -q` **1035 passed, 17 deselected**; `pytest tests/ -m integration -q` **17 passed**;
  `ruff check` + `black --check` limpios; `vulture ... --min-confidence 60` limpio. Toca código de red.

**2) Revisión del plan de Opción B del usuario (read-only; no implementé nada).**
- **Objetivo real del usuario:** que el monitoreo se acerque lo más posible al **ping verdadero in-game**, porque un pico de lag durante
  la medición puede repetirse en ranked → decidir no entrar. Honesto `≈`, `None`, no prometer 66.
- Plan del usuario verificado contra código + entorno: OB-0..OB-8 orden razonable; **pero** OB-2 "emparejar out→in seq/payload/key"
  **asume pares correlacionables no confirmados**; y el provider no debe contaminar baselines.

**3) Verificación EMPÍRICA del entorno (sin tocar repo; sin admin; sin inyectar paquetes).**
- **Npcap NO estaba; usuario lo instaló.** `sc query npcap` RUNNING; `C:\Windows\System32\Npcap\{Packet.dll,wpcap.dll}` +
  `C:\Windows\System32\{Packet.dll,wpcap.dll}`; registro `AdminOnly=0`, `WinPcapCompatible=1`. **pktmon.exe ya estaba** (no hacía falta).
- Captura pasiva propia vía `ctypes`+`wpcap.dll`, BPF `udp and host <serverIp>`, interfaz Ethernet; guardada en `%TEMP%\opencode`. Scripts en TEMP, no repo.
- Partida **Practice Tool InProgress**, **WARP off**, **ping in-game ~69ms**.

**4) HALLAZGOS PROTOCOLO DE RED LoL.**
- **`serverIp` + `serverPort` dinámicos.** `serverIp` por LCU `gameClient.serverIp` (`192.207.0.8`, `precision_tier=exact_ip`; `region_tag=null`).
  **`serverPort` por LCU NO siempre = puerto UDP real.** Observado: `7004`→`7246`→`7113`. Filtrar por **IP + puerto observado**.
- **Server no responde ICMP ni TCP-443**; sólo UDP propietario. `RealPingRunner`→TIMEOUT; `stats=None`≠desconexión.
- **NO hay ping expuesto por API:** LCU sin campo; LCD sin `ping`; game no responde. El ping lo **calcula el cliente**.
- **Protocolo = ENet (libenet), reliable UDP.** Header `peerID(2)+sentTime(2ms,wrap 65535)`, 6/8 bytes; ACK `receivedReliableSequenceNumber` + `receivedSentTime`;
  RTT = `serviceTime - receivedSentTime`. Layout público 2015 **probable, no verificado** contra esta build.
- Captura empírica: tráfico simétrico, ~19-28 ms inter-arrival, tokens de sesión compartidos; **pareja RTT NO probada con parser propio**.
- **Ping in-game (~66-69ms) vs transporte medido (~19-28ms): NO coinciden.**

**5) VEREDICTO honesto sobre `rtt_ms` (en esa sesión).**
- RTT arquitectónicamente posible en ENet, pero **NO empíricamente demostrado** por captura propia.
- `rtt_ms` sólo si par comprobable; si no `None`/`Live: --`; **no prometer 66/69**.
- **Proveedor:** no meter `rtt_ms` UDP en `provider="riot_game_server"` (contamina baselines ICMP/TCP + `_rule5`).
- Fase A+B+C intacta. Opción B pendiente.

**6) Rutas propuestas.**
- A) RE riguroso acotado del layout ENet-de-LoL. B) Opción B-Lite pasiva (Npcap, `rtt_ms=None` salvo par confirmado).
- Recomendado: B primero.

**Rotación:** el detalle de la sesión Fase A+B+C ya estaba en archive; esta sesión (ENet) se archiva aquí en la rotación siguiente (2026-11-30, Fase 16 RTT real vía logs).

---

### Sesión 2026-11-30 — RTT real in-game desde GameLogs (Fase 16 / Opción B honesta)

**Objetivo cumplido: el Live Match Monitor muestra el RTT que el propio cliente de LoL usa in-game, leído pasivamente de disco. Sin ICMP, sin Npcap, sin tocar el proceso del juego. Suite: 1049 unit + 17 integration.**

**1) Hallazgo que resuelve `rtt_ms` (verificado EN VIVO).**
- El cliente de LoL **mide su propio RTT** y lo escribe en `C:\Riot Games\League of Legends\Logs\GameLogs\<sesión>\`:
  - `<sesión>_netlog.txt` (texto, fila cada ~10 s): `ping` (col 8), `Latency in Window` (14), `Packet Loss percentage in Window` (15),
    `Jitter in Window` (16), `Latency Min in Window` (19), `Latency Max in Window` (20). Address enmascarado `X.X.X.X`.
  - `<sesión>_netstats.csv` (CSV con header, fila cada ~10 s): `network.rtt_average` y `network.rtt_jitter` **en segundos**,
    `network.peer_address`/`network.peer_port` (IP/puerto reales), `network.status`.
- Es el **mismo número que el jugador ve in-game** (promedio de ventana del cliente), no una estimación de transporte.
- Los archivos se actualizan **en vivo** (~10 s); verificado con `rtt_average` pasando de 70.6 → 71.8 ms mientras la partida seguía.
- Lectura **pasiva y read-only**: no se inyectan paquetes, no se toca el proceso, no requiere admin. Sin Npcap.

**2) Implementación (archivos nuevos/modificados).**
- `models/game_latency.py` — VO frozen `GameLatencySample`: `rtt_ms`, `jitter_ms`, `latency_min_ms`, `latency_max_ms`,
  `packet_loss_pct`, `game_time_ms`, `observed_at`, `source`; valida finitud/rangos.
- `domain/ports/game_latency_source.py` — Protocol `GameLatencySource.latest(server_ip) -> GameLatencySample | None`; **nunca lanza** (EP §1.2).
- `network/lol_game_log_latency.py` — adapter `LolGameLogLatencySource`:
  - escanea `Logs/GameLogs/*/` por mtime, elige la sesión cuyo `netstats.csv` tenga el `server_ip` del LCU (o sin peer aún);
  - tails incrementales (`_FileTail` bytes + buffer, `_CsvTail` con header) que descartan la última línea incompleta mientras el juego escribe;
  - frescura por mtime del archivo (default 15 s); si está viejo → `None` (no se inventa latencia);
  - prefiere `netlog.txt` (trae min/max/loss/jitter) y cae a `netstats.csv` si no hay netlog;
  - detección opcional de instalación no-default vía `psutil` **con import diferido** (Regla 12b.2.1); sin psutil → sólo rutas default.
- `domain/fakes/fake_game_latency_source.py` — fake in-memory.
- `application/live_match_monitor.py`:
  - kwarg opcional `game_latency_source`, campo `LiveMatchStatus.latency_source`;
  - con fuente, la latencia sale del log del juego; el ping ICMP **no se ejecuta** (en LoL siempre TIMEOUT) salvo flag
    `use_game_server_icmp_as_connectivity`;
  - dedupe de ventanas (`game.time` o mtime) para no inflar `samples`/timeline cada 2 s;
  - picos sobre `latency_max_ms` de la ventana (un pico transitorio aparece ahí aunque el promedio suba poco); requiere 1 ventana
    cuando la fuente es el juego (`spike_min_samples` se mantiene para ICMP);
  - `rtt_ms=None` cuando no hay ventana fresca (`Live: --`), nunca un valor inventado.
- `config/__init__.py` + `config.toml` — `use_game_log_latency=True`, `game_log_root=None` (autodetección),
  `game_log_stale_seconds=15`. `composition_root` cablea `LolGameLogLatencySource`.
- `ui/main_window.py` — muestra `Live: 76 ms in-game · N muestras · M picos` para `game_log`/`game_stats`; el resto sigue igual.

**3) Verificación real (no mocks).**
- Adapter contra la partida activa (Practice Tool): `rtt_ms` 74 → 80 → 76 ms en tres ventanas consecutivas, `source="game_log"`,
  `game_time_ms` avanzando ~10 s, `observed_at` = mtime del log. Coincide con el ping mostrado in-game.
- E2E `LiveMatchMonitor` + `RealLockfileReader` + `RealLcuClient` + `LolGameLogLatencySource` + `RealPingRunner`:
  `('monitoring', None)` al detectar `serverIp=192.207.0.8`, luego `('monitoring', 76.0, 'game_log', 1)` y
  `('monitoring', 75.0, 'game_log', 2)`. **Cero llamadas ICMP** en el camino con fuente de logs.
- Tests nuevos: 10 de `LolGameLogLatencySource` (parseo netlog/netstats, peer mismatch, stale, append incremental, línea parcial,
  fallback, sesión más vieja con peer correcto, root inexistente/archivo, roots default) + 4 del monitor (RTT real sin ICMP,
  pico por max de ventana, sin muestra no inventa, flag de conectividad conserva ICMP).
- `pytest tests/ -q` **1049 passed, 17 deselected**; `pytest tests/ -m integration -q` **17 passed**;
  `ruff check src tests` + `black --check src tests` limpios; `vulture` (config pyproject) limpio.

**4) Límites honestos.**
- Granularidad ~10 s (una fila por ventana), no por paquete: es el promedio que reporta el cliente, fiel al in-game pero no instantáneo.
- Detección de picos = `Latency Max in Window` de 10 s; un pico sub-ventana se ve como máximo de ventana.
- No se agregó provider nuevo ni se tocaron baselines (`riot_game_server` sigue ICMP/TCP).
- No hay fallback a ICMP cuando la fuente de logs devuelve `None` (sería ruido: el game server no responde ICMP); se muestra `--`.
- Sin commits (no autorizado).

**Rotación:** la sesión anterior (fix lockfile + análisis UDP/ENet + revisión Opción B) se comprimió a HISTORIAL y su detalle
verbatim pasó a `session_log_archive.md`.

---

### Sesión 2026-12-03 — Assessment en vivo sin falsos positivos (Fase 16.1 + Fase A "Partida", ventana abierta, progreso en vivo)

**Objetivo cumplido: el assessment de 120 s no produce veredictos falsos. La evaluación de la partida es una pantalla propia ("Partida") con ventana abierta (no corta a los 120 s), sin score inventado, sin schema change, sin provider nuevo, sin tocar `_rule5` ni `evaluate_recommendation`. Suite: 1109 unit + 17 integration.**

**1) Diagnóstico del problema (review + verificación en código).**
- `evaluate_recommendation` (recommendations/engine.py) compara `riot_game_server` contra `HistoricalBaseline` ICMP/TCP vía `_rule5` con umbral **2x**. `_is_unmeasured` protege contra probes sin medición, pero un probe **medido** contra baseline de otra base de medición sigue disparando.
- Latencia in-game (netlog/netstats de LoL) **no es ICMP/TCP**: el game server no responde ICMP (`stats is None`, `TIMEOUT`), por eso Opción B. Comparar RTT de cliente contra baseline ICMP/TCP producía `no_ranked` falso.
- `evaluate_recommendation` devuelve `score=0` placeholder; score real solo `compute_network_score` (pesos 35/25/20/15/5 + renormalización). `LiveMatchStatus` no expone progreso/cobertura. `LiveMatchSession` persiste solo al final limpio y `precision_tier` hardcodeado `"exact_ip"`. `_VERDICT_SAFE` pone `responsible="unknown"`.
- Review completo entregado en español (P0/P1/P2 + UI con skill `impeccable`). Planteo original rechazado porque tenía 6 errores P0 (fake ya existía; campos inexistentes; falso `_rule5`; `score=0`; renormalización; sin progreso).

**2) Fase 16.1 — núcleo `LiveAssessment`, separado de `Recommendation`.**
- `models/live_assessment.py` — VO `frozen`, `LiveAssessment`, `LiveAssessmentVerdict`, `LIVE_ASSESSMENT_VERDICTS`. Veredictos `sin_datos | insuficiente | estable | riesgo | no_ranked`. **No genera score; nunca alimenta `compute_network_score`; no es `Recommendation`.** `__post_init__` exhaustivo: coverage `windows/expected`; spike_ratio `n/windows`; `windows==0` ⇒ `sin_datos`/`no_ranked` + métricas `None`; `avg<=max`; `started<=ended`; `reasons` no vacío; `baseline_avg` > 0 + sesiones; `baseline_avg<=max...`. Inmutabilidad Protocolo 5.
- `application/live_assessment.py` — `LiveAssessmentConfig` (duration 120, window 10, poll 2, min_windows 4, confident 8, min_coverage 0.5, RTT in-game 130/200, jitter 20/40 (duro 80), loss 1/3 + ratios 10%/30%, picos 150 + avg×1.5 + baseline×1.5, picos 15%/30%, baseline 3 + 1.5x/2x, **max_duration 3600**; validación de orden); `assess_live_match()` puro; `collect_live_samples()` (dedup `game_time_ms` o `observed_at`+`rtt_ms`, deadline `monotonic`, `sleep`/`cancel` inyectables, `latest` nunca propaga); `_dedupe`, `_sample_key`, `_live_baseline`, `_coverage_suffix`. kwargs nuevos con default `None`. EP §1.2 + §1.4.
- `models/__init__.py` + `application/__init__.py` exports.
- **Misma base de medición**: baseline = mediana `LiveMatchSession.latency_avg_ms` (≥3 sesiones, `samples_count>0`, `list_recent(50)`); 2x vs 1.5x **solo** RTT-cliente vs RTT-cliente. Nunca `HistoricalBaseline`. `caution = max(abs, baseline×1.5)`, `bad = max(abs, baseline×2)`. Un jugador con RTT estable alto no ve picos.
- **Condiciones sostenidas**: `no_ranked` solo con ≥8 ventanas + cobertura + proporción: RTT avg ≥ bad; loss `loss_ratio_bad` (30%) o `loss_windows>=2`+mediana≥3; picos ratio ≥30%; jitter avg ≥80; `connectivity_ok is False`. **Pico aislado severo (max ≥ 2× bad, ej. 400 ms) → `riesgo`, nunca `no_ranked`.** `connectivity_ok is None` no penaliza. `estable`/`no_ranked` exigen ≥8 ventanas (+cobertura ≥0.5); `riesgo` desde 4; `insuficiente` <4.
- `evaluate_recommendation` y `_rule5` **no se tocan**. Conectividad separada de latencia. Sin provider nuevo. `models/` sin infraestructura. Sin schema change. Lectura pasiva read-only de logs. Vulture limpio (sin whitelist nueva).

**3) `LiveMatchMonitor`.**
- `assess_match() -> LiveAssessmentSnapshot` (`overall` + `recent` los últimos 120 s si la partida >1.5×; `VERDICT_SEVERITY`; `verdict` = peor; validación). `_connectivity_signal`, `_within_max_window`, `_observed_duration`, `_tail_window`, `_recent_sessions` (EP §1.2 repo roto→sin baseline). kwarg `assessment_config`.
- Buffer `deque(maxlen=max(24, round(max_duration/window)))` (360); **ventanas únicas** (`game_time_ms` o mtime); `_append_sample`; clear + `last_window_key=None` al iniciar partida; **no segunda lectura de `GameLatencySource`** (no compite con el tail); solo se bufferizan muestras de logs (ICMP no contamina la base). `_filter_recent` reemplazado. `assess_recent` renombrado `assess_match`. `supports_live_assessment`. `assessment_progress()`.
- `_within_max_window` tope 1 h + dato viejo→`[]`; `_observed_duration` = max(N×window, span+window, clamp); `_tail_window` estricto `>`.
- **Ventana abierta** (respuesta al usuario): la ventana arranca en la primera ventana y termina al pulsar; no corte a 120 s; "mínimo 120 s" sigue siendo criterio de confianza no techo; duración real mostrada; huecos→cobertura<100%; `max_duration_seconds`. Corrección post-review `_coverage_suffix`, cases 3/4 re-texto; `LiveAssessment` docstring.
- `composition_root`: repo + `game_latency_source` + probe sin cambios; `assessment_config` default.

**4) Fase A — UI (Tkinter, `ui/sections.py` patterns, `ui/theme.py`).**
- Nuevo `ui/live_result_section.py` `LiveResultSection(SectionFrame)` + `format_live_assessment` + `format_duration`. Pestaña **Partida** (después de Current Status), estado vacío, `--` siempre que `None`, colores `SUCCESS/WARNING/DANGER/FG_DIM`, veredicto efectivo, `Por qué` + `Por qué (últimos 120 s)`, `show_error`, "Últimos 120 s registrados".
- `MainWindow`: botón **"Evaluar partida"** (antes "Evaluar 120 s"), habilitado `monitoring|disconnected|finished` + `supports_live_assessment`, disabled mientras `_assessment_in_flight`; **worker thread + `root.after(0)`** (tkinter solo en main loop; no UI desde worker); línea live + pestaña; auto-select pestaña; error sin veredicto inventado; `LiveAssessmentSnapshot`.
- **Progreso en vivo** `_assessment_progress_text`: `eval N ventanas · faltan N (ventana|ventanas)` / `mínimo ok · veredicto confiable en 8` / `veredicto confiable` + tiempo `format_duration`; vacío si no hay logs o no en partida.
- `sections._fmt_responsible`: `unknown`→`ninguno (sin problemas detectados)` si `safe_to_play`, `sin determinar` si no; CurrentStatus + Recommendations.
- **Sin score en panel live**; no se persiste el veredicto (usuario eligió no persistir); **sin schema change**; no `LiveMatchStatus` progress field.

**5) Fase A original (correcciones del review, no re-implementadas).** No se inventa; no `score=0`; no `Recommendation` live; progreso honesto; persistencia diferida; separación.

**6) Tests.** +`tests/test_live_assessment.py`, +`tests/test_live_result_section.py`, +monitor `assess_match`, +UI; `pytest tests/ -q` **1109 passed, 17 deselected**; `pytest tests/ -m integration -q` **17 passed**; `ruff check .` + `black --check .` limpios; `vulture` limpio (whole repo; `vulture <files>` aislado da falsos positivos de API pública/entry point; `collect_live_samples`, `MainWindow`, `_targets`, `_params` falsos). **Sin commits.**

**7) Validación REAL del usuario (no mocks).** Pruebas en partida: 12 ventanas/120 s **100 ms máx 102 jitter 3 loss 0**; luego **ESTABLE 32 ventanas 5 min 22 s RTT 73.2 máx 78 jitter 2.5 loss 0 picos 0**, últimos 120 s 73.9/76, `Por qué: 32 ventanas en 322 s...`; botón, pestaña, resto del flujo OK; segundo diagnóstico pre-partida 87/100 safe `unknown`. Coincide con el RTT in-game.

**Rotación (PROTOCOLO_SALIDA):** sesión previa (Fase 16 / Opción B honesta, 2026-11-30) comprimida a 1-3 líneas en HISTORIAL y detalle verbatim a `session_log_archive.md`. No se agregaron Reglas de Oro. `tech_stack`/`roadmap` actualizados si aplica. Ediciones de `.agent/memory/*` solo con `edit`/`write`, sin PowerShell. **Sin commits.**

---

### Sesión 2026-12-09 — Plan de Mejoras de Run Diagnostics R1-R5 (solo planificación y docs, sin código)

**Objetivo cumplido: plan cerrado para reforzar `Run Diagnostics` (pre-partida) sin tocar el assessment en vivo de Fase 16.1. R1 es la prioridad y quedó especificada para implementar en una sesión siguiente, solo con autorización explícita. Sin cambios de código, sin tests ejecutados en esta sesión, sin commits.**

**1) Análisis previo (Graphify + lectura de código, solo lectura).**
- Hallazgo central R1: `riot_public` mezcla `auth.riotgames.com` (internacional vía Cloudflare) y `lol.secure.dyn.riotcdn.net` (CDN local). El baseline promedia ambos y `_get_probe` toma el último del provider, mientras traceroute toma el primero: ping de reglas y ruta quedan inconsistentes.
- Burst/percentiles: `ParsedPing` ya conserva RTTs individuales, pero `LatencyStats` no tiene p95/p99 y Windows no permite intervalar el `ping` nativo a 150 ms.
- Bufferbloat: SpeedTest existente corre después del diagnóstico justamente para no interferir; una prueba bajo carga debe ser caso de uso separado y opt-in.
- Baseline por franja: ya existe antecedente visual `best_hours_to_play`, pero el baseline del motor no segmenta por hora.
- Correlación pre/live: viable sin schema nuevo con `RunHistoryReader` + `LiveMatchSessionRepository`; aún no implementada.
- Export: `unknown` crudo confirmado en `export/markdown_renderer.py` y en el agregado de `reports/composer.py`.

**2) Decisiones R1 cerradas.**
- Providers: `riot_international` (auth) y `riot_cdn_local` (riotcdn); `riot_game_server` intacto. Sin tocar `RealPingRunner`.
- Config: campos `riot_cdn_local`, `riot_international`, `riot_cdn_local_ipv6`, `riot_international_ipv6` (rename limpio; defaults = hosts actuales). Consumidores incluidos: `DiagnosticTargets`, fallback sin módulo, etapa DNS, detector anti-telemetría por unión de hosts, `ValorantModule` por unión bajo `valorant_public` sin cambio observable, visualización con default `riot_international`.
- Baseline retrocompatible **en lectura, sin migración de datos**: filas legacy `provider="riot_public"` se asignan por `target_ip` persistido a su grupo nuevo. Alias genérico en el cálculo (la aplicación aporta provider legacy + hosts); aplica a baseline y a lecturas visuales por provider. Sin doble conteo.
- Motor/traceroute: Reglas 4/5 evalúan `riot_international` (o game server medible) contra su baseline propio; `riot_cdn_local` no es proxy y no dispara Regla 4/5 en R1. Traceroute selecciona `riot_international` por familia, sin fallback al CDN para LoL. Contrato R1: un endpoint efectivo por `(provider, family)`.
- Helper compartido `format_responsible_component(component, verdict=None)` junto a `RESPONSIBLE_COMPONENTS` en `models/recommendation.py`; DB sigue guardando `unknown` canónico. En reportes periódicos se normaliza **cada run con su veredicto antes** de contar el agregado.
- Segundo target de Miami fuera de Cloudflare: fuera de R1 hasta verificación empírica DNS/ASN/ruta (Regla 14.0a.1).

**3) Docs actualizados (sin archivo nuevo en `docs/`).**
- `docs/IMPLEMENTATION_PLAN.md` — sección “Mejoras de Run Diagnostics (post-Fase 15/16.1, pre-Fase 16)” con R1 detallado (alcance + Definition of Done) y R2-R5 resumidas, antes de Fase 16.
- `docs/TECHNICAL_SPEC.md` — §§1, 2.2, 3 (regla clave + lectura legacy), 4.1 (alias legacy), 5 (proxy = `riot_international`) y 6 (config nueva).
- `docs/ARCHITECTURE.md` §4 y `README.md` — taxonomía de tres providers.
- `PRD.md`/`ENGINEERING_PRINCIPLES.md` sin cambios. Las menciones restantes a `riot_public` en docs son legacy/históricas intencionales.

**4) DoD de R1 incluye revisión de Vulture.** Tras los tests al implementar: grep de `riot_public` en `src/` + revisar `[tool.vulture]` en `pyproject.toml` (verificado en esta sesión: hoy no contiene literales del provider). Solo whitelist si hay falso positivo genuino (Protocolo 35); código muerto real se borra. Cierre R1 exige suite verde + ruff/black/vulture repo completo.

**5) R2-R5 quedan planificadas, no implementadas.** R2 correlación histórica report-only (ventana 15 min, sin predicción); R3 baseline por franja primero report-only con fallback y mínimos; R4 burst/percentiles prototipo opt-in (solo internacional; p95/max; limitación Windows); R5 bufferbloat experimental separado y opt-in.

**6) Verificación de esta sesión.** Solo se editaron documentos de planificación (`docs/*`, `README.md`) y memoria. No se ejecutaron pytest/ruff/black/vulture (sin cambios de código; la verificación completa queda en el DoD de R1). Las consultas Graphify generaron artefactos untracked en `graphify-out/`; el stamp tracked fue restaurado. **Sin commits.**

**Rotación (PROTOCOLO_SALIDA):** sesión 2026-12-03 (Fase 16.1 + Fase A “Partida”) quedó comprimida en HISTORIAL y su detalle verbatim pasó a `session_log_archive.md`. No se agregaron Reglas de Oro. `INDEX.md`/`roadmap.md`/`tech_stack.md` actualizados en este cierre. Ediciones de `.agent/memory/*` solo con `edit`/`write`, sin PowerShell.

**Pendiente para la próxima sesión:** implementar R1 solo si el usuario lo autoriza. Ojo: los docs ya describen el comportamiento objetivo (`riot_international`/`riot_cdn_local`); el código todavía usa `riot_public` hasta implementar R1.

---

### Sesión 2026-12-09 — Implementación y cierre de R1 (providers Riot separados + helper `unknown`)

**Objetivo cumplido: R1 implementado según su Definition of Done y cerrado con el protocolo de salida. El código ya usa `riot_international`/`riot_cdn_local` (rename limpio; `riot_public` solo sobrevive como alias legacy de lectura). R2-R5 siguen planificadas sin implementar. Suite: 1125 unit + 17 integration. Commits de la fase realizados al cierre de esta sesión (ver `git log`).**

**1) Config y orquestador.**
- `config.Targets`: `riot_public` → `riot_international` (default `auth.riotgames.com`) + `riot_cdn_local` (default `lol.secure.dyn.riotcdn.net`) + `riot_international_ipv6`/`riot_cdn_local_ipv6` (defaults `[]`). Un `config.toml` viejo con `riot_public` se ignora en silencio y aplican los defaults (extra=ignore).
- `DiagnosticTargets` (grep `application/run_full_diagnostics.py`): mismos grupos con `default_factory=list`; `game_process_names` se movió antes de los campos con default; `has_any_ipv6_target` incluye ambos v6.
- Specs sin módulo: por grupo con target_name `{provider}:{host}[:v6]`. Etapa DNS default = unión internacional+CDN. `run.start` cuenta ambos grupos.
- Traceroute: `_select_game_traceroute_endpoint(endpoints, family)` elige `riot_international` por familia sin importar orden; sin internacional NO sustituye por CDN. Fallback no-CDN conserva el primer endpoint en módulos no-Riot (Valorant sigue con `valorant_public`, blindado por test existente).

**2) Baseline/visualización legacy en lectura (sin migración).**
- `analysis/baseline.compute_baseline(..., legacy_provider=None, legacy_hosts=None)`: alias **genérico** — la aplicación aporta provider legacy + hosts del grupo; `analysis/` no hardcodea LoL. SQL `(provider=? OR (provider=? AND target_ip IN (...)))`; hosts vacíos = sin alias (nunca `IN ()`). Filas viejas intactas.
- `RunFullDiagnostics._legacy_hosts_for(provider, targets)`: hosts desde `game_module.public_endpoints()` si hay módulo, si no desde `DiagnosticTargets` (v4+v6).
- `visualization.SqliteSeriesDataSource(..., legacy_aliases={nuevo: (legacy, hosts)})` inyectado en `composition_root.build_series_source` desde config. Alias en métodos single-provider (`riot_latency_over_time`, `best_hours_to_play`, default `riot_international`) y multi-provider con remapeo de grupo (`latency_over_time`, `packet_loss_over_time`). `ports.SeriesDataSource`, `FakeSeriesDataSource` y `ui/charts_section` actualizados al nuevo default.

**3) Motor y helper `unknown`.**
- Reglas 4/5 (`recommendations/engine.py`): proxy = `riot_international` (o `riot_game_server` medible); `riot_cdn_local` nunca dispara. Notas de transparencia actualizadas.
- `models/recommendation.format_responsible_component(component, verdict=None)` junto a `RESPONSIBLE_COMPONENTS`. Consumidores: `ui/sections._fmt_responsible`, `export/markdown_renderer`, `reports/composer` (normaliza **cada run con su veredicto antes** de contar). DB sigue guardando `unknown` canónico (sin cambio de schema).
- `LeagueOfLegendsModule.public_endpoints()` declara provider por grupo/familia. `ValorantModule` lee la unión intl+cdn bajo `valorant_public` (observable sin cambio). Detector anti-telemetría: símbolo renombrado `RiotHostsProvider`/`riot_hosts_provider`/`_resolve_riot_hosts_ips`; default lee la unión de ambos grupos.

**4) Scripts auxiliares corregidos** (quedaban rotos con el rename): `profile_execute_e2e.py`, `repro_thread_bug.py`, `smoke_fix_phase9_anomaly.py`, `verify_phase2_windows.py`, `verify_phase6_windows.py` (unión de hosts; el resto de menciones son terminología histórica de la fase), `verify_phase7_windows.py`, `verify_phase9_fix.py`, `verify_phase10_charts.py`, `verify_phase10_sparse_scenario.py`, `verify_phase12a4_ipv6.py`. Diff mínimo, compilación + ruff/black sobre `scripts/` limpios.

**5) Verificación (PROTOCOLO_SALIDA paso 1 + 4).**
- `pytest tests/ -q`: **1125 passed, 17 deselected** (1109 + 16 tests nuevos R1). `pytest tests/ -m integration -q`: **17 passed** (red real, ~115 s; se tocó código de red/orquestación).
- `ruff check .` + `black --check .` limpios; `vulture` repo completo limpio. **Whitelist sin cambios**: `[tool.vulture]` no contiene literales `riot_public` (confirmado por grep) y no hizo falta agregar entradas.
- Grep `riot_public` en `src/`: solo alias legacy intencional (`_PROVIDER_RIOT_PUBLIC_LEGACY`, literales del alias en `composition_root.py`) y docstrings históricos/legacy.
- **Flujo real** (paso 4): `composition_root.build_run_full_diagnostics()` + `execute()` con red real y DB temporal (`GND_DATABASE__PATH` a temp): probes `riot_international` 85.9 ms vs `riot_cdn_local` 17.4 ms (justo la mezcla que R1 separa), traceroute a `riot_international`, verdict `safe_to_play` score 83. Esto ejercita la carga real de `config.toml` del repo.
- Tests nuevos R1: motor (sin módulo orden invertido, solo-CDN no dispara 4/5), baseline alias (mapeo por `target_ip`, sin alias, sin hosts, fila legacy intacta), visualización alias (single, multi con remapeo, best_hours, sin alias), orquestador (specs separadas, traceroute selecciona internacional con CDN primero, sin internacional no hay traceroute Riot), LoL endpoints por grupo, config defaults/TOML, helper `unknown` (unit + export + composer + smoke UI existente).

**Rotación (PROTOCOLO_SALIDA):** sesión de planificación 2026-12-09 comprimida a 1 línea en HISTORIAL y su detalle verbatim pasó a `session_log_archive.md` (delta de caracteres verificado, sin pérdida). Reglas de Oro nuevas en `lessons_learned.md` (R1.1 alias legacy genérico, R1.2 selección por provider/familia). `INDEX.md`/`roadmap.md`/`tech_stack.md` actualizados en este cierre. Ediciones de `.agent/memory/*` solo con `edit`/`write`, sin PowerShell.

**Pendiente:** R2 (correlación histórica report-only) solo con autorización. Commits de R1 + planificación previa realizados al cierre (sin push).

---

### Sesión 2026-12-09 — Implementación y cierre de R2 (correlación histórica pre-partida vs partida real, report-only)

**Objetivo cumplido: R2 implementado según el plan (§Mejoras de Run Diagnostics) con las 3 decisiones cerradas con el usuario antes de codear: superficie core + pestaña UI, pareo por `finished_at`, y correlaciones descriptivas + Pearson sin veredicto ni predicción. Sin cambio de schema (reusa `RunHistoryReader` + `LiveMatchSessionRepository`). Suite: 1150 unit + 17 integration. Commits de la fase + push realizados al cierre de esta sesión (ver `git log`).**

**1) Core (núcleo nuevo, sin tocar DB ni red).**
- `models/pre_match_correlation.py`: VOs frozen `PreMatchCorrelationPair` (validación exhaustiva: gap consistente, score/veredicto cerrados, hora consistente, métricas opcionales finitas), `CorrelationStat` (valor solo con n≥3), `CorrelationGroupStat`, `PreMatchCorrelationReport` (cobertura derivada `paired/unpaired/coverage_ratio`). Sin campos de veredicto/score propios: el score y el veredicto del par son datos observados del run, no una conclusión nueva.
- `application/pre_match_correlation.py`: `PreMatchCorrelationConfig(window_minutes=15.0, sessions_limit=50)` + función pura `correlate_pre_match(sessions, runs, config)` + `PreMatchCorrelationUseCase` (lee `list_recent(limit)` y `get_runs_in_period(fetch_start, fetch_end)`; sin sesiones no lee runs). Pareo: último run con `finished_at ∈ [session.started_at − ventana, session.started_at]` (empate determinista por `started_at`/`run_id`); un run que termina después del inicio no cuenta. Como el reader filtra por `started_at` y el pareo es por `finished_at`, la lectura lleva 1 h de margen previo (`_FETCH_MARGIN`) y +1 s al final; el cálculo filtra exacto.
- **Internacional**: probe `riot_international` efectivo (IPv4 preferido, último ante duplicados — mismo criterio que el motor); legacy `riot_public` → `None` (no separable de la CDN); probe no-SUCCESS → `None` excluido de correlaciones, nunca 0 (Regla 4.1). Hop culpable solo del traceroute `riot_international` (con flag `has_international_traceroute` para distinguir "sin traceroute" de "sin hop").
- **Pearson descriptivo** con guardas: `None` si n<3 (con n=2 siempre es ±1) o varianza cero en algún eje; clamp a [-1,1] por redondeo. Cuatro correlaciones: score↔`latency_max` live, score↔spikes, internacional↔`latency_max`, internacional↔spikes. Grupos: por veredicto pre-partida (orden canónico), por franja horaria de inicio (`HH:00`), y con/sin hop culpable (solo pares con traceroute internacional).

**2) Config, wiring y UI.**
- `config.LiveMatch`: `pre_match_correlation_window_minutes=15.0` + `pre_match_correlation_sessions_limit=50`.
- `composition_root.build_pre_match_correlation()`: adapters SQLite reales sobre factory nueva (Regla 9.1), config desde settings. `__main__` lo construye siempre (stateless) y lo pasa a `MainWindow(pre_match_correlation=...)` — kwarg opcional, None = botón deshabilitado (backwards-compat, patrón Fase 15.5).
- Pestaña **"Correlación"** tras "Partida" (`ui/pre_match_correlation_section.py`, patrón Charts/LiveResult): botón "Actualizar correlación" → worker thread + `root.after` (patrón assessment Fase 16.1; la sección no conoce puertos ni DB). Formatter puro `format_pre_match_correlation`: cobertura (con `unpaired_sessions` — lo usa Vulture-verificado), correlaciones con `--` si no calculables, grupos y tabla de pares; ausente = `--`, nunca inventado. Error → `show_error` sin mostrar pares viejos como actuales.
- `docs/IMPLEMENTATION_PLAN.md` §R2 reescrito como implementado (alcance + decisiones + verificación).

**3) Verificación (PROTOCOLO_SALIDA pasos 1, 2 y 4).**
- Tests nuevos (25): `tests/test_pre_match_correlation.py` (pareo último-en-ventana, borde exacto de ventana inclusivo, run que termina después excluido, ventana configurable, IPv4>IPv6, timeout→None, legacy→None, hop solo internacional, Pearson ±1 exacto/n<3/varianza cero, grupos, validaciones de VOs/config, use case con fakes) + `tests/test_pre_match_correlation_section.py` (formatter: cobertura, `intl --`, sin sesiones/sin pares; smoke `MainWindow._apply_correlation` con Tk real y destrucción del root).
- `pytest tests/ -q`: **1150 passed, 17 deselected** (1125 + 25). `pytest tests/ -m integration -q`: **17 passed** (~107 s; paso 1: se tocó wiring de DB en `composition_root`, aunque no adapters ni red).
- `ruff check .` + `black --check .` limpios; `vulture` (config del repo, `src/gnd`) limpio — cazó `unpaired_sessions` como muerto y quedó usado en el formatter. **Whitelist sin cambios.**
- **Flujo real** (paso 4): DB temporal (`GND_DATABASE__PATH` a temp, nunca la del usuario): siembra vía adapters SQLite reales (`SqliteDiagnosticsRepository.save_run` + `SqliteLiveMatchSessionRepository.save`) y lectura vía `build_pre_match_correlation().execute()`: 1 sesión, 1 par, intl 85.0 ms, gap 300 s, formatter OK. Script temporal borrado tras verificar.
- Higiene de repo al cierre: artefactos de consultas Graphify en `graphify-out/` (untracked) NO stageados; stamp tracked `cache/last_query_stamp` restaurado con `git restore`. Staging solo por paths explícitos (nunca `git add -A`); `config.toml` sigue ignorado por `.gitignore` y no trackeado.

**Rotación (PROTOCOLO_SALIDA):** sesión R1 (2026-12-09) comprimida a 1 línea en HISTORIAL y su detalle verbatim pasó a `session_log_archive.md` (+6005 caracteres, delta verificado sin pérdida). Reglas de Oro nuevas en `lessons_learned.md` (R2.1 pareo finished_at con margen de lectura, R2.2 Pearson con guardas). `INDEX.md`/`roadmap.md`/`tech_stack.md` actualizados en este cierre. Ediciones de `.agent/memory/*` solo con `edit`/`write`, sin PowerShell.

**Pendiente:** R3 (baseline por franja horaria, primero report-only) solo con autorización. Commits de R2 + push a `origin/main` realizados al cierre de esta sesión.

---

### Sesión 2026-12-09 — Implementación y cierre de R3 (baseline por franja horaria, report-only)

**Objetivo cumplido: R3 implementado según el plan (§Mejoras de Run Diagnostics) con las 4 decisiones cerradas con el usuario antes de codear: ventana pico vs resto configurable (19:00–22:30), mínimos n≥10/días≥5, superficie Historical Comparison para todos los providers, siempre report-only. Sin cambio de schema; score/motor/anomalía (`avg + 2σ`) siguen sobre el baseline global intacto. Suite: 1173 unit + 17 integration. Commits de la fase + push realizados al cierre de esta sesión (ver `git log`).**

**1) Core (cálculo nuevo en `analysis/`, sin schema ni red).**
- `models/historical_baseline.py`: `TimeOfDayWindow(start, end)` frozen — valida `HH:MM` estricto (con cero a izquierda), ventana `[start, end)`, cruza medianoche si start > end; `contains_moment`. `TimeSlotBaseline` frozen (global/slot/window/`in_peak`/`distinct_days`/mínimos): `uses_time_slot` solo con `min_samples` y `min_days` cumplidos; `bucket_label` usado por el formatter de UI (Vulture lo verificó).
- `analysis/baseline.py`: `compute_time_slot_baseline(conn, provider, *, period_days, window, reference, global_baseline=None, min_samples=10, min_days=5, legacy_*)` — baseline crudo de la franja que contiene a `reference` (pico o complementaria) vs global del mismo período; solo `SUCCESS` (nunca 0 por medición fallida, Regla 4.1), alias legacy R1 por `target_ip`, días distintos vía `date(timestamp)`. Refactor interno compartido (`_provider_condition`, `_window_condition`, `_fetch_samples`, `_baseline_from_samples`); `compute_baseline` conserva comportamiento (test de global intacto).

**2) Orquestador, config y UI.**
- `DiagnosticParams` (defaults backwards-compat): `baseline_peak_start/end="19:00"/"22:30"`, `baseline_time_slot_min_samples=10`, `baseline_time_slot_min_days=5`; `__post_init__` fail-fast (ventana/mínimos inválidos = config estática corrupta, no degrada en silencio).
- Etapa 5 de `RunFullDiagnostics`: tras el global de cada provider calcula la franja en la **misma conexión** (mismo alias legacy R1) con referencia `started_at`; el global ahora se computa con `now=started_at` para que ambos compartan exactamente el período (hallazgo del test e2e: antes el global usaba `now()` de Etapa 5 y la franja `started_at`). Cachés públicas `last_baselines` + `last_time_slot_baselines` para la UI sin reabrir DB (Regla 9.1). La franja **no** entra a `baselines`: score/motor/anomalía intactos.
- `config.Thresholds`: `baseline_peak_start/end`, `baseline_time_slot_min_samples/days`; wiring en `composition_root` → `DiagnosticParams`.
- UI: bloque "Baseline por franja" en Historical Comparison (`ui/sections._format_time_slot_baselines`, puro): por provider global vs franja (avg, n, días, fuente `franja`/`global (fallback)`); franja insuficiente → `--`, nunca el promedio crudo como señal. `MainWindow._apply_run` pasa `time_slot_baselines` vía `getattr` (backwards-compat con use cases sin el atributo). Sin slots, la sección queda byte-idéntica a pre-R3.
- `docs/IMPLEMENTATION_PLAN.md` §R3 reescrito como implementado (alcance + decisiones + verificación).

**3) Verificación (PROTOCOLO_SALIDA pasos 1, 2 y 4).**
- Tests nuevos (23): `tests/test_baseline_time_slot.py` (formatos de ventana inválidos ×6, bordes `[start, end)` exactos, wrap de medianoche, pico usa franja, fallback por días y por n por separado, off-peak complementaria, bordes 19:00/22:30 en SQL, no-SUCCESS nunca 0, alias legacy dentro de franja, global intacto vs `compute_baseline`, validaciones VO/params/config, formatter fallback `--`, execute end-to-end) + aserciones de caché `last_time_slot_baselines` en `tests/test_sqlite_threading.py`.
- `pytest tests/ -q`: **1173 passed, 17 deselected** (1150 + 23; 1 warning Tcl conocido 12b.4.2). `pytest tests/ -m integration -q`: **17 passed** (~108 s; se tocó código de DB/baseline).
- `ruff check .` + `black --check .` limpios (232 archivos); `vulture` (config del repo) limpio — cazó `effective_baseline`/`bucket_label` solo-usados-en-tests: `bucket_label` quedó usado por el formatter y `effective_baseline` se eliminó (muerto real; el fallback lo expresa `uses_time_slot`). **Whitelist sin cambios.**
- **Flujo real** (paso 4): test e2e permanente con DB archivo temporal (`SqliteConnectionFactory` + `SqliteDiagnosticsRepository` reales, fakes solo en red): siembra 12 pico a 50 ms/6 días + 10 off-peak a 10 ms/10 días, `execute` con reloj fijo 2026-01-31 20:00 → slot pico utilizable (n=12, 6 días, 50.0 ms) y global intacto (22 muestras). Este flujo destapó la desalineación de referencias (global `now()` vs franja `started_at`) y quedó corregida con test que la atrapa.
- Higiene de repo al cierre: stamp tracked `graphify-out/cache/last_query_stamp` restaurado con `git restore`; staging solo por paths explícitos (nunca `git add -A`); `config.toml` sigue ignorado por `.gitignore` y no trackeado.

**Rotación (PROTOCOLO_SALIDA):** sesión R2 (2026-12-09) comprimida a 1 línea en HISTORIAL y su detalle verbatim pasó a `session_log_archive.md` (+5991 caracteres, delta verificado sin pérdida). Regla de Oro nueva en `lessons_learned.md` (R3.1 ventana `[start, end)` + mínimos con fallback explícito). `INDEX.md`/`roadmap.md`/`tech_stack.md` actualizados en este cierre. Ediciones de `.agent/memory/*` solo con `edit`/`write`, sin PowerShell.

**Pendiente:** R4 (burst probe + p95/max solo internacional, prototipo opt-in) solo con autorización; luego R5. Después, Fase 16. Commits de R3 + push a `origin/main` realizados al cierre de esta sesión.

---

### Sesión 2026-12-09 — Implementación y cierre de R4 (burst probe + percentiles de cola, prototipo opt-in)

**Objetivo cumplido: R4 implementado según el plan (§Mejoras de Run Diagnostics) con las 3 decisiones cerradas con el usuario antes de codear: reemplazar el count del internacional IPv4 (sin probe extra ni provider nuevo), baseline de percentiles solo desde corridas burst, superficie Historical Comparison. Sin cambio de schema; score/motor/veredicto intactos (report-only). Suite: 1188 unit + 17 integration. Validación in-vivo con la app real (4 corridas burst del usuario). El usuario deja `burst_enabled=true` en su `config.toml` local (ignorado por git): acepta los ~36 s a cambio de la señal de cola pre-partida. Commits de la fase + push al cierre (ver `git log`).**

**1) Core (percentiles sin schema nuevo: plumbing en memoria + baseline desde agregados).**
- `models/latency_stats.py`: campo `rtt_ms: tuple[float, ...]` default `()` con `compare=False, repr=False` — igualdad/hash históricos intactos; validación solo si está poblado (len==samples, sin negativos, min/`fmean`/max consistentes). Vacío = no plomado (fakes/stubs): percentiles degradan a ausentes. `network/real_ping_runner._success_result` lo ploma desde `ParsedPing.rtt_ms` (antes los RTTs individuales se descartaban tras agregar).
- `models/burst_latency.py`: VOs frozen `BurstLatencyStats` (corrida actual: requested/received, p95/max/avg opcionales) y `BurstPercentileBaseline` (`uses_baseline` solo con n≥`min_runs`).
- `analysis/burst.py`: `percentile_nearest_rank` (validado 0<q≤100) + `compute_burst_stats` — p95 solo con RTTs plomados y ≥10 recibidas (`BURST_MIN_SAMPLES`); probe no-SUCCESS → todo ausente/0 recibidas; sin RTTs → p95 ausente pero max/avg de agregados presentes. Agnóstico del juego (el caller selecciona el probe).
- `analysis/baseline.py`: `compute_burst_percentile_baseline` — p95 nearest-rank sobre `max_ms` solo de filas SUCCESS IPv4 con `samples >= min_samples_per_run` (distingue burst de probes normales), alias legacy R1 y período por `now`. Referencia del máximo actual, nunca del promedio (la DB no guarda RTTs individuales: no hay p95 histórico real sin schema nuevo).

**2) Orquestador, config y UI.**
- `config.Probes`: `burst_enabled=False`, `burst_count=30`. `DiagnosticParams` idem con fail-fast: `burst_count<1` siempre inválido; con burst activo, `<BURST_MIN_SAMPLES` (10) inválido — un p95 con <10 no es percentil de cola presentable.
- Etapa de pings: el primer spec `riot_international`/ipv4 usa `burst_count` vía lista `counts` por-spec en `_run_pings_in_parallel` (mismo pool paralelo; ~30 s en Windows por intervalo fijo de 1 s). Sin internacional IPv4 no hay burst — nunca sustitución por CDN ni por IPv6 (R1.2). Una sola fila persistida (`samples~30`): sin doble conteo en el motor.
- Etapa 5 (misma conexión): baseline de percentiles con `min_samples_per_run=burst_count//2` + alias legacy; cachés públicas `last_burst_stats`/`last_burst_baseline` (patrón R3/Regla 9.1) y evento log `burst.stats`. Nada entra a `baselines`.
- UI: bloque "Burst internacional" en Historical Comparison (`ui/sections._format_burst_stats`, puro): p95/max/avg/n actuales + referencia histórica o `--` con n/mínimos visibles. `MainWindow._apply_run` pasa el estado vía `getattr`. Sin burst, la sección queda idéntica a pre-R4.
- `docs/IMPLEMENTATION_PLAN.md` §R4 reescrito como implementado (alcance + decisiones + verificación).

**3) Verificación (PROTOCOLO_SALIDA pasos 1, 2 y 4).**
- Tests nuevos (15): `tests/test_burst_probe.py` (nearest-rank bordes/p95-de-30, stats timeout→ausente, sin RTTs plomados→sin p95 pero con max/avg, <10 recibidas→sin p95, validación `rtt_ms` + igualdad con `compare=False`, plumbing del runner real con fixture, baseline solo-burst: exclusiones por samples/familia/provider/outcome/período + alias legacy + guarda n<min, validaciones params/config, formatter con/sin mínimos y ausentes, `execute` e2e con DB real — count 30 solo en internacional, un solo probe, cachés pobladas — y apagado = count normal sin cachés).
- `pytest tests/ -q`: **1188 passed, 17 deselected** (1173 + 15). `pytest tests/ -m integration -q`: **17 passed** (~110 s; se tocó runner real y lectura DB).
- `ruff check .` + `black --check .` limpios (235 archivos); `vulture` (config del repo) limpio. **Whitelist sin cambios.**
- **Flujo real (paso 4, el del usuario con la app):** 1ª corrida sin burst (14,6 s, sin bloque) porque su `config.toml` no tenía `[probes]` guardado — diagnosticado leyendo el archivo en disco (clave ausente = default apagado); tras guardar + reiniciar la app, 4 corridas burst: 1ª (36,3 s) `p95=91.0 max=103.0 avg=82.1 n=30/30`, ref. n=0; 4ª `p95=90.0 max=157.0 avg=81.4`, ref. histórica `106.0ms (n_corridas=3)` — pico aislado (solo 1 muestra >90) con p95 estable vs la 1ª. Usuario decide dejar `burst_enabled=true`.
- Higiene de repo al cierre: stamp tracked `graphify-out/cache/last_query_stamp` restaurado con `git restore`; staging solo por paths explícitos (nunca `git add -A`); `config.toml` sigue ignorado por `.gitignore` y no trackeado (la preferencia de burst activo es local del usuario).

**Rotación (PROTOCOLO_SALIDA):** sesión R3 (2026-12-09) comprimida a 1 línea en HISTORIAL y su detalle verbatim pasó a `session_log_archive.md` (+5589 caracteres, delta + substring verbatim verificados sin pérdida). Regla de Oro nueva en `lessons_learned.md` (R4.1 percentiles: plumbing individual sin tocar igualdad/persistencia + baseline solo desde agregados burst). `INDEX.md`/`roadmap.md`/`tech_stack.md` actualizados en este cierre. Ediciones de `.agent/memory/*` solo con `edit`/`write`, sin PowerShell.

**Pendiente:** R5 (bufferbloat bajo carga controlada, caso de uso opt-in separado) solo con autorización; luego Fase 16.

---

### Sesión 2026-12-09 — Implementación y cierre de R5 (bufferbloat bajo carga controlada, experimental)

**Objetivo cumplido: R5 implementado según el plan (§Mejoras de Run Diagnostics) con las 3 decisiones cerradas con el usuario antes de codear: carga = ookla concurrente (SpeedTestController en background vía puerto nuevo `LoadGenerator`), gateway + `riot_international` IPv4 (10 muestras/fase en reposo/recuperación; bajo carga, batches hasta el fin real de la carga), superficie report-only experimental en pestaña propia sin persistencia. Sin cambio de schema; score/motor/veredicto intactos. Suite: 1230 unit + 17 integration. Validación in-vivo con la app real (2 corridas del usuario): la 1ª destapó un bug de ventana de medición (ver §3); corregido y revalidado con grado ALTO por bufferbloat aguas arriba (+130 ms avg bajo carga, gateway plano). El usuario deja `[bufferbloat] enabled=true` y `[probes] burst_enabled=true` en su `config.toml` local. Commits de la fase + push al cierre (ver `git log`).**

**1) Core (puerto de carga + análisis puro, sin schema ni persistencia).**
- `domain/ports/load_generator.py`: `LoadGenerator`/`LoadHandle` + `LoadError` — `start()` en background, `finish()` con join (la recuperación nunca mide sobre una carga todavía viva), `is_running` para detectar el fin anticipado. Adapter `network/real_load_generator.OoklaLoadGenerator` sobre el `SpeedTestController` existente (ookla satura el enlace real y reporta el throughput logrado: evidencia de saturación, no una tasa fija con falso negativo en enlaces anchos); sin binario → `available=False`/`LoadError`, nunca crash (Regla 12b.2.1). Fake programable (`loaded_batches` simula una carga que termina sola) en `domain/fakes/fake_load_generator.py`.
- `models/bufferbloat.py`: `BufferbloatPhaseStats` (avg/p95/max/jitter/loss por fase; `None` nunca 0), `BufferbloatTargetResult` (deltas derivados carga−reposo y recuperación−reposo), `BufferbloatResult` (grade `sin_datos|bajo|moderado|alto`, load, explanation).
- `analysis/bufferbloat.py`: `compute_phase_stats` (p95 nearest-rank reusa `analysis/burst`; ausente sin RTTs plomados), `merge_phase_probes` (fusiona batches: RTTs concatenados con recálculo exacto — jitter=pstdev como el parser — o promedios ponderados por muestras sin plumbing), `classify_delta`/`overall_grade` (bordes inclusivos, peor target manda; umbrales configurables, default moderado ≥10 / alto ≥30 ms de delta avg).

**2) Caso de uso, config y UI.**
- `application/bufferbloat.BufferbloatUseCase` (DI PingRunner+LoadGenerator): reposo → carga (batches de `samples//2` hasta que el handle deja de correr, merge en una fase; tope 36 batches) → `finish()` → recuperación. Targets por contrato R1: gateway + primer host IPv4 de `riot_international` (sin grupo no hay target, nunca el CDN). Carga no disponible/fallida → grado `sin_datos` con explicación aunque haya números. La explicación distingue buffer local (gateway) vs aguas arriba (internacional) y avisa recuperación incompleta y último batch con la cola drenando. Eventos `bufferbloat.*`.
- `config.Bufferbloat`: `enabled=False`, `samples_per_phase=10`, `ping_timeout_ms=1000`, `moderate/high_delta_ms=10/30`; `BufferbloatConfig` fail-fast (samples≥3, umbrales ordenados). Wiring: `build_load_generator`/`build_bufferbloat_use_case` en composition_root; `__main__` solo construye si está habilitado (reusa el controller de speed test, construido siempre).
- UI: botón "Bufferbloat" + pestaña (`ui/bufferbloat_section.py` con formatter puro `format_bufferbloat_result`; `ui/bufferbloat_controller.py` thread daemon, patrón Speed Test). Botón deshabilitado si la feature está apagada o falta ookla; el click se bloquea si hay otra medición invasiva en curso (diagnóstico/WARP/speed test competirían por el mismo enlace).
- `docs/IMPLEMENTATION_PLAN.md` §R5 reescrito como implementado (alcance + decisiones + verificación + hallazgo in-vivo).

**3) Verificación (PROTOCOLO_SALIDA pasos 1, 2 y 4).**
- **Bug in-vivo:** 1ª corrida del usuario — grado BAJO pero recuperación avg=235.3 ms / jitter=146.8 con la carga ya cortada. Causa: la fase bajo carga era 1 batch de ~10 s y cubría solo el arranque de la descarga de ookla (~30 s descarga+subida); la subida saturó después y su cola drenando contaminó la recuperación. Fix (decisión del usuario entre 3 opciones): muestrear en batches hasta el fin real de la carga + merge. Regresión: el test del caso de uso con `loaded_batches=2` afirma batches repetidos con la carga activa solo en el centro, merge 40/44→42 y requested=10; +5 tests puros de merge.
- Tests nuevos (42): `tests/test_bufferbloat.py` (stats por fase/p95/ausencias, merge con y sin RTTs, bordes de clasificación, overall peor-target, validaciones VO/config, formatter) + `tests/test_bufferbloat_use_case.py` (orden de fases, sin CDN, carga no disponible/al arrancar/durante, targets ausentes, adapter real sobre controller fake, builder). `pytest tests/ -q`: **1230 passed, 17 deselected** (1188 + 42). `pytest tests/ -m integration -q`: **17 passed** (re-corrido tras el fix; ~108 s). `ruff check .` + `black --check .` limpios (245 archivos); `vulture` (config del repo) limpio — whitelist +3 entradas del patrón existente (`_last_bufferbloat_result`, `start_calls`/`finish_calls` del fake); `has_data` y un campo redundante del resultado se eliminaron en vez de whitelistarlos.
- **Flujo real (paso 4, el usuario con la app, 2 corridas):** 1ª (bug de ventana, arriba): carga 502.0↓/57.4↑ Mbps, gateway 1.0 plano, intl bajo carga +4.3 avg/+13.0 p95, recuperación 235.3 contaminada. Fix aplicado y suite reverde. 2ª: **ALTO** — carga 489.3↓/57.6↑, gateway 1.0 plano (delta 0.0), intl reposo 83.4 → carga avg=213.6 / p95=628 / max=695 con n=35/35 (delta +130.2/+496.0) → recuperación 80.1 saneada. Lectura: bufferbloat real aguas arriba (modem/ISP), no local; la cola se llena bajo saturación y drena al cortar. Usuario deja `[bufferbloat] enabled=true` en su config local.
- Higiene de repo al cierre: stamp tracked `graphify-out/cache/last_query_stamp` restaurado con `git restore`; staging solo por paths explícitos (nunca `git add -A`); `config.toml` sigue ignorado por `.gitignore` y no trackeado.

**Rotación (PROTOCOLO_SALIDA):** sesión R4 (2026-12-09) comprimida a 1 línea en HISTORIAL y su detalle verbatim pasó a `session_log_archive.md` (+5985 caracteres, delta + substring verificados sin pérdida). Regla de Oro nueva en `lessons_learned.md` (R5.1: la ventana bajo carga debe cubrir la carga completa muestreando hasta su fin real; una ventana parcial contamina la fase siguiente). `INDEX.md`/`roadmap.md`/`tech_stack.md`/`observations.md` actualizados en este cierre. Ediciones de `.agent/memory/*` solo con `edit`/`write`, sin PowerShell.

**Pendiente:** Fase 16 (correlación con recursos locales, overlay, predicción pre-partida). Commits de R5 + push a `origin/main` realizados al cierre de esta sesión. Commits de R4 + push a `origin/main` realizados al cierre de esta sesión.

---

### Sesión 2026-12-11 — Fusión Current Status/Recommendations + rediseño privacidad-first del Export Markdown (fixes por feedback externo)

**Objetivo cumplido: fusionadas Current Status y Recommendations en una sola pestaña (decisión del usuario tras confirmar duplicación total: ambas renderizaban el mismo `Recommendation`; lo único propio de Recommendations era un bloque de anomalías ya duplicado en Network Tests y una rama `hop_stats` muerta que `_apply_run` nunca alimentaba) y rediseñado el Export Markdown como reporte compartible sin GND pero sin datos sensibles (SSID, IPs, hostnames, nombres de interfaz fuera; alcance = una corrida, sin mezclar partida/WARP/speed test/bufferbloat). El usuario compartió un `.md` real con un amigo, cuyo feedback (4 puntos) se verificó contra el código y se corrigió en la misma sesión. Sin cambio de schema; el score cambia semántica en un componente (fallback proxy, abajo) documentado en TECHNICAL_SPEC §4.2. Suite: 1241 unit + 17 integration.**

**1) Pestañas fusionadas.**
- `RecommendationsSection` eliminada (`ui/sections.py` + notebook en `main_window`); `CurrentStatusSection` absorbe veredicto/score/responsable/explicación + **headline** (antes invisible en UI), duración, anomalías de probes y hop culpable real del run vía `_format_traceroute_anomalies` (salto vs hop anterior que respondió; reemplaza la rama muerta). De paso, `update_state` tolera `recommendation=None` (ruta `_apply_error`).
- `format_anomalies_text` de `monitoring/aggregator.py` quedó sin callers tras la fusión: eliminada con sus 9 tests (vulture la cazó; Regla 9.5: borrar, no whitelistar). La visibilidad de anomalías de ruta queda cubierta por el culpable del traceroute del run.

**2) Export Markdown rediseñado (`export/markdown_renderer.py`).**
- Firma con contexto opcional keyword-only (`baselines`, `time_slot_baselines`, `burst_stats/burst_baseline`, `score_breakdown`) desde los caches `last_*` del caso de uso, snapshotados en `MainWindow._apply_run` junto al run. Sin contexto (reportes periódicos sobre runs viejos) las secciones históricas se omiten.
- Estructura: header con nota de alcance → Resumen ejecutivo (veredicto humano, headline, responsable, estado del game server, peor evidencia) → Veredicto (solo explicación numerada) → Desglose del score → Probes por provider/familia → Comparación con histórico (actual vs baseline±σ, n, período, anómalo > avg+2σ) → Baseline por franja (R3) → Burst (R4) → Traceroutes como forma de ruta (RTT/Δ por hop, culpable marcado, sin IP/hostname) → DNS agregado (conteos/tiempos) → Interfaz sin identificadores (tipo, default route, señal) → Game server sin dirección (protocolo/precisión/región/proceso) → Glosario mínimo.
- **Privacidad por diseño:** el renderer ya no lee `target_ip`, IPs/hostnames de hops, `resolved_ip`/hostname/error de DNS, SSID, nombre de interfaz, IP/puerto/`detected_via` del game server (tests de ausencia en `TestRender*` + smoke del archivo escrito).
- Desglose de score: VO nuevo `models/network_score.py` (`NetworkScoreComponent` con `detail` de fuente + `NetworkScoreBreakdown` que valida que el total derive de los componentes) + `analysis.score.compute_network_score_breakdown` (refactor de `compute_network_score`, total idéntico pre-fallback) + cache `last_score_breakdown` en `RunFullDiagnostics` (Etapa 6, mismo patrón que `last_baselines`).

**3) Fixes por feedback del amigo (4/4 verificados en código).**
- **Fallback Riot pre-partida:** sin medición usable de `riot_game_server`, el componente 35% usa `riot_international` efectivo (IPv4 preferido) contra su baseline — mismo criterio que Regla 5; CDN nunca proxy. Antes el 35% se redistribuía siempre en pre-partida e inflaba los demás (p. ej. Internet health al 23.1%). La fuente queda en `detail` y se imprime en el desglose. Los scores viejos persistidos no se recalculan: no comparables 1:1 con los nuevos pre-partida.
- **Franja con n=0:** el global sin muestras ahora imprime `—`, no `0.0 ms` (ausente ≠ 0 también en el global de la franja).
- **Signo en deltas:** formato `:+.1f` en export (culpable ×2, mayor cambio, Δ por hop) y en Current Status; nada de `+-4.0`. "Salto máximo" → "Mayor cambio de RTT…" (correcto si el mayor delta es negativo).
- **Dedup Resumen/Veredicto:** veredicto/score/headline/responsable viven solo en Resumen.

**4) Verificación (PROTOCOLO_SALIDA pasos 1, 2 y 4).**
- Tests de regresión nuevos: fallback/prioridad/sin-medición en `test_analysis.py` (+ breakdown), privacidad + contexto histórico + burst + desglose + signo + franja n=0 + dedup en `test_export_markdown.py`, fusión y ausencia de IPs en el archivo escrito en `test_main_window_smoke.py`. `pytest tests/ -q`: **1241 passed, 17 deselected**. `pytest tests/ -m integration -q`: **17 passed** (~97 s; se tocó agregación de monitoreo y el orquestador). `ruff check .` + `black --check .` limpios (246 archivos); `vulture` (config del repo) limpio.
- **Flujo real (paso 4):** el usuario confirmó la fusión en la app ("ya no tengo la pestaña de recommendations y está mucho mejor") y un amigo analizó un `.md` real exportado por la app (fuente de los 4 fixes). Render sintético de sanity check generado en sesión (sin valores sensibles, verificado por substring). Pendiente de validación: re-exportar un run real tras los fixes y rechequeo del amigo.
- Higiene de repo al cierre: stamp tracked `graphify-out/cache/last_query_stamp` restaurado con `git restore`; staging solo por paths explícitos (nunca `git add -A`); `config.toml` sigue ignorado y no trackeado.

**Rotación (PROTOCOLO_SALIDA):** sesión R5 (2026-12-09) comprimida a 1 línea en HISTORIAL y su detalle verbatim pasó a `session_log_archive.md` (+7058 bytes, delta + substrings verificados sin pérdida). Reglas de Oro nuevas en `lessons_learned.md` (EXP.1 privacidad en superficies compartibles; SCORE.1 fallback proxy consistente con las reglas). `INDEX.md`/`roadmap.md`/`tech_stack.md` actualizados en este cierre; `observations.md` sin cambios. Ediciones de `.agent/memory/*` solo con `edit`/`write`, sin PowerShell.

**Pendiente:** Fase 16 (correlación con recursos locales, overlay, predicción pre-partida). Validar en vivo el export post-fixes (run real + rechequeo del amigo). Commits + push a `origin/main` al cierre de esta sesión (feat + docs(memoria), formato habitual).

