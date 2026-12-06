"""Router FastAPI pour le journal quotidien des repas (4 créneaux), les repas legacy et l'historique d'objectifs."""

import datetime as dt_module
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple, Union

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from src.auth import AuthUser
from src.db import Database
from src.dependencies import (
    get_calorie_estimator,
    get_current_user,
    get_db,
    get_nutrition_engine,
    invalidate_dashboard_cache,
)
from src.domain.nutrition import (
    calculate_bmr_mifflin_st_jeor,
    calculate_dynamic_tdee_target,
    compute_daily_macro_goals_history,
)
from src.meal_recommendations import (
    compute_weighted_meal_recommendations,
    get_daily_nutrition_targets,
    get_historical_meal_averages,
    get_historical_meal_candidates,
)
from src.models import CatalogItem, FoodItem, MealEntry, MealLog, MealType
from src.nutrition_engine import NutritionEngine
from src.repositories.metrics import workout_local_date
from src.routers.friends import verify_view_access
from src.vision_nutrition import PhotoCalorieEstimator

router = APIRouter(tags=["meals"])


def determine_meal_type(hour: Optional[int] = None) -> MealType:
    """Détermine automatiquement le créneau de repas (slot) selon l'heure courante ou fournie.

    5h - 11h : breakfast
    11h - 15h : lunch
    15h - 18h : snack
    18h - 23h : dinner
    23h - 5h : snack
    """
    if hour is None:
        hour = datetime.now().hour
    if 5 <= hour < 11:
        return "breakfast"
    elif 11 <= hour < 15:
        return "lunch"
    elif 15 <= hour < 18:
        return "snack"
    elif 18 <= hour < 23:
        return "dinner"
    else:
        return "snack"


class MealSaveRequest(BaseModel):
    date: Optional[dt_module.date] = None
    meal_type: Optional[MealType] = None
    photo_data_url: Optional[str] = None
    portion_scale: float = Field(1.0, ge=0.5, le=2.0)
    items: List[FoodItem] = Field(default_factory=list)
    total_calories_kcal: Optional[float] = None
    protein_g: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    fiber_g: Optional[float] = None
    meal_name: Optional[str] = None


class MealJournalAddItemRequest(BaseModel):
    date: Optional[dt_module.date] = None
    food_item_id: Optional[int] = None
    name: Optional[str] = None
    quantity: float = Field(..., gt=0, description="Quantité consommée")
    unit: Optional[str] = "g"
    calories: Optional[float] = None
    protein_g: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    fiber_g: Optional[float] = None


class MealJournalAddBatchRequest(BaseModel):
    date: Optional[dt_module.date] = None
    items: List[MealJournalAddItemRequest] = Field(..., min_length=1)


class SaveAsDishRequest(BaseModel):
    name: str = Field(..., min_length=1, description="Nom du plat à créer dans le catalogue")
    date: Optional[dt_module.date] = None
    photo_url: Optional[str] = None
    category: Optional[str] = Field(None, description="Catégorie alimentaire")


