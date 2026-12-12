# Session Log — Game Network Diagnostics (GND)

> MEMORIA ACTIVA. Se lee completa al inicio de sesión.
> REGLA DE ROTACIÓN (obligatoria, no opcional): al cerrar CADA sesión nueva,
> la sesión que hoy está en "ÚLTIMA SESIÓN" se comprime a 1-3 líneas y pasa a
> "HISTORIAL RELEVANTE"; el detalle completo se mueve a `session_log_archive.md`.
> Nunca debe haber más de 1 sesión en detalle completo en este archivo.

---

## ÚLTIMA SESIÓN (detalle completo)

### Sesión 2026-12-11 (2ª del día) — Rediseño UI/UX de la pestaña Bufferbloat (panel resumen + tablas por destino)

**Objetivo cumplido: la pestaña Bufferbloat deja de ser un volcado de texto monospaciado sin tematizar y pasa a tres niveles de lectura — panel de resumen (grado + carga lograda), una tabla por destino con Δ vs reposo y la fila bajo carga resaltada, y bloque "Lectura" sin duplicar la carga. Solo presentación (`ui/bufferbloat_section.py`): sin cambio de lógica, modelo, score ni schema, y sin iniciar Fase 16 (decisión explícita del usuario). Skills de diseño aplicadas: `impeccable` (modo Operate, polish sobre el sistema dark incumbente) + `emil-design-eng` (sin animación: pantalla de lectura ocasional). Suite: 1243 unit + 17 integration (los 17 integration no re-corridos: no se tocó red/DB).**

**1) Nueva presentación estructurada.**
- **Panel resumen** (`tk.Frame` sobre `BG_ALT`/`BORDER`): grado grande coloreado (`● BAJO/MODERADO/ALTO/SIN DATOS` con descriptor llano y rótulo `experimental · provisorio`) a la izquierda; carga lograda ookla a la derecha en dos renglones (Bajada/Subida). Ausente = "No disponible"/"No se completó" en warning, nunca 0.
- **Una tabla `ttk.Treeview` por destino** (títulos legibles: `local` → "Router local", `riot_international` → "Riot internacional", otro provider = crudo): columnas Fase/Promedio/p95/Máx./Jitter/Pérdida/Muestras/Δ prom./Δ p95. La fila "carga" lleva tag `BG_ELEV`; Δ = fase − reposo también en recuperación (prom vía `recovery_delta_avg_ms`, p95 calculado de las fases). Caption bajo el panel fija unidades (ms salvo Pérdida %).
- **Bloque "Lectura":** `tk.Text` tematizado (`BG_ALT`/`FG`/`BORDER`, scrollbar) con la explicación del caso de uso **sin la línea "Carga lograda (ookla):…"** (ya está en el panel; dedup). Estados vacío/corriendo/error ocultan panel y caption y muestran hints; el estado corriendo ya no hardcodea "10 muestras".
- Helpers puros testeables sin Tk: `_phase_rows`, `_load_lines`, `_visible_explanation`, `_target_title`, `_delta`; labels de grado (`SIN DATOS` en vez de `SIN_DATOS` crudo).

**2) Formatter textual eliminado (Regla 9.5).**
- `format_bufferbloat_result` + `_phase_line` quedaron sin callers tras el rediseño y vulture (config del repo) los marcó muertos: eliminados con sus 2 tests (borrar, no whitelistar; mismo criterio que `format_anomalies_text` en la sesión anterior). Cobertura nueva: `TestSectionRows` (4 tests: título, Δ vs reposo con ausente `--` nunca 0, líneas de carga, dedup de la explicación). Neto: 1241 − 2 + 4 = 1243 unit.

**3) Verificación (PROTOCOLO_SALIDA pasos 1, 2 y 4).**
- `pytest tests/ -q`: **1243 passed, 17 deselected**. Integration **no** re-corrida (solo presentación; sin red/DB/orquestador tocados). `ruff check .` limpio; `black` aplicado a los 2 archivos tocados; `vulture` (config del repo) limpio tras borrar el formatter muerto.
- **Flujo real (paso 4):** ventana Tk real renderizada con los números exactos que pegó el usuario, capturada en pantalla y revisada: 1ª captura destapó heading "Promedio" truncado contra p95 y la columna Fase absorbiendo todo el stretch con el heading centrado — corregido (anchos + headings alineados por columna + stretch repartido entre Fase y las Δ). Transiciones resultado → vacío → midiendo → resultado ×2 sin errores Tcl. `test_main_window_smoke` (construye la sección real vía MainWindow) verde dentro de los 56 tests focalizados. **Pendiente de validación in-vivo:** el render usó datos sintéticos (los del usuario), no una medición ookla nueva — falta que el usuario corra Bufferbloat en la app y confirme.
- Higiene de repo al cierre: stamp tracked `graphify-out/cache/last_query_stamp` restaurado con `git restore`; staging solo por paths explícitos (nunca `git add -A`); `config.toml` sigue ignorado y no trackeado.

**Rotación (PROTOCOLO_SALIDA):** sesión 2026-12-11 (fusión/export) comprimida a 1 línea en HISTORIAL y su detalle verbatim pasó a `session_log_archive.md` (+6476 caracteres, delta + substrings verificados sin pérdida). Sin Regla de Oro nueva (se aplicaron patrones existentes: tema dark, tabla tipo WARP, dedup de superficies). `INDEX.md`/`roadmap.md`/`tech_stack.md` actualizados en este cierre; `lessons_learned.md`/`observations.md` sin cambios. Ediciones de `.agent/memory/*` solo con `edit`/`write`, sin PowerShell.

**Pendiente:** Fase 16 (correlación con recursos locales, overlay, predicción pre-partida) — no iniciada por decisión del usuario. Validar en vivo la UI de Bufferbloat y el export post-fixes de la sesión anterior. Commits + push a `origin/main` al cierre de esta sesión (feat + docs(memoria), formato habitual).

---

## HISTORIAL RELEVANTE (comprimido, detalle completo en session_log_archive.md)

- **Fusión Current Status/Recommendations + Export Markdown privacidad-first (2026-12-11):** una sola pestaña de veredicto (headline, anomalías de probes, hop culpable real; `format_anomalies_text` eliminada por muerta) y export compartible sin GND ni datos sensibles (sin IPs/SSID/hostnames; resumen ejecutivo, desglose `NetworkScoreBreakdown`, histórico/franja/burst desde `last_*`, rutas solo RTT/Δ); fallback proxy `riot_international` del score en pre-partida (Regla 5, fuente en `detail`) + fixes del `.md` real de un amigo (4/4). Sin schema. 1241 unit + 17 integration. Detalle en archive.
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
