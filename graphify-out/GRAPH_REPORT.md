# Graph Report - gnd  (2026-12-03)

## Corpus Check
- 250 files · ~191,006 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 3 file(s) not represented in the graph (top: (none) 2, .vbs 1)

## Summary
- 3988 nodes · 10865 edges · 186 communities (121 shown, 65 thin omitted)
- Extraction: 79% EXTRACTED · 21% INFERRED · 0% AMBIGUOUS · INFERRED: 2291 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c643e9ad`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- MonitoringSession
- LiveClientApi
- _build_use_case
- ProbeResult
- test_visualization_queries.py
- RunFullDiagnostics
- MonitoringSample
- test_recommendation_engine.py
- TracerouteResult
- SqliteMonitoringRepository
- ParsedPing
- ._build_layout
- test_sqlite_diagnostics_repository.py
- monitoring/route_monitor.py
- RealPingRunner
- _FakeProc
- config/__init__.py
- detect_culprit_hop
- RealTracerouteRunner
- main
- DiagnosticRun
- load_tracert_fixture
- fakes/__init__.py
- network/__init__.py
- SqliteSeriesDataSource
- Protocol
- composition_root.py
- test_visualization_charts.py
- ChartsSection
- visualization/__init__.py
- MainWindow
- ChartDataSet
- RealWarpController
- _probe
- Network Protocols (Ping, Traceroute, ActiveGameServerDetector)
- JsonFormatter
- load_fixture
- evaluate_recommendation
- test_active_game_server_detector.py
- tracert_parser.py
- pytest
- sqlite_run_history_reader.py
- test_analysis.py
- ActiveGameServerDetector
- WarpComparisonUseCase
- test_diagnostic_run.py
- _good_hop_stats
- format_anomalies_text
- engine.py
- test_real_traceroute_runner.py
- WarpComparisonResult
- verify_phase10_charts.py
- render_run_to_markdown
- FakeWarpController
- HistoricalBaseline
- LeagueOfLegendsModule
- Windows Tracert Success
- HopStats
- _runner_with_exception
- SpeedTestComparisonUseCase
- test_integration_ping.py
- socket
- verify_phase8_windows.py
- .execute
- demo_fallback_evidence.py
- test_network_interface.py
- RealLcuClient
- assess_live_match
- format_live_assessment
- ProcessRunner
- 3-Layer Riot Connectivity Model
- real_traceroute_runner.py
- _looks_like_ipv4
- ProcessRunner
- DiagnosticsController
- main_window.py
- Windows Ping Success
- Error Handling Matrix
- GameLatencySample
- Module Responsibilities
- Technology Decisions
- Out of Scope (v1)
- Success Metrics
- Configuration (Targets, Thresholds, etc.)
- gnd
- Target Python 3.12+
- Target Windows 11
- LolGameLogLatencySource
- Linux Ping All Timeout Fixture
- Linux Ping General Failure Fixture
- Linux Ping Host Unreachable Fixture
- Linux Ping Partial Loss Fixture
- Windows Ping All Timeout Fixture
- test_report_composer.py
- LiveMatchMonitor
- time
- test_report_scheduler.py
- test_run_history_reader.py
- RealLockfileReader
- ReportsScheduler
- _build_use_case
- LockfileData
- PlyerDesktopNotifier
- build_run_notification
- DnsResolution
- GameDiagnosticsModule
- GameEndpoint
- test_live_match_monitor.py
- SpeedTestComparisonResult
- TestDoDValorantNoTocaAnalysisDatabaseRecommendations
- FakeSpeedTestController
- WarpController
- GameflowSession
- SpeedTestResult
- NetworkInterfaceSnapshot
- DesktopNotification
- Próximas Fases (pendientes en orden estricto)
- test_warp_comparison_use_case.py
- .load
- ValorantModule
- WarpStatus
- markdown_renderer.py
- ActiveGameServerInfo
- get_settings
- build_game_module
- FakeLockfileReader
- test_main_window_reports.py
- SpeedTestDelta
- Stack Actual (Fase 0-11 completadas)
- _build_use_case
- LiveMatchSession
- TestNotificacionOnApplyRun
- live_client_api.py
- PerfClock
- _parse_netsh_output
- compose_period_report
- test_fake_diagnostics_repository.py
- .test_returns_iface_name_when_psutil_matches
- RealSpeedTestController
- DnsOutcome
- .__init__
- .__init__
- SpeedTestComparisonController
- test_main_window_smoke.py
- .test_enabled_but_no_inspector_injected_skips_with_log
- test_config_toml_loading.py
- TestRunWithGameModule
- Lessons Learned — Game Network Diagnostics (GND)
- TestProtocolCompliance
- Session Log — ARCHIVO
- verify_phase12a4_ipv6.py
- FakeConnectivityProbe
- .has_any_ipv6_target
- run_formatter.py
- _build_report_path
- INDEX — .agent/memory/
- En curso
- _looks_like_ip_literal
- Próximas Fases (pendientes en orden estricto)
- _constraint6_packet_loss
- _constraint7_jitter
- _ConnectionError
- _InspectorStub
- Observaciones — ARCHIVO (resueltas)
- PROTOCOLO DE INICIO (pegar al arrancar una sesión nueva)
- PROTOCOLO DE SALIDA (al cerrar una sesión con trabajo hecho)
- GndSettings
- _DefaultReportWriter
- .test_targets_ipv6_defaults_none
- TestFormatProbeAnomaliesExporter
- .claude/CLAUDE.md
- skills/CLAUDE.md
- _looks_like_ipv6

## God Nodes (most connected - your core abstractions)
1. `DiagnosticRun` - 110 edges
2. `ProbeResult` - 110 edges
3. `MainWindow` - 107 edges
4. `RunFullDiagnostics` - 90 edges
5. `ProbeOutcomeKind` - 88 edges
6. `ActiveGameServerInfo` - 76 edges
7. `FakeWarpController` - 71 edges
8. `LiveMatchMonitor` - 69 edges
9. `DiagnosticTargets` - 69 edges
10. `HistoricalBaseline` - 65 edges

## Surprising Connections (you probably didn't know these)
- `Pendientes Críticos Detectados` --references--> `ConnectionInspector`  [INFERRED]
  .agent/memory/roadmap.md → src/gnd/domain/ports/connection_inspector.py
- `Estado del proyecto` --references--> `GameLatencySource`  [INFERRED]
  .agent/memory/INDEX.md → src/gnd/domain/ports/game_latency_source.py
- `Regla de Oro 12b.2.1 [Import diferido de libs de infraestructura: plyer, no solo psutil]` --references--> `PlyerDesktopNotifier`  [INFERRED]
  .agent/memory/lessons_learned.md → src/gnd/notifications/plyer_notifier.py
- `Regla de Oro 12b.2.2 [Filtrado notify_only_on_issues: omitir > toast vacía]` --references--> `build_run_notification()`  [INFERRED]
  .agent/memory/lessons_learned.md → src/gnd/notifications/run_formatter.py
- `Sesión 2026-12-03 — Assessment en vivo sin falsos positivos (Fase 16.1 + Fase A "Partida", ventana abierta, progreso en vivo)` --references--> `compute_network_score()`  [INFERRED]
  .agent/memory/session_log.md → src/gnd/analysis/score.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Riot IP Distinction (Public vs Game Server)** — readme_riot_public_ip, readme_game_server_ip, docs_architecture_three_layer_riot_connectivity, docs_technical_spec_network_protocols [EXTRACTED 1.00]
- **Recommendation Pipeline (Network → Analysis → Verdict)** — docs_technical_spec_network_protocols, docs_technical_spec_analysis, docs_technical_spec_recommendation_engine, docs_prd_user_stories [EXTRACTED 1.00]
- **Test Fixtures for Ping Parsing** — tests_fixtures_ping_outputs_linux_success, tests_fixtures_ping_outputs_linux_all_timeout, tests_fixtures_ping_outputs_windows_general_failure, docs_engineering_principles_testing_strategy [INFERRED 0.75]
- **Ping Failure Scenarios** — tests_fixtures_ping_outputs_windows_host_unreachable, tests_fixtures_ping_outputs_windows_partial_loss [INFERRED 0.85]
- **Traceroute Latency Anomaly Scenarios** — tests_fixtures_tracert_outputs_windows_dod_salto_80ms_sostenido_en, tests_fixtures_tracert_outputs_windows_pico_un_solo_hop_en, tests_fixtures_tracert_outputs_windows_salto_sostenido_en [INFERRED 0.85]
- **Bilingual Traceroute Test Pairs** — tests_fixtures_tracert_outputs_windows_dod_salto_80ms_sostenido_en, tests_fixtures_tracert_outputs_windows_dod_salto_80ms_sostenido_es, tests_fixtures_tracert_outputs_windows_hop_sin_respuesta_en, tests_fixtures_tracert_outputs_windows_hop_sin_respuesta_es [INFERRED 0.95]

## Communities (186 total, 65 thin omitted)

### Community 0 - "MonitoringSession"
Cohesion: 0.10
Nodes (12): _empty_session(), FakeMonitoringRepository, FakeRouteMonitor, MonitoringRepository, RouteMonitor, MonitoringSession, _session(), test_fake_monitoring_repository_implements_protocol() (+4 more)

### Community 1 - "LiveClientApi"
Cohesion: 0.17
Nodes (5): LiveClientApi, _FakeHttpClient, TestFetchActivePlayer, TestHttpClientParams, TestIsGameActive

### Community 2 - "_build_use_case"
Cohesion: 0.17
Nodes (6): _build_use_case(), _params(), _RepoSpy, _targets(), TestRunFullDiagnostics, TestStructuredLoggingEvents

### Community 3 - "ProbeResult"
Cohesion: 0.05
Nodes (26): probe(), _probe(), normalize_internet_health(), normalize_local_stability(), _score_single_probe(), RecommendationEngine, LatencyStats, ProbeOutcomeKind (+18 more)

### Community 4 - "test_visualization_queries.py"
Cohesion: 0.10
Nodes (17): _insert_probe(), _make_source(), _seed_conn(), test_best_hours_to_play_aggregates_by_hour(), test_best_hours_to_play_excludes_hours_below_min_samples(), test_best_hours_to_play_finds_minimum(), test_best_hours_to_play_includes_n_samples_metadata(), test_best_hours_to_play_min_samples_default_is_three() (+9 more)

### Community 5 - "RunFullDiagnostics"
Cohesion: 0.09
Nodes (18): main(), build_use_case_with_db(), main(), DiagnosticParams, DiagnosticTargets, RunFullDiagnostics, build_run_full_diagnostics(), FakeConnectionInspector (+10 more)

### Community 6 - "MonitoringSample"
Cohesion: 0.12
Nodes (8): MonitoringSample, aggregate_hops(), fill_ip_hostname_mode(), TestAggregateHopsMultiHop, TestAggregateHopsMultiSample, TestAggregateHopsSingleHop, TestFillIpHostnameMode, TestMonitoringSample

### Community 7 - "test_recommendation_engine.py"
Cohesion: 0.06
Nodes (25): _filtered(), test_all_verdicts_have_explanation(), test_combo_isp_bad_local_ok(), test_combo_only_cloudflare_bad(), test_combo_only_riot_game_server_bad(), test_combo_only_riot_public_bad(), test_combo_riot_public_and_game_server_both_bad(), test_is_degraded_inverted() (+17 more)

### Community 8 - "TracerouteResult"
Cohesion: 0.08
Nodes (18): _do_one(), TracerouteHop, TracerouteResult, FakeClock, FakeMonotonic, FakeSleeper, _make_sample_tracert(), _patch_monotonic() (+10 more)

### Community 9 - "SqliteMonitoringRepository"
Cohesion: 0.20
Nodes (5): SqliteMonitoringRepository, _make_session(), TestAtomicity, TestMultipleSessionsSameRun, TestRoundTrip

### Community 11 - "._build_layout"
Cohesion: 0.09
Nodes (9): CurrentStatusSection, _fmt_ms(), _fmt_responsible(), _format_probe_anomalies(), HistoricalComparisonSection, NetworkTestsSection, RecommendationsSection, RouteAnalysisSection (+1 more)

### Community 12 - "test_sqlite_diagnostics_repository.py"
Cohesion: 0.11
Nodes (18): _make_probe(), _make_rec(), _make_run(), _make_traceroute(), _repo(), _repo_and_conn(), _RepoView, test_complete_run_persists_all_tables() (+10 more)

### Community 13 - "monitoring/route_monitor.py"
Cohesion: 0.08
Nodes (9): Clock, _DefaultClock, _DefaultSleeper, _record_single_hop(), _record_take(), RouteMonitor, Sleeper, test_monitoring_session_aggregated_stats_match_manual_aggregation() (+1 more)

### Community 14 - "RealPingRunner"
Cohesion: 0.12
Nodes (25): RealPingRunner, _StubProcess, _tcp_netunreach(), _tcp_open(), _tcp_timeout(), test_build_args_linux_formato(), test_build_args_timeout_minimo_1s_linux(), test_build_args_windows_formato() (+17 more)

### Community 15 - "_FakeProc"
Cohesion: 0.21
Nodes (7): _FakeAddr, _FakeConn, _FakeProc, _make_detector(), TestDetectActiveGameServerErrors, TestDetectActiveGameServerHappyPath, TestDetectActiveGameServerNoMatch

### Community 16 - "config/__init__.py"
Cohesion: 0.12
Nodes (13): Database, Dns, GameDetection, Lcu, LiveMatch, Logging, Network, Probes (+5 more)

### Community 17 - "detect_culprit_hop"
Cohesion: 0.13
Nodes (7): detect_culprit_hop(), _hops(), TestDoD, TestHopsNoRespondidos, TestPicoPuntualNoCulpable, TestSosten, TestThresholdConfigurable

### Community 18 - "RealTracerouteRunner"
Cohesion: 0.10
Nodes (3): RealTracerouteRunner, TestIntegrationTraceroute, TestRealTracerouteRunnerEdgeCases

### Community 19 - "main"
Cohesion: 0.15
Nodes (8): banner(), main(), resolve_ipv4(), _ip_in_private_range(), is_public_ipv4(), _looks_like_ipv4(), _raddr_to_ip_port(), TestIsPublicIpv4

### Community 20 - "DiagnosticRun"
Cohesion: 0.06
Nodes (20): Regla de Oro 12b.3.1 [Lectura de runs históricos: nuevo puerto + adapter, NO extender repo de escritura], Estado Actual, Protocolos Críticos (Inamovibles), build_report_pipeline(), _period_string_to_enum(), _resolve_db_path(), _resolve_reports_dir(), SqliteConnectionFactory (+12 more)

### Community 21 - "load_tracert_fixture"
Cohesion: 0.12
Nodes (7): parse(), ParsedTracert, load_tracert_fixture(), TestFixturesLoaded, TestParserEdgeCases, TestParserHeaders, TestParserHops

### Community 22 - "fakes/__init__.py"
Cohesion: 0.06
Nodes (15): _dt_to_str(), _row_to_session(), SqliteLiveMatchSessionRepository, FakeDatabaseConnectionFactory, _make_session(), test_list_recent_ordering_and_limit(), test_nullable_stats(), test_repository_implements_protocol() (+7 more)

### Community 23 - "network/__init__.py"
Cohesion: 0.16
Nodes (11): is_host_alive(), probe(), TcpSynOutcome, TcpSynResult, _FakeSock, test_is_host_alive_cobertura(), test_probe_network_unreachable_cuando_oserror(), test_probe_open_cuando_connect_exito() (+3 more)

### Community 24 - "SqliteSeriesDataSource"
Cohesion: 0.11
Nodes (6): _cutoff(), _parse_ts(), SqliteSeriesDataSource, test_render_latency_over_time_empty_shows_message(), test_render_packet_loss_empty_shows_message(), test_chart_dataset_empty_factory()

### Community 25 - "Protocol"
Cohesion: 0.13
Nodes (8): Addr, Conn, _DefaultRiotPublicHostsProvider, Proc, ProcessEnumerator, ProcIterable, _PsutilEnumerator, RiotPublicHostsProvider

### Community 26 - "composition_root.py"
Cohesion: 0.04
Nodes (4): ConnectionInspector, LcuClient, LockfileReader, _DefaultSleeper

### Community 27 - "test_visualization_charts.py"
Cohesion: 0.10
Nodes (17): _make_dataset(), _make_loss_dataset(), _normalize_color(), _parse_color(), _seed_series(), test_all_renderers_returns_five_entries(), test_packet_loss_chart_ylim_autoescala_con_datos_bajos(), test_packet_loss_chart_ylim_piso_minimo_con_todo_cero() (+9 more)

### Community 29 - "visualization/__init__.py"
Cohesion: 0.13
Nodes (8): all_renderers(), _finalize(), render_best_hours_to_play(), render_cloudflare_vs_google(), render_latency_over_time(), render_packet_loss_over_time(), render_riot_latency_over_time(), _style_dark_axes()

### Community 30 - "MainWindow"
Cohesion: 0.06
Nodes (3): Rediseño UI/UX dark mode (2026-11-30), Sesión Post-Fase 14.0a — Empaquetado Windows: launcher VBS + acceso directo escritorio + CREATE_NO_WINDOW (2026-08-02), MainWindow

### Community 31 - "ChartDataSet"
Cohesion: 0.09
Nodes (11): _default_best_hours(), _default_latency(), _default_packet_loss(), FakeSeriesDataSource, ChartDataSet, SeriesPoint, SeriesDataSource, test_chart_dataset_groups_preserves_order() (+3 more)

### Community 32 - "RealWarpController"
Cohesion: 0.07
Nodes (14): Regla de Oro 12b.4.3 [WARP restore: replicar modo/protocolo o fail-safe, NO restaurar a ciego], main(), RealWarpController, _WarpSettings, _FakeCompleted, _match_mode(), _match_settings_list(), _match_status() (+6 more)

### Community 33 - "_probe"
Cohesion: 0.05
Nodes (29): _rule1_gateway_local(), _full_set(), _probe(), test_combo_everything_perfect(), test_combo_high_jitter(), test_combo_local_bad_isp_ok(), test_constraint8_no_baseline_no_effect(), test_constraint8_with_local_anomaly_responsible_local() (+21 more)

### Community 34 - "Network Protocols (Ping, Traceroute, ActiveGameServerDetector)"
Cohesion: 0.10
Nodes (17): Review Checklist, Definition of Done per Phase, Implementation Phases (0-13), Features (Must-have, Should-have, Nice-to-have), Product Objective, Problem Statement, Target User (Competitive Player), User Stories (+9 more)

### Community 35 - "JsonFormatter"
Cohesion: 0.06
Nodes (10): build_default_handlers(), configure_logging(), _resolve_logs_dir(), RunContextAdapter, _iso_utc(), JsonFormatter, _make_record(), TestConfigureLogging (+2 more)

### Community 36 - "load_fixture"
Cohesion: 0.14
Nodes (13): load_fixture(), test_linux_all_timeout_sin_error_letter(), test_linux_host_unreachable_error_letter_u(), test_linux_net_unreachable_error_letter_g(), test_linux_partial_loss_parsea(), test_linux_success_parsea_rtts_y_stats(), test_parsed_ping_immutable(), test_windows_all_timeout_sin_error_letter() (+5 more)

### Community 37 - "evaluate_recommendation"
Cohesion: 0.06
Nodes (17): main(), evaluate_recommendation(), _worse_verdict(), test_all_healthy_safe_to_play(), test_combo_high_packet_loss(), test_constraint6_downgrades_safe_to_not_recommended(), test_constraint6_on_local_provider(), test_constraint7_downgrades_to_playable() (+9 more)

### Community 38 - "test_active_game_server_detector.py"
Cohesion: 0.19
Nodes (5): AccessDenied, NoSuchProcess, _RaisingEnumerator, TestDetectorImplementaProtocol, ZombieProcess

### Community 39 - "tracert_parser.py"
Cohesion: 0.20
Nodes (4): _extract_ip_hostname(), _parse_hop_line(), ParsedHop, TestParsedTracertInvariants

### Community 40 - "pytest"
Cohesion: 0.10
Nodes (19): test_historical_baseline_valido(), test_period_days_invalido_falla(), test_stddev_cero_con_un_solo_sample_ok(), test_stddev_no_cero_con_un_solo_sample_falla(), test_valores_negativos_falla(), test_avg_mayor_max_falla(), test_jitter_negativo_falla(), test_latencias_negativas_falla() (+11 more)

### Community 41 - "sqlite_run_history_reader.py"
Cohesion: 0.08
Nodes (8): ensure_schema(), _has_column(), _migrate_v2_to_v3(), _migrate_v3_to_v4(), _hop_to_dict(), _parse_dt(), SqliteRunHistoryReader, DatabaseConnectionFactory

### Community 42 - "test_analysis.py"
Cohesion: 0.07
Nodes (27): compute_baseline(), is_anomaly(), normalize_jitter(), normalize_packet_loss(), _conn(), _insert_probe(), _insert_run(), _populate_30day_dataset() (+19 more)

### Community 43 - "ActiveGameServerDetector"
Cohesion: 0.13
Nodes (4): ActiveGameServerDetector, _FakeEnumerator, _FakeRiotPublicProvider, TestAntiTelemetriaExclusion

### Community 44 - "WarpComparisonUseCase"
Cohesion: 0.15
Nodes (11): WarpComparisonParams, WarpComparisonUseCase, _make_params(), _make_run(), _make_targets(), _MockDiagnostics, _probe(), TestWarpComparisonFailedProviders (+3 more)

### Community 45 - "test_diagnostic_run.py"
Cohesion: 0.44
Nodes (7): make_probe(), make_recommendation(), make_traceroute(), test_active_game_server_valido(), test_diagnostic_run_valido(), test_finished_before_started_falla(), test_run_id_vacio_falla()

### Community 46 - "_good_hop_stats"
Cohesion: 0.20
Nodes (4): _good_hop_stats(), _make_traceroute_result(), test_hop_stats_frozen(), TestHopStatsInvariants

### Community 47 - "format_anomalies_text"
Cohesion: 0.16
Nodes (4): format_anomalies_text(), _hs(), TestAggregateHopsEmpty, TestFormatAnomaliesText

### Community 48 - "engine.py"
Cohesion: 0.18
Nodes (10): Fase A+B+C — fix `SIN CONECTIVIDAD` falso (live) + `responsible=riot` falso (2026-11-30), _constraint8_internet_latency_anomalies(), _get_probe(), _is_degraded(), _is_healthy(), _rule2_isp_degraded(), _rule3_cloudflare_degraded(), _rule4_riot_degraded() (+2 more)

### Community 50 - "WarpComparisonResult"
Cohesion: 0.07
Nodes (8): Regla de Oro 12b.4.5 [Providers con medición fallida: excluir del delta, NO contar como 0], WarpComparisonDelta, WarpComparisonResult, WarpComparisonSection, _delta(), TestWarpComparisonDelta, TestWarpComparisonResult, TestWarpComparisonSection

### Community 51 - "verify_phase10_charts.py"
Cohesion: 0.13
Nodes (6): main(), _RowProxyFactory, _seed_db(), main(), _seed_sparse(), _close_figures_after_test()

### Community 52 - "render_run_to_markdown"
Cohesion: 0.09
Nodes (14): render_run_to_markdown(), _probe(), _run(), _stats(), TestMdEscaping, TestRenderDns, TestRenderGameServer, TestRenderInterface (+6 more)

### Community 53 - "FakeWarpController"
Cohesion: 0.09
Nodes (3): FakeWarpController, WarpError, TestFakeWarpController

### Community 54 - "HistoricalBaseline"
Cohesion: 0.09
Nodes (15): normalize_riot_latency(), HistoricalBaseline, TestHistoricalBaseline, _make_probe(), test_normalize_riot_latency_above_threshold(), test_normalize_riot_latency_no_baseline(), test_normalize_riot_latency_within_avg(), test_score_all_good() (+7 more)

### Community 55 - "LeagueOfLegendsModule"
Cohesion: 0.11
Nodes (14): LeagueOfLegendsModule, FakeLcuClient, _FakeGameDetection, _FakeInspector, _FakeSettings, _FakeTargets, _lockfile(), _make_info() (+6 more)

### Community 56 - "Windows Tracert Success"
Cohesion: 0.18
Nodes (11): Windows Tracert All Timeout, Windows Tracert With Hostnames, Windows Tracert Sustained Latency Jump 80ms, Windows Tracert Sustained Latency Jump 80ms Spanish, Windows Tracert Unresponsive Hop, Windows Tracert Unresponsive Hop Spanish, Windows Tracert Single Hop Latency Spike, Windows Tracert Sustained Latency Increase (+3 more)

### Community 57 - "HopStats"
Cohesion: 0.16
Nodes (5): _row_to_hop_stats(), HopStats, _good_session(), TestHopStatsHappy, TestMonitoringSessionInvariants

### Community 59 - "SpeedTestComparisonUseCase"
Cohesion: 0.20
Nodes (10): SpeedTestComparisonParams, SpeedTestComparisonUseCase, _make_params(), _make_run(), _make_targets(), _MockDiagnostics, _probe(), _recommendation() (+2 more)

### Community 60 - "test_integration_ping.py"
Cohesion: 0.24
Nodes (4): test_diagnostico_completo_no_crashea(), test_fallback_tcp_syn_funciona_contra_host_icmp_bloqueado(), test_ping_ip_documentada_inalcanzable_no_crash(), test_ping_real_end_to_end()

### Community 61 - "socket"
Cohesion: 0.18
Nodes (8): _AllTimeoutProcess, Listener, main(), start_listener(), stop_listener(), banner(), main(), probe_tcp()

### Community 62 - "verify_phase8_windows.py"
Cohesion: 0.31
Nodes (5): banner(), main(), print_anomalies(), print_session_summary(), verify_coherence()

### Community 63 - ".execute"
Cohesion: 0.10
Nodes (6): main(), _do_one(), _resolve_gateway_ip(), _params(), _targets(), worker()

### Community 65 - "test_network_interface.py"
Cohesion: 0.14
Nodes (4): InterfaceType, lineiters_no_blank(), parse(), RealNetworkInterfaceInspector

### Community 66 - "RealLcuClient"
Cohesion: 0.13
Nodes (17): HttpClient, RealLcuClient, _UrllibClient, _lockfile(), _StubClient, test_excepcion_red_devuelve_none(), test_json_malformado_devuelve_none(), test_json_no_objeto_devuelve_none() (+9 more)

### Community 67 - "assess_live_match"
Cohesion: 0.12
Nodes (9): assess_live_match(), LiveAssessmentConfig, _sample(), _samples(), _session(), test_live_assessment_es_inmutable(), TestFalsosPositivos, TestModelo (+1 more)

### Community 68 - "format_live_assessment"
Cohesion: 0.10
Nodes (24): _build(), LiveAssessment, _fmt(), _fmt_baseline(), _fmt_recent(), _fmt_time(), _fmt_window(), format_duration() (+16 more)

### Community 70 - "3-Layer Riot Connectivity Model"
Cohesion: 0.50
Nodes (4): 3-Layer Riot Connectivity Model, Risks and Assumptions, Game Server IP (active match), Riot Public IP (auth/patch)

### Community 71 - "real_traceroute_runner.py"
Cohesion: 0.07
Nodes (11): banner(), main(), _DefaultProcessRunner, _DefaultProcessRunner, _looks_like_ipv4(), _looks_like_ipv6(), _sustained_jump(), subprocess_kwargs() (+3 more)

### Community 75 - "main_window.py"
Cohesion: 0.09
Nodes (3): build_speed_test_comparison(), SpeedTestController, apply_dark_theme()

### Community 76 - "Windows Ping Success"
Cohesion: 0.67
Nodes (4): Windows Ping Host Unreachable, Windows Ping Partial Loss, Windows Ping Success, Windows Ping Success Spanish

### Community 77 - "Error Handling Matrix"
Cohesion: 0.67
Nodes (3): DiagnosticOutcome (Success|Filtered|Unreachable|Timeout), Error Handling Matrix, Windows Ping General Failure Fixture

### Community 79 - "GameLatencySample"
Cohesion: 0.07
Nodes (14): Sesión 2026-12-03 — Assessment en vivo sin falsos positivos (Fase 16.1 + Fase A "Partida", ventana abierta, progreso en vivo), collect_live_samples(), _coverage_suffix(), _dedupe(), _live_baseline(), _sample_key(), GameLatencySource, GameLatencySample (+6 more)

### Community 90 - "LolGameLogLatencySource"
Cohesion: 0.08
Nodes (16): _CsvTail, _FileTail, LolGameLogLatencySource, _to_float(), _to_int(), _make_session(), _netlog_row(), test_incremental_append_returns_new_window() (+8 more)

### Community 100 - "test_report_composer.py"
Cohesion: 0.10
Nodes (25): ReportConfig, ReportPeriod, period_to_label(), _build_period_notification_title(), _config(), _rec(), _run(), test_compose_aggregates_avg_min_max_score() (+17 more)

### Community 101 - "LiveMatchMonitor"
Cohesion: 0.09
Nodes (7): Sesión 2026-11-30 — fix lockfile LCU + análisis UDP/ENet + revisión Opción B (detalle verbatim), Sesión 2026-11-30 — fix lockfile LCU (Riot Client vs LeagueClient) + análisis riguroso protocolo UDP LoL + revisión Opción B, Sesión 2026-11-30 — RTT real in-game desde GameLogs (Fase 16 / Opción B honesta), LiveMatchMonitor, LiveMatchStatus, DesktopNotifier, test_progreso_en_vivo_hacia_el_veredicto()

### Community 102 - "time"
Cohesion: 0.17
Nodes (18): LiveMatchConfig, FakeGameLatencySource, _lockfile(), _no_stats_probe(), test_no_persiste_sin_repository(), test_persiste_sesion_al_finalizar_partida(), _probe(), _SeqLcu (+10 more)

### Community 103 - "test_report_scheduler.py"
Cohesion: 0.10
Nodes (20): _config(), _FakeClock, _FakeWriter, _rec(), _run(), _scheduler(), test_lifecycle_logs_events(), test_start_stop_idempotent() (+12 more)

### Community 104 - "test_run_history_reader.py"
Cohesion: 0.10
Nodes (20): FakeRunHistoryReader, _probe(), _reader_and_repo(), _rec(), _run(), test_fake_reader_add_run_incremental(), test_fake_reader_compliance_with_protocol(), test_fake_reader_filters_half_open_range() (+12 more)

### Community 105 - "RealLockfileReader"
Cohesion: 0.15
Nodes (16): RealLockfileReader, test_archivo_inexistente_devuelve_none(), test_archivo_vacio_devuelve_none(), test_contenido_invalido_devuelve_none(), test_dedup_de_paths(), test_discovery_por_proceso_encuentra_lockfile(), test_error_io_no_propaga(), test_lockfile_de_riot_client_se_salta() (+8 more)

### Community 106 - "ReportsScheduler"
Cohesion: 0.08
Nodes (8): Regla de Oro 12b.3.2 [threading.Timer stdlib: rearme manual en `finally` para hacerlo periódico], lesson 12b.4.2 [FLAKE: tkinter `init.tcl` bajo pytest suite completa en Windows], _build_period_notification_message(), _DefaultClock, _period_to_timedelta(), ReportsScheduler, test_period_to_timedelta_monthly_is_30_days(), test_period_to_timedelta_weekly_is_7_days()

### Community 107 - "_build_use_case"
Cohesion: 0.10
Nodes (8): _build_use_case(), _InspectorStub, _params(), _targets_v4_only(), _targets_with_v6(), TestOrquestadorDuplicaSpecsV6, TestOrquestadorDuplicaTraceroutesV6, TestProbesFamilyEnRun

### Community 108 - "LockfileData"
Cohesion: 0.10
Nodes (5): LockfileData, TestFakeLcuClient, TestLockfileDataInvariante, TestLockfileDataParse, TestLockfileDataRoundTrip

### Community 109 - "PlyerDesktopNotifier"
Cohesion: 0.10
Nodes (9): PlyerDesktopNotifier, TestCapturaErroresPlyer, _raising_notify(), TestEventosEstructurados, TestNotifyExitoso, _fake_notify(), TestPlyerNoDisponible, _blocking_import() (+1 more)

### Community 110 - "build_run_notification"
Cohesion: 0.17
Nodes (6): build_run_notification(), _rec(), _run(), TestFiltradoNotifyOnlyOnIssues, TestFormatoNotificacion, TestVerdictLabels

### Community 111 - "DnsResolution"
Cohesion: 0.11
Nodes (5): FakeDnsResolver, DnsResolver, DnsResolution, TestDnsResolutionInvariants, TestFakeDnsResolver

### Community 112 - "GameDiagnosticsModule"
Cohesion: 0.08
Nodes (5): GameDiagnosticsModule, NetworkInterfaceInspector, PingRunner, TracerouteRunner, RealConnectivityProbe

### Community 113 - "GameEndpoint"
Cohesion: 0.10
Nodes (5): FakeGameDiagnosticsModule, GameEndpoint, TestContractNoRaise, TestDefaultsEmpty, TestFakeCallRecording

### Community 114 - "test_live_match_monitor.py"
Cohesion: 0.12
Nodes (16): FakeLiveMatchSessionRepository, _gls(), _monitor_with_buffer(), _session_row(), test_assess_match_desconectado_es_no_ranked(), test_assess_match_estable_con_12_ventanas(), test_assess_match_hueco_del_log_baja_la_cobertura(), test_assess_match_ignora_ventanas_viejas() (+8 more)

### Community 115 - "SpeedTestComparisonResult"
Cohesion: 0.14
Nodes (4): Sesión Post-Fase 13 (sesión 1) — Habilitación real de Speed Test + fixes de producción (2026-07-30), SpeedTestComparisonResult, SpeedTestComparisonSection, TestSpeedTestComparisonSection

### Community 116 - "TestDoDValorantNoTocaAnalysisDatabaseRecommendations"
Cohesion: 0.10
Nodes (6): _assert_package_does_not_mention(), _InspectorStub, _params(), _RepoSpy, _targets(), TestDoDValorantNoTocaAnalysisDatabaseRecommendations

### Community 117 - "FakeSpeedTestController"
Cohesion: 0.15
Nodes (4): FakeSpeedTestController, SpeedTestError, _result(), TestFakeSpeedTestController

### Community 119 - "GameflowSession"
Cohesion: 0.12
Nodes (5): Fase 14.0a — Protocols + VOs + Fakes para detección de IP real LoL vía lockfile+LCU (2026-07-30), GameflowSession, TestGameflowSession, TestGameflowSessionInvariante, _session()

### Community 120 - "SpeedTestResult"
Cohesion: 0.13
Nodes (4): SpeedTestResult, _result(), TestSpeedTestComparisonResult, TestSpeedTestResult

### Community 121 - "NetworkInterfaceSnapshot"
Cohesion: 0.14
Nodes (4): FakeNetworkInterfaceInspector, NetworkInterfaceSnapshot, TestFakeNetworkInterfaceInspector, TestNetworkInterfaceSnapshotInvariants

### Community 122 - "DesktopNotification"
Cohesion: 0.15
Nodes (4): FakeDesktopNotifier, DesktopNotification, TestFakeDesktopNotifier, TestDesktopNotificationValueObject

### Community 123 - "Próximas Fases (pendientes en orden estricto)"
Cohesion: 0.12
Nodes (4): Próximas Fases (pendientes en orden estricto), compute_network_score(), LiveAssessmentSnapshot, LiveResultSection

### Community 124 - "test_warp_comparison_use_case.py"
Cohesion: 0.11
Nodes (7): Sesión Post-Fase 13 (sesión 3) — WARP in-vivo: 2 bugs críticos race + provider fallido (2026-07-30), _append_failed_note(), _failed_probe(), _FakePerfClock, _FakeSleeper, _ProgrammableTransitionSleeper, _recommendation()

### Community 126 - "ValorantModule"
Cohesion: 0.17
Nodes (3): ValorantModule, TestValorantModuleDetect, TestValorantModuleProtocol

### Community 127 - "WarpStatus"
Cohesion: 0.15
Nodes (3): WarpStatus, _ProgrammableStatusWarpController, _StatefulWarpController

### Community 128 - "markdown_renderer.py"
Cohesion: 0.17
Nodes (15): _fmt_dns_outcome(), _fmt_dt(), _fmt_duration_ms(), _fmt_interface_type(), _fmt_ms(), _fmt_outcome(), _md_escape(), _render_dns() (+7 more)

### Community 129 - "ActiveGameServerInfo"
Cohesion: 0.16
Nodes (3): ActiveGameServerInfo, TestActiveGameServerInfo, TestActiveGameServerInfoFase14a

### Community 130 - "get_settings"
Cohesion: 0.19
Nodes (10): Sesión Fase 15.4 + 15.5 + mejora 15.5.1 (2026-11-30), build_live_match_monitor(), build_live_match_session_repository(), build_notifier(), build_series_source(), build_speed_test_controller(), build_warp_comparison(), build_warp_controller() (+2 more)

### Community 131 - "build_game_module"
Cohesion: 0.15
Nodes (5): build_game_module(), _FakeInspector, TestBuildGameModuleDefault, TestBuildGameModuleUnknownGame, TestBuildGameModuleValorant

### Community 132 - "FakeLockfileReader"
Cohesion: 0.16
Nodes (3): FakeLockfileReader, TestFakeLockfileReader, TestProtocolsRuntimeCheckable

### Community 133 - "test_main_window_reports.py"
Cohesion: 0.13
Nodes (3): _build_run_safe(), _SpyScheduler, TestReportSchedulerOnMainWindow

### Community 135 - "Stack Actual (Fase 0-11 completadas)"
Cohesion: 0.14
Nodes (8): HISTORIAL RELEVANTE (comprimido, detalle completo en session_log_archive.md), Session Log — Game Network Diagnostics (GND), ÚLTIMA SESIÓN (detalle completo), Empaquetado y acceso directo (post-Fase 14.0a), Stack Actual (Fase 0-11 completadas), Tech Stack — Game Network Diagnostics (GND), ConnectivityProbe, _is_unmeasured()

### Community 136 - "_build_use_case"
Cohesion: 0.30
Nodes (5): _build_use_case(), _NoopInspector, _params_with_dns_enabled(), _targets_with_riot_public(), TestRunFullDiagnosticsDnsStage

### Community 138 - "TestNotificacionOnApplyRun"
Cohesion: 0.23
Nodes (3): Notifications, _build_run_safe_to_play(), TestNotificacionOnApplyRun

### Community 140 - "PerfClock"
Cohesion: 0.17
Nodes (5): Regla de Oro 12b.4.4 [Race condition: subprocesses async NO son sync, hay que POLL con timeout], _DefaultPerfClock, _DefaultSleeper, PerfClock, Sleeper

### Community 141 - "_parse_netsh_output"
Cohesion: 0.23
Nodes (3): _detect_default_route_iface_name_windows(), _parse_netsh_output(), TestNetshParser

### Community 142 - "compose_period_report"
Cohesion: 0.29
Nodes (7): compose_period_report(), _fmt_dt(), _md_escape(), _render_aggregates(), _render_header(), _render_runs_compact(), _render_top_runs()

### Community 143 - "test_fake_diagnostics_repository.py"
Cohesion: 0.31
Nodes (9): make_probe(), make_rec(), make_run(), make_traceroute(), test_fake_repository_clear_resets(), test_fake_repository_empty_provider_returns_empty(), test_fake_repository_get_all_returns_both(), test_fake_repository_limit_works() (+1 more)

### Community 146 - "DnsOutcome"
Cohesion: 0.24
Nodes (3): DnsOutcome, RealDnsResolver, TestRealDnsResolver

### Community 149 - ".__init__"
Cohesion: 0.22
Nodes (3): Clock, ReportWriter, Sleeper

### Community 151 - "test_main_window_smoke.py"
Cohesion: 0.20
Nodes (4): test_apply_live_assessment_actualiza_label(), test_boton_assess_solo_activo_con_logs_del_juego(), test_componente_responsable_no_dice_unknown_cuando_todo_esta_bien(), test_panel_partida_vacio_y_con_error()

### Community 152 - ".test_enabled_but_no_inspector_injected_skips_with_log"
Cohesion: 0.33
Nodes (4): _NoopInspector, _params_with_interface(), _targets_basic(), TestRunFullDiagnosticsInterfaceStage

### Community 155 - "Lessons Learned — Game Network Diagnostics (GND)"
Cohesion: 0.25
Nodes (7): Lessons Learned — Game Network Diagnostics (GND), Regla de Oro 12b.2.1 [Import diferido de libs de infraestructura: plyer, no solo psutil], Regla de Oro 12b.2.2 [Filtrado notify_only_on_issues: omitir > toast vacía], Regla de Oro 13.1 [Extensibilidad multi-juego: módulo de juego que expone provider, orquestador kwarg opcional backwards-compat], Regla de Oro 14.0a.1 [Hostnames regionales "Riot-direct": verificar empíricamente antes de meterlos al código], Regla de Oro 16.0.1 [RTT in-game: leer los logs del cliente del juego, no reconstruir el protocolo], Índice de reglas archivadas (Fases 1-9, 12b.1-12b.2, 12b.3)

### Community 157 - "Session Log — ARCHIVO"
Cohesion: 0.29
Nodes (6): AVISO — contenido histórico perdido (2026-07-30, sesión 2), Sesiones posteriores (resumen en `session_log.md` HISTORIAL RELEVANTE), Sesión Fase 14 (14.0b-g) + Fase 15 (15.1-15.3) + fixes de producción (2026-11-29/30), Sesión Post-Fase 13 (sesión 2) — Habilitación WARP + fix bug restore modo/protocolo (2026-07-30), Sesión Post-Fase 13 (sesión 4) — Validación in-vivo WARP Comparison: APROBADA Y CERRADA (2026-07-30), Session Log — ARCHIVO

### Community 158 - "verify_phase12a4_ipv6.py"
Cohesion: 0.48
Nodes (4): banner(), _build_use_case(), main(), _params()

### Community 162 - "_build_report_path"
Cohesion: 0.33
Nodes (3): _build_report_path(), test_build_report_path_expands_env_vars(), test_build_report_path_uses_period_label_and_timestamp()

### Community 163 - "INDEX — .agent/memory/"
Cohesion: 0.40
Nodes (4): Documentación externa del proyecto (docs/, README.md), Estado del proyecto, INDEX — .agent/memory/, Qué leer y cuándo

### Community 164 - "En curso"
Cohesion: 0.40
Nodes (4): Diseño: Ponderación de DNS genéricos bajo VPN (post-Fase 13 sesión 3), En curso, Infraestructura regional LoL: por qué solo NA1/EUW1 tienen hostnames Riot-direct (post-Fase 14.0a), Observations — Game Network Diagnostics (GND)

### Community 167 - "Próximas Fases (pendientes en orden estricto)"
Cohesion: 0.50
Nodes (3): Pendientes Críticos Detectados, Próximas Fases (pendientes en orden estricto), Roadmap — Game Network Diagnostics (GND)

## Knowledge Gaps
- **33 isolated node(s):** `gnd`, `Target Python 3.12+`, `Target Windows 11`, `Riot Public IP (auth/patch)`, `Game Server IP (active match)` (+28 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1380 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **65 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Stack Actual (Fase 0-11 completadas)` connect `Stack Actual (Fase 0-11 completadas)` to `get_settings`, `RunFullDiagnostics`, `SpeedTestDelta`, `RealPingRunner`, `config/__init__.py`, `detect_culprit_hop`, `DiagnosticRun`, `SqliteSeriesDataSource`, `composition_root.py`, `MainWindow`, `FakeConnectivityProbe`, `RealWarpController`, `ChartDataSet`, `JsonFormatter`, `sqlite_run_history_reader.py`, `engine.py`, `render_run_to_markdown`, `LeagueOfLegendsModule`, `SpeedTestComparisonUseCase`, `format_live_assessment`, `main_window.py`, `GameLatencySample`, `LolGameLogLatencySource`, `LiveMatchMonitor`, `time`, `test_run_history_reader.py`, `ReportsScheduler`, `GameDiagnosticsModule`, `GameEndpoint`, `SpeedTestComparisonResult`, `FakeSpeedTestController`, `SpeedTestResult`, `DesktopNotification`, `.load`, `ValorantModule`?**
  _High betweenness centrality (0.084) - this node is a cross-community bridge._
