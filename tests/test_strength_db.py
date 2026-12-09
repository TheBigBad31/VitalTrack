"""Tests unitaires pour le schéma Musculation, le seed Full Body et StrengthRepository."""

import pytest

from src.db import Database
from src.seeds.exercises import (
    PUBLIC_EXERCISES,
    seed_default_full_body_routine,
    seed_public_exercises,
)


@pytest.fixture
def strength_db(tmp_path):
    db_file = tmp_path / "test_strength.db"
    db = Database(db_path=str(db_file), auto_migrate=True)
    with db.get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (uuid, email, password_hash, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            ("uuid-u1", "u1@example.com", "hash1", "2026-12-09T00:00:00Z", "2026-12-09T00:00:00Z"),
        )
        cur.execute(
            "INSERT INTO users (uuid, email, password_hash, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            ("uuid-u2", "u2@example.com", "hash2", "2026-12-09T00:00:00Z", "2026-12-09T00:00:00Z"),
        )
        conn.commit()
    return db


def test_seed_public_exercises_idempotent(strength_db):
    first = seed_public_exercises(strength_db)
    assert len(first) == len(PUBLIC_EXERCISES)
    assert "Squat gobelet" in first
    assert "Planche au sol" in first

    second = seed_public_exercises(strength_db)
    assert second == first


def test_seed_default_full_body_routine_idempotent_and_superset(strength_db):
    r1 = seed_default_full_body_routine(strength_db, user_id=1)
    r2 = seed_default_full_body_routine(strength_db, user_id=1)
    assert r1 == r2

    routine = strength_db.strength.get_routine(r1, user_id=1)
    assert routine is not None
    assert routine["name"] == "Séance Full Body"
    assert len(routine["items"]) == 7

    superset_items = [it for it in routine["items"] if str(it.get("superset_group")) == "1"]
    assert len(superset_items) == 2
    assert superset_items[0]["rest_sec"] == 0
    assert superset_items[1]["rest_sec"] == 60


def test_exercise_catalog_crud_and_isolation(strength_db):
    seed_public_exercises(strength_db)

    ex_id = strength_db.strength.create_exercise(
        user_id=1,
        data={
            "name": "Curl marteau perso",
            "muscle_groups_primary": ["Biceps", "Avant-bras"],
            "equipment": "Haltères",
            "metric_type": "reps",
            "load_mode": "per_hand_kg",
            "default_sets": 3,
            "default_reps_min": 10,
            "default_reps_max": 12,
            "default_weight_kg": 8.0,
            "default_rest_sec": 60,
        },
    )
    assert ex_id > 0

    # User 1 sees public + own
    u1_list = strength_db.strength.list_exercises(user_id=1, search="marteau")
    assert len(u1_list) == 1

    # User 2 cannot see/update/delete User 1's private exercise
    assert strength_db.strength.get_exercise(ex_id, user_id=2) is None
    assert strength_db.strength.update_exercise(ex_id, user_id=2, data={"name": "Hacked"}) is False
    assert strength_db.strength.delete_exercise(ex_id, user_id=2) is False

    # User 1 can update & delete
    assert strength_db.strength.update_exercise(ex_id, user_id=1, data={"default_weight_kg": 10.0}) is True
    updated = strength_db.strength.get_exercise(ex_id, user_id=1)
    assert updated["default_weight_kg"] == 10.0
    assert strength_db.strength.delete_exercise(ex_id, user_id=1) is True
    assert strength_db.strength.get_exercise(ex_id, user_id=1) is None


def test_routines_sessions_sets_crud_isolation_and_n_minus_1(strength_db):
    ex_map = seed_public_exercises(strength_db)
    squat_id = ex_map["Squat gobelet"]

    routine_id = strength_db.strength.create_routine(
        user_id=1, data={"name": "Lower Body", "scheduled_days": ["tue", "thu"]}
    )
    item_id = strength_db.strength.add_routine_item(
        routine_id, user_id=1, data={"exercise_id": squat_id, "order_index": 0, "target_sets": 3}
    )
    assert item_id is not None

    # Isolation: User 2 cannot add item to User 1's routine or read it
    assert strength_db.strength.get_routine(routine_id, user_id=2) is None
    assert (
        strength_db.strength.add_routine_item(
            routine_id, user_id=2, data={"exercise_id": squat_id}
        )
        is None
    )

    # Completed session (N-1)
    s1 = strength_db.strength.create_session(
        user_id=1,
        data={
            "routine_id": routine_id,
            "title": "Lower Body #1",
            "started_at": "2026-12-01T10:00:00",
            "status": "completed",
        },
    )
    set1 = strength_db.strength.add_session_set(
        s1,
        user_id=1,
        data={
            "exercise_id": squat_id,
            "routine_item_id": item_id,
            "set_number": 1,
            "actual_reps": 14,
            "actual_weight_kg": 12.0,
            "rpe": 8,
            "completed": True,
        },
    )
    assert set1 is not None

    # In-progress session should NOT override N-1 completed lookup
    s2 = strength_db.strength.create_session(
        user_id=1,
        data={
            "routine_id": routine_id,
            "title": "Lower Body #2",
            "started_at": "2026-12-08T10:00:00",
            "status": "in_progress",
        },
    )
    strength_db.strength.add_session_set(
        s2,
        user_id=1,
        data={
            "exercise_id": squat_id,
            "set_number": 1,
            "actual_reps": 15,
            "actual_weight_kg": 14.0,
            "completed": True,
        },
    )

    last_sets = strength_db.strength.get_last_completed_sets_for_exercise(
        user_id=1, exercise_id=squat_id
    )
    assert len(last_sets) == 1
    assert last_sets[0]["session_id"] == s1
    assert last_sets[0]["actual_weight_kg"] == 12.0

    # Isolation: User 2 has no history
    assert (
        strength_db.strength.get_last_completed_sets_for_exercise(
            user_id=2, exercise_id=squat_id
        )
        == []
    )
