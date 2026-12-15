# Testing without Neon

Neon compute cost is driven partly by test runs that wake the UAT branch. The
test session now refuses to touch Neon by default (#2207).

## The guard

If any of `DATABASE_URL`, `DATABASE_URL_UAT`, `DATABASE_URL_PRD` or
`TEST_DATABASE_URL` has a host ending in `neon.tech` and `ALLOW_NEON_TESTS` is
not `1`, `tests/conftest.py` skips every test file that reaches a real database,
at collection time and before any connection is opened. Destructive files get a
skip reason that says so. Set `ALLOW_NEON_TESTS=1` to opt in (this writes to
real data).

`scripts/test_migrations.sh` also exits 1 on a neon.tech host unless
`ALLOW_NEON_TESTS=1`; it drops the public schema.

## Running against a local Postgres

    createdb perf_coach_test
    export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/perf_coach_test
    export DATABASE_URL_UAT=$DATABASE_URL
    alembic upgrade head
    .venv/bin/python -m pytest tests

For the migration script: `TEST_DATABASE_URL=postgresql://... bash scripts/test_migrations.sh`.
The fast suite (`-m "not integration"`) runs on sqlite and needs none of this.

## Files that need a real database (219)

A file is listed when it references `DATABASE_URL_UAT`, `DATABASE_URL_PRD`,
`_uat_engine`, `backend.db` imports or `Session(engine)`.

## Destructive files (11)

These contain `create_all`, `drop_all`, `DROP SCHEMA` or `DROP TABLE`:

- `tests/conftest.py`
- `tests/test_1697_weight_stats_min_entries.py`
- `tests/test_delta30d_measured_not_projected__1725.py`
- `tests/test_strength_workout_type_casing__1369_followup.py`
- `tests/test_training_preferences.py`
- `tests/test_weekly_coach_message.py`
- `tests/test_weekly_message_on_conflict__1525.py`
- `tests/test_weight_hermes_brief_block.py`
- `tests/test_weight_lock_group__revamp.py`
- `tests/test_weight_rate_pill_consistency__1698.py`
- `tests/test_weight_stats__revamp.py`

## All database files

- `tests/conftest.py`
- `tests/test_1353_verdict_history.py`
- `tests/test_1358_body_measurements.py`
- `tests/test_1361_score_history_formula_version_stamps.py`
- `tests/test_1368_run_form_metrics.py`
- `tests/test_1370_gap_analyzer_core.py`
- `tests/test_1382_muscle_balance_view.py`
- `tests/test_1399_verdict_history_index_direction.py`
- `tests/test_1449__worker_read_api_training_load.py`
- `tests/test_1462_gap_analysis_deactivate_stale.py`
- `tests/test_1483_export_brief.py`
- `tests/test_1484_worker_feel_entry.py`
- `tests/test_1501_performance_goal.py`
- `tests/test_1524_coach_goal_envelope.py`
- `tests/test_1694_prd_worker_runbook.py`
- `tests/test_1697_weight_stats_min_entries.py`
- `tests/test_2134__week_draft_endpoints.py`
- `tests/test_2141__home_query_budget.py`
- `tests/test_825_ac_verification.py`
- `tests/test_accept_suggestion_flow__696.py`
- `tests/test_accept_threshold_suggestions__591.py`
- `tests/test_activity_streams_table__572.py`
- `tests/test_add_activity_streams_table_and_sqlalchemy_model__572.py`
- `tests/test_add_csv_export_endpoints_and_wire_export_buttons__414.py`
- `tests/test_add_power_cadence_stride_lap_type_migration__665.py`
- `tests/test_add_races_table_alembic_migration_and_sqlalchemy_model__706.py`
- `tests/test_add_races_table_and_sqlalchemy_model__604.py`
- `tests/test_admin_user_creation_listing__293.py`
- `tests/test_admin_user_management__294.py`
- `tests/test_aggregate_and_expose_best_effort_duration_curve__695.py`
- `tests/test_aggregate_and_persist_per_athlete_best_effort_duration_curve__589.py`
- `tests/test_atomic_session_submit__1196.py`
- `tests/test_avatar__284.py`
- `tests/test_banister_refit_pipeline__1206.py`
- `tests/test_brief_today__1498.py`
- `tests/test_calibration_loop__loophole5.py`
- `tests/test_coach_habit_targets__prefs_habits.py`
- `tests/test_compact_sync_controls__602.py`
- `tests/test_compute_store_normalized_power__671.py`
- `tests/test_copy_workout_splits_duplicate__555.py`
- `tests/test_crud_and_auto_detection_for_races_and_checkpoints__708.py`
- `tests/test_crud_endpoints__825.py`
- `tests/test_crud_endpoints_for_user_race_targets__605.py`
- `tests/test_crud_endpoints_habits_habit_logs__825.py`
- `tests/test_daily_bodyweight_logging_by_date__1153.py`
- `tests/test_daily_metrics_schema__38.py`
- `tests/test_daily_metrics_table__38.py`
- `tests/test_date_picker_backfill__313.py`
- `tests/test_decoupling_calls__loophole6.py`
- `tests/test_default_new_workout_type__525.py`
- `tests/test_defer_jsonb_payload_columns__1293.py`
- `tests/test_delta30d_measured_not_projected__1725.py`
- `tests/test_draft_first_ux.py`
- `tests/test_dual_source_badges__601.py`
- `tests/test_explicit_exception_handling_strava_sync__399.py`
- `tests/test_expose_detected_session_profile__683.py`
- `tests/test_extract_training_format_module__531.py`
- `tests/test_feel__256.py`
- `tests/test_fix_check_plan_access_db_lookup__1136.py`
- `tests/test_fix_idor_weight_api__488.py`
- `tests/test_frontend_auth_session_migration__281.py`
- `tests/test_fuel__weighttabfuel1.py`
- `tests/test_fuel_plan_link__1354.py`
- `tests/test_generate_planned_load_schedule__1102.py`
- `tests/test_google_login_toggle__295.py`
- `tests/test_guardrail_warning_summary_cards__1060.py`
- `tests/test_habit_logs_table__386.py`
- `tests/test_habits_habit_logs_migrations_sqlalchemy_models__821.py`
- `tests/test_half_marathon_equivalent__1173.py`
- `tests/test_home_habit_toggle_weight_inline__321.py`
- `tests/test_home_next_race_2139.py`
- `tests/test_home_sections_2140.py`
- `tests/test_home_v4_assembler_2137.py`
- `tests/test_home_v4_query_counts.py`
- `tests/test_home_your_days_2138.py`
- `tests/test_ingest_activity_streams__573.py`
- `tests/test_ingest_activity_streams_on_sync__667.py`
- `tests/test_job_queue__pull_queue.py`
- `tests/test_list_weight_entries_bkk_timezone__505.py`
- `tests/test_log_today_card__311.py`
- `tests/test_log_workout_slide_over_panel__643.py`
- `tests/test_login_db_error_handling__288.py`
- `tests/test_login_page_auth_guard__276.py`
- `tests/test_manual_split_authoring__526.py`
- `tests/test_memory_config_hardening__1292.py`
- `tests/test_mobile_week_strip__639.py`
- `tests/test_mobile_workout_logging_form__390.py`
- `tests/test_move_write_activity_stream__617.py`
- `tests/test_muscle_load_acwr__1380.py`
- `tests/test_pending_exercises__1831.py`
- `tests/test_performance_scores__1051.py`
- `tests/test_performance_thresholds_settings__596.py`
- `tests/test_personal_records__138.py`
- `tests/test_personal_records__359.py`
- `tests/test_personal_records_table_and_crud_api__138.py`
- `tests/test_plan_body_parts.py`
- `tests/test_plan_calendar_estimate__hotfix_calendar.py`
- `tests/test_plan_draft_op_hardening__1585.py`
- `tests/test_plan_editor_ui__1103.py`
- `tests/test_plan_guard__1383.py`
- `tests/test_plan_hotfixes__2026_07_09.py`
- `tests/test_plan_id_convention_consolidation__1177.py`
- `tests/test_plan_load_plan_endpoint__planrevamp1.py`
- `tests/test_plan_router_api_prefix__1138.py`
- `tests/test_plan_router_resolve_user_dedup__1137.py`
- `tests/test_plan_signature_invalidation__loophole7.py`
- `tests/test_plan_suggestions_history_and_notes__v5.py`
- `tests/test_plan_suggestions_scoping__v2.py`
- `tests/test_plan_suggestions_target_aware__planrevamp3.py`
- `tests/test_plan_week_load_endpoint__planrevamp2.py`
- `tests/test_planned_editor_fast__2128.py`
- `tests/test_plyo_sessions_table__1143.py`
- `tests/test_power_to_weight__1360.py`
- `tests/test_pr_storage_ingest_comparison_records_feed__705.py`
- `tests/test_precompute_radar__1938.py`
- `tests/test_prediction_snapshots__1362.py`
- `tests/test_profile_section_settings__361.py`
- `tests/test_projection_endpoint__1112.py`
- `tests/test_projection_endpoint_arrival_date_and_rate__878.py`
- `tests/test_projection_endpoint_uat__878.py`
- `tests/test_projection_race_floor__perftab2.py`
- `tests/test_pwa_phase0.py`
- `tests/test_pydantic_literal_race_priority_status__679.py`
- `tests/test_query_log__1912.py`
- `tests/test_queue_endpoints__phase3.py`
- `tests/test_race_calibration__perftab3.py`
- `tests/test_race_checkpoints_table_and_model__707.py`
- `tests/test_race_goal_resolution__1541.py`
- `tests/test_race_priority_status_defaults_db__684.py`
- `tests/test_race_targets_crud__605.py`
- `tests/test_races_checkpoints_and_planned_load_migration__1099.py`
- `tests/test_races_checkpoints_crud_api_in_plan_router__1100.py`
- `tests/test_ramp_taper_plan_editor__1104.py`
- `tests/test_ramp_taper_plan_model__1101.py`
- `tests/test_readiness_hero_card__141.py`
- `tests/test_readiness_integration__58.py`
- `tests/test_readiness_score_card__64.py`
- `tests/test_readiness_widget_training_log__640.py`
- `tests/test_reconcile_plan_id_convention__1177.py`
- `tests/test_repeat_last_and_duplicate_workout__524.py`
- `tests/test_repeat_last_workout__318.py`
- `tests/test_resolve_user_device_cookie__detached.py`
- `tests/test_revamp_pending_admin__1869.py`
- `tests/test_revamp_week_board__1839.py`
- `tests/test_rpe_save_and_race_anchor__hotfix.py`
- `tests/test_run_view_run_builder__567.py`
- `tests/test_running_body_log_workout_slide_over__645.py`
- `tests/test_running_tss__568.py`
- `tests/test_sanitize_error_reason_performance__1026.py`
- `tests/test_scheduled_batch_refit_pipeline__1206.py`
- `tests/test_score_breakdown__perftab5.py`
- `tests/test_server_side_identity__279.py`
- `tests/test_server_side_identity__280.py`
- `tests/test_session_auth__275.py`
- `tests/test_session_exercises__1827.py`
- `tests/test_session_hygiene__1294.py`
- `tests/test_session_recompute__1832.py`
- `tests/test_session_signal_detail_panel__1052.py`
- `tests/test_set_races_updated_at_server_default__797.py`
- `tests/test_set_user_password_cli__277.py`
- `tests/test_settings_integration.py`
- `tests/test_settings_page__360.py`
- `tests/test_settings_page_nav_cog__282.py`
- `tests/test_settings_thresholds_editor__1022.py`
- `tests/test_show_economy_contribution__1150.py`
- `tests/test_sleep_csv_parser__1034.py`
- `tests/test_sleep_records_table_migration__1032.py`
- `tests/test_sprint140_checkpoint__1834.py`
- `tests/test_strava_sync.py`
- `tests/test_strava_sync_controls_ui__379.py`
- `tests/test_strength_body_log_workout_slide_over__644.py`
- `tests/test_strength_plyo_crud__1144.py`
- `tests/test_strength_plyo_crud_api__1144.py`
- `tests/test_strength_plyo_session_entry_ui__1145.py`
- `tests/test_strength_sessions_table_and_model__1142.py`
- `tests/test_strength_workout_type_casing__1369_followup.py`
- `tests/test_structural_dose__1369.py`
- `tests/test_suite_gate__1606.py`
- `tests/test_sync_history_visibility__380.py`
- `tests/test_sync_jobs.py`
- `tests/test_sync_status_idor__loophole2.py`
- `tests/test_sync_strava_api.py`
- `tests/test_threshold_pace_zone2_weekly_target__597.py`
- `tests/test_training_load.py`
- `tests/test_training_load_single_source__loadmetricfix1.py`
- `tests/test_training_log_calendar__638.py`
- `tests/test_training_month__1810.py`
- `tests/test_training_plan_subtab__650.py`
- `tests/test_training_preferences.py`
- `tests/test_typeahead_workout_exercise_names__319.py`
- `tests/test_unified_daily_load_endpoint__693.py`
- `tests/test_unified_habits_schema__385.py`
- `tests/test_user_preferences.py`
- `tests/test_verify_personal_records__358.py`
- `tests/test_verify_remediate_personal_records__358.py`
- `tests/test_verify_weight_entry_date_index__474.py`
- `tests/test_weekly_coach_message.py`
- `tests/test_weekly_message_on_conflict__1525.py`
- `tests/test_weekly_summary_aggregation__1055.py`
- `tests/test_weight_card__1884.py`
- `tests/test_weight_chart.py`
- `tests/test_weight_entries.py`
- `tests/test_weight_exports.py`
- `tests/test_weight_hermes_brief_block.py`
- `tests/test_weight_inline_edit_delete__322.py`
- `tests/test_weight_lock_group__revamp.py`
- `tests/test_weight_rate_pill_consistency__1698.py`
- `tests/test_weight_recent__1452.py`
- `tests/test_weight_stats__revamp.py`
- `tests/test_weight_target_management_endpoints__336.py`
- `tests/test_weight_targets.py`
- `tests/test_weight_trend_uat__1160.py`
- `tests/test_weight_upsert_partial_index__1210.py`
- `tests/test_what_if_simulation_endpoint__879.py`
- `tests/test_wire_home_weight_widget__346.py`
- `tests/test_wire_home_weight_widget__353.py`
- `tests/test_wire_pr_readiness_widgets__354.py`
- `tests/test_worker_queue_integration__phase1.py`
- `tests/test_workout_templates__320.py`
