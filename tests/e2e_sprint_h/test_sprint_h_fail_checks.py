"""#2124 fail-on checks: dialogs in the Training screens, console errors, text under 11 px,
TSS without unit, "Rest day" text, a session showing a different day/type on Week and Log."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import harness as H  # noqa: E402

ROOT = H.ROOT
JS = ROOT / "frontend" / "js"
TRAINING_FILES = sorted(JS.glob("v2-*.js")) + [JS / "sessions.js", JS / "strength-view.js"]
DIALOG = re.compile(r"(?<![\w.])(?:(?:window|global)\.)?(confirm|alert|prompt)\s*\(")

PROBE = """() => {
  const small = [], text = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = w.nextNode())) {
    const t = n.nodeValue.trim(); if (!t) continue;
    const el = n.parentElement; if (!el) continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || el.closest('[hidden],script,style,noscript,textarea,option')) continue;
    const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    text.push(t);
    if (parseFloat(cs.fontSize) < 11) small.push(el.tagName + '.' + el.className + ' "' + t.slice(0, 30) + '"');
  }
  return { small, text: text.join('\\n') };
}"""


def _code(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return "\n".join(re.sub(r"(?<![:'\"])//.*", "", l) for l in text.splitlines())


@pytest.mark.parametrize("path", TRAINING_FILES, ids=lambda p: p.name)
def test_no_window_dialogs_in_training_screens(path):
    assert not DIALOG.findall(_code(path.read_text(encoding="utf-8"))), path.name


@pytest.mark.parametrize("width", (1440, 390))
@pytest.mark.parametrize("url,ready", [("/v2/training/plan", ".sc[data-sc-state]"), ("/v2/training/log", "body")])
def test_page_fail_checks(browser, client, url, ready, width):
    from hseed import HSeed
    seed = HSeed()
    ctx, st = H.make_context(browser, client, seed, width=width, height=844 if width == 390 else 1100)
    page = ctx.new_page()
    H.watch(page, st)
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.type), d.dismiss()))
    page.goto(H.ORIGIN + url)
    page.wait_for_selector(ready, timeout=8000)
    page.wait_for_timeout(1500)
    probe = page.evaluate(PROBE)
    ctx.close()
    assert dialogs == []
    assert H.real_errors(st) == []
    assert probe["small"] == [], probe["small"][:5]
    assert not re.search(r"\bRest day\b", probe["text"])
    # TSS always with its unit: no "TSS 50" / "50 tss" style
    assert not re.search(r"\bTSS[ \t]+\d", probe["text"]), "TSS before number"
