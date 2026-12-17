"""#2109 in-process browser harness: static files and pages are served by FastAPI's TestClient,
every /api/* call is answered from seeded fixtures. No socket is opened to a live server."""
import json
import re
import time
import uuid
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "http://app.test"
WS = "2026-12-14"                     # Mon; the board week
NOW_ISO = "2026-12-14T01:00:00Z"      # Mon 14 Dec 2026 08:00 Bangkok: the seeded week starts "today"

FONT_HOSTS = ("fonts.googleapis.com", "fonts.gstatic.com", "cdn.jsdelivr.net")


def day(i):
    return "2026-12-%02d" % (14 + i)


def item(pid, d, name, kind="run", status="planned", tss=40, **kw):
    base = {"id": pid, "planned_date": d, "session_type": kind, "kind": kind, "name": name, "status": status,
            "plan_source": "coach", "estimated_tss": tss, "logged_tss": None, "duration_min": 40, "distance_km": None}
    base.update(kw)
    return base


class Seed:
    """Mutable server state for one test."""

    def __init__(self):
        self.patches, self.posts, self.offline_api = [], [], False
        self.items = {
            "p-moved": item("p-moved", day(2), "Evening Run", status="done", logged_tss=36, workout_id="w-moved",
                            plan_name="Easy 35 min", plan_source="coach", workout_source="strava", duration_min=38, distance_km=5.2),
            "p-part": item("p-part", day(3), "Tempo 3 × 10 min", status="done", logged_tss=45, workout_id="w-part",
                           workout_source="strava", duration_min=35, distance_km=6.0),
            "p-miss": item("p-miss", day(4), "Plyo + heavy calf raise", kind="plyo", status="missed", tss=30),
            "p-inst": item("p-inst", day(5), "Tempo run", status="done", logged_tss=60, workout_id="w-inst",
                           plan_name="Long run 16 km", workout_source="strava", duration_min=45, distance_km=8.0),
            "p-today": item("p-today", day(0), "Easy 30 min", tss=25, duration_min=30),
            "p-move": item("p-move", day(6), "Long run 16 km", tss=90, duration_min=100),
            "s-str": item("s-str", day(0), "Strength A", kind="strength", status="done", logged_tss=30, workout_id="w-str",
                          workout_source="logged", duration_min=45),
        }
        self.dates = {k: v["planned_date"] for k, v in self.items.items()}

    def board(self):
        days = []
        for i in range(7):
            d = day(i)
            its = [deepcopy(v) for v in self.items.values() if v["planned_date"] == d]
            days.append({"date": d, "weekday": i, "label": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][i],
                         "is_preferred_rest": False, "rest_placeholder": False, "items": its})
        vdays = []
        for i in range(7):
            d = day(i)
            cards, ghosts = [], []
            if d == day(2):
                cards.append({"kind": "done", "workout_id": "w-moved", "state": "done", "planned_id": "p-moved",
                              "percent": None, "instead_of": None, "moved_from": {"planned_id": "p-moved", "date": day(1), "label": "Tue 15 Dec"}})
            if d == day(3):
                cards.append({"kind": "done", "workout_id": "w-part", "state": "partial", "planned_id": "p-part", "percent": 58,
                              "instead_of": None, "moved_from": None})
            if d == day(5):
                cards.append({"kind": "done", "workout_id": "w-inst", "state": "instead_of", "planned_id": "p-inst", "percent": None,
                              "instead_of": {"planned_id": "p-inst", "name": "Long run 16 km"}, "moved_from": None})
            if d == day(1):
                ghosts.append({"planned_id": "p-moved", "done_date": day(2), "label": "done Wed →", "workout_id": "w-moved"})
            vdays.append({"date": d, "cards": cards, "ghosts": ghosts})
        return {"week_start": WS, "week_end": day(6), "preferred_rest_days": [], "days": days, "drafts": [], "skipped_count": 0,
                "draft_tss": 0, "rules": {"strength_sessions": 1}, "view": {"days": vdays}, "estimate_baseline": True}

    def week_load(self):
        return {"logged_tss": 171, "planned_tss": 115, "target_tss": 255, "race_tss": 0, "phase": "build", "rules": {"strength_sessions": 1}}

    def week_payload(self, sections=None):
        out = {"week_start": WS}
        out["board"] = self.board()
        out["week_load"] = self.week_load()
        out["warnings"] = {"items": []}
        out["rail"] = {}
        out["road"] = None
        out["upcoming_races"] = []
        return out

    # ---- drawer payloads ----
    def drawer(self, pid):
        base = {"planned_id": pid, "name": self.items[pid]["name"], "planned_date": self.dates[pid], "plan_label": "Tue 15 Dec",
                "state": "planned", "short_reasons": ["tired", "time", "pain", "weather"], "skip_reasons": ["sick", "travel", "coach changed", "other"]}
        if pid == "p-moved":
            base.update(state="done", moved=True, planned_date=day(1), match_reason="Matched by type (easy) and duration (38 vs 35 min), one day later.",
                        total={"text": "38 of 35 min · 36 of 36 TSS"}, name="Easy 35 min")
        elif pid == "p-part":
            base.update(state="partial", percent=58, total={"text": "35 of 60 min · 45 of 78 TSS"})
        elif pid == "p-miss":
            base.update(state="missed", planned_tss=30,
                        days=[{"date": day(5), "label": "Sat 19 Dec", "tss": 74}, {"date": day(0 + 7), "label": "Mon 21 Dec", "tss": 0}],
                        effects={"log": "Week effect: done 171 of 255 target", "move": "Week effect: moves 30 TSS to the day you pick",
                                 "skip": "Week effect: done 168 of 255 target · −15 TSS planned"})
        elif pid == "p-inst":
            base.update(state="instead_of", name="Long run 16 km")
        return base

    def workout(self, wid):
        it = next(v for v in self.items.values() if v.get("workout_id") == wid)
        pid = it["id"]
        if wid == "w-str":
            return {"id": wid, "name": it["name"], "workout_date": it["planned_date"], "workout_type": "strength", "source": "logged",
                    "start_time": None, "plan_match": {}, "strength_board": {"tiles": [], "sections": []}}
        return {"workout": {"id": wid, "name": it["name"], "workout_date": it["planned_date"], "workout_type": "run", "source": "strava",
                            "distance_km": it["distance_km"], "duration_seconds": int((it["duration_min"] or 0) * 60), "tss": it["logged_tss"]},
                "splits": [], "sources": {"strava": {}}, "run_sections": [],
                "plan_match": {"planned_id": pid, "planned_name": it.get("plan_name") or it["name"]}, "tss": it["logged_tss"]}

    # ---- the router ----
    def api(self, method, path, query, body):
        """Return (status, json) or None for a generic empty 200."""
        if path == "/api/plan/revamp-week":
            return 200, self.week_payload()
        if path == "/api/csrf-token":
            return 200, {"csrf_token": "t"}
        if path == "/api/auth/me":
            return 200, {"id": "u", "name": "Test", "is_admin": False}
        m = re.fullmatch(r"/api/planned-sessions/([^/]+)/drawer", path)
        if m and m.group(1) in self.items:
            return 200, self.drawer(m.group(1))
        m = re.fullmatch(r"/api/planned-sessions/([^/]+)", path)
        if m and method == "PATCH":
            d = json.loads(body or "{}").get("planned_date")
            self.patches.append((m.group(1), d))
            self.items[m.group(1)]["planned_date"] = d
            return 200, {"board": self.board(), "week_load": self.week_load()}
        if path == "/api/planned-sessions" and method == "GET":
            d = query.get("from", [""])[0]
            rows = [dict(v, structure={}, run_sections=[]) for v in self.items.values() if v["planned_date"] == d]
            return 200, {"days": [{"date": d, "planned": rows}]}
        m = re.fullmatch(r"/api/workouts/([^/]+)/full", path)
        if m:
            return 200, self.workout(m.group(1))
        m = re.fullmatch(r"/api/workouts/([^/]+)", path)
        if m and m.group(1) in ("w-str",):
            return 200, self.workout(m.group(1))
        if path == "/api/plan/revamp-planned-editor/context":
            return 200, {"session_id": "ed-1", "name": "Strength A", "planned_date": day(0), "week_start": WS, "session_type": "strength",
                         "library": [], "rules": None, "estimate": None, "warnings": [], "session_v2": STRENGTH_JSON}
        if path == "/api/sessions/validate" and method == "POST":
            from backend.services.session_schema import validate_and_derive
            try:
                raw = json.loads(json.loads(body or "{}").get("text") or "null")
            except ValueError:
                return 200, {"ok": False, "errors": [{"line": 1, "message": "not JSON"}]}
            return 200, validate_and_derive(raw)  # the product's own validator
        if path == "/api/mobile/sync":
            self.posts.append(json.loads(body or "{}"))
            return 200, {"ops": [{"status": "applied"} for _ in self.posts[-1].get("ops", [])]}
        if path == "/api/mobile/ping":
            return 200, {"ok": True}
        if path == "/api/mobile/bundle":
            return 200, {"sessions": []}
        return 200, {}


