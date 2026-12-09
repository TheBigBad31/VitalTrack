"""add_strength_planner

Revision ID: 0013_add_strength_planner
Revises: 0012_add_phantom_columns
Create Date: 2026-12-09 09:40:00.000000

BALI-362 : Schéma relationnel pour le module Musculation (Planificateur d'exercices & routines) :
- exercise_catalog
- workout_routines
- workout_routine_items
- workout_sessions
- workout_session_sets
+ Index de performance et politiques RLS PostgreSQL Neon.
"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa


revision: str = "0013_add_strength_planner"
down_revision: Union[str, Sequence[str], None] = "0012_add_phantom_columns"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "exercise_catalog",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("muscle_groups_primary", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("muscle_groups_secondary", sa.Text(), nullable=True, server_default="[]"),
        sa.Column("equipment", sa.Text(), nullable=True),
        sa.Column("metric_type", sa.Text(), nullable=False, server_default="reps"),
        sa.Column("load_mode", sa.Text(), nullable=False, server_default="total_kg"),
        sa.Column("default_sets", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("default_reps_min", sa.Integer(), nullable=True),
        sa.Column("default_reps_max", sa.Integer(), nullable=True),
        sa.Column("default_duration_sec_min", sa.Integer(), nullable=True),
        sa.Column("default_duration_sec_max", sa.Integer(), nullable=True),
        sa.Column("default_weight_kg", sa.Float(), nullable=True),
        sa.Column("default_rest_sec", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("cues", sa.Text(), nullable=True),
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )

    op.create_table(
        "workout_routines",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("scheduled_days", sa.Text(), nullable=True, server_default="[]"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )

    op.create_table(
        "workout_routine_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("routine_id", sa.Integer(), sa.ForeignKey("workout_routines.id", ondelete="CASCADE"), nullable=False),
        sa.Column("exercise_id", sa.Integer(), sa.ForeignKey("exercise_catalog.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("superset_group", sa.Integer(), nullable=True),
        sa.Column("target_sets", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("target_reps_min", sa.Integer(), nullable=True),
        sa.Column("target_reps_max", sa.Integer(), nullable=True),
        sa.Column("target_duration_sec_min", sa.Integer(), nullable=True),
        sa.Column("target_duration_sec_max", sa.Integer(), nullable=True),
        sa.Column("target_weight_kg", sa.Float(), nullable=True),
        sa.Column("rest_sec", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("notes", sa.Text(), nullable=True),
    )

    op.create_table(
        "workout_sessions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("routine_id", sa.Integer(), sa.ForeignKey("workout_routines.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("started_at", sa.Text(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("finished_at", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="in_progress"),
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
        sa.Column("estimated_kcal", sa.Float(), nullable=True),
        sa.Column("total_tonnage_kg", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("linked_activity_id", sa.Integer(), sa.ForeignKey("activities.id", ondelete="SET NULL"), nullable=True),
    )

    op.create_table(
        "workout_session_sets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("workout_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("exercise_id", sa.Integer(), sa.ForeignKey("exercise_catalog.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("routine_item_id", sa.Integer(), sa.ForeignKey("workout_routine_items.id", ondelete="SET NULL"), nullable=True),
        sa.Column("set_number", sa.Integer(), nullable=False),
        sa.Column("superset_group", sa.Integer(), nullable=True),
        sa.Column("planned_reps_min", sa.Integer(), nullable=True),
        sa.Column("planned_reps_max", sa.Integer(), nullable=True),
        sa.Column("planned_duration_sec", sa.Integer(), nullable=True),
        sa.Column("planned_weight_kg", sa.Float(), nullable=True),
        sa.Column("actual_reps", sa.Integer(), nullable=True),
        sa.Column("actual_duration_sec", sa.Integer(), nullable=True),
        sa.Column("actual_weight_kg", sa.Float(), nullable=True),
        sa.Column("rpe", sa.Integer(), nullable=True),
        sa.Column("completed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("logged_at", sa.Text(), nullable=True),
    )

    # Index de performance
    op.create_index(
        "idx_workout_sessions_user_started",
        "workout_sessions",
        ["user_id", sa.text("started_at DESC")],
    )
    op.create_index(
        "idx_workout_session_sets_session_ex_set",
        "workout_session_sets",
        ["session_id", "exercise_id", "set_number"],
    )
    op.create_index(
        "idx_workout_routine_items_routine_order",
        "workout_routine_items",
        ["routine_id", "order_index"],
    )

    if not context.is_offline_mode():
        bind = op.get_bind()
        if bind.dialect.name == "postgresql":
            _enable_postgres_rls()
    else:
        # En mode offline SQL, on n'émet pas de RLS spécifique si le dialecte est inconnu
        pass


def _enable_postgres_rls() -> None:
    tables = (
        "exercise_catalog",
        "workout_routines",
        "workout_routine_items",
        "workout_sessions",
        "workout_session_sets",
    )
    for table in tables:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")

    # exercise_catalog : lecture publique si is_public = TRUE, sinon isolation par user_id
    op.execute(
        """
        CREATE POLICY rls_exercise_catalog_select ON exercise_catalog
        FOR SELECT
        USING (
            NULLIF(current_setting('app.current_user_id', true), '') IS NULL
            OR is_public = TRUE
            OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
        );
        """
    )
    op.execute(
        """
        CREATE POLICY rls_exercise_catalog_write ON exercise_catalog
        FOR ALL
        USING (
            NULLIF(current_setting('app.current_user_id', true), '') IS NULL
            OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
        )
        WITH CHECK (
            NULLIF(current_setting('app.current_user_id', true), '') IS NULL
            OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
        );
        """
    )

    # workout_routines & workout_sessions : isolation directe par user_id
    for table in ("workout_routines", "workout_sessions"):
        op.execute(
            f"""
            CREATE POLICY rls_{table}_user_isolation ON {table}
            FOR ALL
            USING (
                NULLIF(current_setting('app.current_user_id', true), '') IS NULL
                OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
            )
            WITH CHECK (
                NULLIF(current_setting('app.current_user_id', true), '') IS NULL
                OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
            );
            """
        )

    # workout_routine_items : isolation via workout_routines.user_id
    op.execute(
        """
        CREATE POLICY rls_workout_routine_items_user_isolation ON workout_routine_items
        FOR ALL
        USING (
            EXISTS (
                SELECT 1 FROM workout_routines r
                WHERE r.id = routine_id
                AND (
                    NULLIF(current_setting('app.current_user_id', true), '') IS NULL
                    OR r.user_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
                )
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM workout_routines r
                WHERE r.id = routine_id
                AND (
                    NULLIF(current_setting('app.current_user_id', true), '') IS NULL
                    OR r.user_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
                )
            )
        );
        """
    )

    # workout_session_sets : isolation via workout_sessions.user_id
    op.execute(
        """
        CREATE POLICY rls_workout_session_sets_user_isolation ON workout_session_sets
        FOR ALL
        USING (
            EXISTS (
                SELECT 1 FROM workout_sessions s
                WHERE s.id = session_id
                AND (
                    NULLIF(current_setting('app.current_user_id', true), '') IS NULL
                    OR s.user_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
                )
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM workout_sessions s
                WHERE s.id = session_id
                AND (
                    NULLIF(current_setting('app.current_user_id', true), '') IS NULL
                    OR s.user_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
                )
            )
        );
        """
    )


def downgrade() -> None:
    op.drop_index("idx_workout_routine_items_routine_order", table_name="workout_routine_items")
    op.drop_index("idx_workout_session_sets_session_ex_set", table_name="workout_session_sets")
    op.drop_index("idx_workout_sessions_user_started", table_name="workout_sessions")

    op.drop_table("workout_session_sets")
    op.drop_table("workout_sessions")
    op.drop_table("workout_routine_items")
    op.drop_table("workout_routines")
    op.drop_table("exercise_catalog")
