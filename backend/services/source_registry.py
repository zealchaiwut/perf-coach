"""One registry of workout sources (#2396).

Every module that used to hard-code "strava"/"stryd" reads from here instead.
A workout's sources are its rows in `workout_source_links`; the legacy
`workouts.source` text ("strava,stryd", "both") and the old strava/stryd pk
columns stay readable until every reader has moved.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

KINDS = ("watch", "app", "sensor", "file")


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    kind: str  # watch | app | sensor | file (manual has kind "app")
    gives: tuple[str, ...]  # what it can give
    sync: str | None  # worker job name, or None when it is not synced
    activity_table: str | None = None
    # Legacy workouts column that links to this source's activity row.
    legacy_pk_column: str | None = None
    syncable: bool = True


SOURCES: dict[str, Source] = {s.key: s for s in (
    Source("garmin", "Garmin", "watch",
           ("distance", "duration", "heart_rate", "power", "cadence", "climb", "laps", "streams"),
           "garmin_sync", "garmin_activities"),
    Source("stryd", "Stryd", "sensor",
           ("power", "cadence", "form_metrics", "splits", "streams", "tss"),
           "stryd_sync", "stryd_activities", "stryd_activity_pk"),
    Source("strava", "Strava", "app",
           ("distance", "duration", "heart_rate", "elevation", "laps", "splits", "streams"),
           "strava_sync", "strava_activities", "strava_activity_pk"),
    Source("file", "File import", "file",
           ("distance", "duration", "heart_rate", "streams"), None, None, None, False),
    Source("manual", "Manual", "app", (), None, None, None, False),
)}

# Older merged text values that are still read (never written for new rows).
LEGACY_BOTH = "both"
JOIN_SEP = ","
LINK_RULES = ("rule", "user")

# Merge order for combined values; keeps "strava,stryd" byte-identical for old pairs.
_MERGE_ORDER = ("strava", "stryd", "garmin", "file")


def keys() -> tuple[str, ...]:
    return tuple(SOURCES)


def synced_keys() -> tuple[str, ...]:
    """Sources that pull activities, in merge order."""
    return tuple(k for k in _MERGE_ORDER if SOURCES[k].syncable)


def get(key: str) -> Source | None:
    return SOURCES.get(key)


def name(key: str) -> str:
    s = SOURCES.get(key)
    return s.name if s else key


def sync_job(key: str) -> str | None:
    s = SOURCES.get(key)
    return s.sync if s else None


def parse_source(value: str | None) -> set[str]:
    """Registry keys named by a legacy `workouts.source` text value."""
    if not value:
        return set()
    text_ = str(value).replace(LEGACY_BOTH, JOIN_SEP.join(("strava", "stryd")))
    return {p.strip() for p in text_.split(JOIN_SEP) if p.strip() in SOURCES}


def join_sources(found: Iterable[str]) -> str | None:
    """Text for `workouts.source` from a set of keys (stable order)."""
    ks = set(found)
    ordered = [k for k in _MERGE_ORDER if k in ks]
    if "manual" in ks and not ordered:
        return "manual"
    return JOIN_SEP.join(ordered) or None


def valid_source_values() -> frozenset[str]:
    """Every value `workouts.source` / the API accepts: single keys, pairs
    in both orders, and the legacy `both`."""
    vals = set(SOURCES) | {LEGACY_BOTH}
    syn = synced_keys()
    for a in syn:
        for b in syn:
            if a != b:
                vals.add(f"{a}{JOIN_SEP}{b}")
    return frozenset(vals)


def merge_source(current: str | None, new_source: str) -> str:
    """Fold `new_source` into a workout's source text (manual wins)."""
    if not current or current == new_source:
        return new_source
    if current == "manual":
        return current
    have = parse_source(current) | {new_source}
    joined = join_sources(have) or new_source
    # The text column only holds single keys and pairs; with three or more
    # sources the links table is the truth, so keep the text as it was.
    return joined if joined in valid_source_values() else current


