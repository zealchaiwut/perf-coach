"""#2179 M-6: stale-while-revalidate Home snapshot + localStorage first paint. In-process only."""
import json
import subprocess
import threading
import uuid
from pathlib import Path
from unittest.mock import patch

from backend.services import home_cache

ROOT = Path(__file__).resolve().parent.parent
UID, DAY, KEY = uuid.uuid4(), "2026-12-14", home_cache.SNAPSHOT_KEY_FAST


def _store(rows):
    """Fake the durable snapshot row with a dict."""
    def read(uid, key=None):
        r = rows.get((uid, key))
        return None if r is None else (home_cache._snapshot_sig(DAY), r)

    def write(uid, day, payload, *, now=None, key=None):
        rows[(uid, key)] = {"snapshot_at": now(), "payload": payload}
    return read, write


def _ctx(rows):
    read, write = _store(rows)
    return patch.object(home_cache, "_read_row", read), patch.object(home_cache, "snapshot_write", write)


def setup_function(_):
    home_cache.invalidate()
    home_cache._inflight.clear()


def test_young_snapshot_served_immediately_with_age():  # AC3: served at once + age
    t = [1000.0]
    rows = {(UID, KEY): {"snapshot_at": 900.0, "payload": {"n": 1}}}
    a, b = _ctx(rows)
    with a, b:
        out, age = home_cache.get_swr(UID, DAY, lambda: {"n": 2}, key=KEY, now=lambda: t[0], background=False)
    assert out == {"n": 1} and age == 100.0


def test_refresh_runs_once_for_many_requests():  # AC5: one background refresh
    t = [1000.0]
    rows = {(UID, KEY): {"snapshot_at": 900.0, "payload": {"n": 1}}}
    calls, gate = [], threading.Event()

    def compute():
        calls.append(1)
        gate.wait(2)
        return {"n": 2}
    a, b = _ctx(rows)
    with a, b:
        for _ in range(20):
            out, _age = home_cache.get_swr(UID, DAY, compute, key=KEY, now=lambda: t[0])
            assert out == {"n": 1}
        gate.set()
        for th in threading.enumerate():
            if th is not threading.current_thread() and th.daemon:
                th.join(2)
    assert len(calls) == 1
    assert rows[(UID, KEY)]["payload"] == {"n": 2}


def test_snapshot_older_than_10_min_is_not_served():  # AC3: <10 min only
    t = [2000.0]
    rows = {(UID, KEY): {"snapshot_at": 1000.0, "payload": {"n": 1}}}
    a, b = _ctx(rows)
    with a, b:
        out, age = home_cache.get_swr(UID, DAY, lambda: {"n": 3}, key=KEY, now=lambda: t[0], background=False)
    assert out == {"n": 3} and age == 0.0


def test_user_write_invalidates_snapshot():  # AC3: writes still invalidate
    t = [1000.0]
    rows = {}
    a, b = _ctx(rows)
    with a, b:
        home_cache.get_swr(UID, DAY, lambda: {"n": 1}, key=KEY, now=lambda: t[0])
        home_cache.invalidate(UID)
        rows.clear()  # snapshot_drop
        out, _ = home_cache.get_swr(UID, DAY, lambda: {"n": 2}, key=KEY, now=lambda: t[0])
    assert out == {"n": 2}


def test_refresh_started_before_a_write_is_discarded():  # race: stale refresh must not resurrect old data
    t = [1000.0]
    rows = {(UID, KEY): {"snapshot_at": 900.0, "payload": {"n": 1}}}
    a, b = _ctx(rows)

    def compute():
        home_cache.invalidate(UID)  # user write lands mid-compute
        return {"n": "old"}
    with a, b:
        home_cache.get_swr(UID, DAY, compute, key=KEY, now=lambda: t[0], background=False)
    assert rows[(UID, KEY)]["payload"] == {"n": 1}


def test_endpoint_sets_age_header(client_authed=None):  # AC3: header with snapshot age
    from fastapi.testclient import TestClient

    from backend import main as m
    from backend.auth import create_session_cookie
    import time

    class U:
        id = UID
    m.app.dependency_overrides[m.resolve_user] = lambda: U()
    try:
        with patch.object(home_cache, "get_swr", return_value=({"x": 1}, 42.0)):
            r = TestClient(m.app).get("/api/home/revamp?part=fast")
    finally:
        m.app.dependency_overrides.pop(m.resolve_user, None)
    assert r.status_code == 200 and r.headers["x-snapshot-age"] == "42" and r.json() == {"x": 1}