def sec(t, name, exs, **params):
    return {"type": t, "name": name, "params": params, "exercises": exs}


STRENGTH_JSON = {"schema_version": 2, "kind": "strength", "sections": [
    sec("warmup", "Warm-up", [{"name": "Arm circles", "sets": [{"reps": 15}] * 2}], minutes=6),
    sec("straight", "Heavy", [{"name": "Back squat", "sets": [{"reps": 5, "kg": 70}] * 4}], rest_s=120),
    sec("superset", "Superset A", [{"name": "Split squat", "sets": [{"reps": 8, "kg": 16}]}, {"name": "Calf raise", "sets": [{"reps": 12, "kg": 40}]}], rounds=3, rest_s=90),
]}


def make_context(browser, client, seed, width=1440, height=1100):
    """New browser context whose every request is answered in-process."""
    ctx = browser.new_context(viewport={"width": width, "height": height}, service_workers="block")
    state = {"errors": [], "ignore": []}

    def handler(route):
        req = route.request
        url = req.url
        if not url.startswith(ORIGIN):
            return route.fulfill(status=200, content_type="text/css" if "css" in url else "application/javascript", body="")
        path = url[len(ORIGIN):]
        pth, _, qs = path.partition("?")
        if pth.startswith("/api/"):
            if seed.offline_api:
                return route.abort("internetdisconnected")
            from urllib.parse import parse_qs
            res = seed.api(req.method, pth, parse_qs(qs), req.post_data)
            status, payload = res
            return route.fulfill(status=status, content_type="application/json", body=json.dumps(payload),
                                 headers={"Cache-Control": "no-store"})
        r = client.get(path, follow_redirects=False)
        ct = r.headers.get("content-type", "text/plain")
        return route.fulfill(status=r.status_code, headers={"content-type": ct}, body=r.content)

    ctx.route("**/*", handler)
    import datetime as _dt
    ctx.clock.install(time=_dt.datetime(2026, 12, 14, 1, 0, 0, tzinfo=_dt.timezone.utc))
    return ctx, state


def watch(page, state):
    page.on("console", lambda m: state["errors"].append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: state["errors"].append(str(e)))


def real_errors(state):
    return [e for e in state["errors"] if not any(s in e for s in state["ignore"])]


def authed_client():
    from fastapi.testclient import TestClient
    from backend.auth import create_session_cookie
    from backend.main import app
    return TestClient(app, cookies={"session": create_session_cookie(str(uuid.uuid4()), time.time())})