- **Are the 65 inferred relationships involving `DiagnosticRun` (e.g. with `Regla de Oro 12b.3.1 [Lectura de runs históricos: nuevo puerto + adapter, NO extender repo de escritura]` and `Estado Actual`) actually correct?**
  _`DiagnosticRun` has 65 INFERRED edges - model-reasoned connections that need verification._
- **What connects `gnd`, `Target Python 3.12+`, `Target Windows 11` to the rest of the system?**
  _33 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `MonitoringSession` be split into smaller, more focused modules?**
  _Cohesion score 0.09523809523809523 - nodes in this community are weakly interconnected._
- **Why does `MainWindow` connect `MainWindow` to `get_settings`, `RunFullDiagnostics`, `test_main_window_reports.py`, `Stack Actual (Fase 0-11 completadas)`, `TestNotificacionOnApplyRun`, `._build_layout`, `.__init__`, `DiagnosticRun`, `SpeedTestComparisonController`, `test_main_window_smoke.py`, `ChartsSection`, `WarpComparisonUseCase`, `WarpComparisonResult`, `SpeedTestComparisonUseCase`, `DiagnosticsController`, `main_window.py`, `GameLatencySample`, `LiveMatchMonitor`, `ReportsScheduler`, `SpeedTestComparisonResult`, `WarpController`, `Próximas Fases (pendientes en orden estricto)`?**
  _High betweenness centrality (0.069) - this node is a cross-community bridge._
- **Are the 80 inferred relationships involving `ProbeResult` (e.g. with `probe()` and `_probe()`) actually correct?**
  _`ProbeResult` has 80 INFERRED edges - model-reasoned connections that need verification._
- **Should `ProbeResult` be split into smaller, more focused modules?**
  _Cohesion score 0.05399625768511093 - nodes in this community are weakly interconnected._