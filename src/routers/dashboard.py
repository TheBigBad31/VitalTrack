"""Router FastAPI pour l'agrégation du Dashboard (VitalTrack).

Endpoints :
- GET /api/dashboard : données globales unifiées pour les 5 vues de dashboards
"""

import asyncio
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from src.repositories.metrics import workout_local_date as _workout_local_date
from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, Depends, Query

from src.auth import AuthUser
from src.connectors.registry import DeviceConnectorRegistry
from src.db import Database
from src.dependencies import (
    get_current_user,
    get_db,
    get_device_registry,
    get_nutrition_engine,
    invalidate_dashboard_cache,
)
from src.routers.friends import verify_view_access


from src.analytics import detect_metabolic_plateau
from src.cache import dashboard_cache, DEFAULT_TTL_SECONDS
from src.meal_recommendations import get_daily_nutrition_targets
from src.nutrition_engine import NutritionEngine
from src.domain.nutrition import (
    calculate_dynamic_tdee_target,
    compute_daily_macro_goals_history,
)

router = APIRouter(tags=["dashboard"])

DASHBOARD_CACHE = dashboard_cache
DASHBOARD_CACHE_TTL_SECONDS = DEFAULT_TTL_SECONDS


@router.get("/api/dashboard")
async def get_dashboard_data(
    include_simulation: bool = Query(False, description="Inclure ou exclure les données de simulation"),
    user_id: Optional[int] = Query(None, description="Identifiant optionnel d'un utilisateur ami pour consultation en lecture seule"),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
    nutrition_engine: NutritionEngine = Depends(get_nutrition_engine),
    device_registry: DeviceConnectorRegistry = Depends(get_device_registry),
):
    """Renvoie les données unifiées pour alimenter l'ensemble des 5 vues de dashboards pour l'utilisateur connecté ou un ami."""
    if nutrition_engine is None or getattr(nutrition_engine, "db", None) is not db:
        nutrition_engine = NutritionEngine(db=db)

    target_uid = current_user.id if user_id is None else user_id
    verify_view_access(target_uid, current_user, database=db)
    user_id = target_uid

    cache_key = (user_id, include_simulation)
    cached_data = DASHBOARD_CACHE.get(cache_key)
    if cached_data is not None:
        return cached_data

    profile, meals, daily_metrics_rows, saved_devices_raw, user_workouts = await asyncio.gather(
        asyncio.to_thread(db.get_user_profile, user_id=user_id),
        asyncio.to_thread(db.get_meals, limit=200, user_id=user_id),
        asyncio.to_thread(db.get_daily_metrics, limit=5, user_id=user_id),
        asyncio.to_thread(db.get_user_devices, user_id=user_id),
        asyncio.to_thread(db.get_workouts, limit=30, user_id=user_id),
    )
    saved_devices = {dev["device_id"]: dev for dev in saved_devices_raw}

    effective_exclude = not include_simulation and not bool(profile.get("is_demo_profile"))

    weights, activities = await asyncio.gather(
        asyncio.to_thread(db.get_weights, limit=90, user_id=user_id, exclude_simulation=effective_exclude),
        asyncio.to_thread(db.get_activities, limit=90, user_id=user_id, exclude_simulation=effective_exclude),
    )
    if not weights and not effective_exclude:
        weights = await asyncio.to_thread(db.get_weights, limit=90, user_id=user_id, exclude_simulation=False)
    if not activities and not effective_exclude:
        activities = await asyncio.to_thread(db.get_activities, limit=90, user_id=user_id, exclude_simulation=False)

    user_tz = profile.get("timezone") or "Europe/Paris"
    try:
        tz_info = ZoneInfo(user_tz)
    except ZoneInfoNotFoundError:
        user_tz = "Europe/Paris"
        tz_info = ZoneInfo(user_tz)
    today = datetime.now(tz_info).date()
    latest_weight = weights[-1] if weights else None
    effective_weight_kg = (
        latest_weight.weight_kg
        if latest_weight
        else (profile.get("current_weight_kg") or profile.get("target_weight_kg"))
    )

    weight_7d_change = 0.0
    if len(weights) >= 7:
        weight_7d_change = round(weights[-1].weight_kg - weights[-7].weight_kg, 2)
    elif len(weights) >= 2:
        weight_7d_change = round(weights[-1].weight_kg - weights[0].weight_kg, 2)

    today_activity = next((a for a in reversed(activities) if a.date == today), None)
    today_metrics = [m for m in daily_metrics_rows if m.date == today]
    today_metric = today_metrics[0] if today_metrics else None

    daily_nutrition = nutrition_engine.get_daily_nutrition_summary(today, user_id=user_id, meals=meals)
    if effective_weight_kg and profile.get("height_cm") and profile.get("age"):
        energy_balance = nutrition_engine.calculate_daily_energy_balance(
            target_date=today,
            user_weight_kg=effective_weight_kg,
            user_height_cm=profile["height_cm"],
            user_age=profile["age"],
            gender=profile.get("gender") or "male",
            user_id=user_id,
            meals=meals,
            activities=activities,
        )
    else:
        energy_balance = {
            "bmr_kcal": None,
            "tdee_kcal": None,
            "calories_intake_kcal": daily_nutrition.get("total_calories_kcal", 0.0),
            "calories_in_kcal": daily_nutrition.get("total_calories_kcal", 0.0),
            "calories_burned_kcal": None,
            "net_energy_balance_kcal": None,
            "balance_kcal": None,
            "status": "insufficient_data",
            "recommendation": "Complétez votre profil (poids, taille, âge) pour calculer votre bilan énergétique.",
        }
    today_workouts = [
        w for w in (user_workouts or [])
        if _workout_local_date(w.start_time, user_tz) == today
    ]
    today_workout_calories = round(sum(float(w.calories_kcal or 0.0) for w in today_workouts), 1)

    today_steps = (today_activity.steps if today_activity else (today_metric.steps if today_metric else 0)) or 0

    # Calcul dynamique du budget calorique et glucidique du jour
    goal_id = profile.get("goal_profile_id") or "weight_loss"
    goal_delta_map = {"weight_loss": -500.0, "maintenance": 0.0, "recomposition": -200.0, "muscle_gain": 300.0}
    goal_delta = goal_delta_map.get(goal_id, -500.0)

    dynamic_tdee = calculate_dynamic_tdee_target(
        bmr_kcal=energy_balance["bmr_kcal"],
        steps=today_steps,
        workout_calories_kcal=today_workout_calories,
        goal_delta=goal_delta,
        weight_kg=effective_weight_kg or 80.0,
        target_steps=int(profile.get("target_steps") or 10000),
        activity_level=profile.get("activity_level") or "moderately_active",
    )
    neat_steps_kcal = dynamic_tdee.get("neat_steps_kcal", round(today_steps * 0.04, 1))
    daily_targets = get_daily_nutrition_targets(
        db,
        user_id=user_id,
        target_calories_override=dynamic_tdee["target_calories_intake"],
        carbs_target_override=dynamic_tdee["daily_carbs_target_g"],
        weight_kg=effective_weight_kg,
        profile=profile,
    )
    effective_target_calories = daily_targets["calories"]
    metabolic_plateau = detect_metabolic_plateau(
        weights=weights,
        meals=meals,
        activities=activities,
        profile=profile,
        today=today,
    )

    seven_days = [(today - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    meals_by_day = {}
    for d_str in seven_days:
        d_date = date.fromisoformat(d_str)
        day_meals = [m for m in meals if m.date == d_date]
        day_dict = {
            "breakfast": 0.0,
            "lunch": 0.0,
            "dinner": 0.0,
            "snack": 0.0,
            "total": 0.0,
            "protein_g": 0.0,
            "carbs_g": 0.0,
            "fat_g": 0.0,
            "fiber_g": 0.0,
        }
        for m in day_meals:
            day_dict[m.meal_type] = round(day_dict[m.meal_type] + m.total_calories_kcal, 1)
            day_dict["total"] = round(day_dict["total"] + m.total_calories_kcal, 1)
            day_dict["protein_g"] = round(day_dict["protein_g"] + float(m.protein_g or 0.0), 1)
            day_dict["carbs_g"] = round(day_dict["carbs_g"] + float(m.carbs_g or 0.0), 1)
            day_dict["fat_g"] = round(day_dict["fat_g"] + float(m.fat_g or 0.0), 1)
            day_dict["fiber_g"] = round(day_dict["fiber_g"] + float(m.fiber_g or 0.0), 1)
        meals_by_day[d_str] = day_dict

    daily_goals_history = compute_daily_macro_goals_history(
        meals=meals,
        targets=daily_targets,
        today=today,
        days=30,
        weight_kg=effective_weight_kg,
        rules=daily_targets.get("rules"),
    )

    device_statuses = []
    for d in device_registry.list_all():
        saved_d = saved_devices.get(d.id, {})
        is_conn = bool(saved_d.get("connected"))
        sync_status = saved_d.get("sync_status", "connected" if is_conn else "disconnected")
        last_sync = saved_d.get("last_sync_at") or saved_d.get("last_sync")
        device_statuses.append({
            "id": d.id,
            "device_id": d.id,
            "name": saved_d.get("name") or d.name,
            "device_type": d.device_type,
            "is_configured": is_conn,
            "connected": is_conn,
            "status": sync_status,
            "sync_status": sync_status,
            "auth_type": saved_d.get("auth_type", "none"),
            "account_email": saved_d.get("account_email"),
            "last_sync": last_sync,
            "last_sync_at": last_sync,
            "has_credentials": bool(saved_d.get("has_credentials")),
            "api_key_masked": saved_d.get("api_key_masked"),
        })

    dashboard_res = {
        "profile": profile,
        "current_user": current_user.model_dump(),
        "summary": {
            "current_weight_kg": latest_weight.weight_kg if latest_weight else None,
            "weight_trend_7d_kg": latest_weight.trend_7d_kg if latest_weight else None,
            "weight_7d_variation_kg": weight_7d_change if latest_weight else None,
            "body_fat_pct": latest_weight.body_fat_pct if latest_weight else None,
            "muscle_mass_kg": latest_weight.muscle_mass_kg if latest_weight else None,
            "water_pct": latest_weight.water_pct if latest_weight else None,
            "bmi": latest_weight.bmi if latest_weight else None,
            "target_weight_kg": profile.get("target_weight_kg", 77.0),
            "steps": (today_activity.steps if today_activity else (today_metric.steps if today_metric else 0)) or 0,
            "steps_target": profile.get("target_steps", 10000),
            "calories_intake_kcal": energy_balance["calories_intake_kcal"],
            "calories_consumed_kcal": energy_balance["calories_intake_kcal"],
            "calories_burned_kcal": energy_balance["calories_burned_kcal"],
            "bmr_kcal": energy_balance["bmr_kcal"],
            "workout_calories_kcal": today_workout_calories,
            "neat_steps_kcal": neat_steps_kcal,
            "net_energy_balance_kcal": energy_balance["net_energy_balance_kcal"],
            "target_calories_intake": effective_target_calories,
            "base_target_calories_intake": profile.get("target_calories_intake", 2000.0),
            "targets": daily_targets,
            "dynamic_tdee": dynamic_tdee,
            "energy_status": energy_balance["status"],
            "recommendation": energy_balance["recommendation"],
            "metabolic_plateau": metabolic_plateau,
            "macros": daily_nutrition["macros"],
            "resting_hr_bpm": (today_activity.resting_hr_bpm if today_activity and today_activity.resting_hr_bpm else (today_metric.resting_hr_bpm if today_metric else None)),
            "hrv_ms": (today_activity.hrv_ms if today_activity and today_activity.hrv_ms else (today_metric.hrv_rmssd_ms if today_metric else None)),
            "sleep_score": (today_activity.sleep_score if today_activity and today_activity.sleep_score else (today_metric.sleep_score if today_metric else None)),
        },
        "weights_history": [w.model_dump() for w in weights],
        "activities_history": [a.model_dump() for a in activities],
        "recent_meals": [m.model_dump() for m in meals],
        "meals_by_day_7d": meals_by_day,
        "daily_goals_history": daily_goals_history,
        "devices": device_statuses,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    DASHBOARD_CACHE.set(cache_key, dashboard_res)
    return dashboard_res
