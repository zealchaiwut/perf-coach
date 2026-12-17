"""Single registry of required environment variables (issue #2213).

Names only — values are never read into output. ``docs/release/env.md`` is
generated from ``REQUIRED_ENV`` via ``render_env_doc()`` (see
``python -m backend.config_required --write-doc``).
"""
from __future__ import annotations

import os
from typing import Callable, Mapping

# provider/feature -> (description, required names, "connected" provider key or None)
REQUIRED_ENV: dict[str, dict] = {
    "database": {"label": "Database URLs", "vars": ["DATABASE_URL"], "core": True},
    "session": {"label": "Session auth", "vars": ["SESSION_SECRET"], "core": True},
    "strava": {
        "label": "Strava OAuth",
        "vars": ["STRAVA_CLIENT_ID", "STRAVA_CLIENT_SECRET", "STRAVA_STATE_SECRET"],
    },
    "stryd": {"label": "Stryd credentials", "vars": ["STRYD_FERNET_KEY"]},
    "google_drive": {
        # Drive sleep import is unused; its secrets matter only when the sync is on (#2204).
        "label": "Google Drive sleep sync (only when DRIVE_SLEEP_SYNC_ENABLED=1)",
        "vars": ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_STATE_SECRET", "OAUTH_FERNET_KEY"],
        "when": "DRIVE_SLEEP_SYNC_ENABLED",
    },
    "llm": {
        "label": "LLM transport (only when LLM_COACH_ENABLED=true)",
        "vars": ["GLM_API_KEY"],
        "when": "LLM_COACH_ENABLED",
        "alt_any": ["GLM_API_KEY", "GROQ_API_KEY", "CEREBRAS_API_KEY"],
    },
    "hermes": {"label": "Hermes", "vars": ["HERMES_BASE_URL"], "optional": True},
    "revamp_ui": {"label": "REVAMP_UI flag", "vars": ["REVAMP_UI"], "optional": True},
    "web_push": {
        "label": "Web Push (VAPID keys; push stays off without them)",
        "vars": ["VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT"],
        "optional": True,
    },
    "worker": {"label": "Compute worker", "vars": ["WORKER_SHARED_SECRET", "WORKER_BASE_URL"], "optional": True},
}

_TRUTHY = ("1", "true", "yes", "on")


def _present(env: Mapping[str, str], name: str) -> bool:
    return bool((env.get(name) or "").strip())


def missing_for(key: str, env: Mapping[str, str] | None = None) -> list[str]:
    """Names missing for one provider/feature (empty list = ok)."""
    env = os.environ if env is None else env
    spec = REQUIRED_ENV[key]
    when = spec.get("when")
    if when and (env.get(when) or "").strip().lower() not in _TRUTHY:
        return []
    if key == "database" and (
        _present(env, "DATABASE_URL")
        or _present(env, "DATABASE_URL_UAT")
        or _present(env, "DATABASE_URL_PRD")
    ):
        return []
    alt = spec.get("alt_any")
    if alt:
        return [] if any(_present(env, n) for n in alt) else [spec["vars"][0]]
    return [n for n in spec["vars"] if not _present(env, n)]


def config_report(env: Mapping[str, str] | None = None) -> dict:
    """{key: {"status": "ok"|"missing", "missing": [names], "optional": bool}} — names only."""
    out = {}
    for key, spec in REQUIRED_ENV.items():
        miss = missing_for(key, env)
        out[key] = {
            "status": "missing" if miss else "ok",
            "missing": miss,
            "optional": bool(spec.get("optional")),
        }
    return out


def all_names() -> list[str]:
    seen: list[str] = []
    for spec in REQUIRED_ENV.values():
        for n in spec["vars"] + spec.get("alt_any", []):
            if n not in seen:
                seen.append(n)
    return seen


def render_env_doc() -> str:
    lines = [
        "# Required environment variables",
        "",
        "<!-- Generated from backend/config_required.py — do not edit by hand. -->",
        "<!-- Regenerate: python -m backend.config_required --write-doc -->",
        "",
        "| Feature | Variables | Required |",
        "|---|---|---|",
    ]
    for spec in REQUIRED_ENV.values():
        names = ", ".join(f"`{n}`" for n in dict.fromkeys(spec["vars"] + spec.get("alt_any", [])))
        req = "optional" if spec.get("optional") else ("when " + f"`{spec['when']}`" if spec.get("when") else "yes")
        lines.append(f"| {spec['label']} | {names} | {req} |")
    lines.append("")
    return "\n".join(lines)


def log_startup_check(
    log,
    connected: Callable[[str], bool],
    env: Mapping[str, str] | None = None,
) -> dict[str, list[str]]:
    """Log an error per provider that a user has connected but whose secrets are missing."""
    problems: dict[str, list[str]] = {}
    for key in ("strava", "stryd", "google_drive"):
        miss = missing_for(key, env)
        if not miss:
            continue
        try:
            if not connected(key):
                continue
        except Exception:
            continue
        problems[key] = miss
        log.error("config: %s is connected but missing env vars: %s", key, ", ".join(miss))
    return problems


if __name__ == "__main__":
    import sys
    from pathlib import Path

    if "--write-doc" in sys.argv:
        Path(__file__).resolve().parent.parent.joinpath("docs/release/env.md").write_text(render_env_doc())
    else:
        print(render_env_doc())
