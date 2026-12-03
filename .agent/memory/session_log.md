# Session Log — Game Network Diagnostics (GND)

> MEMORIA ACTIVA. Se lee completa al inicio de sesión.
> REGLA DE ROTACIÓN (obligatoria, no opcional): al cerrar CADA sesión nueva,
> la sesión que hoy está en "ÚLTIMA SESIÓN" se comprime a 1-3 líneas y pasa a
> "HISTORIAL RELEVANTE"; el detalle completo se mueve a `session_log_archive.md`.
> Nunca debe haber más de 1 sesión en detalle completo en este archivo.

---

## ÚLTIMA SESIÓN (detalle completo)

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

## HISTORIAL RELEVANTE (comprimido, detalle completo en session_log_archive.md)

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
