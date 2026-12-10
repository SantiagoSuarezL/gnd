# Session Log — Game Network Diagnostics (GND)

> MEMORIA ACTIVA. Se lee completa al inicio de sesión.
> REGLA DE ROTACIÓN (obligatoria, no opcional): al cerrar CADA sesión nueva,
> la sesión que hoy está en "ÚLTIMA SESIÓN" se comprime a 1-3 líneas y pasa a
> "HISTORIAL RELEVANTE"; el detalle completo se mueve a `session_log_archive.md`.
> Nunca debe haber más de 1 sesión en detalle completo en este archivo.

---

## ÚLTIMA SESIÓN (detalle completo)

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

## HISTORIAL RELEVANTE (comprimido, detalle completo en session_log_archive.md)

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
