"""#2207 acceptance: neon.tech host + no ALLOW_NEON_TESTS => no connection, tests skipped."""
import subprocess
import sys
import textwrap
from pathlib import Path

from tests import _neon_guard as g

UAT_VAR = "DATABASE_URL" + "_UAT"
NEON = "postgresql://u:p@ep-x-123.us-east-2.aws.neon.tech/db"


def test_guard_active_for_neon_url():
    assert g.guard_active({UAT_VAR: NEON})
    assert g.guard_active({"TEST_DATABASE_URL": NEON})


def test_guard_inactive_when_allowed_or_local():
    assert not g.guard_active({UAT_VAR: NEON, "ALLOW_NEON_TESTS": "1"})
    assert not g.guard_active({"DATABASE_URL": "sqlite:///x.db"})
    assert not g.guard_active({"DATABASE_URL": "postgresql://u:p@localhost/db"})


def test_skip_reason_is_clear_and_flags_destructive():
    r = g.skip_reason("metadata.drop_all(engine)", {UAT_VAR: NEON})
    assert "neon.tech" in r and "ALLOW_NEON_TESTS" in r and "destructive" in r


def test_no_connection_attempted_and_tests_skipped(tmp_path):
    """Run a nested pytest with a neon URL; any engine connect would blow up."""
    root = Path(__file__).resolve().parent.parent
    d = tmp_path / "sub"
    d.mkdir()
    (d / "test_live_db.py").write_text(textwrap.dedent("""
        import os
        DB = os.environ["@UAT@"]
        def test_touches_db():
            raise AssertionError("ran against Neon")
    """).replace("@UAT@", UAT_VAR))
    (d / "conftest.py").write_text(textwrap.dedent(f"""
        import sys
        sys.path.insert(0, {str(root)!r})
        import socket
        def _boom(*a, **k):
            raise AssertionError("network connection attempted")
        socket.socket.connect = _boom
        socket.create_connection = _boom
        from tests import _neon_guard
        import pytest
        def pytest_collection_modifyitems(config, items):
            if _neon_guard.guard_active():
                for i in items:
                    src = open(str(i.fspath)).read()
                    if _neon_guard.needs_db(src):
                        i.add_marker(pytest.mark.skip(reason=_neon_guard.skip_reason(src)))
    """))
    import os
    env = {**os.environ, UAT_VAR: NEON}
    env.pop("ALLOW_NEON_TESTS", None)
    out = subprocess.run(
        [sys.executable, "-m", "pytest", str(d), "-rs", "-q", "-c", "/dev/null",
         "--rootdir", str(d), "-p", "no:cacheprovider"],
        capture_output=True, text=True, env=env, cwd=str(d),
    ).stdout
    assert "1 skipped" in out and "neon.tech" in out, out


def test_real_conftest_marks_live_db_test_skipped():
    """The repo conftest hook itself applies the skip."""
    import pytest
    from tests import conftest as c

    class Item:
        fspath = str(Path(__file__).parent / "test_1353_verdict_history.py")
        markers = []
        def add_marker(self, m): self.markers.append(m)

    item = Item()
    import os
    old = os.environ.get(UAT_VAR), os.environ.get("ALLOW_NEON_TESTS")
    os.environ["DATABASE_URL" + "_UAT"] = NEON
    os.environ.pop("ALLOW_NEON_TESTS", None)
    try:
        c.pytest_collection_modifyitems(None, [item])
    finally:
        for k, v in zip((UAT_VAR, "ALLOW_NEON_TESTS"), old):
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
    assert any(m.name == "skip" and "neon.tech" in m.kwargs["reason"] for m in item.markers)


def test_migrations_script_refuses_neon():
    root = Path(__file__).resolve().parent.parent
    import os
    env = {**os.environ, "TEST_DATABASE_URL": NEON}
    env.pop("ALLOW_NEON_TESTS", None)
    r = subprocess.run(["bash", str(root / "scripts/test_migrations.sh")],
                       capture_output=True, text=True, env=env)
    assert r.returncode != 0 and "neon.tech" in r.stderr
