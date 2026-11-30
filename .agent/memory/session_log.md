# Session Log — Game Network Diagnostics (GND)

> MEMORIA ACTIVA. Se lee completa al inicio de sesión.
> REGLA DE ROTACIÓN (obligatoria, no opcional): al cerrar CADA sesión nueva,
> la sesión que hoy está en "ÚLTIMA SESIÓN" se comprime a 1-3 líneas y pasa a
> "HISTORIAL RELEVANTE"; el detalle completo se mueve a `session_log_archive.md`.
> Nunca debe haber más de 1 sesión en detalle completo en este archivo.

---

## ÚLTIMA SESIÓN (detalle completo)

### Fase 15.4 + 15.5 + mejora 15.5.1 (detección de desconexión) (2026-11-30)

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

## HISTORIAL RELEVANTE (comprimido, detalle completo en session_log_archive.md)

- **Fase 14 (14.0b-g) + Fase 15 (15.1-15.3) + fixes producción (2026-11-29/30):** adapters lockfile/LCU, cascada exact_ip, schema v4, config lcu, LiveMatchMonitor (auto-detect, ping continuo, picos, alertas), fixes encoding/hops vacíos. 1019 unit + 17 integration. Detalle en archive (añadido en esta rotación).
- **Post-Fase 14.0a (empaquetado Windows, 2026-08-02):** launcher VBS + acceso directo + CREATE_NO_WINDOW en 5 adapters. 1007 unit + 17 integration. 4 commits locales sin pushear. Detalle en archive.
- **Fase 14.0a** — Protocols + VOs + Fakes para detección de IP real LoL vía lockfile+LCU. Decisión Opción 3: solo tier `exact_ip`. 50 tests. 1000 tests.
- **Post-Fase 13 (sesión 4)** — Validación in-vivo WARP Comparison aprobada. Fase 12b cerrada en producción. Fase 13 aprobada por tests.
- **Post-Fase 13 (sesión 1)** — Habilitación real Speed Test + fixes producción (config.toml, badge IMPROVED, wiring). 24 tests. 920 tests.
- **Fase 2** — Capa de red real: PingRunner + fallback TCP SYN. 95 tests. Aprobada.
- **Fase 3** — Base de datos y persistencia. Aprobada.
- **Fase 4** — Análisis histórico y Network Score. Aprobada.
- **Fase 5** — Motor de recomendación: 7 reglas + 2 constraints. 60 tests. Aprobada.
- **Fase 6** — Detección de servidor de partida activo (Riot). Aprobada (alcance v1 ajustado).
- **Fase 7** — Traceroute y hop culpable. 66 tests. Aprobada.
- **Fase 8** — Monitoreo continuo (WinMTR). 90 tests. 426 total. Aprobada.
- **Fase 9** — UI (5 secciones). 463 unit + 17 integration. Aprobada.
- **Fase 10** — Visualización (5 gráficos). 497 unit. Aprobada.
- **Fase 11** — Logging estructurado JSON. 520 unit. Aprobada.
- **Fase 12a** — Métricas locales + rotación/retención. 596 unit. Aprobada.
- **Fase 12b.1-12b.5** — Export MD, notificaciones, reportes, WARP compare, speed test. 843 unit. Aprobada.
- **Fase 13** — Extensibilidad multi-juego. 896 unit. Aprobada.