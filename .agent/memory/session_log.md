# Session Log — Game Network Diagnostics (GND)

> MEMORIA ACTIVA. Se lee completa al inicio de sesión.
> REGLA DE ROTACIÓN (obligatoria, no opcional): al cerrar CADA sesión nueva,
> la sesión que hoy está en "ÚLTIMA SESIÓN" se comprime a 1-3 líneas y pasa a
> "HISTORIAL RELEVANTE"; el detalle completo se mueve a `session_log_archive.md`.
> Nunca debe haber más de 1 sesión en detalle completo en este archivo.

---

## ÚLTIMA SESIÓN (detalle completo)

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

**Pendiente:** Fase 16 (correlación con recursos locales, overlay, predicción pre-partida). Commits de R5 + push a `origin/main` realizados al cierre de esta sesión.

---

## HISTORIAL RELEVANTE (comprimido, detalle completo en session_log_archive.md)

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
