from sqlalchemy import BigInteger, Boolean, Column, Index, Integer, LargeBinary, String, Numeric, Float, Date, DateTime, Time, ForeignKey, UniqueConstraint, CheckConstraint, text, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import declarative_base, deferred, relationship, validates

from backend.services import source_registry as _source_registry

Base = declarative_base()


def compute_goal_pace(goal_time_seconds, distance_km):
    """Derive goal pace in seconds per kilometre from race time and distance.

    Returns a 2-tuple ``(pace, reason)`` where *pace* is the rounded integer
    pace (seconds per km) and *reason* is ``None`` on success, or a non-empty
    human-readable string explaining why the pace cannot be computed.

    Invalid when either input is ``None``, zero, or negative — in those cases
    the function returns ``(None, reason)`` rather than raising.

    :param goal_time_seconds: Total goal race time in seconds, or ``None``.
    :param distance_km: Race distance in kilometres, or ``None``.
    :returns: ``(int, None)`` on success; ``(None, str)`` on invalid input.
    """
    if goal_time_seconds is None:
        return (None, "goal_time_seconds is required")
    if distance_km is None:
        return (None, "distance_km is required")
    if goal_time_seconds <= 0:
        return (None, "goal_time_seconds must be positive")
    if distance_km <= 0:
        return (None, "distance_km must be positive")
    return (round(goal_time_seconds / distance_km), None)


def derive_goal_pace(goal_time_seconds, distance_km):
    """Backwards-compatible shim — returns just the pace integer (or ``None``).

    Delegates to :func:`compute_goal_pace` and discards the reason string so
    that existing callers that expect a plain ``int | None`` continue to work.
    """
    pace, _ = compute_goal_pace(goal_time_seconds, distance_km)
    return pace


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    name = Column(String(100), nullable=False, unique=True)
    email = Column(String(255), nullable=True)
    is_admin = Column(Boolean, nullable=False, server_default=text("false"))
    is_active = Column(Boolean, nullable=False, server_default=text("true"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    password_hash = Column(Text, nullable=True)
    avatar = Column(LargeBinary, nullable=True)
    avatar_mime = Column(Text, nullable=True)
    height_cm = Column(Numeric(5, 1), nullable=True)
    birth_date = Column(Date, nullable=True)
    # #2299: Boston-qualifier category (men|women|nonbinary). Optional, private; used only to pick a standard.
    athlete_category = Column(String(12), nullable=True)
    # Free-text athlete identity for the coach export payload — training history,
    # constraints, what the athlete is actually trying to do. Kept separate from
    # plan-prefs `notes` (scheduling instructions), and capped in the API layer.
    athlete_context = Column(Text, nullable=True)
    # Last time GET /api/coach/export/paste was served for this user; the export's
    # meta.previous_export_date, so the coach message can skip a season re-check.
    last_coach_export_at = Column(DateTime(timezone=True), nullable=True)
    # Bumped when workouts, plan, races, prefs, body, mobility, or anchors change — derived-cache signature.
    data_version = Column(Integer, nullable=False, server_default=text("0"))


class WeightEntry(Base):
    __tablename__ = "weight_entries"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    entry_date = Column(Date, nullable=False)
    entry_time = Column(Time, nullable=True)
    weight_kg = Column(Numeric(5, 2), nullable=False)
    # Optional weekly bioimpedance reading. Poor at absolute body fat (±5 pts),
    # acceptable at DIRECTION under standardized conditions — direction is the
    # only thing asked of it. Lean mass is derived, never stored, so the two
    # can't disagree. A guard, never a target.
    body_fat_pct = Column(Numeric(4, 1), nullable=True)
    notes = Column(Text, nullable=True)
    source = Column(String(20), nullable=False, server_default=text("'manual'"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint(
            "user_id", "entry_date", "entry_time",
            name="uq_weight_entries_user_date_time",
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_weight_entries_user_entry_date", "user_id", "entry_date"),
        Index(
            "ix_weight_entries_user_date_null_time",
            "user_id",
            "entry_date",
            unique=True,
            postgresql_where=text("entry_time IS NULL"),
        ),
        CheckConstraint(
            "body_fat_pct IS NULL OR (body_fat_pct >= 3 AND body_fat_pct <= 70)",
            name="ck_weight_entries_body_fat_pct_range",
        ),
        CheckConstraint(
            "source IN ('manual', 'imported', 'backfill')",
            name="ck_weight_entries_source_values",
        ),
    )


class WeightTarget(Base):
    __tablename__ = "weight_targets"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    start_weight_kg = Column(Numeric(5, 2), nullable=False)
    start_date = Column(Date, nullable=False)
    target_weight_kg = Column(Numeric(5, 2), nullable=False)
    target_date = Column(Date, nullable=False)
    status = Column(String(20), nullable=False, server_default=text("'active'"))
    ended_at = Column(DateTime(timezone=True), nullable=True)
    end_weight_kg = Column(Numeric(5, 2), nullable=True)
    notes = Column(Text, nullable=True)
    # Folded in from the now-retired weight_plans table (#1604 schema
    # consolidation). phase is informational (cut/bulk/maintain);
    # target_rate_kg_per_week is an optional EXPLICIT weekly-rate override —
    # when unset (the common case; nothing in the UI sets it), consumers fall
    # back to the implied rate derived from start/target weight and date.
    # Negative = losing weight, matching the old weight_plans convention.
    phase = Column(Text, nullable=False, server_default=text("'cut'"))
    target_rate_kg_per_week = Column(Numeric(4, 2), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'achieved', 'abandoned', 'replaced')",
            name="ck_weight_targets_status_values",
        ),
        CheckConstraint(
            "phase IN ('cut', 'bulk', 'maintain')",
            name="ck_weight_targets_phase_values",
        ),
        Index("ix_weight_targets_user_status", "user_id", "status"),
        # Partial unique index — one active target per user; enforced at DB level
        Index(
            "uix_weight_targets_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )


_HABIT_TYPE_VALUES = ("binary", "count", "duration")
_SCHEDULE_TYPE_VALUES = ("daily", "weekly", "times_per_week")


class Habit(Base):
    __tablename__ = "habits"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(200), nullable=False)
    # v2 schema columns (issue #821)
    habit_type = Column(Text, nullable=False, server_default=text("'binary'"))
    target_value = Column(Numeric(12, 4), nullable=True)
    unit = Column(String(50), nullable=True)
    schedule_type = Column(Text, nullable=False, server_default=text("'daily'"))
    schedule_target = Column(Integer, nullable=True)
    active = Column(Boolean, nullable=False, server_default=text("true"))
    display_order = Column(Integer, nullable=False, server_default=text("0"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=True)
    # Legacy columns retained for backward-compat with existing code
    description = Column(Text, nullable=True)
    tracking_type = Column(String(50), nullable=False, server_default=text("'daily_checkmark'"))
    weekly_target = Column(Numeric(10, 2), nullable=True)
    auto_fill_source = Column(String(100), nullable=True)
    icon = Column(String(100), nullable=True)
    color = Column(String(20), nullable=True)
    sort_order = Column(Integer, nullable=False, server_default=text("0"))
    is_archived = Column(Boolean, nullable=False, server_default=text("false"))
    archived_at = Column(DateTime(timezone=True), nullable=True)
    # Focus-aware coaching fields (issue #925)
    minimum_version = Column(Text, nullable=True)
    anchor_event = Column(Text, nullable=True)
    # Three-focus-habit model (issue #924)
    is_focus = Column(Boolean, nullable=True)
    focus_since = Column(DateTime(timezone=True), nullable=True)
    # Section grouping: 'training' or 'general' (issue #1506)
    section = Column(Text, nullable=False, server_default=text("'general'"))
    # Weekly checklist role (WC-05): core counts toward day score; optional never
    # "missed"; off hides without archiving.
    checklist_role = Column(Text, nullable=False, server_default=text("'core'"))

    __table_args__ = (
        CheckConstraint(
            "habit_type IN ('binary', 'count', 'duration')",
            name="ck_habits_habit_type_values",
        ),
        CheckConstraint(
            "schedule_type IN ('daily', 'weekly', 'times_per_week')",
            name="ck_habits_schedule_type_values",
        ),
        CheckConstraint(
            "section IN ('training', 'general', 'checkin')",
            name="ck_habits_section_values",
        ),
        CheckConstraint(
            "checklist_role IN ('core', 'optional', 'off')",
            name="ck_habits_checklist_role",
        ),
        # Same list as the database rule (migration a3c1d97e5b20). A new source needs
        # a migration too; without this copy, tests on model-built tables miss that.
        CheckConstraint(
            "auto_fill_source IS NULL OR auto_fill_source IN ("
            "'workout.zone2_minutes', 'workout.run_count', 'workout.lift_count', "
            "'workout.total_duration_minutes', 'workout.distance_km', "
            "'coach.stretch_daily', 'weight.logged', 'long_run.fuelled', 'sleep.hours_min', "
            "'checkin.exercise', 'checkin.calories', 'checkin.protein', "
            "'checkin.sleep', 'checkin.no_soda', 'checkin.vegetables')",
            name="ck_habits_auto_fill_source",
        ),
        # Partial unique indexes (#1604) closing ensure_goal_habits' check-then-
        # insert race — see goal_habits.py and
        # alembic/versions/becc012af2e6_derive_habit_type_from_tracking_type_.py.
        # Both scoped WHERE is_archived = false so archiving-then-recreating a
        # habit with the same name/source stays legal. Two indexes because
        # goal_habits._find matches by auto_fill_source when the spec has one,
        # else falls back to name — auto_fill_source alone would miss habits
        # like "Protein first" that have none (NULL is never equal to NULL).
        Index(
            "uq_habits_user_id_auto_fill_source_active",
            "user_id",
            "auto_fill_source",
            unique=True,
            postgresql_where=text("is_archived = false AND auto_fill_source IS NOT NULL"),
        ),
        Index(
            "uq_habits_user_id_name_active",
            "user_id",
            "name",
            unique=True,
            postgresql_where=text("is_archived = false"),
        ),
    )

    habit_logs = relationship(
        "HabitLog",
        back_populates="habit",
        cascade="all, delete-orphan",
        order_by="HabitLog.log_date",
    )

    @validates("habit_type")
    def _validate_habit_type(self, key, value):
        if value not in _HABIT_TYPE_VALUES:
            raise ValueError(
                f"habit_type must be one of {_HABIT_TYPE_VALUES}, got {value!r}"
            )
        return value

    @validates("schedule_type")
    def _validate_schedule_type(self, key, value):
        if value not in _SCHEDULE_TYPE_VALUES:
            raise ValueError(
                f"schedule_type must be one of {_SCHEDULE_TYPE_VALUES}, got {value!r}"
            )
        return value

    def effective_schedule_target(self):
        """Return ``(schedule_target, None)`` when set.

        Returns ``(None, reason)`` when ``schedule_target`` is absent so callers
        never need to guard against an unhandled exception.
        """
        if self.schedule_target is None:
            return (None, "schedule_target is not set for this habit")
        return (self.schedule_target, None)


class HabitLog(Base):
    """Habit log entries. For daily_checkmark habits, one row per day checked (value=1). For weekly_count/minutes/quantity habits, one row per logged event with the contributed value. Week aggregation done at read time by summing values where log_week_start matches."""

    __tablename__ = "habit_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    habit_id = Column(UUID(as_uuid=True), ForeignKey("habits.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    log_date = Column(Date, nullable=False)
    value = Column(Numeric(10, 4), nullable=False, server_default=text("1"))
    # v2 column (issue #821)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=True)
    # Legacy columns retained for backward-compat with existing code
    log_week_start = Column(Date, nullable=False)
    notes = Column(Text, nullable=True)
    source = Column(String(50), nullable=False, server_default=text("'manual'"))

    __table_args__ = (
        UniqueConstraint("habit_id", "log_date", name="uq_habit_logs_habit_log_date"),
        Index("ix_habit_logs_habit_id_log_week_start", "habit_id", "log_week_start"),
    )

    habit = relationship("Habit", back_populates="habit_logs")


class Workout(Base):
    __tablename__ = "workouts"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    workout_date = Column(Date, nullable=False)
    name = Column(String(200), nullable=False)
    workout_type = Column(String(50), nullable=False)
    session_v2 = Column(JSONB, nullable=True)  # schema_version 2 session JSON (logged)
    # Optional run subtype (interval | longrun | easy | tempo | race | NULL).
    # Runs keep workout_type='run' so they stay in the full run pipeline; this
    # labels the kind of run for the calendar, volume chart, and Speed feed.
    run_subtype = Column(String(20), nullable=True)
    remarks = Column(Text, nullable=True)
    tss = Column(Float, nullable=True)
    tss_power = Column(Float, nullable=True)
    tss_stryd = Column(Float, nullable=True)
    tss_method_override = Column(String(20), nullable=True)
    tss_source = Column(String(20), nullable=True)
    tss_method = Column(String(20), nullable=True)
    strength_tss_method = Column(String(20), nullable=True)
    session_effort = Column(Integer, nullable=True)
    # #2273: execution score vs the planned ladder step (backend/services/execution.py)
    execution = Column(JSONB, nullable=True)
    # Set when the athlete clicks Done · next / Skip review (#2053); NULL = in review queue.
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    source = Column(String(20), nullable=True)
    strava_activity_url = Column(Text, nullable=True)
    distance_km = Column(Numeric(8, 3), nullable=True)
    duration_seconds = Column(Integer, nullable=True)  # moving time
    # Wall-clock elapsed time (Strava elapsed_time); NULL when not synced (#1876).
    elapsed_time_seconds = Column(Integer, nullable=True)
    avg_hr = Column(Integer, nullable=True)
    max_hr = Column(Integer, nullable=True)
    elevation_m = Column(Integer, nullable=True)
    start_time = Column(DateTime(timezone=True), nullable=True)
    strava_activity_pk = Column(UUID(as_uuid=True), ForeignKey("strava_activities.id", ondelete="SET NULL"), nullable=True)
    stryd_activity_pk = Column(UUID(as_uuid=True), ForeignKey("stryd_activities.id", ondelete="SET NULL"), nullable=True)
    manual_overrides = Column(JSONB, nullable=True)
    zone2_minutes = Column(Integer, nullable=True)
    easy_minutes = Column(Integer, nullable=True)
    # Workout-level Stryd power/cadence/stride aggregates (nullable; manual runs → null).
    avg_power = Column(Integer, nullable=True)
    max_power = Column(Integer, nullable=True)
    np = Column(Integer, nullable=True)
    avg_cadence_spm = Column(Integer, nullable=True)
    avg_stride_m = Column(Numeric(4, 2), nullable=True)
    # Computed speed signal (issue #1048): best short-effort ratio vs threshold.
    speed_signal = Column(Float, nullable=True)
    speed_signal_basis = Column(String(20), nullable=True)
    speed_signal_window_seconds = Column(Integer, nullable=True)
    speed_signal_source = Column(Text, nullable=True)
    # Environmental conditions at time of run (issue #1168).
    temperature_c = Column(Float, nullable=True)
    humidity_pct = Column(Float, nullable=True)
    # Computed endurance signal (issue #1049): aerobic durability metric; runs ≥ 40 min only.
    endurance_signal = Column(Float, nullable=True)
    decoupling_percent = Column(Float, nullable=True)
    efficiency_first_half = Column(Float, nullable=True)
    efficiency_second_half = Column(Float, nullable=True)
    endurance_signal_source = Column(String(20), nullable=True)
    # Flat-equivalent pace for treadmill activities (issue #1219): computed from
    # normalize_treadmill_signal via the Minetti NGP formula. None for outdoor runs.
    flat_equivalent_pace = Column(Float, nullable=True)
    # Did this session take on fuel (gels / drink)? Nullable on purpose: unknown
    # for everything logged before the column existed, and "unknown" must never
    # read as "no". Only consulted for long runs, by the long-run-fuel habit.
    fuelled = Column(Boolean, nullable=True)
    gel_count = Column(Integer, nullable=True)
    first_gel_minute = Column(Integer, nullable=True)
    fluid_level = Column(String(10), nullable=True)
    stomach_ok = Column(Boolean, nullable=True)
    shoe_id = Column(UUID(as_uuid=True), ForeignKey("athlete_shoes.id", ondelete="SET NULL"), nullable=True)
    # Running drills done alongside this session — form drills, strides, skips.
    # A duration only, on purpose: no exercise breakdown and no TSS. Drills ride
    # along with a session rather than being one, so they never claim a skeleton
    # slot or a load budget. Nullable = unknown (logged before the column
    # existed), which must not read as "did no drills".
    drills_minutes = Column(Integer, nullable=True)
    # Self-reported effort feeling (issue #1241): 'hard' | 'ok' | 'easy' | NULL.
    # One shared column tagged from either the Plan tab (matched workout) or the
    # Log tab. Does not affect scores.
    feeling = Column(String(10), nullable=True)
    exercises_json = Column(JSONB, nullable=True)
    recompute_pending = Column(DateTime(timezone=True), nullable=True)
    # #2354: set when this run was merged into another (a soft hide so Undo works).
    # Every ORM query and every load/TSS read skips rows where this is set.
    hidden_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    # Column already exists in the DB; map it so edits can stamp it and the
    # summary/performance cache signature can include MAX(updated_at).
    updated_at = Column(DateTime(timezone=True), nullable=True, onupdate=text("now()"))

    __table_args__ = (
        CheckConstraint("tss IS NULL OR tss >= 0", name="ck_workouts_tss_non_negative"),
        CheckConstraint("tss_source IS NULL OR tss_source IN ('manual', 'calculated', 'stryd', 'power', 'pace', 'hr', 'duration_only')", name="ck_workouts_tss_source_values"),
        CheckConstraint(_source_registry.check_constraint_sql(), name="ck_workouts_source_values"),
        CheckConstraint("distance_km IS NULL OR distance_km >= 0", name="ck_workouts_distance_non_negative"),
        CheckConstraint("duration_seconds IS NULL OR duration_seconds >= 0", name="ck_workouts_duration_non_negative"),
        CheckConstraint("avg_hr IS NULL OR (avg_hr >= 20 AND avg_hr <= 250)", name="ck_workouts_avg_hr_range"),
        CheckConstraint("max_hr IS NULL OR (max_hr >= 20 AND max_hr <= 250)", name="ck_workouts_max_hr_range"),
        CheckConstraint("feeling IS NULL OR feeling IN ('hard', 'ok', 'easy')", name="ck_workouts_feeling_values"),
        CheckConstraint("drills_minutes IS NULL OR (drills_minutes >= 0 AND drills_minutes <= 120)", name="ck_workouts_drills_minutes_range"),
        CheckConstraint(
            "first_gel_minute IS NULL OR (first_gel_minute >= 0 AND first_gel_minute <= 300)",
            name="ck_workouts_first_gel_minute_range",
        ),
        # Matches alembic/versions/c3d4e5f6a7b8_create_workouts_table.py's raw-SQL
        # index (already in the DB) — declared here so autogenerate stays quiet.
        Index("ix_workouts_user_id_workout_date", "user_id", workout_date.desc()),
    )

    exercises = relationship(
        "WorkoutExercise",
        back_populates="workout",
        cascade="all, delete-orphan",
        order_by="WorkoutExercise.display_order",
    )

    splits = relationship(
        "WorkoutSplit",
        back_populates="workout",
        cascade="all, delete-orphan",
        order_by="WorkoutSplit.split_index",
    )

    strava_activity = relationship(
        "StravaActivity",
        foreign_keys="[Workout.strava_activity_pk]",
        lazy="select",
    )

    stryd_activity = relationship(
        "StrydActivity",
        foreign_keys="[Workout.stryd_activity_pk]",
        lazy="select",
    )


class WorkoutMerge(Base):
    """#2354: one merge of a duplicate run into a kept run, with what Undo needs."""

    __tablename__ = "workout_merges"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    primary_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False)
    secondary_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False)
    undo_json = Column(JSONB, nullable=False)
    merged_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    undone_at = Column(DateTime(timezone=True), nullable=True)


class WorkoutDedupeDecision(Base):
    """#2354: a pair the user chose to keep as two runs ('keep_both'); never suggested again."""

    __tablename__ = "workout_dedupe_decisions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    workout_a_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False)
    workout_b_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False)
    decision = Column(String(20), nullable=False, server_default=text("'keep_both'"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "workout_a_id", "workout_b_id", name="uq_workout_dedupe_pair"),
    )


class WorkoutExercise(Base):
    __tablename__ = "workout_exercises"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    workout_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False)
    display_order = Column(Integer, server_default=text("0"), nullable=False)
    # Training-block grouping (Warm-up / Heavy compound / Superset 1 / ...) —
    # same vocabulary as PlannedSession.structure.exercises[].block. Nullable:
    # old rows and ungrouped logs render flat. NOTE: restored after the
    # sprint-104 merge (15db9bb1) dropped this hunk while the DB column
    # (migration 1d5caaeaaa26) and every writer in main.py survived.
    block = Column(String(80), nullable=True)
    name = Column(String(200), nullable=False)
    sets = Column(Integer, nullable=True)
    reps = Column(Integer, nullable=True)
    weight_kg = Column(Numeric(6, 2), nullable=True)
    duration = Column(String(50), nullable=True)
    rpe = Column(Integer, nullable=True)
    distance_km = Column(Numeric(8, 3), nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    avg_hr = Column(Integer, nullable=True)
    sets_json = Column(Text, nullable=True)  # per-set detail for strength builder
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint("sets IS NULL OR sets > 0", name="ck_workout_exercises_sets_positive"),
        CheckConstraint("rpe IS NULL OR (rpe >= 1 AND rpe <= 10)", name="ck_workout_exercises_rpe_range"),
        CheckConstraint("distance_km IS NULL OR distance_km >= 0", name="ck_workout_exercises_distance_non_negative"),
        CheckConstraint("duration_seconds IS NULL OR duration_seconds >= 0", name="ck_workout_exercises_duration_non_negative"),
        CheckConstraint("avg_hr IS NULL OR (avg_hr >= 20 AND avg_hr <= 250)", name="ck_workout_exercises_avg_hr_range"),
    )

    workout = relationship("Workout", back_populates="exercises")


