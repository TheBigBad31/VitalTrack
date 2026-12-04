"""Tests de non-régression : alembic_version.version_num >= 128 chars sur PostgreSQL."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_alembic_env_widens_version_num_for_postgres():
    env_py = (ROOT / "alembic" / "env.py").read_text(encoding="utf-8")

    assert 'connection.dialect.name == "postgresql"' in env_py
    assert "ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128)" in env_py


def test_db_ensures_refresh_tokens_table_on_postgres():
    db_py = (ROOT / "src" / "db.py").read_text(encoding="utf-8")

    assert "CREATE TABLE IF NOT EXISTS refresh_tokens" in db_py
