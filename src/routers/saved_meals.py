"""Router FastAPI pour la bibliothèque de plats sauvegardés / favoris réutilisables."""

import datetime as dt_module
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from src.auth import AuthUser
from src.db import Database
from src.dependencies import get_current_user, get_db, invalidate_dashboard_cache
from src.models import FoodItem, MealEntry, MealType, SavedMeal

router = APIRouter(tags=["meals"])


class SavedMealCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, description="Nom du plat")
    meal_type: MealType = Field("lunch", description="Type de repas (breakfast, lunch, snack, dinner)")
    serving_size: Optional[str] = Field("1 portion", description="Taille ou libellé de portion")
    quantity_grams: Optional[float] = Field(None, ge=0.0)
    calories: float = Field(..., ge=0.0, description="Calories (kcal)")
    protein_g: float = Field(0.0, ge=0.0)
    carbs_g: float = Field(0.0, ge=0.0)
    fat_g: float = Field(0.0, ge=0.0)
    fiber_g: Optional[float] = Field(0.0, ge=0.0)
    ingredients: Optional[str] = None
    items: Optional[List[FoodItem]] = Field(default_factory=list)
    photo_url: Optional[str] = None
    is_favorite: Optional[bool] = False


class SavedMealUpdateRequest(BaseModel):
    name: Optional[str] = None
    meal_type: Optional[MealType] = None
    serving_size: Optional[str] = None
    quantity_grams: Optional[float] = None
    calories: Optional[float] = None
    protein_g: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    fiber_g: Optional[float] = None
    ingredients: Optional[str] = None
    items: Optional[List[FoodItem]] = None
    photo_url: Optional[str] = None
    is_favorite: Optional[bool] = None


class SavedMealLogRequest(BaseModel):
    date: Optional[dt_module.date] = None
    meal_type: Optional[MealType] = None
    portion_factor: Optional[float] = Field(1.0, ge=0.1, le=10.0, description="Facteur multiplicateur de portion")


@router.get("/api/meals/saved")
def list_saved_meals(
    meal_type: Optional[str] = Query(None, description="Filtre par repas (breakfast, lunch, snack, dinner)"),
    is_favorite: Optional[bool] = Query(None, description="Filtre par favoris"),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Récupère la liste des plats sauvegardés/réutilisables de l'utilisateur connecté."""
    meals = db.get_saved_meals(meal_type=meal_type, is_favorite=is_favorite, user_id=current_user.id)
    return [m.model_dump() for m in meals]


@router.post("/api/meals/saved")
def create_saved_meal(
    req: SavedMealCreateRequest,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Crée et enregistre un nouveau plat type dans la bibliothèque réutilisable."""
    saved_meal = SavedMeal(
        user_id=current_user.id,
        name=req.name,
        meal_type=req.meal_type,
        serving_size=req.serving_size or "1 portion",
        quantity_grams=req.quantity_grams,
        calories=req.calories,
        protein_g=req.protein_g,
        carbs_g=req.carbs_g,
        fat_g=req.fat_g,
        fiber_g=req.fiber_g or 0.0,
        ingredients=req.ingredients,
        items=req.items or [],
        photo_url=req.photo_url,
        is_favorite=bool(req.is_favorite)
    )
    created = db.insert_saved_meal(saved_meal, user_id=current_user.id)
    return created.model_dump()


@router.get("/api/meals/saved/{meal_id}")
def get_saved_meal(
    meal_id: int,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Récupère les détails d'un plat type réutilisable."""
    saved = db.get_saved_meal_by_id(meal_id, user_id=current_user.id)
    if not saved:
        raise HTTPException(status_code=404, detail="Plat réutilisable introuvable")
    return saved.model_dump()


@router.put("/api/meals/saved/{meal_id}")
def update_saved_meal(
    meal_id: int,
    req: SavedMealUpdateRequest,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Met à jour un plat type réutilisable existant."""
    existing = db.get_saved_meal_by_id(meal_id, user_id=current_user.id)
    if not existing:
        raise HTTPException(status_code=404, detail="Plat réutilisable introuvable")

    data = existing.model_dump()
    req_data = req.model_dump(exclude_unset=True)
    for k, v in req_data.items():
        if v is not None:
            data[k] = v

    to_save = SavedMeal(**data)
    updated = db.update_saved_meal(meal_id, to_save, user_id=current_user.id)
    if not updated:
        raise HTTPException(status_code=404, detail="Plat réutilisable introuvable")
    return updated.model_dump()


@router.delete("/api/meals/saved/{meal_id}")
def delete_saved_meal(
    meal_id: int,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Supprime un plat réutilisable de la bibliothèque."""
    deleted = db.delete_saved_meal(meal_id, user_id=current_user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Plat réutilisable introuvable")
    return {"status": "success", "message": f"Plat sauvegardé #{meal_id} supprimé avec succès"}


@router.post("/api/meals/saved/{meal_id}/log")
def log_saved_meal_to_journal(
    meal_id: int,
    req: SavedMealLogRequest = SavedMealLogRequest(),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Logge instantanément un plat réutilisable dans le journal alimentaire du jour."""
    saved = db.get_saved_meal_by_id(meal_id, user_id=current_user.id)
    if not saved:
        raise HTTPException(status_code=404, detail="Plat réutilisable introuvable")

    factor = req.portion_factor if req.portion_factor is not None else 1.0
    target_date = req.date or dt_module.date.today()
    meal_type = req.meal_type or saved.meal_type

    if saved.items:
        scaled_items = []
        for it in saved.items:
            scaled_items.append(FoodItem(
                name=it.name,
                portion_g=round(it.portion_g * factor, 1) if it.portion_g else None,
                calories_kcal=round(it.calories_kcal * factor, 1),
                protein_g=round(it.protein_g * factor, 1),
                carbs_g=round(it.carbs_g * factor, 1),
                fat_g=round(it.fat_g * factor, 1),
                fiber_g=round((it.fiber_g or 0.0) * factor, 1),
                confidence_score=it.confidence_score
            ))
    else:
        scaled_items = [FoodItem(
            name=saved.name,
            portion_g=round(saved.quantity_grams * factor, 1) if saved.quantity_grams else None,
            calories_kcal=round(saved.calories * factor, 1),
            protein_g=round(saved.protein_g * factor, 1),
            carbs_g=round(saved.carbs_g * factor, 1),
            fat_g=round(saved.fat_g * factor, 1),
            fiber_g=round((saved.fiber_g or 0.0) * factor, 1),
            confidence_score=1.0
        )]

    entry = MealEntry(
        date=target_date,
        meal_type=meal_type,
        total_calories_kcal=round(saved.calories * factor, 1),
        protein_g=round(saved.protein_g * factor, 1),
        carbs_g=round(saved.carbs_g * factor, 1),
        fat_g=round(saved.fat_g * factor, 1),
        fiber_g=round((saved.fiber_g or 0.0) * factor, 1),
        photo_data_url=saved.photo_url,
        items=scaled_items
    )

    logged = db.insert_meal(entry, user_id=current_user.id)

    items_dict = [it.model_dump() for it in scaled_items]
    db.sync_meal_items_to_meal_log(
        date_val=target_date,
        meal_type=meal_type,
        items=items_dict,
        user_id=current_user.id,
        append=False
    )

    invalidate_dashboard_cache(current_user.id)
    return {
        "status": "success",
        "message": f"Plat '{saved.name}' ajouté au journal ({meal_type}) avec portion x{factor}",
        "logged_meal": logged.model_dump()
    }