class SessionVersion(Base):
    """Snapshot of canonical strength session JSON at each save (revamp P2-4)."""

    __tablename__ = "session_versions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    workout_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False)
    saved_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    exercises_json = Column(JSONB, nullable=False)
    duration_seconds = Column(Integer, nullable=True)
    session_effort = Column(Integer, nullable=True)
    tss = Column(Float, nullable=True)
    summary_line = Column(Text, nullable=True)

    workout = relationship("Workout", backref="session_versions")

    __table_args__ = (
        Index("ix_session_versions_workout_saved", "workout_id", saved_at.desc()),
    )


class RaceReadinessRecord(Base):
    """#2357: one record per race. Saved live on the day before (source 'live') or calculated later from history.

    checks = the five readiness checks; metrics = fitness, freshness, 4-week average load, longest run, races in
    the last 8 weeks, longest effort in the last 10 days; result = after the race. Owner: race_readiness_records.
    """

    __tablename__ = "race_readiness_records"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    race_id = Column(UUID(as_uuid=True), ForeignKey("races.id", ondelete="CASCADE"), nullable=False)
    source = Column(String(20), nullable=False, server_default=text("'live'"))
    as_of = Column(Date, nullable=False)
    checks = Column(JSONB, nullable=False)
    metrics = Column(JSONB, nullable=False)
    result = Column(JSONB, nullable=True)
    saved_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("race_id", name="uq_race_readiness_records_race"),
        Index("ix_race_readiness_records_user", "user_id"),
        CheckConstraint("source IN ('live', 'calculated_later')", name="ck_race_readiness_records_source"),
    )


class RevampLoadSettings(Base):
    """Per-user revamp block load settings (P3-12)."""

    __tablename__ = "revamp_load_settings"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    a_race_id = Column(UUID(as_uuid=True), ForeignKey("races.id", ondelete="SET NULL"), nullable=True)
    block_start = Column(Date, nullable=True)
    phase = Column(JSONB, nullable=True)
    peak_tss = Column(Float, nullable=True)
    max_consecutive_days = Column(Integer, nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)


class BaseBlock(Base):
    """V-1: a dated Base / Off-season block. Weeks inside it are phase 'base'."""

    __tablename__ = "base_blocks"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    label = Column(String(20), nullable=False, server_default=text("'Base'"))
    # Block-wide edits of the suggested weekly targets, e.g. {"run_count": 5}
    targets = Column(JSONB, nullable=True)
    # Per-week edits keyed by Monday ISO date: {"2027-03-15": {"z2_minutes": 200}}
    week_overrides = Column(JSONB, nullable=True)
    # The A race this block follows (drives the recovery weeks); NULL when manual.
    after_race_id = Column(UUID(as_uuid=True), ForeignKey("races.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (Index("ix_base_blocks_user_start", "user_id", "start_date"),)


class LoadPlanWeekSnapshot(Base):
    """Frozen weekly load target + phase once a block week has started (P3-1)."""

    __tablename__ = "load_plan_week_snapshots"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    week_start = Column(Date, nullable=False)
    target_tss = Column(Float, nullable=False)
    phase = Column(String(20), nullable=False)
    peak_tss = Column(Float, nullable=True)
    settings_fingerprint = Column(String(16), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "week_start", name="uq_load_plan_week_snapshots_user_week"),
    )


class LoadPlanWeek(Base):
    """Applied weekly load targets owned by Performance › Season (V3-3)."""

    __tablename__ = "load_plan_weeks"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    week_start = Column(Date, nullable=False)
    phase = Column(String(32), nullable=False)
    training_tss = Column(Float, nullable=False)
    race_tss = Column(Float, nullable=False, server_default=text("0"))
    target_tss = Column(Float, nullable=False)
    planned_km = Column(Float, nullable=True)
    ctl_end = Column(Float, nullable=True)
    phase_label = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "week_start", name="uq_load_plan_weeks_user_week"),
        Index("ix_load_plan_weeks_user_id", "user_id"),
    )


class PendingExercise(Base):
    """Custom exercise names awaiting admin remap (revamp P2-5)."""

    __tablename__ = "pending_exercises"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    normalized_name = Column(String(200), nullable=False, unique=True)
    display_name = Column(String(200), nullable=False)
    first_seen_workout_id = Column(
        UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="SET NULL"), nullable=True
    )
    occurrence_count = Column(Integer, nullable=False, server_default=text("1"))
    closest_match = Column(String(200), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=True)


class WorkoutSplit(Base):
    __tablename__ = "workout_splits"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    workout_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False)
    split_index = Column(Integer, nullable=False)
    distance_km = Column(Numeric(6, 3), nullable=False)
    duration_seconds = Column(Integer, nullable=False)  # moving time (back-compat)
    # Explicit moving / elapsed per lap (#1876); NULL on rows written before then.
    moving_time_seconds = Column(Integer, nullable=True)
    elapsed_time_seconds = Column(Integer, nullable=True)
    avg_hr = Column(Integer, nullable=True)
    # Per-km Stryd metrics (nullable; manual/Strava-only splits → null).
    avg_power = Column(Integer, nullable=True)
    cadence_spm = Column(Integer, nullable=True)
    stride_length_m = Column(Numeric(4, 2), nullable=True)
    lap_type = Column(String(10), nullable=False, server_default=text("'auto'"))
    intensity_band = Column(String(20), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("workout_id", "split_index", name="uq_workout_splits_workout_split_index"),
        CheckConstraint("lap_type IN ('auto', 'manual')", name="ck_workout_splits_lap_type_values"),
        CheckConstraint(
            "intensity_band IS NULL OR intensity_band IN ('easy', 'steady', 'tempo', 'threshold', 'hard')",
            name="ck_workout_splits_intensity_band_values",
        ),
    )

    workout = relationship("Workout", back_populates="splits")


