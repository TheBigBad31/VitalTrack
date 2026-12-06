"""add_phantom_columns_timezone_sleep_bone_mass

Revision ID: 0012_add_phantom_columns
Revises: 0011_fix_friendships_rls_and_api_key_hash
Create Date: 2026-12-06 09:45:00.000000

BALI-339 : Ajoute les colonnes fantômes attendues par le code :
- user_profile.timezone (TEXT, défaut 'Europe/Paris')
- user_profile.target_sleep_hours (REAL, défaut 8.0)
- weights.bone_mass_kg (REAL, nullable)
"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa


revision: str = "0012_add_phantom_columns"
down_revision: Union[str, Sequence[str], None] = "0011_fix_friendships_rls_and_api_key_hash"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if context.is_offline_mode():
        op.add_column("user_profile", sa.Column("timezone", sa.Text(), server_default="Europe/Paris", nullable=True))
        op.add_column("user_profile", sa.Column("target_sleep_hours", sa.Float(), server_default="8.0", nullable=True))
        op.add_column("weights", sa.Column("bone_mass_kg", sa.Float(), nullable=True))
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)

    up_cols = {col["name"] for col in inspector.get_columns("user_profile")}
    with op.batch_alter_table("user_profile") as batch_op:
        if "timezone" not in up_cols:
            batch_op.add_column(sa.Column("timezone", sa.Text(), server_default="Europe/Paris", nullable=True))
        if "target_sleep_hours" not in up_cols:
            batch_op.add_column(sa.Column("target_sleep_hours", sa.Float(), server_default="8.0", nullable=True))
        batch_op.alter_column("gender", existing_type=sa.Text(), nullable=True)
        batch_op.alter_column("age", existing_type=sa.Integer(), nullable=True)
        batch_op.alter_column("height_cm", existing_type=sa.Float(), nullable=True)
        batch_op.alter_column("target_weight_kg", existing_type=sa.Float(), nullable=True)

    w_cols = {col["name"] for col in inspector.get_columns("weights")}
    if "bone_mass_kg" not in w_cols:
        with op.batch_alter_table("weights") as batch_op:
            batch_op.add_column(sa.Column("bone_mass_kg", sa.Float(), nullable=True))


def downgrade() -> None:
    if context.is_offline_mode():
        op.drop_column("weights", "bone_mass_kg")
        op.drop_column("user_profile", "target_sleep_hours")
        op.drop_column("user_profile", "timezone")
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)

    w_cols = {col["name"] for col in inspector.get_columns("weights")}
    if "bone_mass_kg" in w_cols:
        with op.batch_alter_table("weights") as batch_op:
            batch_op.drop_column("bone_mass_kg")

    up_cols = {col["name"] for col in inspector.get_columns("user_profile")}
    with op.batch_alter_table("user_profile") as batch_op:
        if "target_sleep_hours" in up_cols:
            batch_op.drop_column("target_sleep_hours")
        if "timezone" in up_cols:
            batch_op.drop_column("timezone")