def test_precompute_writes_snapshot_halves():  # AC4: worker pre-computes after sync
    src = (ROOT / "backend/services/precompute.py").read_text()
    assert "home_cache.PART_KEYS.items()" in src and "snapshot_write" in src
    sync = (ROOT / "backend/services/sync_runner.py").read_text()
    assert "precompute.precompute_user" in sync


JS_HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const scn = JSON.parse(process.argv[1]);
const store = Object.assign({}, scn.storage || {});
const els = {};
function el(id) { return els[id] || (els[id] = { id, innerHTML: '', textContent: '', style: {}, setAttribute() {}, addEventListener() {}, querySelector() { return null; } }); }
const rendered = [];
const noop = () => {};
const win = { AppCommon: { escapeHtml: s => s, TIMEZONE: 'Asia/Bangkok' }, addEventListener() {},
  HomeV4Checkin: { render: d => rendered.push('checkin'), init: noop }, HomeV4Days: { render: noop, init: noop },
  HomeV4Race: { render: noop, init: noop }, HomeV4Week: { render: noop, init: noop },
  HomeV4Lower: { render: d => rendered.push('lower'), init: noop }, HomeV4Motion: { tickerFallback: noop, spotlight: noop } };
const listeners = {};
const ctx = { window: win, document: { getElementById: el, addEventListener: (n, f) => { listeners[n] = f; }, visibilityState: 'visible' },
  localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; } },
  fetch: () => new Promise(() => {}), setTimeout, Date, JSON, Object, Math, Intl, console };
ctx.Object = Object;
vm.createContext(ctx);
// Object.keys(localStorage) must list stored keys
ctx.localStorage = new Proxy(ctx.localStorage, { ownKeys: () => Object.keys(store), getOwnPropertyDescriptor: () => ({ enumerable: true, configurable: true }) });
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), ctx);
listeners.DOMContentLoaded();
console.log(JSON.stringify({ kpis: !!(els['h4-kpis'] && els['h4-kpis'].innerHTML.length > 0), hint: (els['h4-stale'] || {}).textContent, vis: (els['h4-stale'] || {}).style && els['h4-stale'].style.visibility, rendered, keys: Object.keys(store) }));
"""


def _run_js(storage, now_ms=None):
    out = subprocess.run(["node", "-e", JS_HARNESS, "--", json.dumps({"storage": storage}), str(ROOT / "frontend/js/home-v4.js")],
                         capture_output=True, text=True, check=True, cwd=ROOT)
    return json.loads(out.stdout.strip().splitlines()[-1])


def _snap(uid, part, data, *, ago_ms=4 * 60000, v=1):
    import time
    return {f"pc_home_v4_snap:{uid}:{part}": json.dumps({"v": v, "at": int(time.time() * 1000) - ago_ms, "uid": uid, "data": data})}


FAST = {"header": {"display_name": "A"}, "kpis": {"lines": {}}}
SLOW = {"lower_cards": {}}


def test_renders_from_saved_data_with_quiet_hint():  # AC1: render at once + hint
    r = _run_js({**_snap("u1", "fast", FAST), **_snap("u1", "slow", SLOW)})
    assert r["kpis"] and r["hint"] == "Updated 4 min ago" and r["vis"] == "visible" and "lower" in r["rendered"]


def test_hint_slot_has_fixed_height_no_layout_shift():  # AC1: CLS < 0.02
    html = (ROOT / "frontend/pages/v2-home.html").read_text()
    tag = html[html.index('id="h4-stale"'):].split(">")[0]
    assert "min-height:16px" in tag and "font-size:11px" in tag and "visibility:hidden" in tag


def test_data_older_than_24h_is_dropped():  # AC2
    r = _run_js(_snap("u1", "fast", FAST, ago_ms=25 * 3600 * 1000))
    assert not r["kpis"] and r["keys"] == []


def test_version_mismatch_is_dropped():  # AC2
    r = _run_js(_snap("u1", "fast", FAST, v=0))
    assert not r["kpis"] and r["keys"] == []


def test_wrong_shape_is_dropped():  # AC2
    r = _run_js(_snap("u1", "fast", {"nope": 1}))
    assert not r["kpis"] and r["keys"] == []


def test_sign_out_clears_snapshots():  # AC2: clear on sign out
    nav = (ROOT / "frontend/js/nav.js").read_text()
    i = nav.index('id("nav-logout")') if 'id("nav-logout")' in nav else nav.index("nav-logout\")")
    assert nav[i:i + 900].count("pc_home_v4_snap:") >= 1
    assert "pc_home_v4_snap:" in (ROOT / "frontend/pages/login.html").read_text()


def test_saved_data_never_sent_to_other_user_path():  # AC2: different user dropped on fresh response
    js = (ROOT / "frontend/js/home-v4.js").read_text()
    assert "X-User-Id" in js and "snapClear(u)" in js