class DailyMetric(Base):
    __tablename__ = "daily_metrics"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    metric_date = Column(Date, nullable=False)
    resting_hr = Column(Integer, nullable=True)
    hrv = Column(Integer, nullable=True)
    sleep_hours = Column(Numeric(3, 1), nullable=True)
    sleep_quality = Column(Integer, nullable=True)
    energy = Column(Integer, nullable=True)
    mood = Column(Integer, nullable=True)
    notes = Column(Text, nullable=True)
    kcal_intake = Column(Integer, nullable=True)
    lunch_rule = Column(Boolean, nullable=True)
    feet = Column(Integer, nullable=True)
    steps = Column(Integer, nullable=True)
    steps_source = Column(String(20), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "metric_date", name="uq_daily_metrics_user_date"),
        CheckConstraint(
            "resting_hr IS NULL OR (resting_hr >= 20 AND resting_hr <= 200)",
            name="ck_daily_metrics_resting_hr",
        ),
        CheckConstraint(
            "hrv IS NULL OR (hrv >= 0 AND hrv <= 300)",
            name="ck_daily_metrics_hrv",
        ),
        CheckConstraint(
            "sleep_hours IS NULL OR (sleep_hours >= 0 AND sleep_hours <= 24)",
            name="ck_daily_metrics_sleep_hours",
        ),
        CheckConstraint(
            "sleep_quality IS NULL OR (sleep_quality >= 1 AND sleep_quality <= 5)",
            name="ck_daily_metrics_sleep_quality",
        ),
        CheckConstraint(
            "energy IS NULL OR (energy >= 1 AND energy <= 5)",
            name="ck_daily_metrics_energy",
        ),
        CheckConstraint(
            "mood IS NULL OR (mood >= 1 AND mood <= 5)",
            name="ck_daily_metrics_mood",
        ),
        CheckConstraint(
            "kcal_intake IS NULL OR kcal_intake > 0",
            name="ck_daily_metrics_kcal_intake",
        ),
        CheckConstraint(
            "feet IS NULL OR (feet >= 0 AND feet <= 3)",
            name="ck_daily_metrics_feet",
        ),
        CheckConstraint(
            "steps IS NULL OR steps >= 0",
            name="ck_daily_metrics_steps",
        ),
        CheckConstraint(
            "steps_source IS NULL OR steps_source IN ('manual', 'imported')",
            name="ck_daily_metrics_steps_source",
        ),
    )


class FuelSettings(Base):
    """One row per user — the calorie-budget model's inputs (see
    docs/calculations/fuel.md and backend/services/fuel.py). Maintenance is
    an ESTIMATE until the calibrate flow runs (`maintenance_source`); never
    presented as authoritative — see fuel.md §0."""
    __tablename__ = "fuel_settings"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    weight_kg = Column(Numeric(5, 2), nullable=False)
    # Optional manual override, not a workaround: fuel.current_lean_mass_kg()
    # prefers a measured value (from body_fat_pct history) and reports this
    # setting only as its 'setting' fallback tier, ahead of the last-resort
    # 'estimated' weight_kg * 0.76 — an intentional escape hatch for athletes
    # who know their lean mass from a source this app doesn't ingest (DEXA,
    # etc.) (#1604).
    lean_mass_kg = Column(Numeric(5, 2), nullable=True)  # fallback: weight_kg * 0.76
    base_kcal = Column(Integer, nullable=False)
    maintenance_source = Column(Text, nullable=False, server_default=text("'estimated'"))
    deficit_kcal = Column(Integer, nullable=False, server_default=text("300"))
    protein_g_per_kg = Column(Numeric(4, 2), nullable=False, server_default=text("2.0"))
    fat_g = Column(Integer, nullable=False, server_default=text("70"))
    ea_floor = Column(Numeric(5, 2), nullable=False, server_default=text("30.0"))
    run_kcal_per_kg_per_km = Column(Numeric(4, 2), nullable=False, server_default=text("1.0"))
    auto_periodize = Column(Boolean, nullable=False, server_default=text("true"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint("maintenance_source IN ('estimated', 'measured')", name="ck_fuel_settings_maintenance_source"),
        CheckConstraint("deficit_kcal >= 0 AND deficit_kcal <= 750", name="ck_fuel_settings_deficit_kcal"),
        CheckConstraint("protein_g_per_kg >= 0.25 AND protein_g_per_kg <= 2.5", name="ck_fuel_settings_protein_g_per_kg"),
        CheckConstraint("fat_g > 0", name="ck_fuel_settings_fat_g"),
        CheckConstraint("ea_floor > 0", name="ck_fuel_settings_ea_floor"),
        CheckConstraint("run_kcal_per_kg_per_km > 0", name="ck_fuel_settings_run_kcal_per_kg_per_km"),
    )


class FuelEntry(Base):
    """One row per user per day (upsert, not append) — the day's logged food
    against the five tracked rows + a catch-all `other_*` bucket. See
    docs/calculations/fuel.md."""
    __tablename__ = "fuel_entries"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    entry_date = Column(Date, nullable=False)
    meat_g = Column(Integer, nullable=False, server_default=text("0"))
    rice_g = Column(Integer, nullable=False, server_default=text("0"))
    eggs = Column(Integer, nullable=False, server_default=text("0"))
    fruit_g = Column(Integer, nullable=False, server_default=text("0"))
    oil_tsp = Column(Numeric(4, 1), nullable=False, server_default=text("0"))
    other_kcal = Column(Integer, nullable=False, server_default=text("0"))
    other_protein_g = Column(Numeric(6, 1), nullable=False, server_default=text("0"))
    other_carbs_g = Column(Numeric(6, 1), nullable=False, server_default=text("0"))
    other_fat_g = Column(Numeric(6, 1), nullable=False, server_default=text("0"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "entry_date", name="uq_fuel_entries_user_date"),
        Index("ix_fuel_entries_user_date", "user_id", entry_date.desc()),
        CheckConstraint("meat_g >= 0", name="ck_fuel_entries_meat_g"),
        CheckConstraint("rice_g >= 0", name="ck_fuel_entries_rice_g"),
        CheckConstraint("eggs >= 0", name="ck_fuel_entries_eggs"),
        CheckConstraint("fruit_g >= 0", name="ck_fuel_entries_fruit_g"),
        CheckConstraint("oil_tsp >= 0", name="ck_fuel_entries_oil_tsp"),
        CheckConstraint("other_kcal >= 0", name="ck_fuel_entries_other_kcal"),
        CheckConstraint("other_protein_g >= 0", name="ck_fuel_entries_other_protein_g"),
        CheckConstraint("other_carbs_g >= 0", name="ck_fuel_entries_other_carbs_g"),
        CheckConstraint("other_fat_g >= 0", name="ck_fuel_entries_other_fat_g"),
    )


class PersonalRecord(Base):
    __tablename__ = "personal_records"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    track_key = Column(String(100), nullable=False)
    track_name = Column(String(200), nullable=False)
    track_type = Column(String(10), nullable=False)
    value_numeric = Column(Numeric(12, 4), nullable=False)
    achieved_on = Column(Date, nullable=False)
    source = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint("track_type IN ('time', 'weight')", name="ck_personal_records_track_type"),
        CheckConstraint("value_numeric > 0", name="ck_personal_records_value_positive"),
    )


class StrengthPersonalRecord(Base):
    """Current best per (user, exercise_key, rep_band_label).

    When a new PR is set the old weight and its date are preserved in
    previous_weight_kg / previous_achieved_on so clients can show the delta.
    A row is created on first-ever ingest for an exercise; previous_weight_kg
    is NULL for that first record.
    """

    __tablename__ = "strength_personal_records"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    exercise_key = Column(String(200), nullable=False)
    exercise_name = Column(String(200), nullable=False)
    rep_band_label = Column(String(20), nullable=False)
    rep_band_min = Column(Integer, nullable=False)
    rep_band_max = Column(Integer, nullable=False)
    weight_kg = Column(Numeric(6, 2), nullable=False)
    reps = Column(Integer, nullable=False)
    previous_weight_kg = Column(Numeric(6, 2), nullable=True)
    previous_achieved_on = Column(Date, nullable=True)
    achieved_on = Column(Date, nullable=False)
    workout_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="SET NULL"), nullable=True)
    exercise_id = Column(UUID(as_uuid=True), ForeignKey("workout_exercises.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "exercise_key", "rep_band_label", name="uq_strength_pr_user_exercise_band"),
        CheckConstraint("weight_kg > 0", name="ck_strength_pr_weight_positive"),
        CheckConstraint("reps >= 1", name="ck_strength_pr_reps_positive"),
    )


class StrengthRecordAchievement(Base):
    """One row per PR-beating event, written at workout-ingest time.

    Retains enough context to populate the achievements feed and annotate the
    workout-full response without re-deriving history on every read.
    """

    __tablename__ = "strength_record_achievements"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    strength_record_id = Column(UUID(as_uuid=True), ForeignKey("strength_personal_records.id", ondelete="CASCADE"), nullable=False)
    exercise_key = Column(String(200), nullable=False)
    exercise_name = Column(String(200), nullable=False)
    rep_band_label = Column(String(20), nullable=False)
    new_weight_kg = Column(Numeric(6, 2), nullable=False)
    previous_weight_kg = Column(Numeric(6, 2), nullable=True)
    previous_achieved_on = Column(Date, nullable=True)
    achieved_on = Column(Date, nullable=False)
    workout_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="SET NULL"), nullable=True)
    exercise_id = Column(UUID(as_uuid=True), ForeignKey("workout_exercises.id", ondelete="SET NULL"), nullable=True)
    set_index = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))


class StravaToken(Base):
    __tablename__ = "strava_tokens"

    # This sprint uses the DEFAULT user from users table for OAuth flows; user_id column exists for multi-user readiness later.
    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    athlete_id = Column(BigInteger, nullable=False)
    access_token_encrypted = Column(Text, nullable=False)
    refresh_token_encrypted = Column(Text, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    scope = Column(String(255), nullable=True)
    athlete_data = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))


class GoogleOAuthCredentials(Base):
    __tablename__ = "google_oauth_credentials"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    google_sub = Column(String(255), nullable=False)
    email = Column(String(255), nullable=False)
    email_verified = Column(Boolean, nullable=False, server_default=text("false"))
    access_token_encrypted = Column(Text, nullable=False)
    refresh_token_encrypted = Column(Text, nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    id_token_payload = Column(JSONB, nullable=True)
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))


class DriveSleepConnection(Base):
    __tablename__ = "drive_sleep_connections"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    refresh_token_encrypted = Column(Text, nullable=True)
    folder_id = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, server_default=text("'not_connected'"))
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))


class StrydCredentials(Base):
    __tablename__ = "stryd_credentials"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    stryd_email = Column(String(255), nullable=False)
    stryd_password_encrypted = Column(Text, nullable=False)
    session_token = Column(Text, nullable=True)
    session_token_expires_at = Column(DateTime(timezone=True), nullable=True)
    auth_failed_at = Column(DateTime(timezone=True), nullable=True)
    # Stryd athlete id is a UUID string (not numeric like Strava's).
    athlete_id = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))


class StravaActivity(Base):
    __tablename__ = "strava_activities"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    strava_activity_id = Column(BigInteger, nullable=False, unique=True, index=True)
    start_time = Column(DateTime(timezone=True), nullable=False, index=True)
    activity_type = Column(String(50), nullable=False)
    name = Column(String(255), nullable=False)
    distance_km = Column(Numeric(10, 3), nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    elapsed_time_seconds = Column(Integer, nullable=True)  # Strava elapsed_time (#1876)
    avg_hr = Column(Integer, nullable=True)
    max_hr = Column(Integer, nullable=True)
    elevation_m = Column(Integer, nullable=True)
    avg_power_w = Column(Integer, nullable=True)
    max_power_w = Column(Integer, nullable=True)
    avg_cadence = Column(Numeric(6, 2), nullable=True)
    suffer_score = Column(Integer, nullable=True)
    device_name = Column(String(255), nullable=True)
    external_id = Column(String(255), nullable=True)
    is_stryd_synced = Column(Boolean, server_default=text("false"), nullable=False)
    raw_payload = deferred(Column(JSONB, nullable=False))
    # Full-capture blobs — everything Strava exposes per activity (decide what to
    # surface later). detail_payload = /activities/{id}; streams_payload = its /streams.
    detail_payload = deferred(Column(JSONB, nullable=True))
    streams_payload = deferred(Column(JSONB, nullable=True))
    # Promoted scalars from detail_payload (issue #1307): populated at sync time so
    # _strava_source_dict can serve these fields without touching the large detail_payload
    # blob for new rows. NULL means the row was synced before this column was added.
    laps = deferred(Column(JSONB, nullable=True))
    splits_metric = deferred(Column(JSONB, nullable=True))
    best_efforts = deferred(Column(JSONB, nullable=True))
    calories = Column(Integer, nullable=True)
    synced_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        Index("ix_strava_activities_user_start_time", "user_id", "start_time"),
    )


class DailyReadiness(Base):
    __tablename__ = "daily_readiness"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    date = Column(Date, nullable=False)
    score = Column(Numeric(5, 2), nullable=False)
    components = Column(JSONB, nullable=False)
    computed_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    daily_metric_id = Column(
        UUID(as_uuid=True),
        ForeignKey("daily_metrics.id", ondelete="SET NULL"),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_daily_readiness_user_date"),
        CheckConstraint("score >= 0 AND score <= 100", name="ck_daily_readiness_score_range"),
        # Matches the raw-SQL index already in the DB (created by
        # 59a1b2c3d4e5_create_daily_readiness_table.py and its duplicate-head
        # counterpart) — declared here so autogenerate stays quiet. Queried
        # per-day per-user throughout readiness/training-load code.
        Index("ix_daily_readiness_user_date", "user_id", date.desc()),
    )


class StrydActivity(Base):
    __tablename__ = "stryd_activities"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    stryd_activity_id = Column(String(255), nullable=False, unique=True, index=True)
    start_time = Column(DateTime(timezone=True), nullable=False, index=True)
    name = Column(String(255), nullable=True)
    distance_km = Column(Numeric(10, 3), nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    avg_power_w = Column(Integer, nullable=True)
    avg_hr = Column(Integer, nullable=True)
    tss = Column(Integer, nullable=True)
    form_metrics = deferred(Column(JSONB, nullable=True))
    power_zones = Column(JSONB, nullable=True)
    splits = deferred(Column(JSONB, nullable=True))
    streams_payload = deferred(Column(JSONB, nullable=True))
    raw_payload = deferred(Column(JSONB, nullable=False))
    # Computed at sync time by compute_manual_laps; avoids materialising streams_payload
    # on the detail request path (issue #1295).
    manual_laps = deferred(Column(JSONB, nullable=True))
    synced_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    # Treadmill incline extracted from the Stryd raw payload (average_incline field).
    # Present only for treadmill activities; None for outdoor runs.
    grade_percent = Column(Float, nullable=True)

    __table_args__ = (
        Index("ix_stryd_activities_user_start_time", "user_id", "start_time"),
    )


class GarminCredentials(Base):
    """Garmin Personal API key + token for one user. Both are encrypted with
    backend/services/crypto.py and never leave the backend (#2396)."""

    __tablename__ = "garmin_credentials"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    api_key_encrypted = Column(Text, nullable=True)
    token_encrypted = Column(Text, nullable=True)
    api_key_expires_at = Column(DateTime(timezone=True), nullable=True)
    token_expires_at = Column(DateTime(timezone=True), nullable=True)
    state = Column(String(20), nullable=False, server_default=text("'not_connected'"))
    last_error = Column(Text, nullable=True)
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))


