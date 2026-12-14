"""#2124 Sprint H QA. Reuses the in-process Sprint G harness (no live HTTP: TestClient serves pages, /api/* is seeded)."""
import sys
from pathlib import Path

import pytest

G = Path(__file__).resolve().parents[1] / "e2e_sprint_g"
sys.path.insert(0, str(G))
import harness as H  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e_sprint_h"))
from hseed import HSeed  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="session")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:
            pytest.skip("chromium not installed: %s" % exc)
        yield b
        b.close()


@pytest.fixture(scope="session")
def client():
    return H.authed_client()


@pytest.fixture
def env(browser, client):
    seed = HSeed()
    ctx, state = H.make_context(browser, client, seed)
    page = ctx.new_page()
    H.watch(page, state)
    dialogs = state["dialogs"] = []
    page.on("dialog", lambda d: (dialogs.append(d.type), d.dismiss()))
    yield page, seed, state, ctx
    ctx.close()


def tr(n, base):
    return [{"value": base + k} for k in range(n)]


class HomeSeed(HSeed):
    """Home v4 payload matching the Sat 12 Dec 2026 figures (seeded; no dev DB)."""

    def api(self, method, path, query, body):
        if path == "/api/home/revamp":
            return 200, {
                "header": {"display_name": "Zeal", "line": "Sat 12 Dec"},
                "chips": {"review_count": 2, "chips": [{"id": "weekly_checkin", "label": "x"}],
                          "sync": {"stryd": "green", "strava": "amber"}},
                "kpis": {
                    "fitness": {"value": 38, "trend": tr(8, 30)}, "fatigue": {"value": 37, "trend": tr(8, 40)},
                    "freshness": {"value": 1, "trend": tr(8, -3)},
                    "week": {"totals": {"done_tss": 107}}, "race": {"name": "Half", "days_to_race": 42},
                    "lines": {"fitness": "+5 vs last week", "fatigue": "-3", "freshness": "balanced",
                              "week": {"of": 196, "pct": 55, "sub": "on track"}, "race": {"pct": 40, "sub": "6 weeks"},
                              "weight": {"value": 71.2, "trend": tr(8, 70), "sub": "-0.4 kg"}},
                },
            }
        return super().api(method, path, query, body)


@pytest.fixture
def home(browser, client):
    seed = HomeSeed()
    ctx, state = H.make_context(browser, client, seed)
    page = ctx.new_page()
    H.watch(page, state)
    dialogs = state["dialogs"] = []
    page.on("dialog", lambda d: (dialogs.append(d.type), d.dismiss()))
    yield page, state, ctx
    ctx.close()