def check_constraint_sql() -> str:
    vals = ", ".join(f"'{v}'" for v in sorted(valid_source_values()))
    return f"source IS NULL OR source IN ({vals})"


# ── Links (workout_source_links) ────────────────────────────────────────────

def link_row_id(workout, source: str):
    """The source row id a workout holds for `source` in its legacy pk column."""
    s = SOURCES.get(source)
    col = s.legacy_pk_column if s else None
    return getattr(workout, col, None) if col else None


def sync_links(session, workouts, joined_by: str = "rule") -> int:
    """Make `workout_source_links` match the legacy pk columns of `workouts`
    (insert missing rows, drop links whose pk column was cleared). Call after
    a flush so every workout has an id. Returns how many rows were added."""
    from backend.models import WorkoutSourceLink

    added = 0
    for w in workouts:
        if getattr(w, "id", None) is None:
            continue
        have = {
            l.source: l for l in
            session.query(WorkoutSourceLink).filter(WorkoutSourceLink.workout_id == w.id)
        }
        for key, s in SOURCES.items():
            if not s.legacy_pk_column:
                continue
            rid = getattr(w, s.legacy_pk_column, None)
            cur = have.get(key)
            if rid is None:
                if cur is not None:
                    session.delete(cur)
            elif cur is None:
                session.add(WorkoutSourceLink(workout_id=w.id, source=key, source_row_id=rid, joined_by=joined_by))
                added += 1
            elif cur.source_row_id != rid:
                cur.source_row_id = rid
    return added


def sources_from_links(session, workout_ids) -> dict:
    """{workout_id: set of source keys} read from the links table."""
    from backend.models import WorkoutSourceLink

    out: dict = {}
    ids = list(workout_ids)
    if not ids:
        return out
    for wid, src in session.query(WorkoutSourceLink.workout_id, WorkoutSourceLink.source).filter(
        WorkoutSourceLink.workout_id.in_(ids)
    ):
        out.setdefault(wid, set()).add(src)
    return out


def values_with(key: str) -> list[str]:
    """Every `workouts.source` text value that includes `key`."""
    return sorted(v for v in valid_source_values() if key in parse_source(v))


def active_sync_keys() -> tuple[str, ...]:
    """Synced sources that are switched on now. Garmin joins only when
    GARMIN_SYNC_ENABLED is set, so a Strava+Stryd user sees no change."""
    import os
    on_garmin = os.getenv("GARMIN_SYNC_ENABLED", "0").strip().lower() in ("1", "true", "yes", "on")
    return tuple(k for k in synced_keys() if k != "garmin" or on_garmin)


def is_synced_source(value: str | None) -> bool:
    """True when `value` is exactly one synced source key (not manual/file)."""
    return (value or "").lower() in synced_keys()


# Column holding the provider's own activity id, per activity table.
_EXTERNAL_ID_COLUMN = {
    "strava": ("StravaActivity", "strava_activity_id"),
    "stryd": ("StrydActivity", "stryd_activity_id"),
    "garmin": ("GarminActivity", "garmin_activity_id"),
}


def external_id(session, source: str, row_id) -> str | None:
    """The provider's activity id (as text) for a source row, or None."""
    spec = _EXTERNAL_ID_COLUMN.get(source)
    if not spec or row_id is None:
        return None
    from backend import models
    row = session.get(getattr(models, spec[0]), row_id)
    return None if row is None else str(getattr(row, spec[1]))


def external_id_of_act(source: str, act) -> str:
    return str(getattr(act, _EXTERNAL_ID_COLUMN[source][1]))


def workout_source_rows(session, workout) -> dict:
    """{source: source_row_id} for a workout: its links, plus the legacy pk
    columns for rows not yet backfilled."""
    from backend.models import WorkoutSourceLink
    out = {
        l.source: l.source_row_id
        for l in session.query(WorkoutSourceLink).filter(WorkoutSourceLink.workout_id == workout.id)
    }
    for key, s in SOURCES.items():
        if s.legacy_pk_column and key not in out:
            rid = getattr(workout, s.legacy_pk_column, None)
            if rid is not None:
                out[key] = rid
    return out
