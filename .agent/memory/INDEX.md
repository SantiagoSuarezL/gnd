# INDEX — .agent/memory/

> Este archivo se lee SIEMPRE, primero y completo (es chico a propósito).
> Los demás archivos activos se leen completos salvo que este índice diga
> lo contrario. Los archivos `*_archive.md` NUNCA se leen completos — se
> consultan con grep/búsqueda de palabra clave solo si la tarea actual
> toca esa fase vieja.

> **AVISO PERMANENTE — leído antes de cualquier edición de memoria:**
> Editar archivos bajo `.agent/memory/` **SÓLO con el tool `edit`
> (puntual) o `write` (completo)**. NUNCA `Add-Content`/`Set-Content`/
> `Out-File` de PowerShell — corrompen UTF-8 y destruyen contenido
> (incidente 2026-07-30 sesión 2: pérdida irreversible de ~600 líneas
> del session_log_archive). Detalle en `PROTOCOLO_SALIDA.md`.

## Estado del proyecto

**Fase actual:** Fases 0-15 COMPLETADAS + rediseño UI/UX dark mode + Fase A+B+C + **Fase 16 / Opción B (RTT real in-game) + Fase 16.1 + Fase A "Partida" (assessment en vivo sin falsos positivos, ventana abierta, progreso)** + **Mejoras de Run Diagnostics R1 IMPLEMENTADO Y CERRADO** (2026-12-09: providers `riot_international`/`riot_cdn_local` en código, baseline/visualización legacy en lectura sin migración, helper `unknown` compartido; R4-R5 planificadas sin implementar) + **R2 IMPLEMENTADO Y CERRADO** (2026-12-09: correlación histórica pre-partida vs partida real report-only, pareo por `finished_at` en ventana configurable de 15 min, Pearson descriptivo con guardas n≥3, pestaña "Correlación"; sin veredicto/predicción ni cambio de schema) + **R3 IMPLEMENTADO Y CERRADO** (2026-12-09: baseline por franja horaria report-only en Historical Comparison, ventana pico configurable 19:00–22:30 `[start, end)`, mínimos n≥10/días≥5 con fallback al global, mismo instante de referencia `started_at` para global y franja; sin tocar score/motor ni cambio de schema) + **R4 IMPLEMENTADO Y CERRADO** (2026-12-09: burst probe opt-in que reemplaza el count del `riot_international` IPv4 efectivo, p95/max nearest-rank en memoria vía `LatencyStats.rtt_ms` compare=False sin cambio de schema, baseline de percentiles solo desde corridas burst con n≥3, bloque "Burst internacional" report-only en Historical Comparison; validado in-vivo con la app real, 4 corridas del usuario). Commits de la fase al cierre de esa sesión. + **R5 IMPLEMENTADO Y CERRADO** (2026-12-09: puerto `LoadGenerator` + `OoklaLoadGenerator` concurrente, muestreo bajo carga en batches hasta el fin real de la carga con merge de RTTs, grado experimental provisorio por delta avg carga−reposo, pestaña "Bufferbloat" report-only sin persistencia ni schema; validado in-vivo — 1ª corrida destapó bug de ventana de medición corregido, 2ª corrida ALTO +130 ms aguas arriba con gateway plano). + fix lockfile LCU (Riot Client vs LeagueClient) 2026-11-30. + **Rediseño UI/export (2026-12-11):** Current Status fusiona Recommendations; Export Markdown privacidad-first (sin IPs/SSID/hostnames) con resumen ejecutivo, desglose de score auditable, histórico/franja/burst opcionales y fallback proxy `riot_international` del componente Riot en pre-partida — feedback de un `.md` real compartido corregido 4/4 (fallback, `—` vs `0.0 ms`, signo en deltas, dedup Resumen/Veredicto). + **Rediseño UI Bufferbloat (2026-12-11, 2ª sesión):** panel resumen (grado coloreado con descriptor + carga lograda ookla), una tabla por destino con Δ vs reposo y fila de carga resaltada, bloque "Lectura" sin duplicar la carga; formatter textual eliminado por muerto (Regla 9.5); sin cambios de lógica/schema ni Fase 16.
**Próxima fase:** **Fase 16** (correlación con recursos locales, overlay always-on-top, predicción pre-partida). Opción B **ya resuelta** vía logs del cliente (`GameLatencySource`); vía Npcap/ENet = fallback teórico sin ventaja. Assessment en vivo (Fase 16.1) no persiste el veredicto y no cambia schema. El código ya usa `riot_international`/`riot_cdn_local`; `riot_public` solo queda como alias legacy de lectura (baseline/visualización). El usuario deja `burst_enabled=true` y `[bufferbloat] enabled=true` en su `config.toml` local (ignorado por git).
**Suite:** 1243 unit + 17 integration, ruff+black+vulture limpio (1 flake tkinter 12b.4.2 conocido, pasa aislado).

## Qué leer y cuándo

| Archivo | Se lee | Contiene |
|---|---|---|
| `INDEX.md` (este) | Siempre, primero | Estado + mapa de dónde está cada cosa |
| `session_log.md` | Siempre | Última sesión en detalle + historial comprimido (1 línea/sesión) |
| `lessons_learned.md` | Siempre | Reglas de Oro de Fases 12b.2-12b.3 + índice de lo archivado |
| `tech_stack.md` | Siempre | Stack, arquitectura, 45 Protocolos Críticos (cortos, con referencia) |
| `roadmap.md` | Siempre | Estado de fases + pendientes críticos |
| `observations.md` | Siempre (es chico) | Observaciones de red en curso, no resueltas |
| `session_log_archive.md` | Solo bajo demanda | Detalle de sesiones archivadas; **parcialmente reconstruido** post-incidente 2026-07-30 sesión 2 (~600 líneas perdidas de Fase 2-12b.5, ver aviso al final del propio archivo). Contiene sesión Post-Fase 13 sesión 1 íntegra + Fase 14.0a íntegra. |
| `lessons_learned_archive.md` | Solo bajo demanda | Reglas de Oro completas Fases 1-9 + 12a + 12b.1 |
| `observations_archive.md` | Solo bajo demanda | Observaciones ya resueltas (ej. incidente Vulture) |

**Regla para vos (agente):** si la tarea de hoy es sobre Fase 12b.2-12b.3, con los 6 archivos "Siempre" alcanza. Solo abrí un `*_archive.md` si la tarea toca directamente un módulo de una fase vieja (ej. "tocar el parser de tracert" → grep `lessons_learned_archive.md` por "tracert" o "7.1/7.2").

## Documentación externa del proyecto (docs/, README.md)

Estos son specs, no logs — cambian poco entre sesiones. **No los releas enteros cada vez.**
Ver PROTOCOLO_INICIO.md para el criterio de cuándo sí ameritan lectura completa.
