import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import harness as H  # noqa: E402

pw = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="session")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # browser binary missing
            pytest.skip("chromium not installed: %s" % exc)
        yield b
        b.close()


@pytest.fixture(scope="session")
def client():
    return H.authed_client()


@pytest.fixture
def env(browser, client):
    """(page, seed, state) for the Week page, 1440 px."""
    seed = H.Seed()
    ctx, state = H.make_context(browser, client, seed)
    page = ctx.new_page()
    H.watch(page, state)
    yield page, seed, state, ctx
    ctx.close()


def open_week(page):
    page.goto(H.ORIGIN + "/v2/training/plan")
    page.wait_for_selector(".sc[data-sc-state]", timeout=8000)
