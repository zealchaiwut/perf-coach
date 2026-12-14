# Home v4 data map (#2137, J-1)

`GET /api/home/revamp` -> `revamp_home.build_home_v4(session, user_id, today)`.
v4 is the only shape (K-8, #2155); `?v=4` is ignored. The assembler only selects and maps;
every number comes from the owning function. Each section logs `home_v4 section=<name> ms=<n>`;
a failing section degrades to an empty value instead of a 500.

| Section | Field | Owning function | Same value shown on |
|---|---|---|---|
| chips | chips, alerts | `build_chips`, `build_alerts` (revamp_home) | Home header |
| chips | sync | `sync_provider_status.build_providers` + `dot_state` | Settings, nav status |
| chips | review_count | `review_queue.review_queue` | Log review queue |
| kpis | fitness / fatigue / freshness `.value` | `build_form` -> `training_load.current_load` | Home Form card, Trends |
| kpis | fitness / fatigue / freshness `.trend` | `training_load.get_snapshot_series` (week-end row, 8 weeks) | Trends fitness chart |
| kpis | week | `week_view.week_payload` (`view.totals`, `race_items`) | Week board, Log |
| kpis | race | `build_races_list` + `race_finish_estimate.estimate_race_finish` + `race_hero.build_estimate_block` | Season race card |
| kpis | weight | `body_log_weight_card.weight_card_payload` | `GET /api/home/weight-card` |
| your_days | groups: last_done, today, tomorrow, next_week | `week_view.week_payload` (this and next week, one call each per request), `build_today_view`, `race_plan_panel`, `estimate_race_finish`, `race_day_tss.race_estimate` | Week board, Season card |
| your_days | groups: to_review | `review_queue.review_queue` minus the last_done items; carries id, type, run_subtype, session_effort | Log review |
| next_race | all | `build_next_race_card` (`race_hero.build_hero`) | Season hero |
| week_strip | sessions (id, date, kind, name, tss, state) | `week_view.week_payload` | Week board |
| checkin | daily_basics | `body_log_store.body_log_day_payload` | Log day |
| checkin | weekly | `weekly_checkin.get_or_create_checkin` + `checkin_payload` | `GET /api/weekly-check-in` |
| signal | radar | `radar_payload.build_radar` | Status radar |
| signal | focus | `build_focus_teaser` | Home focus teaser |
| signal | moved, axes | `session_axis_signal.session_axis_signal` + `axis_signal_summary` (latest workout this week) | Session drawer |
| load_balance | ratio, band, guidance | `acwr.compute_acwr` over `training_load.daily_tss_series` (28 d) | load plan |
| trends | range | `revamp_trends.trends_payload(range_key="8w")` | Trends |
| trends | long_run_ladder | `long_run_ladder.long_run_ladder_payload` | Home ladder |
| anchors | all | `axis_strength.get_anchors_view` | Status anchors |
| results | list | `race_list.build_race_list()["completed"]` | Season completed races |

## Caching and delivery (#2141)

- The endpoint reads the `summary_cache` snapshot `derived:home:v2` (Bangkok-day keyed). `derived:home:v1` is retired (only dropped by `snapshot_drop`). The worker's `precompute_user` writes `home_v4`.
- The response carries a strong `ETag` (sha1 of the body); a matching `If-None-Match` gets 304.
- `home_cache.should_invalidate` deletes both snapshots on writes to plan, week-draft, planned-sessions, weight entries/targets, daily metrics, weekly check-in, anchor lifts and strength sessions, and on a finished sync. Snapshots older than 10 min are ignored.

## Notes (#2139, #2140)

- `next_race.start_time` is always `null`: the `races` table has no start-time column.
- `next_race.goal_gap_sec` / `goal_gap_pace_seconds_per_km` come from `race_list.upcoming_row` (positive = faster than goal), shared with Season.
- `load_balance.trend`: `acwr.acwr_week_end_trend` over 8 week ends. `anchors.history` / `change_kg`: `axis_strength.anchor_weekly_history` for the first anchor.

## Shell (#2148, K-1)

- New section `header` (`revamp_home._v4_header`): `display_name`, `line` ("Saturday 12 Dec · Build · Adda Half (C) tomorrow"), `phase`.
- `kpis.lines` (`home_kpi_lines.kpi_lines`): sub lines and bar fills for the six number cards, formatted from the owners' values (signed numbers use a true minus). The page only draws them.
- Page: `v2-home.html` + `home-v4.js` / `home-v4-motion.js` + `home-v4.css` / `home-v4-motion.css`. The v3 Home body and `v3-home.js` are removed.

## your_days today group: `freshness` shape (#2174)

`your_days.groups[kind=today].freshness` is the kpis freshness object (`{value, line, trend}`), not a string.
The day row shows `line` (falling back to `value`) after "check-in". Payload unchanged; every `esc()` in
`home-v4*.js` also renders an object as empty text instead of `[object Object]`.