def calculate_day_summary(
    target_date: date,
    user_id: int = 1,
    db: Optional[Database] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Calcule les 4 repas et le résumé nutritionnel de la journée sans écriture en base."""
    active_db = db or get_db()
    logs = active_db.get_meal_logs_for_date(target_date, user_id=user_id)
    logs_by_type = {log.meal_type: log for log in logs}

    meal_types = ["breakfast", "lunch", "snack", "dinner"]
    meals_response = []
    day_total_cal = 0.0
    day_total_prot = 0.0
    day_total_carbs = 0.0
    day_total_fat = 0.0
    day_total_fiber = 0.0

    for mt in meal_types:
        mlog = logs_by_type.get(mt)
        if not mlog:
            mlog = MealLog(
                id=None,
                user_id=user_id,
                date=target_date,
                meal_type=mt,
                total_calories=0.0,
                total_protein_g=0.0,
                total_carbs_g=0.0,
                total_fat_g=0.0,
                total_fiber_g=0.0,
                items=[]
            )
        m_dict = mlog.model_dump()
        meals_response.append(m_dict)

        day_total_cal += mlog.total_calories
        day_total_prot += mlog.total_protein_g
        day_total_carbs += mlog.total_carbs_g
        day_total_fat += mlog.total_fat_g
        day_total_fiber += (mlog.total_fiber_g or 0.0)

    cal_p = day_total_prot * 4.0
    cal_c = day_total_carbs * 4.0
    cal_f = day_total_fat * 9.0
    sum_macro_cal = cal_p + cal_c + cal_f
    macros_pct = {
        "protein_pct": round((cal_p / sum_macro_cal) * 100.0, 1) if sum_macro_cal > 0 else 0.0,
        "carbs_pct": round((cal_c / sum_macro_cal) * 100.0, 1) if sum_macro_cal > 0 else 0.0,
        "fat_pct": round((cal_f / sum_macro_cal) * 100.0, 1) if sum_macro_cal > 0 else 0.0
    }

    day_summary = {
        "calories_consumed_kcal": round(day_total_cal, 1),
        "total_calories": round(day_total_cal, 1),
        "total_protein_g": round(day_total_prot, 1),
        "total_carbs_g": round(day_total_carbs, 1),
        "total_fat_g": round(day_total_fat, 1),
        "total_fiber_g": round(day_total_fiber, 1),
        "macros_pct": macros_pct
    }
    return meals_response, day_summary


@router.get("/api/meals/journal")
def get_meals_journal(
    date_param: Optional[str] = Query(None, alias="date", description="Date YYYY-MM-DD"),
    user_id: Optional[int] = Query(None, description="Identifiant optionnel d'un utilisateur ami pour consultation en lecture seule"),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Récupère les 4 repas du jour avec la composition et les totaux (lecture pure sans écriture en base)."""
    target_uid = current_user.id if user_id is None else user_id
    verify_view_access(target_uid, current_user, database=db)
    target_date = dt_module.date.fromisoformat(date_param) if date_param else dt_module.date.today()
    meals_response, day_summary = calculate_day_summary(target_date, user_id=target_uid, db=db)

    user_profile = db.get_user_profile(user_id=target_uid) if hasattr(db, "get_user_profile") else {}
    workouts = db.get_workouts(limit=30, user_id=target_uid) if hasattr(db, "get_workouts") else []
    user_tz = (user_profile or {}).get("timezone") or "Europe/Paris"
    day_workouts = [w for w in (workouts or []) if workout_local_date(w.start_time, user_tz) == target_date]
    workout_calories_kcal = round(sum(float(w.calories_kcal or 0.0) for w in day_workouts), 1)

    activities = db.get_activities(limit=30, user_id=target_uid) if hasattr(db, "get_activities") else []
    day_activity = next((a for a in reversed(activities) if a.date == target_date), None)
    day_steps = day_activity.steps if day_activity else 0

    weights = db.get_weights(limit=10, user_id=target_uid) if hasattr(db, "get_weights") else []
    latest_weight = weights[-1] if weights else None
    user_weight_kg = (
        latest_weight.weight_kg
        if latest_weight
        else (user_profile.get("current_weight_kg") or user_profile.get("target_weight_kg"))
    )
    height_cm = user_profile.get("height_cm")
    age = user_profile.get("age")
    if user_weight_kg and height_cm and age:
        bmr = calculate_bmr_mifflin_st_jeor(
            weight_kg=float(user_weight_kg),
            height_cm=float(height_cm),
            age=int(age),
            gender=user_profile.get("gender") if user_profile.get("gender") in ("male", "female") else "male"
        )
    else:
        bmr = 0.0
    goal_id = user_profile.get("goal_profile_id") or "weight_loss"
    goal_delta_map = {"weight_loss": -500.0, "maintenance": 0.0, "recomposition": -200.0, "muscle_gain": 300.0}
    goal_delta = goal_delta_map.get(goal_id, -500.0)

    dynamic_tdee = calculate_dynamic_tdee_target(
        bmr_kcal=bmr,
        steps=day_steps,
        workout_calories_kcal=workout_calories_kcal,
        goal_delta=goal_delta,
        weight_kg=user_weight_kg,
        target_steps=int(user_profile.get("target_steps") or 10000),
        activity_level=user_profile.get("activity_level") or "moderately_active",
    )
    targets = get_daily_nutrition_targets(
        db,
        user_id=target_uid,
        target_calories_override=dynamic_tdee["target_calories_intake"],
        carbs_target_override=dynamic_tdee["daily_carbs_target_g"],
        weight_kg=user_weight_kg,
    )
    meal_averages = get_historical_meal_averages(db, user_id=target_uid, before_date=target_date)
    historical_meals = get_historical_meal_candidates(db, user_id=target_uid, before_date=target_date)
    nutrition_guidance = compute_weighted_meal_recommendations(
        meals_response=meals_response,
        day_summary=day_summary,
        targets=targets,
        meal_averages=meal_averages,
        historical_meals=historical_meals,
    )

    return {
        "date": target_date.isoformat(),
        "meals": meals_response,
        "day_summary": day_summary,
        "targets": targets,
        "dynamic_tdee": dynamic_tdee,
        "workout_calories_kcal": workout_calories_kcal,
        "nutrition_guidance": nutrition_guidance,
    }


@router.post("/api/meals/journal/{meal_type}/items")
def add_item_to_meal_journal(
    meal_type: str,
    payload: Union[MealJournalAddItemRequest, MealJournalAddBatchRequest, List[MealJournalAddItemRequest]],
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Ajoute un ou plusieurs aliments/plats (avec quantité spécifiée) dans le repas d'une date."""
    if meal_type not in ["breakfast", "lunch", "snack", "dinner"]:
        raise HTTPException(status_code=400, detail="meal_type invalide (breakfast, lunch, snack, dinner)")

    if isinstance(payload, list):
        items_to_add = payload
        target_date = dt_module.date.today()
    elif isinstance(payload, MealJournalAddBatchRequest):
        items_to_add = payload.items
        target_date = payload.date or dt_module.date.today()
    else:
        items_to_add = [payload]
        target_date = payload.date or dt_module.date.today()

    resolved_items_by_date: Dict[dt_module.date, List[Dict[str, Any]]] = {}
    for it in items_to_add:
        item_target_date = it.date or target_date
        food_item = None
        if it.food_item_id:
            food_item = db.get_food_item_by_id(it.food_item_id, user_id=current_user.id)
            if not food_item:
                raise HTTPException(status_code=404, detail=f"Aliment de catalogue #{it.food_item_id} introuvable")

        name = it.name or (food_item.name if food_item else "Aliment")
        unit = it.unit or (food_item.default_unit if food_item else "g")
        qty = it.quantity

        if food_item:
            ratio = qty / (food_item.default_quantity or 100.0)
            cal = round(food_item.calories_per_unit * ratio, 1)
            prot = round(food_item.protein_per_unit_g * ratio, 1)
            carbs = round(food_item.carbs_per_unit_g * ratio, 1)
            fat = round(food_item.fat_per_unit_g * ratio, 1)
            fiber = round((food_item.fiber_per_unit_g or 0.0) * ratio, 1)
        else:
            cal = it.calories if it.calories is not None else 0.0
            prot = it.protein_g if it.protein_g is not None else 0.0
            carbs = it.carbs_g if it.carbs_g is not None else 0.0
            fat = it.fat_g if it.fat_g is not None else 0.0
            fiber = it.fiber_g if it.fiber_g is not None else 0.0

        resolved_items_by_date.setdefault(item_target_date, []).append({
            "name": name,
            "quantity": qty,
            "unit": unit,
            "calories": cal,
            "protein_g": prot,
            "carbs_g": carbs,
            "fat_g": fat,
            "fiber_g": fiber,
            "food_item_id": it.food_item_id
        })

    last_log = None
    for d_val, items_list in resolved_items_by_date.items():
        if len(items_list) == 1:
            it_data = items_list[0]
            last_log = db.add_item_to_meal_log(
                date_val=d_val,
                meal_type=meal_type,
                name=it_data["name"],
                quantity=it_data["quantity"],
                unit=it_data["unit"],
                calories=it_data["calories"],
                protein_g=it_data["protein_g"],
                carbs_g=it_data["carbs_g"],
                fat_g=it_data["fat_g"],
                fiber_g=it_data["fiber_g"],
                food_item_id=it_data["food_item_id"],
                user_id=current_user.id
            )
        else:
            last_log = db.batch_add_items_to_meal_log(
                date_val=d_val,
                meal_type=meal_type,
                items=items_list,
                user_id=current_user.id
            )

    action_date = last_log.date if last_log else target_date
    _, day_summary = calculate_day_summary(action_date, user_id=current_user.id, db=db)
    invalidate_dashboard_cache(current_user.id)

    return {
        "status": "success",
        "meal_type": meal_type,
        "meal_log": last_log.model_dump() if last_log else None,
        "day_summary": day_summary
    }


@router.delete("/api/meals/journal/items/{item_id}")
def delete_meal_journal_item(
    item_id: int,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Retire un aliment d'un repas et actualise le repas parent."""
    updated_log = db.delete_meal_log_item(item_id, user_id=current_user.id)
    if not updated_log:
        raise HTTPException(status_code=404, detail="Ligne d'aliment introuvable dans le journal")

    _, day_summary = calculate_day_summary(updated_log.date, user_id=current_user.id, db=db)
    invalidate_dashboard_cache(current_user.id)

    return {
        "status": "success",
        "message": f"Aliment #{item_id} retiré du repas",
        "meal_log": updated_log.model_dump(),
        "day_summary": day_summary
    }


@router.post("/api/meals/journal/{meal_type}/save-as-dish")
def save_meal_as_dish(
    meal_type: str,
    req: SaveAsDishRequest,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Transforme la composition d'un repas consommé en un nouveau plat réutilisable dans le catalogue."""
    target_date = req.date or dt_module.date.today()
    meal_log = db.get_or_create_meal_log(target_date, meal_type, user_id=current_user.id)

    if not meal_log.items:
        raise HTTPException(status_code=400, detail="Ce repas ne contient aucun aliment à sauvegarder comme plat")

    recipe_items = [
        {
            "food_item_id": item.food_item_id,
            "name": item.name,
            "quantity": item.quantity,
            "unit": item.unit,
            "calories": item.calories,
            "protein_g": item.protein_g,
            "carbs_g": item.carbs_g,
            "fat_g": item.fat_g,
            "fiber_g": item.fiber_g or 0.0,
        }
        for item in meal_log.items
    ]

    dish_item = CatalogItem(
        user_id=current_user.id,
        name=req.name.strip(),
        item_type="dish",
        category=req.category or "plats_composes",
        default_unit="portion",
        default_quantity=1.0,
        calories_per_unit=meal_log.total_calories,
        protein_per_unit_g=meal_log.total_protein_g,
        carbs_per_unit_g=meal_log.total_carbs_g,
        fat_per_unit_g=meal_log.total_fat_g,
        fiber_per_unit_g=meal_log.total_fiber_g or 0.0,
        photo_url=req.photo_url or meal_log.photo_url,
        recipe_items=recipe_items
    )
    created_dish = db.insert_food_item(dish_item, user_id=current_user.id)
    return {
        "status": "success",
        "message": f"Repas transformé en plat '{created_dish.name}' dans votre catalogue !",
        "dish": created_dish.model_dump()
    }


@router.get("/api/nutrition/goals-history")
def get_nutrition_goals_history(
    days: int = Query(14, ge=1, le=90, description="Nombre de jours d'historique (1 à 90)"),
    user_id: Optional[int] = Query(None, description="ID utilisateur ami en lecture seule"),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Retourne l'historique quotidien des objectifs (protéines, calories, glucides, lipides) et leurs KPIs d'adhérence."""
    target_uid = current_user.id if user_id is None else user_id
    verify_view_access(target_uid, current_user, database=db)

    profile = db.get_user_profile(user_id=target_uid)
    meals = db.get_meals(limit=max(200, days * 6), user_id=target_uid)
    weights = db.get_weights(limit=5, user_id=target_uid, exclude_simulation=not bool(profile.get("is_demo_profile")))
    latest_weight = weights[-1] if weights else None
    effective_weight_kg = (
        latest_weight.weight_kg
        if latest_weight
        else (profile.get("current_weight_kg") or profile.get("target_weight_kg"))
    )

    daily_targets = get_daily_nutrition_targets(db, user_id=target_uid, weight_kg=effective_weight_kg)
    return compute_daily_macro_goals_history(
        meals=meals,
        targets=daily_targets,
        today=dt_module.date.today(),
        days=days,
        weight_kg=effective_weight_kg,
        rules=daily_targets.get("rules"),
    )


@router.get("/api/meals")
def get_meals(
    limit: int = Query(50, ge=1, le=200),
    user_id: Optional[int] = Query(None, description="Identifiant optionnel d'un utilisateur ami pour consultation en lecture seule"),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Retourne les repas récemment enregistrés pour l'utilisateur connecté ou un ami autorisé."""
    target_uid = current_user.id if user_id is None else user_id
    verify_view_access(target_uid, current_user, database=db)
    meals = db.get_meals(limit=limit, user_id=target_uid)
    return [m.model_dump() for m in meals]


@router.post("/api/meals")
def log_meal(
    req: MealSaveRequest,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
    nutrition_engine: NutritionEngine = Depends(get_nutrition_engine),
    calorie_estimator: PhotoCalorieEstimator = Depends(get_calorie_estimator),
):
    """Enregistre définitivement un repas décomposé ou direct dans le journal alimentaire pour l'utilisateur connecté."""
    target_date = req.date or dt_module.date.today()
    meal_type = req.meal_type or determine_meal_type()

    if req.items:
        items = req.items
        saved = nutrition_engine.log_meal(
            date_val=target_date,
            meal_type=meal_type,
            items=items,
            photo_data_url=req.photo_data_url,
            user_id=current_user.id
        )
    elif req.total_calories_kcal is not None:
        meal_name = req.meal_name or f"Repas direct ({meal_type})"
        items = [
            FoodItem(
                name=meal_name,
                calories_kcal=round(req.total_calories_kcal, 1),
                protein_g=round(req.protein_g or 0.0, 1),
                carbs_g=round(req.carbs_g or 0.0, 1),
                fat_g=round(req.fat_g or 0.0, 1),
                fiber_g=round(req.fiber_g or 0.0, 1),
                confidence_score=1.0
            )
        ]
        entry = MealEntry(
            date=target_date,
            meal_type=meal_type,
            total_calories_kcal=round(req.total_calories_kcal, 1),
            protein_g=round(req.protein_g or 0.0, 1),
            carbs_g=round(req.carbs_g or 0.0, 1),
            fat_g=round(req.fat_g or 0.0, 1),
            fiber_g=round(req.fiber_g or 0.0, 1),
            photo_data_url=req.photo_data_url,
            items=items
        )
        saved = db.insert_meal(entry, user_id=current_user.id)
    else:
        est = calorie_estimator.analyze_meal(
            description=None,
            portion_scale=req.portion_scale,
            meal_type=meal_type
        )
        items = [FoodItem(**item) for item in est.get("items", [])]
        saved = nutrition_engine.log_meal(
            date_val=target_date,
            meal_type=meal_type,
            items=items,
            photo_data_url=req.photo_data_url,
            user_id=current_user.id
        )

    items_dict = [it.model_dump() for it in items]
    db.sync_meal_items_to_meal_log(
        date_val=target_date,
        meal_type=meal_type,
        items=items_dict,
        user_id=current_user.id,
        append=False
    )

    invalidate_dashboard_cache(current_user.id)
    return saved.model_dump()


@router.put("/api/meals/{meal_id}")
def update_meal(
    meal_id: int,
    req: MealSaveRequest,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Met à jour un repas existant dans le journal pour l'utilisateur connecté."""
    target_date = req.date or dt_module.date.today()
    meal_type = req.meal_type or determine_meal_type()
    if req.items:
        items = req.items
        tot_cal = round(sum(i.calories_kcal for i in items), 1)
        tot_prot = round(sum(i.protein_g for i in items), 1)
        tot_carbs = round(sum(i.carbs_g for i in items), 1)
        tot_fat = round(sum(i.fat_g for i in items), 1)
        tot_fiber = round(sum(i.fiber_g or 0.0 for i in items), 1)
    elif req.total_calories_kcal is not None:
        meal_name = req.meal_name or f"Repas direct ({meal_type})"
        items = [
            FoodItem(
                name=meal_name,
                calories_kcal=round(req.total_calories_kcal, 1),
                protein_g=round(req.protein_g or 0.0, 1),
                carbs_g=round(req.carbs_g or 0.0, 1),
                fat_g=round(req.fat_g or 0.0, 1),
                fiber_g=round(req.fiber_g or 0.0, 1),
                confidence_score=1.0
            )
        ]
        tot_cal = round(req.total_calories_kcal, 1)
        tot_prot = round(req.protein_g or 0.0, 1)
        tot_carbs = round(req.carbs_g or 0.0, 1)
        tot_fat = round(req.fat_g or 0.0, 1)
        tot_fiber = round(req.fiber_g or 0.0, 1)
    else:
        raise HTTPException(status_code=400, detail="Données de repas invalides")

    entry = MealEntry(
        date=target_date,
        meal_type=meal_type,
        total_calories_kcal=tot_cal,
        protein_g=tot_prot,
        carbs_g=tot_carbs,
        fat_g=tot_fat,
        fiber_g=tot_fiber,
        photo_data_url=req.photo_data_url,
        items=items
    )
    updated = db.update_meal(meal_id, entry, user_id=current_user.id)
    if not updated:
        raise HTTPException(status_code=404, detail="Repas introuvable")

    items_dict = [it.model_dump() for it in items]
    db.sync_meal_items_to_meal_log(
        date_val=target_date,
        meal_type=meal_type,
        items=items_dict,
        user_id=current_user.id,
        append=False
    )

    invalidate_dashboard_cache(current_user.id)
    return updated.model_dump()


@router.delete("/api/meals/{meal_id}")
def delete_meal(
    meal_id: int,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Supprime un repas du journal pour l'utilisateur connecté."""
    deleted = db.delete_meal(meal_id, user_id=current_user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Repas introuvable")
    invalidate_dashboard_cache(current_user.id)
    return {"status": "success", "message": f"Repas #{meal_id} supprimé avec succès"}