class GarminActivity(Base):
    __tablename__ = "garmin_activities"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    garmin_activity_id = Column(String(64), nullable=False)
    start_time = Column(DateTime(timezone=True), nullable=False)
    activity_type = Column(String(50), nullable=True)
    name = Column(String(255), nullable=True)
    distance_km = Column(Numeric(10, 3), nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    elapsed_time_seconds = Column(Integer, nullable=True)
    avg_hr = Column(Integer, nullable=True)
    max_hr = Column(Integer, nullable=True)
    avg_power_w = Column(Integer, nullable=True)
    max_power_w = Column(Integer, nullable=True)
    avg_cadence = Column(Numeric(6, 2), nullable=True)
    elevation_m = Column(Integer, nullable=True)
    device_name = Column(String(255), nullable=True)
    laps = deferred(Column(JSONB, nullable=True))
    raw_payload = deferred(Column(JSONB, nullable=False))
    streams_payload = deferred(Column(JSONB, nullable=True))
    synced_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "garmin_activity_id", name="uq_garmin_activities_user_garmin_id"),
        Index("ix_garmin_activities_user_start_time", "user_id", "start_time"),
    )


class WorkoutSourceLink(Base):
    """Joins a workout to one row per source (#2396). `source_row_id` is the
    row id in that source's activity table (a UUID for strava/stryd/garmin)."""

    __tablename__ = "workout_source_links"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    workout_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False)
    source = Column(String(20), nullable=False)
    source_row_id = Column(UUID(as_uuid=True), nullable=False)
    joined_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    joined_by = Column(String(10), nullable=False, server_default=text("'rule'"))

    __table_args__ = (
        UniqueConstraint("workout_id", "source", name="uq_workout_source_links_workout_source"),
        UniqueConstraint("source", "source_row_id", name="uq_workout_source_links_source_row"),
        CheckConstraint("joined_by IN ('rule', 'user')", name="ck_workout_source_links_joined_by"),
        Index("ix_workout_source_links_workout", "workout_id"),
    )


class RemovedActivity(Base):
    """Tombstone for a synced activity the user removed from their log.

    Keyed by the external activity id so reconcile skips it on future syncs and
    does not recreate the workout. Holds a name/date snapshot for the Removed
    list; deleting the row (restore) lets the next reconcile rebuild the workout.
    """

    __tablename__ = "removed_activities"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    source = Column(String(10), nullable=False)  # 'strava' | 'stryd'
    external_id = Column(String(255), nullable=False)
    workout_name = Column(String(255), nullable=True)
    workout_date = Column(Date, nullable=True)
    removed_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "user_id", "source", "external_id",
            name="uq_removed_activities_user_source_external",
        ),
        Index("ix_removed_activities_user", "user_id"),
    )


class WorkoutFeel(Base):
    __tablename__ = "workout_feel"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    feel_date = Column(Date, nullable=False)
    workout_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="SET NULL"), nullable=True)
    rpe_1_to_10 = Column(Integer, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        Index("ix_workout_feel_user_feel_date", "user_id", "feel_date"),
        CheckConstraint("rpe_1_to_10 >= 1 AND rpe_1_to_10 <= 10", name="ck_workout_feel_rpe_range"),
    )


class SleepImport(Base):
    __tablename__ = "sleep_imports"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    source = Column(String(30), nullable=False)
    source_identifier = Column(String(255), nullable=True)
    import_date = Column(Date, nullable=False)
    raw_data = Column(JSONB, nullable=False)
    parsed_data = Column(JSONB, nullable=True)
    import_status = Column(String(20), nullable=False, server_default=text("'pending'"))
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(
            "source IN ('samsung_health', 'google_fit', 'manual_json', 'ocr_screenshot')",
            name="ck_sleep_imports_source_values",
        ),
        CheckConstraint(
            "import_status IN ('pending', 'parsed', 'merged', 'rejected', 'failed')",
            name="ck_sleep_imports_import_status_values",
        ),
        UniqueConstraint("user_id", "source", "source_identifier", name="uq_sleep_imports_user_source_identifier"),
        Index("ix_sleep_imports_user_import_date", "user_id", "import_date"),
    )


class AppConfig(Base):
    __tablename__ = "app_config"

    key = Column(String(100), primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))


class WorkoutTemplate(Base):
    __tablename__ = "workout_templates"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(200), nullable=False)
    exercises = Column(JSONB, nullable=False)  # legacy, read-only (schema 1)
    session_v2 = Column(JSONB, nullable=True)  # schema_version 2 session JSON
    session_type = Column(String(20), nullable=False, server_default=text("'strength'"))
    tss_estimate = Column(Float, nullable=True)
    # Drafting slot (#2278): strength_a|strength_b|strength_light|plyo_p1..plyo_p4; NULL = untagged.
    slot_tag = Column(String(20), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        Index("ix_workout_templates_user_id", "user_id"),
    )


class UserPreferences(Base):
    __tablename__ = "user_preferences"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE", name="fk_user_preferences_user_id"),
        nullable=False,
        unique=True,
    )
    # Strength-axis anchor lifts (P4-4): [{key, label, target_factor, match: [...]}].
    # NULL = DEFAULT_ANCHOR_LIFTS in backend/services/axis_strength.py.
    anchor_lifts = Column(JSONB, nullable=True)
    # T-6: pain notes written before this moment no longer raise the Week board notice or adjust drafts.
    pain_cleared_at = Column(DateTime(timezone=True), nullable=True)
    ftp_w = Column(Integer, nullable=True)
    ftp_w_source = Column(String(30), nullable=True)
    ftp_w_updated_at = Column(DateTime(timezone=True), nullable=True)
    threshold_hr = Column(Integer, nullable=True)
    threshold_hr_source = Column(String(30), nullable=True)
    threshold_hr_updated_at = Column(DateTime(timezone=True), nullable=True)
    threshold_pace_seconds_per_km = Column(Integer, nullable=True)
    threshold_pace_seconds_per_km_source = Column(String(30), nullable=True)
    threshold_pace_seconds_per_km_updated_at = Column(DateTime(timezone=True), nullable=True)
    max_hr = Column(Integer, nullable=True)
    zone2_hr_min = Column(Integer, nullable=True)
    zone2_hr_min_updated_at = Column(DateTime(timezone=True), nullable=True)
    zone2_hr_max = Column(Integer, nullable=True)
    zone2_hr_max_updated_at = Column(DateTime(timezone=True), nullable=True)
    weekly_zone2_target_min = Column(Integer, nullable=True)
    preferred_units = Column(String(20), nullable=False, server_default=text("'metric'"))
    timezone = Column(String(100), nullable=False, server_default=text("'Asia/Bangkok'"))
    week_start_day = Column(Integer, nullable=False, server_default=text("1"))
    display_name = Column(String(100), nullable=True)
    date_format = Column(String(20), nullable=False, server_default=text("'YYYY-MM-DD'"))
    strength_rpe_max = Column(Integer, nullable=True)
    aerobic_decoupling_threshold = Column(Float, nullable=True)
    # V-5: user-editable easy reference (NULL = median of last 8 weeks of easy laps).
    easy_reference_pace_s_per_km = Column(Integer, nullable=True)
    easy_reference_power_w = Column(Integer, nullable=True)
    # V-4 weight guard: on/off, per-user bands (% body weight / week), optional check-in sleep input.
    weight_guard_enabled = Column(Boolean, nullable=False, server_default=text("true"))
    weight_guard_sleep = Column(Boolean, nullable=False, server_default=text("false"))
    weight_guard_bands = Column(JSONB, nullable=True)
    # #2355: weight-plan speed (0.25 | 0.4 | 0.5 kg/wk, default 0.4) and the daily checklist items (max 4).
    weight_plan_speed_kg_wk = Column(Float, nullable=True)
    checkin_items = Column(JSONB, nullable=True)
    ctl_days = Column(Integer, nullable=True)
    atl_days = Column(Integer, nullable=True)
    scale_constant = Column(Float, nullable=True)
    max_tss = Column(Integer, nullable=True)
    tss_method_default = Column(String(20), nullable=False, server_default=text("'power'"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))


class TrainingLoadSnapshot(Base):
    """The sole persisted CTL/ATL/TSB/ACWR record for a user+date — see
    backend/services/training_load.py's daily_update()/get_snapshot_series()
    and docs/calculations/training-load.md. No other code path may compute
    and independently render these metrics; every consumer reads this row
    (computing it on a cache miss/stale formula_version, then storing it)."""

    __tablename__ = "training_load_snapshots"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    snapshot_date = Column(Date, nullable=False)
    tss_for_day = Column(Integer, nullable=False)
    ctl = Column(Float, nullable=False)
    atl = Column(Float, nullable=False)
    tsb = Column(Float, nullable=False)
    # Acute:Chronic Workload Ratio, from acwr.compute_acwr() over the 35-day
    # window ending this date. Nullable — None when there isn't enough
    # trailing history yet (acwr.py's own _MIN_DAYS guard), same convention
    # every other ACWR consumer already follows.
    acwr = Column(Float, nullable=True)
    # Stamps which formula/constants produced this row (mirrors the
    # tss_method stamping pattern on Workout) — a row whose formula_version
    # doesn't match training_load._FORMULA_VERSION is treated as a cache
    # miss and recomputed, so a change to the EWMA/ACWR math can never
    # silently keep serving stale-shape rows forever.
    formula_version = Column(Text, nullable=True)
    # The per-user EWMA windows this row was computed with (issue #1366 —
    # user-tunable CTL/ATL constants). Nullable: rows predating the feature.
    # NOTE: restored after the sprint-104 merge (15db9bb1) dropped this hunk
    # while migration 3c5bf7cf48ed and training_load.daily_update()'s writes
    # survived — without these, every snapshot upsert dies with
    # CompileError: Unconsumed column names.
    ctl_days = Column(Integer, nullable=True)
    atl_days = Column(Integer, nullable=True)
    # Fingerprint of the target date's own workout rows (count/max(created_at)/
    # max(updated_at)) at compute time — see training_load._day_workout_signature.
    # A stored value that no longer matches the date's current signature means
    # a workout was logged/edited/deleted for that date after this row was
    # cached; get_snapshot_series() treats that as a cache miss and recomputes,
    # instead of serving a snapshot computed before the day's data existed
    # (found live: tss_for_day stuck at 0 for weeks with real workouts,
    # because nothing previously invalidated on data change — only on a
    # formula/calibration change). Nullable: rows predating this column are
    # simply treated as stale on next read (self-heals, no bulk backfill).
    workout_signature = Column(Text, nullable=True)
    computed_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "snapshot_date", name="uq_training_load_snapshots_user_date"),
        Index("ix_training_load_snapshots_user_date", "user_id", "snapshot_date"),
    )


class SyncJob(Base):
    __tablename__ = "sync_jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    source = Column(String(50), nullable=False)
    job_type = Column(String(50), nullable=False)
    status = Column(String(20), nullable=False, server_default=text("'pending'"), default="pending")
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    activities_fetched = Column(Integer, nullable=False, server_default=text("0"), default=0)
    activities_created = Column(Integer, nullable=False, server_default=text("0"), default=0)
    activities_updated = Column(Integer, nullable=False, server_default=text("0"), default=0)
    activities_skipped = Column(Integer, nullable=False, server_default=text("0"), default=0)
    error_message = Column(Text, nullable=True)
    since_date = Column(Date, nullable=True)
    parameters = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        Index("ix_sync_jobs_user_source_started_at", "user_id", "source", "started_at"),
    )


class WorkerJobRun(Base):
    __tablename__ = "worker_job_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    job_type = Column(String(30), nullable=False)  # 'strava_sync'|'stryd_sync'|'backfill'|'banister_refit'
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    status = Column(String(10), nullable=False, server_default=text("'running'"), default="running")  # running|success|error
    phase = Column(String(30), nullable=True)
    items_synced = Column(Integer, nullable=False, server_default=text("0"), default=0)
    error = Column(Text, nullable=True)
    triggered_by = Column(String(10), nullable=False, server_default=text("'manual'"), default="manual")  # manual|schedule
    stats = Column(JSONB, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_worker_job_runs_user_started_at", "user_id", "started_at"),
        Index("ix_worker_job_runs_job_type_started_at", "job_type", "started_at"),
    )


class JobQueue(Base):
    """Neon-backed pull queue: the worker (behind home NAT) claims rows instead
    of being called over HTTP. Separate from worker_job_runs, which stays the
    execution audit trail — this table is the intent/queue. See
    backend/services/job_queue.py (repo) and backend/worker_app.py (poll loop).
    """

    __tablename__ = "job_queue"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    job_type = Column(String(40), nullable=False)  # strava_sync|stryd_sync|backfill|banister_refit|...
    payload = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    status = Column(String(12), nullable=False, server_default=text("'queued'"), default="queued")  # queued|running|done|failed|cancelled
    priority = Column(Integer, nullable=False, server_default=text("0"), default=0)  # lower = sooner
    attempts = Column(Integer, nullable=False, server_default=text("0"), default=0)
    max_attempts = Column(Integer, nullable=False, server_default=text("3"), default=3)
    claimed_by = Column(String(120), nullable=True)  # worker instance id (hostname:pid)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True)
    heartbeat_at = Column(DateTime(timezone=True), nullable=True)
    result = Column(JSONB, nullable=True)
    error = Column(Text, nullable=True)
    worker_job_run_id = Column(UUID(as_uuid=True), ForeignKey("worker_job_runs.id", ondelete="SET NULL"), nullable=True)
    enqueued_by = Column(String(12), nullable=True)  # web|schedule|manual
    dedupe_key = Column(String(200), nullable=True)  # skip re-enqueue while an active row shares this
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        # Claim query: WHERE status='queued' ORDER BY priority, created_at.
        Index("ix_job_queue_claim", "priority", "created_at",
              postgresql_where=text("status = 'queued'")),
        # Stale reaper: WHERE status='running' AND lease_expires_at < now().
        Index("ix_job_queue_lease", "lease_expires_at",
              postgresql_where=text("status = 'running'")),
        # Dedupe lookup for active rows sharing a key.
        Index("ix_job_queue_dedupe", "dedupe_key",
              postgresql_where=text("status IN ('queued', 'running') AND dedupe_key IS NOT NULL")),
    )


