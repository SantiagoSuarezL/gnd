# Session Log — Game Network Diagnostics (GND)

> MEMORIA ACTIVA. Se lee completa al inicio de sesión.
> REGLA DE ROTACIÓN (obligatoria, no opcional): al cerrar CADA sesión nueva,
> la sesión que hoy está en "ÚLTIMA SESIÓN" se comprime a 1-3 líneas y pasa a
> "HISTORIAL RELEVANTE"; el detalle completo se mueve a `session_log_archive.md`.
> Nunca debe haber más de 1 sesión en detalle completo en este archivo.

---

## ÚLTIMA SESIÓN (detalle completo)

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

## HISTORIAL RELEVANTE (comprimido, detalle completo en session_log_archive.md)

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
