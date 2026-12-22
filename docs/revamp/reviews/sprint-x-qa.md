# Sprint X — QA of the 22 Dec review fixes (#2319)

Environment: UAT, `http://127.0.0.1:9001`.

**Status: every check below is PENDING OPERATOR CHECK.** The coder run has no
owner login or second test user for UAT (`GET /api/auth/me` returns 401
anonymously), and UAT data must not be edited. Nothing here is marked passed.
No failures have been observed, so none were filed. If the operator finds one,
file it as a new issue linked to sprint-188 / #2319.

Dependencies #2309–#2318 are all CLOSED on GitHub.

Screenshots go in `docs/revamp/reviews/shots/sprint-x/`.

| # | Check | Related issues | Status | Evidence |
|---|-------|----------------|--------|----------|
| 1 | Re-draft the regression week (21–27 Dec, recovery 1 day); show it next to the 22 Dec result | #2309 #2310 #2311 | Pending operator check | — |
| 2 | Normal build week (18–24 Jan) drafted to its km; floors kept; order rules met | #2309 #2310 #2311 | Pending operator check | — |
| 3 | Strength from tagged templates; drawer shows the full prescription | #2312 | Pending operator check | — |
| 4 | Two bars with the correct targets (done / planned / draft on one track) | #2313 | Pending operator check | — |
| 5 | Pills; Refine this session with AI on a kept session; unavailable messages | #2314 #2315 | Pending operator check | — |
| 6 | Season checks collapsed; ladders readable and confirmed; More menu and ⚙ | #2316 #2317 #2318 | Pending operator check | — |
| 7 | Second test user with different settings and no strength history | #2312 #2309 | Pending operator check | — |
| 8 | Timings: draft preview, apply, revamp-week | #2309 | Pending operator check | — |

## Timings (to fill in)

| Operation | Time (s) |
|-----------|----------|
| Draft preview | pending |
| Draft apply | pending |
| revamp-week | pending |

## Notes

- The acceptance criterion is that this doc is committed. The operator
  completes the checks above on UAT with the owner login.
