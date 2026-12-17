# perf-coach: UAT capture login

- Date: 2026-12-07
- Sprint label: sprint-161
- Default labels: perf-coach, uat, lookout (plus `backlog`; the `uat` tag is omitted because it collides with the `UAT` state label)
- Sprint goal: Lookout can log in to perf-coach UAT without Google, as a seeded test athlete, so screenshots are captured unattended.
- Depends on: none (Lookout S7 uses it; can run in parallel).
- Status: ready (created, not yet dispatched)

## Context

Lookout UI v2 captures screenshots of the running UAT app on every resync. perf-coach signs in with Google, which cannot be automated reliably. Decision 7 Dec: add a test login that exists only on UAT, for a dedicated test athlete with realistic seeded data, so captures never show real personal training data and never need a human. Production must never expose the route.

## Prompts

```
Add POST /auth/test-login that exists only when the app runs in the UAT environment (a single explicit setting such as APP_ENV=uat; the router is not registered otherwise). It accepts a bearer token compared in constant time with LOOKOUT_UAT_TOKEN from the environment, and on success creates a normal session for the seeded test athlete (never any other user) and returns the same cookie the Google login sets. Rate limit failures and log attempts without the token. AC: with APP_ENV=uat and the right token the response sets a session cookie and GET /api/home works as the test athlete; with a wrong token it returns 401; with any other APP_ENV the route returns 404 and is absent from the OpenAPI schema; a test proves production settings never register it.
---
Add an idempotent seed script for UAT that creates the test athlete and realistic data for screenshots: about 12 weeks of runs with Strava and Stryd duplicates for reconcile, a training plan with planned sessions for the current week, a target race with an estimate, body weight entries and personal records. Data is synthetic (no copy of real activities) and dates are relative to today so pages never look stale; re-running refreshes dates without duplicating rows. Document how to run it on UAT and how to rotate LOOKOUT_UAT_TOKEN. AC: after the seed, Home, Training Log, Plan and Performance, Body and Races pages all show data for the test athlete; running the seed twice leaves the same row counts; the seed refuses to run when APP_ENV is not uat.
```

## Posted issues

| # | Title | Issue |
|---|---|---|
| 1 | UAT-only test login route | #2067 |
| 2 | Seeded test athlete for UAT | #2068 |