class ActivityStream(Base):
    """Per-sample time-series channel data for a workout.

    One row per workout; the absence of a row is the canonical signal that a
    workout has no stream data (e.g. a manual strength session). Each channel
    column is independently nullable — a row may exist with only workout_id and
    source set.

    Worked example::

        from sqlalchemy.orm import Session
        from backend.db import engine
        from backend.models import ActivityStream

        with Session(engine) as session:
            stream = ActivityStream(
                workout_id=some_workout_uuid,
                source="strava",
                sample_interval_seconds=1,
                time_offset_seconds=[0, 1, 2, 3],
                power_w=[250, 260, 245, 255],
                heart_rate_bpm=[145, 147, 146, 148],
            )
            session.add(stream)
            session.commit()
    """

    __tablename__ = "activity_streams"

    workout_id = Column(
        UUID(as_uuid=True),
        ForeignKey("workouts.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    )
    sample_interval_seconds = Column(Integer, nullable=True)
    source = Column(String(20), nullable=True)
    time_offset_seconds = deferred(Column(JSONB, nullable=True))
    power_w = deferred(Column(JSONB, nullable=True))
    heart_rate_bpm = deferred(Column(JSONB, nullable=True))
    pace_seconds_per_km = deferred(Column(JSONB, nullable=True))
    cadence_spm = deferred(Column(JSONB, nullable=True))
    altitude_m = deferred(Column(JSONB, nullable=True))
    latitude = deferred(Column(JSONB, nullable=True))
    longitude = deferred(Column(JSONB, nullable=True))
    channel_attribution = deferred(Column(JSONB, nullable=True))

    __table_args__ = (
        CheckConstraint(
            "source IS NULL OR source IN ('strava', 'stryd', 'merged')",
            name="ck_activity_streams_source_values",
        ),
    )


# Valid priority and status values — referenced by the Race model and migration.
RACE_PRIORITY_VALUES = ("A", "B", "C")
RACE_STATUS_VALUES = ("planned", "done", "abandoned")
RACE_TYPE_VALUES = ("race", "checkpoint")
RACE_ROLE_VALUES = ("a_race", "pb", "long_run", "fun")


def _in_clause(values):
    """Build an SQL IN(...) literal from a tuple of string constants."""
    return ", ".join(f"'{v}'" for v in values)


class Race(Base):
    """A target race entry for a user.

    ``goal_pace_seconds_per_km`` is always the output of :func:`compute_goal_pace`;
    callers must never set it directly.  It is ``NULL`` when either input is
    absent, zero, or negative.
    """

    __tablename__ = "races"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    """Surrogate primary key, auto-generated UUID."""
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    """Owner of this race target; cascades to delete on user removal."""
    name = Column(String(200), nullable=False)
    """Human-readable event name (e.g. 'Boston Marathon 2026')."""
    race_date = Column(Date, nullable=False)
    """Scheduled or actual date of the race."""
    distance_km = Column(Numeric(8, 3), nullable=True)
    """Distance in km. NULL only for a duration-defined checkpoint (issue #1226)."""
    duration_seconds = Column(Integer, nullable=True)
    """Target duration in seconds — set instead of distance for a duration-defined
    checkpoint; NULL for distance-defined races/checkpoints."""
    goal_time_seconds = Column(Integer, nullable=True)
    """Target finish time in seconds; NULL if no goal is set."""
    goal_pace_seconds_per_km = Column(Integer, nullable=True)
    """Derived goal pace (goal_time_seconds / distance_km); always set via compute_goal_pace."""
    priority = Column(String(10), nullable=False, server_default=text("'A'"))
    """Race importance tier — one of RACE_PRIORITY_VALUES ('A', 'B', 'C')."""
    status = Column(String(20), nullable=False, server_default=text("'planned'"))
    """Lifecycle status — one of RACE_STATUS_VALUES ('planned', 'done', 'abandoned')."""
    race_type = Column(String(20), nullable=False, server_default="race")
    """Classification of the effort — one of RACE_TYPE_VALUES ('race', 'checkpoint')."""
    actual_time_seconds = Column(Integer, nullable=True)
    """Recorded finish time in seconds after the race is completed; NULL for future races."""
    role = Column(String(20), nullable=False, server_default=text("'pb'"))
    """Training role — one of RACE_ROLE_VALUES (revamp P6-4)."""
    power_cap_w = Column(Integer, nullable=True)
    """long_run role: average-power cap in watts."""
    addon_distance_km = Column(Numeric(8, 3), nullable=True)
    """long_run role: add-on distance target in km after the race (0 allowed)."""
    goal_band_low_seconds = Column(Integer, nullable=True)
    """a_race role: goal band low (seconds)."""
    goal_band_high_seconds = Column(Integer, nullable=True)
    """a_race role: goal band high (seconds)."""
    addon_workout_id = Column(
        UUID(as_uuid=True),
        ForeignKey("workouts.id", ondelete="SET NULL"),
        nullable=True,
    )
    """Synced run linked as the post-race add-on (revamp P6-4)."""
    workout_id = Column(
        UUID(as_uuid=True),
        ForeignKey("workouts.id", ondelete="SET NULL"),
        nullable=True,
    )
    """Saved link to the race-day run (#2185); owner: race_roles.link_race_workout."""
    long_run_need_seconds = Column(Integer, nullable=True)
    """a_race: minimum long-run duration reference (default 3:30 when unset)."""
    long_run_manual_target_seconds = Column(Integer, nullable=True)
    """a_race: fallback weekly long-run target when the plan has none (P6-8)."""
    tss_if_override = Column(Numeric(4, 3), nullable=True)
    """Optional intensity factor override for race-day TSS (revamp P3-2)."""
    planned_rpe = Column(Integer, nullable=True)
    """How hard the athlete plans to run it (1-10). Null uses V3 defaults."""
    season_start = Column(Date, nullable=True)
    """A race only: manual season start. Null uses 6 months before, or the day after the previous A race."""
    recovery_days = Column(Integer, nullable=True)
    """Days of recovery after this race (0-28). Null uses the priority default (season.recovery_days_for)."""
    notes = Column(Text, nullable=True)
    toilet_plan_done = Column(Boolean, nullable=False, server_default=text("false"))
    expected_weather = Column(String(10), nullable=True)
    """#2357: expected race-day weather, 'cool' | 'mild' | 'hot'; NULL = not set (neutral, not counted)."""
    result_temperature_c = Column(Float, nullable=True)
    """#2357: temperature the user filled in after the race when the activity has none."""
    marathon_equiv_seconds = Column(Integer, nullable=True)
    """#2300: finished time as a marathon equivalent; set from actual_time_seconds via riegel.riegel_project (see _race_stamp_equivalent)."""
    pacing_plan = Column(JSONB, nullable=True)
    """W-1 start cap: {cap_km, cap_type hr|power|pace, cap_value, then_target, notes}; owner: pacing_plan."""
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    """Timestamp when this record was first created."""
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"), onupdate=text("now()"))
    """Timestamp of the most recent modification; auto-updated by the ORM on change."""

    __table_args__ = (
        Index("ix_races_user_id", "user_id"),
        CheckConstraint(
            f"priority IN ({_in_clause(RACE_PRIORITY_VALUES)})",
            name="ck_races_priority_values",
        ),
        CheckConstraint(
            f"status IN ({_in_clause(RACE_STATUS_VALUES)})",
            name="ck_races_status_values",
        ),
        CheckConstraint(
            "distance_km > 0",
            name="ck_races_distance_positive",
        ),
        CheckConstraint(
            "goal_time_seconds IS NULL OR goal_time_seconds > 0",
            name="ck_races_goal_time_positive",
        ),
        CheckConstraint(
            f"race_type IN ({_in_clause(RACE_TYPE_VALUES)})",
            name="ck_races_race_type_values",
        ),
        CheckConstraint(
            f"role IN ({_in_clause(RACE_ROLE_VALUES)})",
            name="ck_races_role_values",
        ),
        CheckConstraint(
            "planned_rpe IS NULL OR (planned_rpe >= 1 AND planned_rpe <= 10)",
            name="ck_races_planned_rpe_1_10",
        ),
    )

    user = relationship("User", foreign_keys=[user_id])
    addon_workout = relationship("Workout", foreign_keys=[addon_workout_id])
    checkpoints = relationship("RaceCheckpoint", back_populates="race", cascade="all, delete-orphan")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # goal_pace_seconds_per_km is always computed — never passed directly
        pace, _ = compute_goal_pace(
            self.goal_time_seconds,
            float(self.distance_km) if self.distance_km is not None else None,
        )
        self.goal_pace_seconds_per_km = pace

    def __repr__(self):
        return (
            f"<Race id={self.id} name={self.name!r} date={self.race_date} "
            f"distance_km={self.distance_km} priority={self.priority} status={self.status}>"
        )


class RaceCheckpoint(Base):
    """An intermediate milestone within a target race.

    Stores optional target fields (distance, pace, duration) so progress toward
    a goal race can be tracked in structured milestones.  All target fields are
    nullable — only ``race_id``, ``user_id``, ``label``, and ``target_date``
    are required at insert time.
    """

    __tablename__ = "race_checkpoints"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    race_id = Column(UUID(as_uuid=True), ForeignKey("races.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    label = Column(String(200), nullable=False)
    target_date = Column(Date, nullable=False)
    target_distance_km = Column(Numeric(8, 3), nullable=True)
    target_pace_seconds_per_km = Column(Integer, nullable=True)
    target_duration_seconds = Column(Integer, nullable=True)
    met = Column(Boolean, server_default=text("false"), nullable=False)
    met_override = Column(Boolean, server_default=text("false"), nullable=False)
    met_workout_id = Column(
        UUID(as_uuid=True),
        ForeignKey("workouts.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=text("now()"),
        onupdate=text("now()"),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_race_checkpoints_race_id", "race_id"),
        Index("ix_race_checkpoints_user_id", "user_id"),
    )

    race = relationship("Race", foreign_keys=[race_id], back_populates="checkpoints")
    user = relationship("User", foreign_keys=[user_id])
    met_workout = relationship("Workout", foreign_keys=[met_workout_id])

    def effective_target_pace(self):
        """Return ``(target_pace_seconds_per_km, None)`` when set.

        Returns ``(None, reason)`` when ``target_pace_seconds_per_km`` is absent,
        so callers never need to guard against an unhandled exception.
        """
        if self.target_pace_seconds_per_km is None:
            return None, "target_pace_seconds_per_km is not set for this checkpoint"
        return self.target_pace_seconds_per_km, None

    def __repr__(self):
        return (
            f"<RaceCheckpoint id={self.id} race_id={self.race_id} "
            f"label={self.label!r} target_date={self.target_date}>"
        )


class RaceCalibration(Base):
    """One calibration event per finished race: what the model predicted vs
    what the athlete actually ran, and the resulting correction factor
    (actual/predicted). The weighted blend of these rows (recency +
    distance-similarity, clamped) corrects every future finish estimate —
    the real implementation of the previously-stubbed recalibrate-from-race
    loop. See backend/services/race_calibration.py and
    docs/calculations/projection.md §3."""
    __tablename__ = "race_calibrations"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    race_id = Column(UUID(as_uuid=True), ForeignKey("races.id", ondelete="CASCADE"), nullable=False, unique=True)
    race_date = Column(Date, nullable=False)
    distance_km = Column(Numeric(8, 3), nullable=False)
    predicted_seconds = Column(Integer, nullable=False)
    actual_seconds = Column(Integer, nullable=False)
    correction = Column(Numeric(6, 4), nullable=False)  # actual / predicted, UNclamped
    source = Column(Text, nullable=False, server_default=text("'backcast'"))  # backcast | stored_prediction
    excluded = Column(Boolean, nullable=False, server_default=text("false"))  # athlete left it out of the blend (#2267)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        Index("ix_race_calibrations_user_date", "user_id", "race_date"),
        CheckConstraint("predicted_seconds > 0", name="ck_race_calibrations_predicted_seconds"),
        CheckConstraint("actual_seconds > 0", name="ck_race_calibrations_actual_seconds"),
        CheckConstraint("correction > 0", name="ck_race_calibrations_correction"),
        CheckConstraint("source IN ('backcast', 'stored_prediction')", name="ck_race_calibrations_source"),
    )


class RacePrediction(Base):
    """Daily persisted race-day finish predictions — one row per race per day
    the bundle computed an estimate. Future calibrations diff the actual
    result against what was actually SHOWN to the athlete instead of a
    backcast, and the residual history is the dataset every learned
    confidence band needs (docs/calculations/README.md ML-blocker #1)."""
    __tablename__ = "race_predictions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    race_id = Column(UUID(as_uuid=True), ForeignKey("races.id", ondelete="CASCADE"), nullable=False)
    prediction_date = Column(Date, nullable=False)
    predicted_seconds = Column(Integer, nullable=False)
    band_seconds = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("race_id", "prediction_date", name="uq_race_predictions_race_day"),
        Index("ix_race_predictions_user_race", "user_id", "race_id"),
        CheckConstraint("predicted_seconds > 0", name="ck_race_predictions_predicted_seconds"),
    )


class CpHistory(Base):
    """Dated audit trail of confirmed Critical Power changes (#1877).

    The current CP lives on ``user_preferences.ftp_w``; every confirmed change
    appends a row here. ``source`` is suggested | stryd | manual.
    """

    __tablename__ = "cp_history"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE", name="fk_cp_history_user_id"),
        nullable=False,
    )
    cp_w = Column(Integer, nullable=False)
    previous_cp_w = Column(Integer, nullable=True)
    source = Column(String(30), nullable=False)
    effective_date = Column(Date, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        Index("ix_cp_history_user_date", "user_id", "effective_date"),
    )


class AthleteDurationCurve(Base):
    """Per-athlete best-effort duration curve aggregated across all run workouts.

    One row per athlete. The ``curve_data`` JSONB stores a dict keyed by
    str(duration_seconds) mapping to the best observed value at that window and
    the workout it came from. Absence of a row means no runs have been processed
    for that athlete yet.

    Worked example::

        from sqlalchemy.orm import Session
        from backend.db import engine
        from backend.models import AthleteDurationCurve
        import uuid

        with Session(engine) as session:
            curve = AthleteDurationCurve(
                user_id=some_user_uuid,
                curve_data={
                    "60": {"best_value": 270.0, "workout_id": str(uuid.uuid4()),
                           "date": "2026-01-15", "confidence": "measured"},
                    "300": {"best_value": 255.0, "workout_id": str(uuid.uuid4()),
                            "date": "2026-01-15", "confidence": "measured"},
                },
            )
            session.add(curve)
            session.commit()
    """

    __tablename__ = "athlete_duration_curves"

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    )
    curve_data = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    # Number of run workouts the last rebuild considered. Lets the PR endpoint
    # skip re-enqueueing a rebuild for an athlete whose runs legitimately
    # produce an empty curve (no power data) until a new run appears.
    runs_considered = Column(Integer, nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"), onupdate=text("now()"))

    user = relationship("User", foreign_keys=[user_id])


# NOTE: WeightPlan (table weight_plans) and its validate_weight_plan_required
# helper were removed in #1604 — schema consolidation. weight_plans' two
# distinguishing columns (phase, target_rate_kg_per_week) now live on
# WeightTarget above; see that class's docstring comment and
# alembic/versions/6f945c183d82_merge_weight_plans_into_weight_targets_.py.


class SleepRecord(Base):
    """One night of sleep data from an external source (e.g. health_sync_csv)."""

    __tablename__ = "sleep_records"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    sleep_date = Column(Date, nullable=False)
    start_at = Column(DateTime(timezone=True), nullable=False)
    end_at = Column(DateTime(timezone=True), nullable=False)
    total_sleep_minutes = Column(Integer, nullable=False)
    time_in_bed_minutes = Column(Integer, nullable=False)
    awake_minutes = Column(Integer, nullable=True)
    light_minutes = Column(Integer, nullable=True)
    deep_minutes = Column(Integer, nullable=True)
    rem_minutes = Column(Integer, nullable=True)
    sleep_score = Column(Integer, nullable=True)
    sleep_efficiency = Column(Numeric(5, 2), nullable=True)
    source = Column(Text, nullable=False)
    device = Column(Text, nullable=True)
    external_id = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"), onupdate=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "external_id", name="uq_sleep_records_user_external_id"),
        Index("ix_sleep_records_user_sleep_date", "user_id", "sleep_date"),
    )


TAPER_SHAPE_VALUES = ("linear", "step", "exponential")


class TrainingPlan(Base):
    """Training plan with ramp-up and taper-down configuration parameters."""

    __tablename__ = "training_plans"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(Text, nullable=False)
    # Fraction, e.g. 0.05 = 5%/week (see backend/services/load_plan.py). Was
    # Numeric(6, 2)/absolute TSS-per-week in the old client-only schedule
    # preview; widened+repurposed for the race-anchored Session Load Plan.
    ramp_rate = Column(Numeric(6, 4), nullable=True)
    taper_start = Column(Numeric(6, 2), nullable=True)
    taper_length = Column(Numeric(6, 2), nullable=True)
    taper_shape = Column(Text, nullable=True)
    # Peak-hold length in weeks between the end of the ramp and the start of
    # the taper. Raising this LOWERS peak load (it shortens the ramp) — see
    # docs/calculations/load-plan.md.
    hold_weeks = Column(Integer, nullable=False, server_default=text("4"))
    # "Cut 30% every 4th week" deload toggle — see load_plan.py's
    # DELOAD_CUT_FRACTION / compute_load_plan(deload_enabled=...).
    deload_enabled = Column(Boolean, nullable=False, server_default=text("false"))
    # Which week of the 4-week cycle the deload lands on (1-4): first deload
    # at this week_index, then every 4 weeks (4 → 4, 8, 12; 2 → 2, 6, 10).
    # NOTE: restored after the sprint-104 merge (15db9bb1) silently dropped
    # this hunk while the DB column (migration fe28c4815e7e) and every reader
    # (main.py _plan_rules_dict, plan_suggestions.assemble_facts) survived —
    # without it those endpoints 500 with AttributeError.
    deload_start_week = Column(Integer, nullable=False, server_default=text("4"))
    # Cached computed Plan-tab bundle + the signature it was computed for
    # (see GET /api/plan/computed). Recomputed when the signature changes.
    computed_cache = Column(JSONB, nullable=True)
    computed_signature = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"), onupdate=text("now()"))

    __table_args__ = (
        Index("ix_training_plans_user_id", "user_id"),
        CheckConstraint(
            "taper_shape IS NULL OR taper_shape IN ('linear', 'step', 'exponential')",
            name="ck_training_plans_taper_shape",
        ),
    )


class PlannedLoad(Base):
    """One planned-TSS value per calendar date (issue #1102)."""

    __tablename__ = "planned_load"

    date = Column(Date, primary_key=True)
    planned_tss = Column(Numeric(8, 2), nullable=False)


class StrengthSession(Base):
    """A logged heavy-strength training session (issue #1142).

    Supports two load-capture patterns:
    - sets × reps × load: provide sets, reps, load; leave session_rpe/duration_minutes null.
    - session-RPE × duration: provide session_rpe, duration_minutes; leave sets/reps/load null.
    Both patterns may coexist in the same row.
    """

    __tablename__ = "strength_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_date = Column(Date, nullable=False)
    exercise_name = Column(String(200), nullable=True)
    sets = Column(Integer, nullable=True)
    reps = Column(Integer, nullable=True)
    load = Column(Numeric(8, 2), nullable=True)
    load_unit = Column(String(10), nullable=True)
    session_rpe = Column(Integer, nullable=True)
    duration_minutes = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        Index("ix_strength_sessions_user_date", "user_id", "session_date"),
        CheckConstraint("sets IS NULL OR sets > 0", name="ck_strength_sessions_sets_positive"),
        CheckConstraint("reps IS NULL OR reps > 0", name="ck_strength_sessions_reps_positive"),
        CheckConstraint("load IS NULL OR load >= 0", name="ck_strength_sessions_load_non_negative"),
        CheckConstraint(
            "session_rpe IS NULL OR (session_rpe >= 1 AND session_rpe <= 10)",
            name="ck_strength_sessions_rpe_range",
        ),
        CheckConstraint(
            "duration_minutes IS NULL OR duration_minutes > 0",
            name="ck_strength_sessions_duration_positive",
        ),
        CheckConstraint(
            "load_unit IS NULL OR load_unit IN ('kg', 'lbs')",
            name="ck_strength_sessions_load_unit_values",
        ),
    )


