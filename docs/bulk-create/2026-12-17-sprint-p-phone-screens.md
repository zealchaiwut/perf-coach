# Sprint P: phone app v2 screens (Home, Log and review, Gym helper, More)

Status 2026-12-17: **pending.** Create these issues only after sprint O (sprint-178, #2235–#2241) is merged to develop and GET /api/mobile/bundle returns bundle_version 2 on develop.

Labels for every issue:
- sprint label: the next unused sprint number;
- `pwa-v2`;
- `sprint-p-phone-screens`;
- an area label;
- `P0` where marked.

Check every file and component name against develop. Correct names that differ, but don't change the rules or acceptance criteria. Post the issues in order and fill `Depends on` with real numbers.

## Rules for every issue body

- No double-quote characters in issue bodies.
- The sprint tool must not be mentioned in issue bodies.
- **Design source (top of every issue):**
  > The design is the phone app v2 boards on the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (bottom of the canvas, three rows: Home, race day and app · Log and review · Gym helper, boards 17a to 17s; board 17i explains how it fits together). Exact copies are in docs/pwa/mocks/v2/ (one file per board, for example MobGymSets.dc.html is board 17f). Open every board this issue names before you start. Build from the board's structure, not on top of the old phone screens, and delete the markup it replaces. Match it exactly: layout, order, spacing, colours, type sizes, labels, copy, icons and number formats. Before closing, attach the board and the phone side by side at 390 × 844, using UAT data, on Android Chrome and iPhone Safari (installed). Anything left out must be listed in the PR with the reason. The canvas needs a claude.ai sign-in; use the repo copies when you can't open it.
- **No logic in the phone:**
  - The screens only show the bundle (sprint O) and queue changes to the outbox.
  - No TSS, fitness, estimate, type, matching or what-now rule is computed in JavaScript (only the time-of-day part O-5 allows).
  - Formatting uses the shared phone helpers in m/format.js, matching the web formats: dates as Thu 17 Dec, TSS whole with its unit, durations as 1:05:43 or 35 min.
- **Phone UX rules:**
  - touch targets at least 44 px;
  - the main gym actions at least 54 px, in the bottom half of the screen (thumb zone);
  - the gym screens are always dark; the other tabs follow the system theme;
  - motion uses transform and opacity only, and is off under prefers-reduced-motion;
  - no browser dialogs;
  - no text under 11 px.
- **Offline:** every screen works from the cached bundle in airplane mode, shows as-of times where the board does, and queues writes to the outbox.

## Context

Sprint P builds the four-tab phone app from boards 17a to 17s on top of sprint O's bundle, outbox, conflict handling and gym session state:
- **Home:** 17a what now, 17b offline, 17n race morning.
- **Log:** 17c log, 17j session detail, 17d review.
- **Gym:**
  - 17e pick, 17k resume;
  - 17f set logging, 17l outline, 17m swap;
  - 17s rest ends, 17g interval 40/20, 17h finish.
- **More:** 17o settings, 17p sync log and needs attention, 17q iPhone install guide, 17r Android shortcuts.

It replaces the old Today, Week and Body tabs (m/today.js, m/week.js, m/body.js). Their useful parts move into Home and More.

## Issues

### P-1 (P0) Four-tab shell and Home (what now, offline, race morning)

Area: frontend · Boards: 17a, 17b, 17n · Depends on: none

**Shell**
- m/shell.js routes: Home, Log, Gym, More.
- The tab bar has the review badge.
- Delete the Today, Week and Body tabs and their files once their parts have moved (P-6 takes the check-in and body history).

**Home**
- The what now card from bundle what_now (primary action, then items), as on 17a.
- Then three number tiles (Fitness, Fresh, Week) and the next race row.
- The sync pill: synced time, offline, or waiting N.

**Offline (17b)**
- The banner with the as-of time and the queued count.
- Numbers show as of HH:MM.
- The waiting-to-send list from the outbox.
- The works-offline card text from the board.

**Race morning (17n)**
- When what_now is race morning, Home becomes the race card: countdown to start, goal, pace, HR cap, 5 km splits, fuel, and a tickable checklist (saved locally).
- Works fully offline.

**Acceptance**, on UAT:
- at 17:20 on Thu 17 Dec, Home shows Review yesterday's run as the main card, equal to board 17a;
- in airplane mode, the board 17b state;
- with the clock set to Sun 20 Dec 04:40, the race card equals 17n.

### P-2 (P0) Log, session detail and review

Area: frontend · Boards: 17c, 17j, 17d · Depends on: P-1

**Log (17c)**
- Weeks from bundle log, with the week totals.
- Filter chips: All, Runs, Strength, To review.
- Review rows highlighted.
- Pull to sync.
- Race-linked runs show the race name with the source name under it.

**Session detail (17j)**
- From bundle session_detail: tiles, Type and RPE pills (suggested type dashed), the laps summary chart, and plan vs done sections.
- The note that the route, power stream and Effort chart load online, with Open on web.
- Pill changes queue a review mutation.

**Review (17d)**
- One session at a time with progress.
- The lap mini chart and the reason the type is suggested (from the bundle, not computed).
- Type buttons, the RPE 1–10 grid, an optional note with voice input from the keyboard, Open full session, and Save and next.
- Each save queues review mutations and moves on with the slide motion from the web review panel.
- The tab badge and the Home count update at once.

**Acceptance**, on UAT:
- the Wed 16 Dec Intervals run can be reviewed offline;
- after reconnecting, it shows as reviewed on the web Log list with the same type and RPE;
- Adda Half shows its race name.

### P-3 (P0) Gym pick and resume

Area: frontend · Boards: 17e, 17k · Depends on: none

**Pick (17e)**
- In order: the planned strength session first (from bundle gym planned), then templates, then Free session and a plain 40/20 timer, then last sessions.
- An offline-ready pill when the library and templates are cached.

**Resume (17k)**
- The bottom sheet from O-3's session state: Resume, Finish early (save N sets), and Discard with an inline second confirm.

**Starting a session** creates the O-3 session state and takes the Wake Lock.

**Acceptance**
1. Start Light strength offline.
2. Kill the app.
3. Reopen: the resume sheet equals 17k and continues at the same set.

### P-4 (P0) Gym set logging with thumb-zone controls, auto-flow, outline and swap

Area: frontend · Boards: 17f, 17l, 17m · Depends on: P-3

**Set logging (17f)**
- Header: Finish early, elapsed time, Outline, and section progress segments.
- The exercise name with plan and last time (from bundle last numbers).
- Done sets as compact rows.
- The plate line for barbell exercises: bar 20 plus plates each side, from the load and the exercise's equipment.
- At the bottom:
  - the current set's reps and kg steppers, pre-filled from the previous set or the plan;
  - Undo;
  - a big tick button naming what comes next.

**Auto-flow**
- In a superset, the tick moves A1 → A2. After the last exercise of a round, the section's rest_s starts.
- For straight sets, the rest starts after each set.
- Then the next set is ready.

**Outline (17l)**
- A bottom sheet listing all sections with their state.
- Jump to a section, add a set, add an exercise (from the library picker, the same suggestions by section type as the web editor), and skip an exercise.

**Swap (17m)**
- A bottom sheet with alternatives for the same muscles, from the exercise library groups and focus tags.
- The user's usual swap (swap history) is starred first. Search the full list.
- The swap applies to this session only and is recorded (gym.swap_recorded).

Every change writes the O-3 session state.

**Acceptance**, on a phone:
- run Light strength end to end with one hand, using only the bottom half of the screen;
- a superset round needs one tap per set;
- a swap and an undo both survive an app kill;
- side by side with 17f, 17l and 17m.

### P-5 (P0) Rest end, interval 40/20 and finish

Area: frontend · Boards: 17s, 17g, 17h · Depends on: P-4

**Rest end (17s)**
- At zero: a short sound, a lime screen flash, and on Android navigator.vibrate. iPhone has no vibration, so sound and flash only.
- Up next card, +15 s, +1 set, and Start of the next section.
- Sounds play only after a user gesture in the session (iPhone audio rule) and respect the More toggle.

**Interval 40/20 (17g)**
- The work/rest ring from section params (work_s, rest_s, rounds), the current and next exercise, ±1 round, and pause.
- Beep and flash at every switch.
- Time is computed from anchors (O-3), so a locked screen doesn't drift.

**Finish (17h)**
- A summary of time, sets and volume, with section results, the RPE 1–10 grid, and Save session.
- Saving queues strength.log_session, ends the session state and releases the Wake Lock.
- It shows TSS after sync until the server answers, then the server TSS.

**Acceptance**
- A 6-round 40/20 run with the screen locked for 2 minutes stays on time within 1 s.
- A saved session appears on the web Log with the same sets and the server TSS, linked to its planned session.

### P-6 More: check-in, sync log with Needs attention, settings, install

Area: frontend · Boards: 17o, 17p, 17q, 17r · Depends on: P-1

**More (17o)**
- Check-in history for 7 days (weight and feet), and today's check-in entry. It replaces the old Body tab and writes checkin.set mutations.
- Sync card: last sync, waiting count, storage used, Sync now, Sync log ›.
- App settings: theme (System, Light, Dark), gym sounds and flash, notify when a new run syncs (O-7), Install on iPhone.
- Open the full web app.
- Sign out: an inline confirm that warns if changes are waiting.

**Sync log (17p)**
- Needs attention cards first, with their choices (O-4).
- Then waiting items, including the signed-out state with Sign in.
- Then sent items.

**Install**
- iPhone guide (17q).
- Android install prompt.
- The shortcuts (17r) come from the manifest (O-7); add a short Android only note.

**Acceptance**: on a device, the Needs attention flow from O-4 is resolved from this screen, and both choices work.

### P-7 Phone app v2 check on Android and iPhone

Area: frontend · Boards: all of 17a–17s · Depends on: P-1 to P-6

**Playwright in Android and iPhone emulation**
- every board's screen side by side with its board;
- airplane mode for Home, Log, review, gym and check-in;
- the app killed during a gym session and resumed;
- a conflict resolved;
- an expired sign-in with queued changes;
- review and gym results equal on the web (same-number tests).

**Manual, on a real Android phone and an installed iPhone**, with the results written in the PR:
- Wake Lock in the gym;
- rest sound, flash and vibration (Android);
- shortcuts;
- push.

**Fail on:**
- browser dialogs;
- console errors;
- text under 11 px;
- touch targets under 44 px;
- any value differing from the web.

Screenshots are saved to docs/pwa/qa/<date>/sprint-p/.

**Acceptance**: all checks pass, and the device notes and screenshots are attached.
