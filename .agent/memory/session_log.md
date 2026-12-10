# Session Log — Game Network Diagnostics (GND)

> MEMORIA ACTIVA. Se lee completa al inicio de sesión.
> REGLA DE ROTACIÓN (obligatoria, no opcional): al cerrar CADA sesión nueva,
> la sesión que hoy está en "ÚLTIMA SESIÓN" se comprime a 1-3 líneas y pasa a
> "HISTORIAL RELEVANTE"; el detalle completo se mueve a `session_log_archive.md`.
> Nunca debe haber más de 1 sesión en detalle completo en este archivo.

---

## ÚLTIMA SESIÓN (detalle completo)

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

## HISTORIAL RELEVANTE (comprimido, detalle completo en session_log_archive.md)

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
