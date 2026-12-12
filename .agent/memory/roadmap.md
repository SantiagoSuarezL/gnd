# Roadmap — Game Network Diagnostics (GND)

## Estado Actual

> **Plan actualizado (2026-11-29):** se definió el plan para medir ms reales
> de partida y detectar picos transitorios durante la partida. Fases nuevas:
> - **Fase 14** (14.0b-h): IP real del server de partida vía lockfile+LCU
>   (tier `exact_ip`), prerequisito para ms reales.
> - **Fase 15**: Live Match Monitor (alcance Básico) — ping continuo al game
>   server real durante la partida + detección de picos + alertas (toast +
>   sonido) + resumen persistido + indicador en UI.
> - **Fase 16** (futuro): correlación con recursos locales, overlay, predicción.
>
> **Última sesión (2026-12-11):** **Fusión de pestañas + rediseño del
> Export Markdown** — Current Status absorbe Recommendations (headline,
> anomalías de probes y hop culpable del run; `format_anomalies_text`
> eliminada por muerta) y el export pasa a reporte compartible
> privacidad-first: sin IPs/SSID/hostnames, con resumen ejecutivo,
> desglose de score auditable (VO `NetworkScoreBreakdown`), histórico/
> franja/burst desde los caches `last_*`, rutas sin direcciones y nota
> de alcance de una sola corrida. Un amigo analizó un `.md` real y sus
> 4 observaciones se verificaron y corrigieron (fallback proxy
> `riot_international` del componente Riot en pre-partida espejando la
> Regla 5, `—` vs `0.0 ms` en franja sin muestras, signo en deltas,
> dedup Resumen/Veredicto). Sin cambio de schema. Verificación:
> **1241 unit + 17 integration**, ruff+black+vulture limpios; fusión
> confirmada por el usuario en la app y `.md` real analizado por el
> amigo (pendiente re-export post-fixes). Ver `session_log.md`. Sesión
> previa R5 en `session_log_archive.md`.
>
> **Fases 1-15 completadas + R1 + R2 + R3 + R4 + R5 + rediseño UI/export (2026-12-11).** Próximo trabajo:
> **Fase 16** (correlación con recursos locales,
> overlay always-on-top, predicción pre-partida). Observación abierta:
> ponderación DNS genéricos bajo VPN. TECHNICAL_SPEC §2.2 v2 pendiente (doc).

