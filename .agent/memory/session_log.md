# Session Log — Game Network Diagnostics (GND)

> MEMORIA ACTIVA. Se lee completa al inicio de sesión.
> REGLA DE ROTACIÓN (obligatoria, no opcional): al cerrar CADA sesión nueva,
> la sesión que hoy está en "ÚLTIMA SESIÓN" se comprime a 1-3 líneas y pasa a
> "HISTORIAL RELEVANTE"; el detalle completo se mueve a `session_log_archive.md`.
> Nunca debe haber más de 1 sesión en detalle completo en este archivo.

---

## ÚLTIMA SESIÓN (detalle completo)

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

---

## HISTORIAL RELEVANTE (comprimido, detalle completo en session_log_archive.md)

- **R5 bufferbloat bajo carga controlada (2026-12-09):** puerto `LoadGenerator` + `OoklaLoadGenerator` concurrente, reposo → batches hasta el fin real de la carga (merge de RTTs) → recuperación, gateway + `riot_international` IPv4, grado experimental por delta avg, pestaña "Bufferbloat" report-only sin persistencia/schema; validado in-vivo (bug de ventana de la 1ª corrida corregido muestreando hasta el fin real; 2ª corrida ALTO +130 ms aguas arriba, gateway plano). 1230 unit + 17 integration. Detalle en archive.
- **R4 burst probe + percentiles de cola (2026-12-09):** probe `riot_international` IPv4 con count reemplazado opt-in (`burst_enabled`/`burst_count=30`), p95/max nearest-rank en memoria vía `LatencyStats.rtt_ms` compare=False sin cambio de schema, baseline de percentiles solo desde corridas burst con n≥3, bloque "Burst internacional" report-only en Historical Comparison; validado in-vivo con la app real, 4 corridas del usuario. Detalle en archive.
- **R3 baseline por franja horaria (2026-12-09):** ventana pico 19:00–22:30 `[start, end)` vs global del mismo período (misma referencia `started_at`), mínimos n≥10/días≥5 con fallback explícito al global; bloque "Baseline por franja" en Historical Comparison vía `last_time_slot_baselines`; sin tocar score/motor ni cambio de schema. 1173 unit + 17 integration. Detalle en archive.
- **R2 correlación histórica pre-partida vs partida real (2026-12-09):** pareo por último `finished_at` en ventana configurable (15 min default; lectura con margen porque el reader filtra por `started_at`), Pearson descriptivo con guardas n≥3/varianza, grupos por veredicto/franja horaria/hop culpable, pestaña UI "Correlación" on-demand en worker; sin veredicto/predicción ni cambio de schema. 1150 unit + 17 integration. Detalle en archive.
- **R1 providers Riot separados + helper `unknown` (2026-12-09):** rename limpio `riot_international`/`riot_cdn_local` (+v6), Reglas 4/5 y traceroute por provider/familia sin sustitución por CDN, baseline/visualización legacy en lectura por `target_ip` (alias genérico, sin migración), helper compartido `unknown` (UI/export/reportes), scripts corregidos. 1125 unit + 17 integration. Detalle en archive.
- **Plan Mejoras Run Diagnostics R1-R5 (2026-12-09, solo docs):** plan cerrado sin código — R1 (separar `riot_public` en `riot_international`/`riot_cdn_local` + helper `unknown`, baseline legacy en lectura, DoD con Vulture) especificado para implementar con autorización; R2-R5 planificadas. Detalle en archive.
- **Fase 16.1 + Fase A "Partida" (2026-12-03):** `LiveAssessment`/`LiveAssessmentSnapshot` separados de `Recommendation`, no score, no `_rule5`, misma base misma medición + sostenido + confianza, pico aislado→riesgo no no_ranked; `assess_match`, ventana **abierta** + últimos 120 s, buffer 1 h, progreso en vivo, pestaña Partida "Evaluar partida"; `unknown`→ninguno; no persistencia, no schema. 1109+17. Detalle en archive.
- **Fase 16 / Opción B honesta (2026-11-30):** RTT real in-game pasivo desde `Logs/GameLogs/<sesión>_netlog.txt` (`Latency in Window`, max/loss/jitter) + `_netstats.csv`; `GameLatencySource` + `LolGameLogLatencySource`, dedupe ~10 s, `Live: 76 ms in-game`, sin ICMP, sin provider nuevo; verificado en vivo 74-80 ms. 1049+17. Detalle en archive.
- **Fix lockfile + análisis UDP/ENet (2026-11-30):** `RealLockfileReader` elegía Riot Client (LCU 404) → filtra por `process_name`/proceso no-LCU; +4 tests. Análisis pasivo Npcap del protocolo ENet-de-LoL: `serverIp/port` dinámicos, sin ICMP/TCP, RTT de transporte no demostrado; Opción B quedó pendiente. 1035+17. Detalle en archive.
- **Fase A+B+C (2026-11-30):** fix `SIN CONECTIVIDAD` falso (`stats is None`≠disconnected, histéresis, `ConnectivityProbe`, `session is None`/Reconnect→disconnected) + `responsible=riot` falso (`_is_unmeasured`, `TIMEOUT stats=None` no→riot). +6 tests. 1031+17. Detalle en archive.
- **Rediseño UI/UX dark mode (2026-11-30):** `ui/theme.py`, header/acciones, tabs, secciones, charts sincronizados, F5/Ctrl+E; 1025 unit + 17 integration. Detalle en archive.
- **Fase 15.4 + 15.5 + 15.5.1 (2026-11-30):** persistencia `live_match_sessions` (schema v5), UI del live monitor + cableado automático, detección de desconexión. 1025 unit + 17 integration. Detalle en archive.
- **Fase 14 (14.0b-g) + Fase 15 (15.1-15.3) + fixes producción (2026-11-29/30):** adapters lockfile/LCU, cascada exact_ip, schema v4, config lcu, LiveMatchMonitor (auto-detect, ping continuo, picos, alertas), fixes encoding/hops vacíos. 1019 unit + 17 integration. Detalle en archive.
- **Post-Fase 14.0a (empaquetado Windows, 2026-08-02):** launcher VBS + acceso directo + CREATE_NO_WINDOW en 5 adapters. 1007 unit + 17 integration. 4 commits locales sin pushear. Detalle en archive.
- **Fase 14.0a** — Protocols + VOs + Fakes para detección de IP real LoL vía lockfile+LCU. Decisión Opción 3: solo tier `exact_ip`. 50 tests. 1000 tests.
- **Post-Fase 13 (sesión 4)** — Validación in-vivo WARP Comparison aprobada. Fase 12b cerrada en producción. Fase 13 aprobada por tests.
- **Post-Fase 13 (sesión 1)** — Habilitación real Speed Test + fixes producción (config.toml, badge IMPROVED, wiring). 24 tests. 920 tests.
- **Fase 2** — Capa de red real: PingRunner + fallback TCP SYN. 95 tests. Aprobada.
- **Fase 3** — Base de datos y persistencia. Aprobada.
- **Fase 4** — Análisis histórico y Network Score. Aprobada.
- **Fase 5** — Motor de recomendación: 7 reglas + 2 constraints. 60 tests del engine. Aprobada.
- **Fase 6** — Detección de servidor de partida activo (Riot). Aprobada (alcance v1 ajustado).
- **Fase 7** — Traceroute y hop culpable. 66 tests. Aprobada.
- **Fase 8** — Monitoreo continuo (WinMTR). 90 tests. 426 total. Aprobada.
- **Fase 9** — UI (5 secciones). 463 unit + 17 integration. Aprobada.
- **Fase 10** — Visualización (5 gráficos). 497 unit. Aprobada.
- **Fase 11** — Logging estructurado JSON. 520 unit. Aprobada.
- **Fase 12a** — Métricas locales + rotación/retención. 596 unit. Aprobada.
- **Fase 12b.1-12b.5** — Export MD, notificaciones, reportes, WARP compare, speed test. 843 unit. Aprobada.
- **Fase 13** — Extensibilidad multi-juego. 896 unit. Aprobada.
