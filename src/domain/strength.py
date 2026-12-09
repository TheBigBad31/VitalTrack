"""Pure domain logic for strength training (tonnage, 1RM, progressive overload, kcal, muscle volume)."""

from typing import Any, Dict, List, Optional


def compute_set_tonnage(
    weight_kg: Optional[float],
    reps: Optional[int],
    load_mode: str = "total_kg",
    metric_type: str = "reps",
) -> float:
    """Compute real tonnage (kg) for a single set.

    Rules:
    - weight * reps
    - x2 if load_mode == "per_hand_kg"
    - x2 if metric_type == "reps_per_side"
    - 0.0 if load_mode == "bodyweight" without added weight (weight_kg <= 0)
    """
    if not reps or reps <= 0:
        return 0.0
    w = float(weight_kg or 0.0)
    if w <= 0.0:
        return 0.0

    multiplier = 1.0
    if load_mode == "per_hand_kg":
        multiplier *= 2.0
    if metric_type == "reps_per_side":
        multiplier *= 2.0

    return round(w * reps * multiplier, 2)


def compute_session_tonnage(sets: List[Dict[str, Any]]) -> float:
    """Compute total real tonnage across completed sets in a session."""
    total = 0.0
    for s in sets:
        if not s.get("completed", True):
            continue
        total += compute_set_tonnage(
            weight_kg=s.get("actual_weight_kg"),
            reps=s.get("actual_reps"),
            load_mode=s.get("load_mode") or "total_kg",
            metric_type=s.get("metric_type") or "reps",
        )
    return round(total, 2)


def compute_estimated_1rm(weight_kg: Optional[float], reps: Optional[int]) -> Optional[float]:
    """Compute estimated 1RM using Epley formula: weight * (1 + reps / 30)."""
    if not reps or reps <= 0 or not weight_kg or weight_kg <= 0:
        return None
    return round(float(weight_kg) * (1.0 + int(reps) / 30.0), 2)


def compute_progressive_overload_suggestion(
    last_sets: List[Dict[str, Any]],
    metric_type: str = "reps",
    load_mode: str = "total_kg",
    target_reps_min: Optional[int] = 8,
    target_reps_max: Optional[int] = 12,
    target_duration_sec_max: Optional[int] = 45,
) -> Optional[Dict[str, Any]]:
    """Compute progressive overload suggestion from the last completed session sets.

    Returns a dict with:
    - action: "increase_weight" | "increase_duration" | "increase_reps"
    - suggested_weight_kg: Optional[float]
    - suggested_reps: Optional[int]
    - suggested_duration_sec: Optional[int]
    - reason: str
    """
    completed_sets = [s for s in last_sets if s.get("completed", True)]
    if not completed_sets:
        return None

    weights = [float(s.get("actual_weight_kg") or 0.0) for s in completed_sets]
    current_weight = max(weights) if weights else 0.0

    if metric_type == "duration_sec":
        durations = [int(s.get("actual_duration_sec") or 0) for s in completed_sets]
        dur_max = target_duration_sec_max or 45
        if durations and all(d >= dur_max for d in durations):
            new_dur = dur_max + 5
            return {
                "action": "increase_duration",
                "suggested_weight_kg": current_weight,
                "suggested_reps": None,
                "suggested_duration_sec": new_dur,
                "reason": f"Toutes les séries >= {dur_max}s : passer à {new_dur}s.",
            }
        min_dur = min(durations) if durations else 0
        return {
            "action": "increase_duration",
            "suggested_weight_kg": current_weight,
            "suggested_reps": None,
            "suggested_duration_sec": min_dur + 5,
            "reason": f"Maintenir la charge et viser +5s ({min_dur + 5}s) sur la série la plus faible.",
        }

    reps_list = [int(s.get("actual_reps") or 0) for s in completed_sets]
    r_max = target_reps_max or 12
    r_min = target_reps_min or 8

    if reps_list and all(r >= r_max for r in reps_list):
        increment = 1.0 if (load_mode == "per_hand_kg" or current_weight < 15.0) else 2.0
        new_weight = round(current_weight + increment, 2)
        return {
            "action": "increase_weight",
            "suggested_weight_kg": new_weight,
            "suggested_reps": r_min,
            "suggested_duration_sec": None,
            "reason": f"Toutes les séries >= {r_max} reps : +{increment:g} kg ({new_weight:g} kg) et retour à {r_min} reps.",
        }

    min_reps = min(reps_list) if reps_list else r_min
    return {
        "action": "increase_reps",
        "suggested_weight_kg": current_weight,
        "suggested_reps": min_reps + 1,
        "suggested_duration_sec": None,
        "reason": f"Maintenir {current_weight:g} kg et viser +1 rep ({min_reps + 1}) sur la série la plus faible.",
    }


def estimate_strength_kcal(
    duration_minutes: int,
    user_weight_kg: Optional[float] = None,
    completed_sets_count: int = 0,
    total_sets_count: int = 0,
    base_met: float = 5.0,
) -> float:
    """Estimate calories burned during a strength session using MET formula.

    Formula: MET (weighted by completion ratio) * weight_kg * (duration_minutes / 60).
    Fallback user weight is 75.0 kg.
    """
    if duration_minutes <= 0:
        return 0.0
    weight = float(user_weight_kg) if user_weight_kg and user_weight_kg > 0 else 75.0
    if total_sets_count > 0:
        ratio = max(0.3, min(1.2, completed_sets_count / total_sets_count))
    else:
        ratio = 1.0
    effective_met = base_met * ratio
    kcal = effective_met * weight * (duration_minutes / 60.0)
    return round(kcal, 1)


def _parse_muscle_list(raw: Any) -> List[str]:
    """Parse muscle group value from list, JSON array string, or CSV/plain string."""
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(m).strip() for m in raw if str(m).strip()]
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                import json

                parsed = json.loads(text)
                if isinstance(parsed, list):
                    return [str(m).strip() for m in parsed if str(m).strip()]
            except Exception:
                pass
        return [m.strip() for m in text.split(",") if m.strip()]
    return []


def aggregate_muscle_volume(sets: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Aggregate effective sets and tonnage by primary/secondary muscle group.

    Primary muscle receives 1.0 effective set + full tonnage;
    each secondary muscle receives 0.5 effective set + 0.5 tonnage.
    """
    stats: Dict[str, Dict[str, Any]] = {}

    def _ensure(muscle: str) -> Dict[str, Any]:
        if muscle not in stats:
            stats[muscle] = {"muscle": muscle, "effective_sets": 0.0, "tonnage_kg": 0.0}
        return stats[muscle]

    for s in sets:
        if not s.get("completed", True):
            continue
        tonnage = compute_set_tonnage(
            weight_kg=s.get("actual_weight_kg"),
            reps=s.get("actual_reps"),
            load_mode=s.get("load_mode") or "total_kg",
            metric_type=s.get("metric_type") or "reps",
        )
        primaries = _parse_muscle_list(s.get("primary_muscle") or s.get("muscle_groups_primary"))
        for primary in primaries:
            entry = _ensure(primary)
            entry["effective_sets"] = round(entry["effective_sets"] + 1.0, 2)
            entry["tonnage_kg"] = round(entry["tonnage_kg"] + tonnage, 2)

        secondaries = _parse_muscle_list(s.get("secondary_muscles") or s.get("muscle_groups_secondary"))
        for sec in secondaries:
            entry = _ensure(sec)
            entry["effective_sets"] = round(entry["effective_sets"] + 0.5, 2)
            entry["tonnage_kg"] = round(entry["tonnage_kg"] + tonnage * 0.5, 2)

    return stats