class PlyoSession(Base):
    """Plyometric training session with foot-contact volume tracking (issue #1143)."""

    __tablename__ = "plyo_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_date = Column(Date, nullable=False)
    exercise_name = Column(String(200), nullable=True)
    foot_contacts = Column(Integer, nullable=False)
    plyo_phase = Column(String(20), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "foot_contacts >= 0",
            name="ck_plyo_sessions_foot_contacts_non_negative",
        ),
        CheckConstraint(
            "plyo_phase IN ('intro', 'build', 'maintain')",
            name="ck_plyo_sessions_plyo_phase_values",
        ),
    )


class EconomyCeilingSnapshot(Base):
    """Per-user per-date economy stimulus and lagged ceiling bonus (issue #1149)."""

    __tablename__ = "economy_ceiling_snapshots"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    snapshot_date = Column(Date, nullable=False)
    economy_stimulus = Column(Float, nullable=False, server_default=text("0.0"))
    ceiling_bonus = Column(Float, nullable=False, server_default=text("0.0"))
    computed_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "snapshot_date", name="uq_economy_ceiling_snapshots_user_date"),
        Index("ix_economy_ceiling_snapshots_user_date", "user_id", "snapshot_date"),
        CheckConstraint("economy_stimulus >= 0", name="ck_economy_ceiling_snapshots_stimulus_non_negative"),
        CheckConstraint("ceiling_bonus >= 0", name="ck_economy_ceiling_snapshots_bonus_non_negative"),
    )


class UserBanisterParams(Base):
    """Per-user fitted Banister model parameters with versioned history (issue #1204).

    Each call to save_banister_params inserts a new row; old rows are never
    overwritten, enabling a full audit trail of refits.
    """

    __tablename__ = "user_banister_params"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    tau1 = Column(Float, nullable=False)
    tau2 = Column(Float, nullable=False)
    k1 = Column(Float, nullable=False)
    k2 = Column(Float, nullable=False)
    fitted_at = Column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        Index("ix_user_banister_params_user_fitted_at", "user_id", "fitted_at"),
    )


class SummaryCache(Base):
    """Durable (Neon-backed) L2 cache for computed summary/performance payloads.

    Mirrors the in-memory ``_SUMMARY_CACHE`` (L1) in ``backend/main.py``: one row
    per ``(user_id, cache_key)``, invalidated when the stored ``signature`` no
    longer matches the recomputed signature. Persisting to Neon means a server
    restart (which wipes L1) does not force a cold recompute — the first request
    after restart reads straight from this table.

    ``cache_key`` values in use: ``"weekly"``, ``"monthly:<...>"``,
    ``"performance"`` — the same keys the callers already pass to get/put.
    """

    __tablename__ = "summary_cache"

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    )
    cache_key = Column(Text, primary_key=True, nullable=False)
    signature = Column(Text, nullable=False)
    payload = Column(JSONB, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )


class PlannedSession(Base):
    """A hand-entered planned training session for the new Plan tab.

    Distinct from Projection's synthetic ramp/taper load model (TrainingPlan /
    PlannedLoad). Link-only: ``matched_workout_id`` points at the reconciled
    ``workouts`` row that fulfilled this planned session — the workout stays its
    own row and the Log tab is unchanged.
    """

    __tablename__ = "planned_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    planned_date = Column(Date, nullable=False, index=True)
    # run | strength | plyo | mobility | rest
    session_type = Column(String(20), nullable=False)
    name = Column(String(200), nullable=True)
    # blocks[] for runs / exercises[] for strength·plyo; null for rest
    structure = Column(JSONB, nullable=True)  # legacy, read-only (schema 1)
    session_v2 = Column(JSONB, nullable=True)  # schema_version 2 session JSON
    notes = Column(Text, nullable=True)
    # coach | draft | mine — coach = created by coach_week_import; draft = app
    # suggestion (status 'draft', never counted); mine = user-added or accepted draft.
    # Legacy 'user' / 'support' are migrated to 'mine'.
    plan_source = Column(String(20), nullable=False, server_default=text("'user'"))
    # Set by coach_week_import; lets an accepted draft keep the coach source.
    import_batch_id = Column(String(40), nullable=True)
    # draft | planned | missed | missed_auto | missed_manual | needs_review | done_auto | done_manual | skipped
    status = Column(String(20), nullable=False, server_default=text("'planned'"))
    matched_workout_id = Column(
        UUID(as_uuid=True),
        ForeignKey("workouts.id", ondelete="SET NULL"),
        nullable=True,
    )
    # sick | travel | coach_changed | other — set when status == 'skipped' (#2052)
    skip_reason = Column(String(20), nullable=True)
    # True when the matched workout is a different run type than planned
    # (e.g. tempo done on a long-run day): the plan is shown as replaced (#2050).
    match_swapped = Column(Boolean, nullable=False, server_default=text("false"))
    # #2108: tired | time | pain | weather — optional "Why cut short?" on a partial.
    short_reason = Column(String(20), nullable=True)
    # #2108: "Count as done" on a partial — the card reads done, TSS still the done TSS.
    count_as_done = Column(Boolean, nullable=False, server_default=text("false"))
    # #2108: workout ids the user unlinked; the matcher never pairs them again.
    excluded_workout_ids = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_planned_sessions_user_date", "user_id", "planned_date"),
    )


class WeekDraftDiscard(Base):
    """#2331: the athlete discarded this week's drafts. Auto-draft (Monday job, ensure_week_drafted)
    must not silently refill it; an explicit Draft the week or an Undo clears the row."""

    __tablename__ = "week_draft_discards"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    week_start = Column(Date, primary_key=True)
    discarded_at = Column(DateTime(timezone=True), server_default=text("now()"))


class WeekDraftOptions(Base):
    """#2334: the guided-draft options a week was drafted with, so opening the guided draft again starts from them.
    Never read by quick draft or the Monday auto-draft, and never written to the plan settings."""

    __tablename__ = "week_draft_options"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    week_start = Column(Date, primary_key=True)
    options = Column(JSONB, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))


class SessionPriority(Base):
    """#2334: "Add to plan": one ladder session (slot + step) that gets the first quality place in the next draft.
    ``target_week`` NULL = the next draft of any week, else only that week. Ends when the session is kept or done,
    or on Undo; a discarded draft leaves it in place."""

    __tablename__ = "session_priority"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    slot = Column(String(20), nullable=False)
    step = Column(String(8), nullable=False)
    target_week = Column(Date, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))


class ExerciseCatalog(Base):
    """Global catalog of exercises with body-part ratios, LLM- or manually classified.

    name is normalized (stripped, lowercased) to dedup across users and workout sources.
    body_parts: [{part: str, ratio: float}, ...] — ratios sum to ~1.0.
    source: 'llm' | 'manual'
    """

    __tablename__ = "exercise_catalog"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    name = Column(String(200), nullable=False, unique=True, index=True)
    body_parts = Column(JSONB, nullable=False, default=list)
    source = Column(String(20), nullable=False, default="llm")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


INJURY_KIND_VALUES = ("injury", "illness", "niggle")


