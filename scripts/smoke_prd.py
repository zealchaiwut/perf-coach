#!/usr/bin/env python3
"""Post-deploy smoke test (#2224). Read-only checks plus one reversible write.

Usage:
  SMOKE_USER=... SMOKE_PASSWORD=... scripts/smoke_prd.py http://host:9001
Exit code 1 if any check fails. The only write is a test weight entry that is
deleted again in the same run. Tests drive run_smoke() with a TestClient.
"""
from __future__ import annotations

import os
import sys
import time
from datetime import date, timedelta

BUDGET_S = 3.0  # per-request wall budget for the page endpoints


def _find(obj, key):
    """First value for ``key`` anywhere in a JSON payload, else None."""
    if isinstance(obj, dict):
        if key in obj and not isinstance(obj[key], (dict, list)):
            return obj[key]
        for v in obj.values():
            r = _find(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find(v, key)
            if r is not None:
                return r
    return None


def run_smoke(client, *, budget_s: float = BUDGET_S, today: date | None = None, write: bool = True) -> list[dict]:
    today = today or date.today()
    mon = today - timedelta(days=today.weekday())
    results: list[dict] = []

    def rec(name, ok, detail=""):
        results.append({"name": name, "ok": bool(ok), "detail": detail})

    def timed(name, path, params=None):
        t0 = time.perf_counter()
        try:
            r = client.get(path, params=params)
        except Exception as exc:  # noqa: BLE001
            rec(name, False, f"error {exc}")
            return None
        dt = time.perf_counter() - t0
        ok = r.status_code == 200 and dt <= budget_s
        rec(name, ok, f"{r.status_code} in {dt:.2f}s (budget {budget_s:.1f}s)")
        try:
            return r.json() if r.status_code == 200 else None
        except ValueError:
            return None

    # Providers connected
    for p in ("strava", "stryd"):
        r = client.get(f"/api/{p}/status")
        rec(f"provider:{p}", r.status_code == 200 and r.json().get("connected") is True, f"{r.status_code}")

    # Screens
    home = timed("home", "/api/home/revamp")
    week = timed("week", "/api/planned-sessions",
                 {"from": mon.isoformat(), "to": (mon + timedelta(days=6)).isoformat(), "include_drafts": "true"})
    log = timed("log", "/api/workouts", {"from": (today - timedelta(days=28)).isoformat(), "to": today.isoformat()})
    timed("season", "/api/season")
    timed("status", "/api/sync/status")

    # Done session, draft, race drawer
    if isinstance(log, list) and log:
        rec("done-session", True, f"{len(log)} workouts in last 28 days")
    else:
        rec("done-session", False, "no workouts in last 28 days")
    sessions = []
    if week is not None:
        for d in (week.get("days") if isinstance(week, dict) else None) or []:
            sessions += d.get("planned") or []
    draft = next((s for s in sessions if s.get("is_draft") or s.get("status") == "draft"), None)
    if draft and (draft.get("id") or draft.get("planned_id")):
        sid = draft.get("id") or draft.get("planned_id")
        r = client.get(f"/api/planned-sessions/{sid}/drawer")
        rec("draft-drawer", r.status_code == 200, f"{r.status_code}")
    else:
        rec("draft-drawer", False, "no draft session found in this week")
    r = client.get("/api/races")
    races = r.json() if r.status_code == 200 else []
    races = races.get("races", races) if isinstance(races, dict) else races
    rec("race-list", r.status_code == 200 and bool(races), f"{r.status_code}, {len(races or [])} races")

    # Same number on two screens (today's CTL/ATL: Home vs the load owner)
    cur = ((((home or {}).get("trends") or {}).get("range") or {}).get("fitness") or {}).get("current") or {}
    r = client.get("/api/training-load/current")
    own = r.json() if r.status_code == 200 else {}
    for k in ("ctl", "atl"):
        a, b = cur.get(k), own.get(k)
        if a is None or b is None:
            rec(f"numbers:{k}", False, f"missing (home={a}, owner={b})")
        else:
            rec(f"numbers:{k}", float(a) == float(b), f"home={a} owner={b}")

    # One reversible write
    if write:
        h = {"X-CSRF-Token": client.cookies.get("csrf-token", "")}
        r = client.post("/api/weight-entries", headers=h, json={"entry_date": today.isoformat(), "weight_kg": 80.0, "notes": "smoke"})
        if r.status_code == 201:
            eid = r.json().get("id")
            d = client.delete(f"/api/weight-entries/{eid}", headers=h)
            rec("write:weight-roundtrip", d.status_code in (200, 204), f"create 201, delete {d.status_code}")
        else:
            rec("write:weight-roundtrip", False, f"create {r.status_code}")
    return results


def main() -> int:
    import httpx

    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    c = httpx.Client(base_url=sys.argv[1].rstrip("/"), timeout=30)
    r = c.post("/api/auth/login", json={"username": os.environ.get("SMOKE_USER", ""),
                                        "password": os.environ.get("SMOKE_PASSWORD", "")})
    if r.status_code != 200:
        print(f"FAIL login {r.status_code}")
        return 1
    res = run_smoke(c)
    for x in res:
        print(f"{'PASS' if x['ok'] else 'FAIL'} {x['name']}: {x['detail']}")
    return 0 if all(x["ok"] for x in res) else 1


if __name__ == "__main__":
    sys.exit(main())
