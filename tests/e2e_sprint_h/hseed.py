import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_g"))
import harness as H


class HSeed(H.Seed):
    """Sprint G seed plus two strength sessions: one with no sets, one with a single short set."""

    def __init__(self):
        super().__init__()
        self.items["s-empty"] = H.item("s-empty", H.day(1), "Light strength", kind="strength", status="done", logged_tss=0,
                                       workout_id="w-empty", workout_source="logged", duration_min=20)
        self.items["s-short"] = H.item("s-short", H.day(2), "Quick lift", kind="strength", status="done", logged_tss=8,
                                       workout_id="w-short", workout_source="logged", duration_min=10)
        self.dates = {k: v["planned_date"] for k, v in self.items.items()}


    # #2112 payload: days[].items[] are the cards; done items carry workout_id + state, planned ones planned_id.
    EXTRA = {"p-moved": ("done", {"moved_from": {"planned_id": "p-moved", "date": H.day(1), "label": "Tue 15 Dec"}}),
             "p-part": ("partial", {"percent": 58}),
             "p-inst": ("instead_of", {"instead_of": {"planned_id": "p-inst", "name": "Long run 16 km"}})}

    def board(self):
        days = []
        for i in range(7):
            d = H.day(i)
            its = []
            for k, v in self.items.items():
                if v["planned_date"] != d:
                    continue
                done = v["status"] == "done"
                state, extra = self.EXTRA.get(k, ("done" if done else v["status"], {}))
                tss = v.get("logged_tss") if done else v.get("estimated_tss")
                it = dict(v, id=v.get("workout_id") or k, date=d, state=state, status="done" if done else v["status"],
                          workout_id=v.get("workout_id"), planned_id=k, tss=tss, type_label=v["kind"].title(),
                          run_subtype="easy" if v["kind"] == "run" else None, source=v.get("workout_source") or "coach",
                          sources=[v["workout_source"]] if v.get("workout_source") in ("strava", "stryd") else [],
                          percent=None, moved_from=None, instead_of=None, skip_reason=None)
                it.update(extra)
                its.append(it)
            ghosts = [{"planned_id": "p-moved", "done_date": H.day(2), "label": "done Wed →", "workout_id": "w-moved"}] if d == H.day(1) else []
            days.append({"date": d, "weekday": i, "label": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][i], "state": "planned",
                         "is_preferred_rest": False, "rest_placeholder": False, "items": its, "ghosts": ghosts, "sections": {}})
        return {"week_start": H.WS, "week_end": H.day(6), "preferred_rest_days": [], "days": days, "drafts": [], "skipped_count": 0,
                "draft_tss": 0, "rules": {"strength_sessions": 1}, "view": {"days": days}, "estimate_baseline": True}

    def workout(self, wid):
        if wid == "w-empty":
            return {"id": wid, "name": "Light strength", "workout_date": H.day(1), "workout_type": "strength", "source": "logged",
                    "start_time": None, "plan_match": {"planned_id": "s-empty", "planned_name": "Strength A", "source": "coach"},
                    "strength_board": {"tiles": [], "sections": [], "state": "empty"}}
        if wid == "w-short":
            sec = {"badge": "STRAIGHT", "badgeStyle": "", "name": "Heavy", "meta": "1 set",
                   "rows": [{"label": "", "name": "Back squat", "chips": [{"text": "5 × 40 kg", "status": "ok"}]}]}
            return {"id": wid, "name": "Quick lift", "workout_date": H.day(2), "workout_type": "strength", "source": "logged",
                    "start_time": None, "plan_match": {}, "strength_board": {"tiles": [], "sections": [sec], "state": "done"}}
        return super().workout(wid)

    def api(self, method, path, query, body):
        m = re.fullmatch(r"/api/workouts/(w-empty|w-short)", path)
        if m and method == "GET":
            return 200, self.workout(m.group(1))
        return super().api(method, path, query, body)

    def drawer(self, pid):
        if pid in ("s-empty", "s-short", "s-str"):
            return {"planned_id": pid, "name": self.items[pid]["name"], "planned_date": self.dates[pid], "state": "done"}
        return super().drawer(pid)


def open_week(page):
    page.goto(H.ORIGIN + "/v2/training/plan")
    page.wait_for_selector(".sc[data-sc-state]", timeout=8000)
