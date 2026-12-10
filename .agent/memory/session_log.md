# Session Log — Game Network Diagnostics (GND)

> MEMORIA ACTIVA. Se lee completa al inicio de sesión.
> REGLA DE ROTACIÓN (obligatoria, no opcional): al cerrar CADA sesión nueva,
> la sesión que hoy está en "ÚLTIMA SESIÓN" se comprime a 1-3 líneas y pasa a
> "HISTORIAL RELEVANTE"; el detalle completo se mueve a `session_log_archive.md`.
> Nunca debe haber más de 1 sesión en detalle completo en este archivo.

---

## ÚLTIMA SESIÓN (detalle completo)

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

**Pendiente:** R5 (bufferbloat bajo carga controlada, caso de uso opt-in separado) solo con autorización; luego Fase 16. Commits de R4 + push a `origin/main` realizados al cierre de esta sesión.

---

## HISTORIAL RELEVANTE (comprimido, detalle completo en session_log_archive.md)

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