- ✅ **Fase 0** — Setup del proyecto (estructura, pyproject.toml, .venv, CI local, README, config/ Pydantic Settings)
- ✅ **Fase 1** — Modelos de dominio + Protocolos + Fakes in-memory (100% cobertura models/, 57 tests)
- ✅ **Fase 2** — Capa de red real: `RealPingRunner` + parser multiplataforma + fallback TCP SYN. 95 unit + 7 integration. Aprobada tras evidencia empírica Windows. (IP legacy de Riot documentada en lessons_learned_archive.md #2.7)
- ✅ **Fase 3** — Base de datos y persistencia: schema SQLite, `DiagnosticsRepository`, migraciones, round-trip completo.
- ✅ **Fase 4** — Análisis histórico y Network Score: baseline por provider, score ponderado 35/25/20/15/5 con redistribución (ver tech_stack.md #2).
- ✅ **Fase 5** — Motor de recomendación: 7 reglas + 2 constraints, 60 tests del engine.
- ✅ **Fase 6** — Detección de servidor de partida activo (Riot) — **COMPLETADA (alcance v1 ajustado, proxy riot_public documentado en tech_stack.md #12)**
- ✅ **Fase 7** — Traceroute y hop culpable: parser dual EN/ES, `detect_culprit_hop()`. 66 tests nuevos.
- ✅ **Fase 8** — Monitoreo continuo (estilo WinMTR) — **COMPLETADA**. 90 tests nuevos, 426 total.
- ✅ **Fase 9** — UI (5 secciones) — **COMPLETADA**. Fix threading SQLite + performance 129s→14.5s + Historical Comparison real + fix motor de recomendación (anomalías de baseline). 463 unit + 17 integration.
- ✅ **Fase 10** — Visualización (5 gráficos PRD §10) — **COMPLETADA**. matplotlib embebido en tkinter via FigureCanvasTkAgg. 5 gráficos puros: latencia en el tiempo, packet loss histórico, Cloudflare vs Google, latencia Riot histórica, mejores horas. Auto-zoom del eje Y en packet_loss (Regla 10.5). DB temporal en todos los tests/scripts. 497 unit + 17 integration.
- ✅ **Fase 11** — Logging estructurado JSON — **COMPLETADA**. `src/gnd/logging/` (JsonFormatter + RunContextAdapter + configure_logging). FileHandler JSONL diario `logs/gnd_YYYYMMDD.jsonl` + StreamHandler stderr. `RunFullDiagnostics.execute()` emite eventos `run.start`/`run.finish` + `stage.start`/`stage.finish` para 6 etapas con `run_id` inyectado por adapter. `provider` en `extra` de logs de ping/traceroute. Limitaciones v1 documentadas (no rotación medianoche, sin retención). 520 unit + 17 integration, ruff+black+vulture limpio.
- ✅ **Fase 12a** — Features locales post-v1 — **COMPLETADA**. 12a.1 rotación+retención JSONL, 12a.2 DNS timing serial, 12a.3 Wi-Fi/Ethernet (verificado in-vivo Windows), 12a.4 IPv6 opt-in (verificación empírica Windows real). Detalle de decisiones: ver `session_log.md` / `lessons_learned.md` (Reglas 12a.1-12a.4.3). 596 unit + 17 integration, ruff+black+vulture limpio.
- ✅ **Fase 12b** — Comparativa, reportes y automatización — **COMPLETADA**. 12b.1 Export Markdown completada (renderer funcion pura sobre `DiagnosticRun` + botón "Export Markdown" en UI top bar + filedialog + logging eventos export.start/finish/error). 12b.2 Notificaciones de escritorio (plyer) completada: `notifications/` paquete (PlyerDesktopNotifier adapter con import deferido + build_run_notification formatter pura), VO `DesktopNotification`, Protocol `DesktopNotifier` + fake, wiring via `build_notifier()`, integración en `_apply_run` con filtrado `notify_only_on_issues`, logging eventos `notification.start`/`finish`/`error`/`skip`. 12b.3 Reportes semanales/mensuales automáticos completada: `reports/` paquete (compose_period_report función pura + ReportsScheduler con threading.Timer), VO `ReportConfig`, Protocol `RunHistoryReader` + `SqliteRunHistoryReader` (lectura segregada del repo de escritura, bulk reconstruction, half-open range), wiring via `build_report_pipeline()`, integración opcional en MainWindow con `close()` hook para detener el scheduler. 12b.4 Comparación con/sin Cloudflare WARP completada: `warp_controller/` Protocol + `RealWarpController` (warp-cli subprocess, import diferido Regla 12b.2.1) + `FakeWarpController`. `WarpComparisonUseCase` orquesta 2 runs (WARP off → WARP on → restore estado original), computa deltas por provider y veredicto agregado. Config `WarpComparison`, wiring condicional, UI: botón + pestaña WARP Compare. 741 unit + 17 integration, ruff+black+vulture limpio. Detalle en `session_log.md` (Reglas 12b.3.1-12b.3.2, 12b.4.1).

---

## Próximas Fases (pendientes en orden estricto)

- [x] **Fase 12** — Features avanzadas post-v1 — **COMPLETADA Y CERRADA** (12a + 12b validadas in-vivo sesión 4)
  - ✅ **12a.1** TimedRotatingFileHandler (rotación a medianoche + retención)
  - ✅ **12a.2** DNS timing (medición de resolución DNS como métrica independiente)
  - ✅ **12a.3** Wi-Fi/Ethernet (detección de interfaz de red activa)
  - ✅ **12a.4** IPv6 (opt-in: modelos + protocols + fakes + flags en runners + schema migration v3 + persistence + duplicación specs v6 en orquestador + composition_root wiring + tests + verificación empírica Windows real)
    - [x] **12b** Comparativa, reportes y automatización — **CERRADA** (validación in-vivo sesión 4)
      - ✅ **12b.1** Export Markdown (`export/markdown_renderer.py` + botón UI)
      - ✅ **12b.2** Notificaciones de escritorio (plyer)
      - ✅ **12b.3** Reportes semanales/mensuales automáticos (reusa 12b.1)
      - ✅ **12b.4** Comparación con/sin Cloudflare WARP (`warp-cli` subprocess) — **validación in-vivo aprobada 2026-07-30 (sesión 4)**: restore modo+protocolo fiel, columna FAILED funcional, race condition resuelta. Ver `session_log.md` (sesión 4) y Reglas 12b.4.3-4.5.
      - ✅ **12b.5** Speed test bajo demanda (`ookla-speedtest` subprocess) — COMPLETADA. Modelos + Protocol + Fake + Real adapter + UseCase + Controller + Section + config + wiring + UI + 48 tests. 843 unit + 17 integration, ruff+black+vulture limpios.

- [x] **Fase 13** — Extensibilidad multi-juego (`GameDiagnosticsModule` Protocol) — **COMPLETADA**. Protocol + VO `GameEndpoint` (host+provider+family). `LeagueOfLegendsModule` (adapter sobre lógica Riot, reusa `ConnectionInspector`) + `ValorantModule` (provider `valorant_public`, process `VALORANT-Win64-Shipping.exe`). `RunFullDiagnostics` kwarg `game_module` opcional (backwards-compat: None = path Riot hardcodeado). Config `game_detection.active_game`. Builder `build_game_module`. DoD validado (3 tests estáticos blindan que `analysis/`/`recommendations/`/`database/` no mencionan "valorant"). 53 tests nuevos. 896 unit + 17 integration, ruff+black+vulture limpio.

---

## Próximas Fases (pendientes en orden estricto)

- [ ] **Fase 14** — Precisión de medición para LoL: detección de IP real del server de partida vía lockfile+LCU
  - [x] **14.0a** Protocols + VOs + Fakes — **COMPLETADA** (2026-07-30). `models/gameflow_session.py` (VO `GameflowSession`), `models/lockfile_data.py` (VO `LockfileData` + classmethod `parse`), `domain/ports/lockfile_reader.py` (Protocol), `domain/ports/lcu_client.py` (Protocol), + 2 Fakes. `ActiveGameServerInfo` extendido con `precision_tier` + `region_tag` (backwards-compat). 50 tests nuevos → 1000 unit + 17 integration. ruff+black+vulture limpio. Investigación previa + verificación DNS empírica documentada en `lessons_learned.md` Regla 14.0a.1 (DNS regional: solo NA1/EUW1 Riot-direct, resto CF-anycast/NXDOMAIN → tier `regional_edge` pausado al futuro 14.0b). Decisión alcance: solo `exact_ip` (Opción 3) — ver `session_log.md` (14.0a).
  - [x] **14.0b** Adapter real `network/lockfile_discovery.py` — **COMPLETADA** (2026-11-29). `RealLockfileReader` con discovery por paths configurables + procesos (psutil diferido) + defaults `%LOCALAPPDATA%`. Parseo defensivo (LockfileData.parse), degrada con log `lockfile.skip`/`lockfile.found`. Password nunca se loguea. 10 tests unitarios. ruff+black limpio. Próximo: 14.0c.
  - [x] **14.0c** Adapter real `network/lcu_client_http.py` — **COMPLETADA** (2026-11-29). `RealLcuClient` con urllib stdlib, Basic auth `riot:PASSWORD` (password nunca logueado), TLS self-signed acotado a localhost, timeout 2s, límite 1 MiB, parseo JSON defensivo. 12 tests. ruff+black limpio. Próximo: 14.0d.
  - [x] **14.0d** Integración en `LeagueOfLegendsModule.detect_active_server` — **COMPLETADA** (2026-11-29). Cascada exact_ip (lockfile+LCU) con fallback al inspector UDP. 7 tests nuevos de cascada. ruff+black limpio. Próximo: 14.0e.
  - [x] **14.0e** DB schema v4 + config.lcu + wiring — **COMPLETADA** (2026-11-29). Schema v4 con precision_tier/region_tag + migración idempotente. Config Lcu (enabled, lockfile_paths, process_names, timeout_seconds). composition_root construye adapters si lcu.enabled y juego LoL. 1016 tests verdes. Próximo: 14.0f.
  - [x] **14.0f** Integración en `RunFullDiagnostics` — **COMPLETADA** (2026-11-29). active_game_server probe registra precision_tier/region_tag en logs; persistence ya guarda tier/region (14.0e). Provider sigue siendo `riot_game_server` (no rompe baselines). ruff+black limpio. Tests verdes.
  - [x] **14.0g** Documentación — **COMPLETADA** (2026-11-29). Roadmap y IMPLEMENTATION_PLAN actualizados con Fase 14/15/16; lessons en session_log. (TECHNICAL_SPEC §2.2 v2 queda como follow-up opcional.)
  - [x] **14.0h** Validación in-vivo — **COMPLETADA** (2026-11-29). Practice Tool: LCU devolvió `serverIp=192.207.0.8`, tier `exact_ip`, `game_server_detected=true`. `region_tag=null` (map.platformId no presente en esta build; no bloqueante). Diagnóstico midió el server real. Fase 14 cerrada.
  - [ ] **14.0h** Validación in-vivo (no bloqueante para cerrar 14.0): LoL corriendo con partida activa → confirmar `gameClient.serverIp` aparece y el tier `exact_ip` despacha un ping correcto. Pregunta 4 del plan (TCP SYN a 443 sobre game server UDP) revisitada con evidencia empírica aquí.

- [x] **Fase 15** — Live Match Monitor (monitoreo en vivo durante la partida, alcance Básico) — **COMPLETADA** (2026-11-30).
  - [x] **15.1** Detección de inicio/fin de partida vía LCU gameflow (polling configurable) — COMPLETADA. `LiveMatchMonitor._run` state machine.
  - [x] **15.2** Ping continuo al game server real durante la partida (intervalo configurable, ventana rolling) — COMPLETADA.
  - [x] **15.3** Detección de picos + alertas (toast plyer + sonido winsound + log estructurado + cooldown) — COMPLETADA.
  - [x] **15.4** Persistencia del resumen de sesión (DB `live_match_sessions` schema v5 + JSONL de alta resolución opcional) — COMPLETADA.
  - [x] **15.5** UI: indicador "Partida en curso" + botón iniciar/detener manual + cableado automático tras Run Diagnostics — COMPLETADA.
  - [x] **15.5.1** Detección de desconexión (estado `disconnected`, alerta, recuperación) — COMPLETADA.

- [x] **Fase A+B+C (2026-11-30)** — fix `SIN CONECTIVIDAD` falso (live: `stats is None`≠disconnected; `FILTERED`; `session is None`; `Reconnect`; sonda `ConnectivityProbe`; histéresis) + `responsible=riot` falso (`_rule4` + `_is_unmeasured`, `TIMEOUT stats=None` no-medible no→riot; `_rule5` intacto). +6 tests regresión. 1035 unit + 17 integration.
- [x] **Opción B — RTT real in-game (2026-11-30)** — el cliente de LoL escribe su RTT en `Logs/GameLogs/<sesión>/*_netlog.txt` y `*_netstats.csv`. Nuevo VO `GameLatencySample`, puerto `GameLatencySource`, adapter `LolGameLogLatencySource` (selectivo por peer IP, tail incremental, frescura por mtime, read-only), wiring opcional en `LiveMatchMonitor` (sin ICMP cuando hay logs; picos por `Latency Max in Window`; `rtt_ms=None` si no hay ventana fresca) y UI `XX ms in-game`. Verificado en partida real 74–80 ms. **No contamina baselines** (no crea provider). +14 tests. 1049 unit + 17 integration.
- [x] **Fase 16.1 + Fase A (2026-12-03)** — Assessment en vivo sin falsos positivos + pantalla "Cómo salió la partida". `models/live_assessment.py` VO `LiveAssessment` frozen (`sin_datos|insuficiente|estable|riesgo|no_ranked`, no score, `None`→`--`, validación exhaustiva) + `LiveAssessmentSnapshot`; `application/live_assessment.py` `LiveAssessmentConfig` + `assess_live_match` + `collect_live_samples`. Separado de `Recommendation`: no `_rule5`, no `HistoricalBaseline`, no `evaluate_recommendation`, `compute_network_score` intacto. Misma base (baseline = `LiveMatchSession`, RTT-cliente vs RTT-cliente, ≥3 sesiones, 1.5x/2x), sostenido (ratios, no máx puntual; pico aislado→riesgo no no_ranked), confianza (≥4/≥8 + cobertura). `connectivity_ok=False` único sin datos que `no_ranked`; `None` no penaliza. `LiveMatchMonitor.assess_match` (buffer único, `deque` 1 h, clear por partida, no segunda lectura de la fuente, repo roto EP §1.2, progreso). Ventana **abierta** + últimos 120 s + `max_duration_seconds`. kwargs default None; no provider nuevo; no schema change; EP §1.2/§1.4; models sin infra; VOs frozen; Vulture limpio. UI pestaña **Partida** `LiveResultSection`, botón "Evaluar partida", veredicto efectivo peor, razones, threading `root.after`, progreso en vivo, `unknown`→ninguno; no persistencia. + tests. 1109 unit + 17 integration. Sin commits.
- [ ] **Mejoras de Run Diagnostics (plan 2026-12-09)** — detalle en `docs/IMPLEMENTATION_PLAN.md` §“Mejoras de Run Diagnostics”.
  - [x] **R1** Providers Riot separados `riot_international`/`riot_cdn_local` + helper `unknown` compartido + baseline legacy en lectura — **IMPLEMENTADO Y CERRADO (2026-12-09)**. Rename limpio en config/targets/specs/motor; Reglas 4/5 y traceroute por provider/familia (sin sustitución por CDN); alias legacy genérico en baseline y visualización (la aplicación aporta provider+hosts); consumidores actualizados (detector anti-telemetría por unión, Valorant por unión, DNS, charts). DoD: grep `riot_public` en `src/` solo alias legacy intencional; whitelist Vulture revisada sin cambios; **1125 unit + 17 integration**, ruff+black+vulture limpios, flujo real OK. Scripts auxiliares corregidos. Commits al cierre. Ver `session_log.md`.
  - [x] **R2** Correlación histórica `DiagnosticRun`→`LiveMatchSession` (report-only, sin predicción) — **IMPLEMENTADO Y CERRADO (2026-12-09)**. Pareo por último `finished_at` en ventana configurable (`config.live_match.pre_match_correlation_window_minutes`, default 15; límite de sesiones 50), lectura con margen por filtro `started_at` del reader y filtro exacto en el cálculo; internacional `riot_international` (IPv4 preferido, legacy `riot_public`→None); Pearson descriptivo con guardas n≥3/varianza (`None`→`--`), grupos por veredicto/franja horaria/hop culpable; pestaña UI "Correlación" on-demand (worker). Sin veredicto/predicción nueva ni schema. **1150 unit + 17 integration**, ruff+black+vulture limpios (whitelist sin cambios), flujo real con DB temporal OK. Commits + push al cierre. Ver `session_log.md` (Reglas R2.1/R2.2).
  - [x] **R3** Baseline por franja horaria (report-only, sin uso en score/motor) — **IMPLEMENTADO Y CERRADO (2026-12-09)**. Ventana pico configurable `config.thresholds.baseline_peak_start/end` (default 19:00–22:30, `[start, end)`, cruza medianoche), mínimos `baseline_time_slot_min_samples` (10) y `baseline_time_slot_min_days` (5, días distintos) con fallback al global (`--` + fuente `global (fallback)`, n/días reales visibles); `compute_time_slot_baseline` con alias legacy R1 y solo `SUCCESS`; global y franja anclados a `started_at`. Bloque "Baseline por franja" en Historical Comparison (todos los providers) vía `last_time_slot_baselines`. **1173 unit + 17 integration**, ruff+black+vulture limpios (whitelist sin cambios), flujo real e2e con DB sembrada OK. Commits + push al cierre. Ver `session_log.md` (Regla R3.1).
  - [x] **R4** Burst probe + p95/max solo para internacional (prototipo opt-in) — **IMPLEMENTADO Y CERRADO (2026-12-09)**. `config.probes.burst_enabled=False`/`burst_count=30`: el probe `riot_international` IPv4 efectivo reemplaza su count en el pool paralelo (sin probe extra ni provider nuevo; limitación Windows ~1 s entre pings ⇒ ~30 s, por eso opt-in). `LatencyStats.rtt_ms` (`compare=False`, validado contra agregados; la DB persiste solo agregados, sin cambio de schema) plomado por `RealPingRunner`; `analysis/burst.compute_burst_stats` p95 nearest-rank solo con RTTs plomados y n≥10 (ausente ≠ 0); `compute_burst_percentile_baseline` solo desde corridas burst SUCCESS IPv4 (`samples >= burst_count//2`), alias legacy R1, utilizable con n≥3 corridas. Bloque "Burst internacional" en Historical Comparison vía `last_burst_*`; sin tocar score/motor/veredicto. **1188 unit + 17 integration**, ruff+black+vulture limpios (whitelist sin cambios), validación in-vivo OK (4 corridas reales; el usuario deja el burst activo en su config local). Commits + push al cierre. Ver `session_log.md` (Regla R4.1).
  - [x] **R5** Bufferbloat bajo carga controlada (experimental, opt-in separado) — **IMPLEMENTADO Y CERRADO (2026-12-09)**. Caso de uso separado del run normal (`BufferbloatUseCase`): reposo → carga → recuperación, ping a gateway y a `riot_international` IPv4 efectivo (R1.2, nunca CDN) paralelizados por fase; la carga es ookla concurrente vía puerto nuevo `LoadGenerator`/`OoklaLoadGenerator` (thread + `finish()` con join; throughput reportado como evidencia de saturación real, sin el falso negativo de una tasa fija baja). La fase bajo carga se muestrea en batches hasta el fin real de la carga y se mergea (`merge_phase_probes`) — corrección del bug in-vivo de la 1ª corrida (ventana fija de 10 s no cubría ookla ~30 s y contaminaba la recuperación, Regla R5.1). Grado provisorio por delta avg carga−reposo (config `[bufferbloat]`, default moderado ≥10 / alto ≥30 ms; `sin_datos` si la carga falla o falta ookla), pestaña "Bufferbloat" on-demand (`enabled=false` default). Sin persistencia, sin schema, sin tocar score/motor/veredicto. **1230 unit + 17 integration**, ruff+black+vulture limpios, validación in-vivo OK (2ª corrida: ALTO, intl +130.2 ms avg / +496 p95 bajo carga 489/58 Mbps, gateway delta 0.0 → buffer aguas arriba modem/ISP; ver observations). Commits + push al cierre. Ver `session_log.md` (Regla R5.1).
- [x] **Rediseño UI/export (2026-12-11)** — **IMPLEMENTADO Y CERRADO**. Fusión Current Status/Recommendations (una sola pestaña de veredicto con headline, anomalías de probes y hop culpable; `format_anomalies_text` eliminada por muerta) + Export Markdown privacidad-first compartible sin GND: resumen ejecutivo sin duplicar en Veredicto, desglose de score (`NetworkScoreBreakdown` + `compute_network_score_breakdown`, cache `last_score_breakdown`), histórico/franja/burst desde caches `last_*`, rutas sin IP/hostname, DNS/interfaz agregados sin SSID ni direcciones, game server sin dirección, glosario y alcance explícito de una corrida. Fixes por feedback de un `.md` real (4/4): fallback proxy `riot_international` del componente Riot en pre-partida (espeja Regla 5, fuente en `detail`, spec §4.2), `—` en vez de `0.0 ms` sin muestras, signo `:+.1f` en deltas, dedup Resumen/Veredicto. **1241 unit + 17 integration**, ruff+black+vulture limpios. Pendiente menor: re-export real post-fixes validado por el usuario/amigo.
- [ ] **Fase 16** — (Futuro) Correlación con recursos locales, overlay always-on-top, predicción pre-partida. Tecnologías opcionales: `pynvml`, `pywin32`, `icmplib`. Opción B (RTT in-game) **ya resuelta vía logs del cliente**; la vía Npcap/ENet queda como fallback teórico sin ventaja práctica.

---

## Pendientes Críticos Detectados

- [x] **Python 3.12 vs 3.13** — Ya resuelto y fijado en `pyproject.toml` (`requires-python = ">=3.12"`, `target-version = "py312"`). Ver tech_stack.md.
- [x] **Wiring DI (Composition Root)** — Resuelto Fase 2+, ver `composition_root.py`.
- [x] **Configuración Pydantic Settings** — Resuelto Fase 0 (+ fix `config.toml` post-Fase 13 sesión 1 con `TomlConfigSettingsSource`), ver `config/`.
- [ ] **Lockfile League of Legends** — Lectura para LCU API (TECHNICAL_SPEC.md §2.2 nota) — postergado a Fase 14+; no hubo hook real de LCU en Fase 13 (sólo se reusa `ConnectionInspector` existente, no se accede al live client).
- [x] **Retención/limpieza de logs JSONL** (Fase 11 → 12a.1) — Resuelto con `TimedRotatingFileHandler(when='midnight', backupCount=retention_days)`. Rotación a medianoche + retención automática de 30 días.