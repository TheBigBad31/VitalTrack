"""Unit tests for src/domain/strength.py."""

from src.domain.strength import (
    aggregate_muscle_volume,
    compute_estimated_1rm,
    compute_progressive_overload_suggestion,
    compute_session_tonnage,
    compute_set_tonnage,
    estimate_strength_kcal,
)


def test_compute_set_tonnage_variants():
    assert compute_set_tonnage(80, 10, load_mode="total_kg", metric_type="reps") == 800.0
    assert compute_set_tonnage(20, 10, load_mode="per_hand_kg", metric_type="reps") == 400.0
    assert compute_set_tonnage(15, 8, load_mode="total_kg", metric_type="reps_per_side") == 240.0
    assert compute_set_tonnage(12, 10, load_mode="per_hand_kg", metric_type="reps_per_side") == 480.0
    assert compute_set_tonnage(0, 12, load_mode="bodyweight", metric_type="reps") == 0.0
    assert compute_set_tonnage(10, 10, load_mode="bodyweight", metric_type="reps") == 100.0


def test_compute_session_tonnage_ignores_incomplete():
    sets = [
        {"actual_weight_kg": 60, "actual_reps": 10, "load_mode": "total_kg", "metric_type": "reps", "completed": True},
        {"actual_weight_kg": 60, "actual_reps": 10, "load_mode": "total_kg", "metric_type": "reps", "completed": False},
    ]
    assert compute_session_tonnage(sets) == 600.0


def test_compute_estimated_1rm_epley():
    assert compute_estimated_1rm(100, 10) == 133.33
    assert compute_estimated_1rm(0, 10) is None
    assert compute_estimated_1rm(100, 0) is None


def test_progressive_overload_increase_weight():
    last_sets = [
        {"actual_weight_kg": 20.0, "actual_reps": 12, "completed": True},
        {"actual_weight_kg": 20.0, "actual_reps": 12, "completed": True},
    ]
    res = compute_progressive_overload_suggestion(
        last_sets, metric_type="reps", load_mode="total_kg", target_reps_min=8, target_reps_max=12
    )
    assert res["action"] == "increase_weight"
    assert res["suggested_weight_kg"] == 22.0
    assert res["suggested_reps"] == 8

    res_per_hand = compute_progressive_overload_suggestion(
        last_sets, metric_type="reps", load_mode="per_hand_kg", target_reps_min=8, target_reps_max=12
    )
    assert res_per_hand["suggested_weight_kg"] == 21.0


def test_progressive_overload_increase_reps_and_duration():
    last_sets = [
        {"actual_weight_kg": 40.0, "actual_reps": 10, "completed": True},
        {"actual_weight_kg": 40.0, "actual_reps": 9, "completed": True},
    ]
    res = compute_progressive_overload_suggestion(last_sets, target_reps_min=8, target_reps_max=12)
    assert res["action"] == "increase_reps"
    assert res["suggested_weight_kg"] == 40.0
    assert res["suggested_reps"] == 10

    dur_sets = [{"actual_weight_kg": 0.0, "actual_duration_sec": 45, "completed": True}]
    res_dur = compute_progressive_overload_suggestion(
        dur_sets, metric_type="duration_sec", target_duration_sec_max=45
    )
    assert res_dur["action"] == "increase_duration"
    assert res_dur["suggested_duration_sec"] == 50


def test_estimate_strength_kcal_and_muscle_volume():
    kcal = estimate_strength_kcal(duration_minutes=60, user_weight_kg=80.0, completed_sets_count=10, total_sets_count=10)
    assert kcal == 400.0

    kcal_fallback = estimate_strength_kcal(duration_minutes=60)
    assert kcal_fallback == 375.0

    vol = aggregate_muscle_volume(
        [
            {
                "actual_weight_kg": 50,
                "actual_reps": 10,
                "load_mode": "total_kg",
                "metric_type": "reps",
                "primary_muscle": "chest",
                "secondary_muscles": ["triceps"],
                "completed": True,
            }
        ]
    )
    assert vol["chest"]["effective_sets"] == 1.0
    assert vol["chest"]["tonnage_kg"] == 500.0
    assert vol["triceps"]["effective_sets"] == 0.5
    assert vol["triceps"]["tonnage_kg"] == 250.0
