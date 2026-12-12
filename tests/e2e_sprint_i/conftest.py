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


def open_week(page):
    page.goto(H.ORIGIN + "/v2/training/plan")
    page.wait_for_selector(".sc[data-sc-state]", timeout=8000)