class InjuryLog(Base):
    """Injury / illness / niggle log entry for one user."""

    __tablename__ = "injury_log"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind = Column(String(20), nullable=False)
    body_area = Column(String(100), nullable=True)
    severity = Column(Integer, nullable=False)
    started_on = Column(Date, nullable=False)
    ended_on = Column(Date, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        CheckConstraint("kind IN ('injury', 'illness', 'niggle')", name="ck_injury_log_kind"),
        CheckConstraint("severity IN (1, 2, 3)", name="ck_injury_log_severity"),
        CheckConstraint("ended_on IS NULL OR ended_on >= started_on", name="ck_injury_log_ended_after_started"),
        Index("ix_injury_log_user_started_on", "user_id", "started_on"),
    )


class LlmGeneration(Base):
    """Cached LLM-generated text payloads keyed by (user, surface, input_signature).

    Re-used when inputs haven't changed; invalidated by signature mismatch.
    Created by backend/services/llm.py get_or_generate().
    """

    __tablename__ = "llm_generations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    surface = Column(String(100), nullable=False)
    input_signature = Column(String(64), nullable=False)
    payload = Column(JSONB, nullable=False)
    model = Column(String(100), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "surface", "input_signature", name="uq_llm_generations_user_surface_sig"),
        Index("ix_llm_generations_user_surface_sig", "user_id", "surface", "input_signature"),
    )


class VerdictHistory(Base):
    """Persisted snapshot of each day's training verdict and its inputs.

    Written (upserted) whenever compute_verdict runs for the current day so
    there is a durable record of what the app advised vs what happened.
    Historical dates are never touched — only today's computation updates
    this row. The unique constraint enforces one row per user+date.
    """

    __tablename__ = "verdict_history"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    verdict_date = Column(Date, nullable=False)
    verdict = Column(String(20), nullable=False)
    modifiers = Column(JSONB, nullable=True)
    readiness = Column(Float, nullable=True)
    ctl = Column(Float, nullable=True)
    atl = Column(Float, nullable=True)
    tsb = Column(Float, nullable=True)
    acwr = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "verdict_date", name="uq_verdict_history_user_date"),
        Index("ix_verdict_history_user_date", "user_id", text("verdict_date DESC")),
    )


class BodyMeasurement(Base):
    """Periodic body composition measurement (waist circumference and/or body-fat %)."""

    __tablename__ = "body_measurements"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    measure_date = Column(Date, nullable=False)
    waist_cm = Column(Numeric(5, 1), nullable=True)
    body_fat_pct = Column(Numeric(4, 1), nullable=True)
    source = Column(String(20), nullable=False, server_default=text("'manual'"))
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "measure_date", name="uq_body_measurements_user_date"),
        Index("ix_body_measurements_user_date", "user_id", "measure_date"),
        CheckConstraint("source IN ('manual', 'imported')", name="ck_body_measurements_source"),
    )


class PerformanceScoreHistory(Base):
    """Persisted daily endurance/speed scores with formula version stamps (issue #1361/#1365).

    One row per (user, date, formula_version) — upserted each time scores are
    computed so there is a durable series to compute block deltas from without
    relying on the in-request trend[] recomputation.
    """

    __tablename__ = "performance_score_history"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    score_date = Column(Date, nullable=False)
    endurance = Column(Float, nullable=True)
    speed = Column(Float, nullable=True)
    # Phase 4 axes (revamp P4-2..P4-5): one shared snapshot row per day for all
    # seven radar axes. NULL = never-measured on that day.
    durability = Column(Float, nullable=True)
    economy = Column(Float, nullable=True)
    strength = Column(Float, nullable=True)
    mobility = Column(Float, nullable=True)
    power_to_weight = Column(Float, nullable=True)
    formula_version = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint(
            "user_id", "score_date", "formula_version",
            name="uq_performance_score_history_user_date_version",
        ),
        Index("ix_performance_score_history_user_date", "user_id", "score_date"),
    )


class MobilityTest(Base):
    """Monthly mobility self-test (revamp P4-5): knee-to-wall L/R and sit-and-reach, in cm."""

    __tablename__ = "mobility_tests"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    test_date = Column(Date, nullable=False)
    knee_to_wall_left_cm = Column(Numeric(4, 1), nullable=False)
    knee_to_wall_right_cm = Column(Numeric(4, 1), nullable=False)
    sit_and_reach_cm = Column(Numeric(4, 1), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "knee_to_wall_left_cm >= 0 AND knee_to_wall_left_cm <= 30 "
            "AND knee_to_wall_right_cm >= 0 AND knee_to_wall_right_cm <= 30",
            name="ck_mobility_tests_knee_to_wall_range",
        ),
        CheckConstraint(
            "sit_and_reach_cm >= -20 AND sit_and_reach_cm <= 40",
            name="ck_mobility_tests_sit_and_reach_range",
        ),
        Index("ix_mobility_tests_user_date", "user_id", "test_date"),
    )


class PerformanceQueueItem(Base):
    """Focus-work suggestion record queued from Performance (revamp P4-7), consumed by P3-10."""

    __tablename__ = "performance_queue_items"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    axis = Column(String(30), nullable=False)
    template_tags = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    tss_estimate = Column(Float, nullable=True)
    earliest_week = Column(Date, nullable=False)
    status = Column(String(20), nullable=False, server_default=text("'queued'"))
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'applied', 'cancelled')",
            name="ck_performance_queue_items_status",
        ),
        Index("ix_performance_queue_items_user_status", "user_id", "status", "earliest_week"),
    )


class RunFormMetrics(Base):
    """Per-run Stryd running-dynamics extracted from stryd_activities.form_metrics (issue #1368).

    Key mapping (verified against live Stryd calendar API, 2026-06-17 via stryd_sync.py):
        form_metrics["ground_contact_time_ms"]  -> gct_ms
        form_metrics["leg_spring_stiffness"]    -> lss_kn_m  (kN/m, Stryd native unit)
        form_metrics["vertical_oscillation_cm"] -> vertical_oscillation_cm
        form_metrics["cadence_spm"]             -> cadence_spm
        stryd_activities.avg_power_w            -> power_w
    """

    __tablename__ = "run_form_metrics"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    workout_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="SET NULL"), nullable=True)
    stryd_activity_pk = Column(UUID(as_uuid=True), ForeignKey("stryd_activities.id", ondelete="CASCADE"), nullable=False)
    run_date = Column(Date, nullable=False)
    gct_ms = Column(Numeric(8, 2), nullable=True)
    lss_kn_m = Column(Numeric(8, 4), nullable=True)
    vertical_oscillation_cm = Column(Numeric(6, 2), nullable=True)
    cadence_spm = Column(Numeric(6, 2), nullable=True)
    power_w = Column(Numeric(6, 1), nullable=True)
    # form power / running power (dimensionless, ~0.2-0.3). Added in P4-3.
    form_power_ratio = Column(Numeric(6, 4), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("stryd_activity_pk", name="uq_run_form_metrics_stryd_activity_pk"),
        Index("ix_run_form_metrics_user_run_date", "user_id", "run_date"),
    )


class PredictionSnapshot(Base):
    """Daily persisted projection forecast for forecast-vs-actual accuracy evaluation.

    One row per user per day — written on the first projection computation of the day
    (later same-day recomputes do NOT overwrite, preserving the morning forecast).
    The payload JSON contains per-race predicted finish times with race ids, projected
    CTL at race date, peak CTL + peak week, and formula_version. See issue #1362.
    """
    __tablename__ = "prediction_snapshots"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    snapshot_date = Column(Date, nullable=False)
    payload = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "snapshot_date", name="uq_prediction_snapshots_user_date"),
        Index("ix_prediction_snapshots_user_date", "user_id", "snapshot_date"),
    )


class MuscleLoadDaily(Base):
    """Per-day TSS-weighted load per muscle group per source (issue #1367).

    Rows are recomputed-idempotent: the writer deletes existing rows for the
    (user, date, source) triple and inserts fresh ones so re-running never
    double-counts. The unique constraint enforces one row per
    (user, date, muscle_group, source).
    """

    __tablename__ = "muscle_load_daily"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    load_date = Column(Date, nullable=False)
    muscle_group = Column(String(30), nullable=False)
    load = Column(Numeric(10, 4), nullable=False)
    source = Column(String(20), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "user_id", "load_date", "muscle_group", "source",
            name="uq_muscle_load_daily_user_date_group_source",
        ),
        CheckConstraint(
            "source IN ('strength', 'run', 'plyo')",
            name="ck_muscle_load_daily_source",
        ),
        Index("ix_muscle_load_daily_user_date", "user_id", "load_date"),
    )


class GapFinding(Base):
    """Gap-analyzer finding: one persistent row per (user, week_start, code) (issue #1370).

    code      — stable string id for the rule that fired (e.g. 'no_recent_plyo')
    severity  — 1=note, 2=recommend, 3=priority
    evidence  — machine-readable list [{metric, value, threshold, window}]
    target    — nullable: muscle group or session type
    status    — 'active' | 'accepted' | 'dismissed' (accept/dismiss in sprint 108)
    Recomputing upserts evidence/recommendation/computed_at but PRESERVES status.
    """

    __tablename__ = "gap_findings"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    week_start = Column(Date, nullable=False)
    code = Column(String(80), nullable=False)
    severity = Column(Integer, nullable=False)
    recommendation = Column(Text, nullable=False)
    evidence = Column(JSONB, nullable=False, default=list)
    target = Column(String(100), nullable=True)
    computed_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(20), nullable=False, server_default=text("'active'"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    # Suppression metadata (issue #1377)
    dismissed_at = Column(DateTime(timezone=True), nullable=True)
    dismissed_severity = Column(Integer, nullable=True)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    accepted_evidence_hash = Column(String(64), nullable=True)

    __table_args__ = (
        UniqueConstraint("user_id", "week_start", "code", name="uq_gap_findings_user_week_code"),
        CheckConstraint("severity IN (1, 2, 3)", name="ck_gap_findings_severity"),
        CheckConstraint(
            "status IN ('active', 'accepted', 'dismissed')",
            name="ck_gap_findings_status",
        ),
        Index("ix_gap_findings_user_week_start", "user_id", "week_start"),
    )


_RACE_DISTANCE_VALUES = ("5k", "10k", "half", "marathon")


class PerformanceGoal(Base):
    """Race goal set by the user — one active goal per user at a time (issue #1501)."""

    __tablename__ = "performance_goals"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    race_distance = Column(String(20), nullable=False)
    target_time = Column(Integer, nullable=False)
    race_date = Column(Date, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    active = Column(Boolean, nullable=False, server_default=text("true"))

    __table_args__ = (
        CheckConstraint(
            "race_distance IN ('5k', '10k', 'half', 'marathon')",
            name="ck_performance_goals_race_distance_values",
        ),
        Index("ix_performance_goals_user_id", "user_id"),
    )


class Decision(Base):
    """One coaching decision from a consult — the system of record for what was tried.

    The consult loop is deliberately paste-based: a check-in produces a
    ``CHANGES TO APPLY`` block, that block is pasted into ONE textarea, and it
    lands here verbatim as ``raw_text``. There is no parser. A parser is a
    project; a textarea is an afternoon, and the value is in having the history
    at all — the export carries the last ~10 rows so the next consult can
    reference what was already tried instead of re-proposing it.

    Storage lives in the app (Neon), not Notion and not a local file, so the
    record survives the machine and travels with the export.

    ``tags`` is JSONB rather than a Postgres ARRAY: the rest of the schema
    already uses JSONB for list payloads, and it round-trips through the SQLite
    shim the test suite uses.
    """

    __tablename__ = "decisions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    decided_on = Column(Date, nullable=False)
    # Only 'consult' today; the column exists so a future automated source is a
    # value, not a migration.
    source = Column(String(20), nullable=False, server_default=text("'consult'"))
    raw_text = Column(Text, nullable=False)
    tags = Column(JSONB, nullable=True)
    applied = Column(Boolean, nullable=False, server_default=text("true"))
    outcome_note = Column(Text, nullable=True)
    # When to check whether this change worked — surfaced to the next consult.
    review_on = Column(Date, nullable=True)
    # Optional links to the race / session this decision came from (P4-13). A
    # race-debrief paste links its race; the race row's Debrief chip and the next
    # consult's "Previous races" lessons both read through this.
    race_id = Column(UUID(as_uuid=True), ForeignKey("races.id", ondelete="SET NULL"), nullable=True)
    session_id = Column(UUID(as_uuid=True), ForeignKey("workouts.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=True, onupdate=text("now()"))

    __table_args__ = (
        CheckConstraint("source IN ('consult')", name="ck_decisions_source_values"),
        CheckConstraint("length(raw_text) > 0", name="ck_decisions_raw_text_non_empty"),
        Index("ix_decisions_user_decided_on", "user_id", decided_on.desc()),
        Index("ix_decisions_race_id", "race_id"),
    )


class CalibrationSprint(Base):
    """A bounded measurement week — never a diet.

    5-7 days of deliberate logging, once a month, with a visible end date from
    the moment it starts. ``end_date`` is stored rather than derived so the
    countdown can't quietly extend itself: an open-ended "just track for a
    while" is exactly what turns into another failed attempt.

    Its purpose is a maintenance recalibration. Five days of real intake data
    beats a formula estimate, and it only has to happen twelve times a year.
    """

    __tablename__ = "calibration_sprints"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    status = Column(String(20), nullable=False, server_default=text("'active'"))
    logged_days = Column(Integer, nullable=False, server_default=text("0"))
    # Recalibrated maintenance, once the sprint produced enough data.
    result_base_kcal = Column(Integer, nullable=True)
    result_note = Column(Text, nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'completed', 'abandoned')",
            name="ck_calibration_sprints_status",
        ),
        CheckConstraint("end_date >= start_date", name="ck_calibration_sprints_dates"),
        Index("ix_calibration_sprints_user_start", "user_id", start_date.desc()),
    )


class WeeklyCoachMessage(Base):
    """Persisted daily coaching message — one record per (user, for_date).

    Originally weekly (#1504); now keyed by calendar date (Asia/Bangkok) so
    post-sync / evening jobs can refresh Dream/Reflection the same day.
    ``for_week`` is kept denormalized for display. Unique (user_id, for_date)
    enforces idempotency.
    """

    __tablename__ = "weekly_coach_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    for_week = Column(String(8), nullable=False)
    for_date = Column(Date, nullable=False)
    generated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    text = Column(Text, nullable=False)
    plan_state_snapshot = Column(JSONB, nullable=True)

    __table_args__ = (
        UniqueConstraint("user_id", "for_date", name="uq_weekly_coach_messages_user_date"),
        Index("ix_weekly_coach_messages_user_generated_at", "user_id", "generated_at"),
        Index("ix_weekly_coach_messages_user_for_date", "user_id", "for_date"),
    )


class DailyBrief(Base):
    """Coach brief v4 JSON — one structured brief per (user, brief_date)."""

    __tablename__ = "daily_briefs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    brief_date = Column(Date, nullable=False)
    payload = Column(JSONB, nullable=False)
    source = Column(String(32), nullable=False, server_default=text("'fallback'"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "brief_date", name="uq_daily_briefs_user_date"),
        Index("ix_daily_briefs_user_date", "user_id", "brief_date"),
    )


class PlanDraft(Base):
    """Worker-generated week draft for Plan pipeline v2 (athlete reviews before apply)."""

    __tablename__ = "plan_drafts"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    week_start = Column(Date, nullable=False)
    payload = Column(JSONB, nullable=False)
    facts_signature = Column(String(64), nullable=False)
    status = Column(String(20), nullable=False, server_default=text("'fresh'"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "week_start", name="uq_plan_drafts_user_week"),
        CheckConstraint(
            "status IN ('fresh', 'outdated', 'applied', 'expired')",
            name="ck_plan_drafts_status",
        ),
        Index("ix_plan_drafts_user_week", "user_id", "week_start"),
    )


class TrainingPreference(Base):
    """Versioned training-preferences payload (plan prefs). Latest version = active."""

    __tablename__ = "training_preferences"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    version = Column(Integer, nullable=False)
    effective_from = Column(Date, nullable=False)
    payload = Column(JSONB, nullable=False)
    source = Column(String(32), nullable=False)
    origin_gap_code = Column(String(80), nullable=True)
    origin_proposal_id = Column(UUID(as_uuid=True), nullable=True)
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "version", name="uq_training_preferences_user_version"),
        CheckConstraint(
            "source IN ('user', 'user_import', 'coach_proposal', 'carried_forward')",
            name="ck_training_preferences_source",
        ),
        Index("ix_training_preferences_user_version", "user_id", "version"),
    )


