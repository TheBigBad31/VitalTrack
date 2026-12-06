"""Tests unitaires pour BALI-339 : hygiène BDD, NULL vs 0.0, filtrage demo, migration et backup 11/11."""

from datetime import date, datetime, timezone
import os
import pytest
from fastapi.testclient import TestClient

from src.db import Database
from src.models import ActivityEntry, WeightEntry
from api.index import app


@pytest.fixture()
def temp_db(tmp_path):
    db_file = tmp_path / "test_bali339.db"
    db = Database(db_path=str(db_file))
    return db


def test_batch_insert_weights_preserves_nulls(temp_db):
    entry = WeightEntry(
        date=date(2026, 12, 1),
        weight_kg=75.2,
        body_fat_pct=None,
        muscle_mass_kg=None,
        bone_mass_kg=None,
        water_pct=None,
        bmi=None,
        trend_7d_kg=None,
        source="manual",
    )
    inserted = temp_db.batch_insert_weights([entry], user_id=1)
    assert inserted == 1

    rows = temp_db.get_weights(limit=10, user_id=1, exclude_simulation=True)
    assert len(rows) == 1
    w = rows[0]
    assert w.weight_kg == 75.2
    assert w.body_fat_pct is None
    assert w.muscle_mass_kg is None
    assert w.bone_mass_kg is None
    assert w.water_pct is None
    assert w.bmi is None
    assert w.trend_7d_kg is None


def test_exclude_simulation_filters_demo_and_simulation(temp_db):
    temp_db.insert_weight(WeightEntry(date=date(2026, 12, 1), weight_kg=74.0, source="manual"), user_id=1)
    temp_db.insert_weight(WeightEntry(date=date(2026, 12, 2), weight_kg=75.0, source="demo"), user_id=1)
    temp_db.insert_weight(WeightEntry(date=date(2026, 12, 3), weight_kg=76.0, source="simulation"), user_id=1)

    real_weights = temp_db.get_weights(limit=10, user_id=1, exclude_simulation=True)
    assert [w.source for w in real_weights] == ["manual"]

    temp_db.insert_activity(ActivityEntry(date=date(2026, 12, 1), steps=5000, source="health_connect"), user_id=1)
    temp_db.insert_activity(ActivityEntry(date=date(2026, 12, 2), steps=6000, source="demo"), user_id=1)
    temp_db.insert_activity(ActivityEntry(date=date(2026, 12, 3), steps=7000, source="simulation"), user_id=1)

    real_acts = temp_db.get_activities(limit=10, user_id=1, exclude_simulation=True)
    assert [a.source for a in real_acts] == ["health_connect"]


def test_reset_demo_blocked_in_production(monkeypatch, temp_db):
    from src.dependencies import get_current_user, get_db
    from src.auth import AuthUser

    app.dependency_overrides[get_db] = lambda: temp_db
    app.dependency_overrides[get_current_user] = lambda: AuthUser(id=1, uuid="test-uuid", email="test@example.com", name="Test")
    try:
        client = TestClient(app)
        monkeypatch.setenv("APP_ENV", "production")
        resp = client.post("/api/profile/reset-demo")
        assert resp.status_code == 403

        monkeypatch.delenv("APP_ENV", raising=False)
        monkeypatch.setenv("VERCEL_ENV", "production")
        resp2 = client.post("/api/profile/reset-demo")
        assert resp2.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_new_profile_has_no_hardcoded_personal_defaults_and_computes_age(temp_db):
    prof = temp_db.get_user_profile(user_id=99)
    assert prof["age"] is None
    assert prof["height_cm"] is None
    assert prof["target_weight_kg"] is None
    assert prof["current_weight_kg"] is None

    updated = temp_db.update_user_profile(
        {"birth_date": "1990-01-01", "timezone": "America/New_York", "target_sleep_hours": 7.5},
        user_id=99,
    )
    assert updated["age"] is not None and updated["age"] >= 35
    assert updated["timezone"] == "America/New_York"
    assert updated["target_sleep_hours"] == 7.5


def test_bone_mass_kg_persisted(temp_db):
    saved = temp_db.insert_weight(
        WeightEntry(date=date(2026, 12, 4), weight_kg=73.5, bone_mass_kg=3.1, source="withings"),
        user_id=1,
    )
    assert saved.bone_mass_kg == 3.1
    fetched = temp_db.get_weights(limit=5, user_id=1)
    assert fetched[-1].bone_mass_kg == 3.1


def test_full_backup_round_trip_11_tables(temp_db):
    now_iso = datetime.now(timezone.utc).isoformat()
    backup_payload = {
        "profile": {"name": "Alice", "height_cm": 168.0, "timezone": "Europe/Paris", "target_sleep_hours": 8.0},
        "devices": [{"device_id": "withings", "name": "Withings", "device_type": "scale", "connected": True}],
        "weights": [{"date": "2026-12-01", "weight_kg": 62.5, "bone_mass_kg": 2.6, "source": "manual"}],
        "activities": [{"date": "2026-12-01", "steps": 8500, "source": "health_connect"}],
        "meals": [{"date": "2026-12-01", "meal_type": "lunch", "total_calories_kcal": 600.0, "protein_g": 35.0, "carbs_g": 60.0, "fat_g": 20.0}],
        "saved_meals": [{"name": "Bowl", "meal_type": "lunch", "total_calories_kcal": 550.0, "protein_g": 30.0, "carbs_g": 55.0, "fat_g": 18.0, "items": []}],
        "daily_metrics": [{"date": "2026-12-01", "resting_hr_bpm": 58, "hrv_rmssd_ms": 48.0, "source": "ringconn"}],
        "workouts": [{"activity_type": "running", "start_time": now_iso, "duration_sec": 1800, "calories_kcal": 300.0}],
        "sleep_sessions": [{"date": "2026-12-01", "duration_sec": 28800, "efficiency_pct": 92.0, "stages": [{"stage": "deep", "start_time": now_iso, "end_time": now_iso, "duration_sec": 7200}]}],
        "hydration_logs": [{"timestamp": now_iso, "amount_ml": 500.0, "drink_type": "water"}],
        "consents": [{"consent_type": "gdpr_analytics", "granted": True, "granted_at": now_iso}],
    }

    res = temp_db.import_full_backup(backup_payload, overwrite=True, user_id=1)
    assert res["status"] == "success"
    for key in ("weights", "activities", "meals", "devices", "saved_meals", "daily_metrics", "workouts", "sleep_sessions", "hydration_logs", "consents"):
        assert res["imported"][key] == 1

    exported = temp_db.export_full_backup(user_id=1)
    assert len(exported["saved_meals"]) == 1
    assert len(exported["daily_metrics"]) == 1
    assert len(exported["workouts"]) == 1
    assert len(exported["sleep_sessions"]) == 1
    assert len(exported["sleep_sessions"][0]["stages"]) == 1
    assert len(exported["hydration_logs"]) == 1
    assert len(exported["consents"]) == 1