class PreferenceProposal(Base):
    """Coach-proposed preference delta driven by gap findings (never LLM-authored)."""

    __tablename__ = "preference_proposals"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    gap_code = Column(String(80), nullable=False)
    finding_ref = Column(String(128), nullable=True)
    delta = Column(JSONB, nullable=False)
    status = Column(String(20), nullable=False, server_default=text("'proposed'"))
    proposed_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    decided_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    review_at = Column(DateTime(timezone=True), nullable=True)
    review_outcome = Column(String(32), nullable=True)
    dismissed_severity = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(
            "status IN ('proposed', 'accepted', 'declined', 'expired', 'reverted')",
            name="ck_preference_proposals_status",
        ),
        CheckConstraint(
            "review_outcome IS NULL OR review_outcome IN "
            "('gap_closed', 'gap_persists', 'reverted')",
            name="ck_preference_proposals_review_outcome",
        ),
        Index("ix_preference_proposals_user_status", "user_id", "status"),
    )


class UserCustomPreset(Base):
    """User-imported session presets (codes must be user:*)."""

    __tablename__ = "user_custom_presets"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    code = Column(String(80), nullable=False)
    payload = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "code", name="uq_user_custom_presets_user_code"),
    )


class PlanPattern(Base):
    """Admin-editable run/strength session recipe keyed by subtype + duration band."""

    __tablename__ = "plan_patterns"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    kind = Column(String(20), nullable=False)  # run | strength | mobility
    subtype = Column(String(40), nullable=False)
    duration_min_lo = Column(Integer, nullable=False, server_default=text("0"))
    duration_min_hi = Column(Integer, nullable=False, server_default=text("120"))
    name = Column(String(120), nullable=False)
    priority = Column(Integer, nullable=False, server_default=text("10"))
    recipe = Column(JSONB, nullable=False)
    active = Column(Boolean, nullable=False, server_default=text("true"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        CheckConstraint("kind IN ('run', 'strength', 'mobility')", name="ck_plan_patterns_kind"),
        Index("ix_plan_patterns_kind_subtype", "kind", "subtype"),
        Index("ix_plan_patterns_active", "active"),
    )


class PlanExercise(Base):
    """Global exercise pool for strength pattern fill (muscle tags + group eligibility)."""

    __tablename__ = "plan_exercises"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    name = Column(String(200), nullable=False, unique=True)
    groups = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    focus_tags = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    body_parts = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    tss_weight = Column(Float, nullable=False, server_default=text("1.0"))
    default_sets = Column(Integer, nullable=True)
    default_reps = Column(String(40), nullable=True)
    default_load = Column(String(80), nullable=True)
    active = Column(Boolean, nullable=False, server_default=text("true"))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        Index("ix_plan_exercises_active", "active"),
    )


class AthleteShoe(Base):
    """Named running shoe for mileage tracking (revamp P6-14)."""

    __tablename__ = "athlete_shoes"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(120), nullable=False)
    is_race_shoe = Column(Boolean, nullable=False, server_default=text("false"))
    retired = Column(Boolean, nullable=False, server_default=text("false"))
    total_km = Column(Numeric(10, 2), nullable=False, server_default=text("0"))
    longest_run_km = Column(Numeric(10, 2), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=True, onupdate=text("now()"))

    __table_args__ = (Index("ix_athlete_shoes_user", "user_id"),)


class WeeklyCheckIn(Base):
    """One weekly coach check-in (revamp P6-12): snapshot + self-report for a Mon–Sun week."""

    __tablename__ = "weekly_check_ins"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    week_start = Column(Date, nullable=False)
    snapshot = Column(JSONB, nullable=True)
    carried_changes = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    feet = Column(Integer, nullable=True)
    bed_bucket = Column(String(10), nullable=True)
    motivation = Column(String(10), nullable=True)
    note = Column(Text, nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    # T-5 Next week block (week_start is the COMING week; the snapshot describes the week just finished)
    next_blocked = Column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))  # [{"day": 0-6 (Mon=0), "mode": "none"|"easy"}]
    next_hours = Column(Numeric(4, 1), nullable=True)
    soreness = Column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))  # [{"area": "calf", "severity": "light"|"real"}]
    focus = Column(String(10), nullable=True)  # normal | easier | push
    drafted_at = Column(DateTime(timezone=True), nullable=True)  # set when completing the check-in drafted the week
    open_step = Column(Integer, nullable=True)  # #2391: step (1-3) the athlete was on, so coming back resumes there
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=True, onupdate=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "week_start", name="uq_weekly_check_ins_user_week"),
        CheckConstraint("feet IS NULL OR (feet >= 0 AND feet <= 3)", name="ck_weekly_check_ins_feet"),
        CheckConstraint(
            "bed_bucket IS NULL OR bed_bucket IN ('0-2', '3-4', '5-7')",
            name="ck_weekly_check_ins_bed_bucket",
        ),
        CheckConstraint(
            "motivation IS NULL OR motivation IN ('low', 'ok', 'high')",
            name="ck_weekly_check_ins_motivation",
        ),
        Index("ix_weekly_check_ins_user_week", "user_id", week_start.desc()),
    )


class CoachWeekImportPhoto(Base):
    """Audit store for coach-week photo imports (one row per user + week)."""

    __tablename__ = "coach_week_import_photos"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    week_start = Column(Date, nullable=False)
    mime = Column(String(80), nullable=False)
    data = Column(LargeBinary, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "week_start", name="uq_coach_week_import_photos_user_week"),
    )


class PreferenceImportAudit(Base):
    """Raw JSON audit for preference imports."""

    __tablename__ = "preference_import_audits"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    raw_json = Column(JSONB, nullable=False)
    prefs_version = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class APIToken(Base):
    """Scoped read-only API token for machine callers (issue #1759).

    Tokens are generated as 32-byte random secrets and stored here as their
    SHA-256 hex digest only — the plaintext is shown once at creation time and
    never persisted. Callers present the plaintext in an Authorization: Bearer
    header; the server hashes it on each request and looks up this table.

    scope is currently always 'read'; extend the CHECK constraint and
    require_write logic if write-scoped tokens are ever needed.
    """

    __tablename__ = "api_tokens"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True)
    scope = Column(String(20), nullable=False, server_default=text("'read'"))
    label = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_api_tokens_user_id", "user_id"),
        CheckConstraint("scope IN ('read')", name="ck_api_tokens_scope_values"),
    )


class ProcessedMutation(Base):
    """Idempotency ledger for phone/offline writes (PWA P0-1)."""

    __tablename__ = "processed_mutations"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    client_mutation_id = Column(UUID(as_uuid=True), nullable=False)
    op_type = Column(String(40), nullable=False)
    received_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    result = Column(JSONB, nullable=True)

    __table_args__ = (
        UniqueConstraint("user_id", "client_mutation_id", name="uq_processed_mutations_user_client"),
        Index("ix_processed_mutations_received_at", "received_at"),
    )


class DeviceSession(Base):
    """Long-lived remember-this-device login for the phone PWA (PWA P0-5)."""

    __tablename__ = "device_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True)
    label = Column(String(100), nullable=True)
    csrf_current = Column(String(64), nullable=True)
    csrf_previous = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    last_seen_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_device_sessions_user_id", "user_id"),
    )


class PushSubscription(Base):
    """Web Push subscription for the phone PWA (#2241). Off unless the user opts in."""

    __tablename__ = "push_subscriptions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    endpoint = Column(Text, nullable=False, unique=True)
    p256dh = Column(Text, nullable=False)
    auth = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        Index("ix_push_subscriptions_user_id", "user_id"),
    )


class SessionTemplateOverride(Base):
    """Gym apply_to_future edits that the generator replays (PWA P3-8)."""

    __tablename__ = "session_template_overrides"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    template_key = Column(String(120), nullable=False)
    exercise_key = Column(String(160), nullable=False)
    override = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "template_key", "exercise_key", name="uq_session_template_overrides"),
        Index("ix_session_template_overrides_user", "user_id"),
    )


class GoalLadder(Base):
    """#2299: one race goal per user (marathon time, custom distance and time, or Boston qualifier) with its steps."""

    __tablename__ = "goal_ladders"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    goal_type = Column(String(10), nullable=False)
    distance_km = Column(Numeric(8, 3), nullable=True)
    target_seconds = Column(Integer, nullable=True)
    target_year = Column(Integer, nullable=True)
    cutoff_margin_sec = Column(Integer, nullable=True)
    step_seconds = Column(Integer, nullable=True)
    steps = Column(JSONB, nullable=True)  # user-edited [{target_sec, date, race_id}]; null = generated
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (CheckConstraint("goal_type IN ('marathon', 'custom', 'bq')", name="ck_goal_ladders_type"),)


class UserLadderState(Base):
    """#2273: where each user is on each quality ladder (one row per user and slot)."""

    __tablename__ = "user_ladder_state"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    slot = Column(String(20), nullable=False)
    step = Column(String(8), nullable=False)
    source = Column(String(12), nullable=False, server_default=text("'suggested'"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "slot", name="uq_user_ladder_state_user_slot"),
        CheckConstraint("source IN ('suggested', 'confirmed', 'auto')", name="ck_user_ladder_state_source"),
    )


class DraftProposal(Base):
    """#2285 U-1: an AI refinement of one week's Python draft, saved as a proposal.

    Never overwrites drafts by itself; ``base_hash`` pins the draft rows it was made from.
    """

    __tablename__ = "draft_proposals"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    week_start = Column(Date, nullable=False)
    base_hash = Column(String(64), nullable=False)
    input_hash = Column(String(64), nullable=False)
    # pending | ready | applied | partly_applied | stale | failed | expired
    status = Column(String(16), nullable=False, server_default=text("'pending'"))
    model = Column(String(80), nullable=True)
    latency_ms = Column(Integer, nullable=True)
    tokens_in = Column(Integer, nullable=True)
    tokens_out = Column(Integer, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    finished_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_draft_proposals_user_week", "user_id", "week_start"),
        Index("ix_draft_proposals_user_input", "user_id", "input_hash"),
    )


class DraftProposalItem(Base):
    """#2285 U-1: one typed edit inside a proposal (flag/constraint/pick/day_swap/exercise_swap)."""

    __tablename__ = "draft_proposal_items"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    proposal_id = Column(UUID(as_uuid=True), ForeignKey("draft_proposals.id", ondelete="CASCADE"), nullable=False, index=True)
    group_id = Column(String(40), nullable=True)  # linked edits (a day swap) share one group
    kind = Column(String(20), nullable=False)
    session_refs = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    before = Column(JSONB, nullable=True)
    after = Column(JSONB, nullable=True)
    reason = Column(String(60), nullable=True)
    valid = Column(Boolean, nullable=False, server_default=text("true"))
    invalid_reason = Column(Text, nullable=True)
    decision = Column(String(12), nullable=False, server_default=text("'pending'"))  # pending | accepted | kept_python
    decided_at = Column(DateTime(timezone=True), nullable=True)


def _race_stamp_equivalent(mapper, connection, race):
    """#2300: keep ``marathon_equiv_seconds`` in step with the finish time, whichever code path wrote it."""
    from backend.services.riegel import riegel_project

    km = float(race.distance_km) if race.distance_km else None
    race.marathon_equiv_seconds = riegel_project(race.actual_time_seconds, km, 42.195)


from sqlalchemy import event as _sa_event  # noqa: E402

_sa_event.listen(Race, "before_insert", _race_stamp_equivalent)
_sa_event.listen(Race, "before_update", _race_stamp_equivalent)


# #2354: merged (hidden) runs are invisible to every ORM read of Workout. Code that
# must see them (dedupe, undo) passes execution_options(include_hidden=True).
from sqlalchemy.orm import with_loader_criteria as _with_loader_criteria  # noqa: E402


@_sa_event.listens_for(__import__("sqlalchemy.orm", fromlist=["Session"]).Session, "do_orm_execute")
def _hide_merged_workouts(state):
    if state.is_select and not state.execution_options.get("include_hidden", False):
        state.statement = state.statement.options(
            _with_loader_criteria(
                Workout, lambda cls: cls.hidden_at.is_(None),
                include_aliases=True, track_closure_variables=False,
            )
        )
