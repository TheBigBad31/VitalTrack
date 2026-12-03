"""Router FastAPI pour le catalogue d'aliments/plats, les abonnements amis et les bienfaits EFSA/ANSES."""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from src.auth import AuthUser
from src.db import Database
from src.dependencies import get_current_user, get_db
from src.models import CatalogItem, CatalogItemType
from src.nutrition_rules import evaluate_dish_benefits
from src.routers.friends import verify_view_access

router = APIRouter(tags=["meals"])


class UpdateCatalogItemBenefitsRequest(BaseModel):
    benefits: List[Dict[str, Any]] = Field(default_factory=list, description="Liste des bienfaits associés [{benefit_id, source, explanation}]")


class NutritionEvaluateRequest(BaseModel):
    name: Optional[str] = None
    default_quantity: Optional[float] = None
    portion_g: Optional[float] = None
    quantity_grams: Optional[float] = None
    calories: Optional[float] = None
    calories_per_unit: Optional[float] = None
    calories_kcal: Optional[float] = None
    protein_g: Optional[float] = None
    protein_per_unit_g: Optional[float] = None
    carbs_g: Optional[float] = None
    carbs_per_unit_g: Optional[float] = None
    fat_g: Optional[float] = None
    fat_per_unit_g: Optional[float] = None
    fiber_g: Optional[float] = None
    fiber_per_unit_g: Optional[float] = None
    sugars_g: Optional[float] = None
    saturated_fat_g: Optional[float] = None
    unsaturated_fat_g: Optional[float] = None
    sodium_mg: Optional[float] = None
    potassium_mg: Optional[float] = None
    calcium_mg: Optional[float] = None
    water_pct: Optional[float] = None
    ingredients: Optional[str] = None


class CatalogItemCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, description="Nom de l'aliment ou du plat")
    item_type: CatalogItemType = Field("food", description="'food' pour aliment simple, 'dish' pour plat/recette")
    category: Optional[str] = Field(None, description="Catégorie alimentaire")
    default_unit: str = Field("g", description="Unité de référence (g, portion, ml, pièce)")
    default_quantity: float = Field(100.0, gt=0, description="Quantité de référence")
    calories_per_unit: float = Field(..., ge=0.0, description="Calories (kcal) pour la quantité de référence")
    protein_per_unit_g: float = Field(0.0, ge=0.0, description="Protéines (g)")
    carbs_per_unit_g: float = Field(0.0, ge=0.0, description="Glucides (g)")
    fat_per_unit_g: float = Field(0.0, ge=0.0, description="Lipides (g)")
    fiber_per_unit_g: Optional[float] = Field(0.0, ge=0.0, description="Fibres (g)")
    photo_url: Optional[str] = Field(None, description="Photo ou data URL")
    recipe_items: Optional[List[Dict[str, Any]]] = Field(default_factory=list, description="Ingrédients composant le plat")
    benefits: Optional[List[Dict[str, Any]]] = Field(default_factory=list, description="Bienfaits associés à la création")
    is_public: Optional[bool] = Field(False, description="True si l'aliment doit être public")
    barcode: Optional[str] = Field(None, description="Code-barres EAN-13")
    nutriscore: Optional[str] = Field(None, description="Lettre Nutri-Score (a, b, c, d, e)")


class CatalogItemUpdateRequest(BaseModel):
    name: Optional[str] = None
    item_type: Optional[CatalogItemType] = None
    category: Optional[str] = Field(None, description="Catégorie alimentaire")
    default_unit: Optional[str] = None
    default_quantity: Optional[float] = None
    calories_per_unit: Optional[float] = None
    protein_per_unit_g: Optional[float] = None
    carbs_per_unit_g: Optional[float] = None
    fat_per_unit_g: Optional[float] = None
    fiber_per_unit_g: Optional[float] = None
    photo_url: Optional[str] = None
    recipe_items: Optional[List[Dict[str, Any]]] = None
    is_public: Optional[bool] = None
    barcode: Optional[str] = None
    nutriscore: Optional[str] = None


class CatalogSubscriptionCreateRequest(BaseModel):
    target_user_id: Optional[int] = Field(None, description="ID de l'utilisateur auquel s'abonner")
    email: Optional[str] = Field(None, description="Email de l'utilisateur auquel s'abonner")


@router.get("/api/catalog/items")
def get_catalog_items(
    type: Optional[str] = Query(None, description="Filtre par type ('food' ou 'dish')"),
    category: Optional[str] = Query(None, description="Filtre par catégorie alimentaire"),
    sort: Optional[str] = Query(None, description="Tri du catalogue (category, name_asc, calories_asc, calories_desc, protein_desc)"),
    q: Optional[str] = Query(None, description="Recherche textuelle par nom"),
    user_id: Optional[int] = Query(None, description="Identifiant optionnel d'un ami pour consultation en lecture seule"),
    source: Optional[str] = Query(None, description="Source des aliments ('all', 'mine', 'public', 'friends')"),
    friend_id: Optional[int] = Query(None, description="ID d'un ami spécifique pour explorer son catalogue"),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Récupère le catalogue d'aliments et de plats selon la source (all, mine, public, friends) ou friend_id."""
    target_uid = current_user.id if user_id is None else user_id
    verify_view_access(target_uid, current_user, database=db)
    effective_source = source if source is not None else ("mine" if not friend_id else "friends")
    items = db.get_food_items(
        item_type=type,
        query=q,
        user_id=target_uid,
        source=effective_source,
        friend_id=friend_id,
        category=category,
        sort=sort,
    )
    return [it.model_dump() for it in items]


@router.post("/api/catalog/items")
def create_catalog_item(
    req: CatalogItemCreateRequest,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Crée un nouvel aliment ou plat dans le catalogue."""
    item = CatalogItem(
        user_id=current_user.id,
        name=req.name.strip(),
        item_type=req.item_type,
        category=req.category,
        default_unit=req.default_unit or "g",
        default_quantity=req.default_quantity or 100.0,
        calories_per_unit=req.calories_per_unit,
        protein_per_unit_g=req.protein_per_unit_g or 0.0,
        carbs_per_unit_g=req.carbs_per_unit_g or 0.0,
        fat_per_unit_g=req.fat_per_unit_g or 0.0,
        fiber_per_unit_g=req.fiber_per_unit_g or 0.0,
        photo_url=req.photo_url,
        recipe_items=req.recipe_items or [],
        is_public=bool(req.is_public),
        barcode=req.barcode,
        nutriscore=req.nutriscore,
    )
    created = db.insert_food_item(item, user_id=current_user.id)
    return created.model_dump()


@router.put("/api/catalog/items/{item_id}")
def update_catalog_item(
    item_id: int,
    req: CatalogItemUpdateRequest,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Met à jour un aliment ou un plat du catalogue."""
    update_data = {k: v for k, v in req.model_dump().items() if v is not None}
    updated = db.update_food_item(item_id, update_data, user_id=current_user.id)
    if not updated:
        raise HTTPException(status_code=404, detail="Élément de catalogue introuvable ou non autorisé")
    return updated.model_dump()


@router.delete("/api/catalog/items/{item_id}")
def delete_catalog_item(
    item_id: int,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Supprime un aliment ou un plat du catalogue."""
    deleted = db.delete_food_item(item_id, user_id=current_user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Élément de catalogue introuvable ou non autorisé")
    return {"status": "success", "message": f"Élément #{item_id} supprimé du catalogue"}


@router.get("/api/catalog/subscriptions")
def get_catalog_subscriptions(
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Liste tous les catalogues d'amis auxquels l'utilisateur est abonné."""
    subs = db.get_catalog_subscriptions(subscriber_id=current_user.id)
    return subs


@router.post("/api/catalog/subscriptions")
def create_catalog_subscription(
    req: CatalogSubscriptionCreateRequest,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """S'abonne au catalogue d'un utilisateur par son ID ou son adresse email."""
    target_user_id = req.target_user_id
    if not target_user_id and req.email:
        target_user = db.get_user_by_email(req.email)
        if not target_user:
            raise HTTPException(status_code=404, detail="Utilisateur cible introuvable")
        target_user_id = target_user["id"]

    if not target_user_id:
        raise HTTPException(status_code=400, detail="target_user_id ou email obligatoire")

    if target_user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Impossible de s'abonner à son propre catalogue")

    success = db.add_catalog_subscription(subscriber_id=current_user.id, target_user_id=target_user_id)
    if not success:
        raise HTTPException(status_code=404, detail="Utilisateur cible introuvable")

    return {
        "status": "success",
        "message": f"Abonnement au catalogue de l'utilisateur #{target_user_id} activé",
        "subscriber_id": current_user.id,
        "target_user_id": target_user_id
    }


@router.delete("/api/catalog/subscriptions/{target_user_id}")
def delete_catalog_subscription(
    target_user_id: int,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Se désabonne du catalogue d'un ami."""
    removed = db.remove_catalog_subscription(subscriber_id=current_user.id, target_user_id=target_user_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Abonnement introuvable ou déjà supprimé")
    return {
        "status": "success",
        "message": f"Désabonnement du catalogue #{target_user_id} effectué"
    }


@router.get("/api/catalog/friends/{target_user_id}/items")
def get_friend_catalog_items(
    target_user_id: int,
    type: Optional[str] = Query(None, description="Filtre par type ('food' ou 'dish')"),
    q: Optional[str] = Query(None, description="Recherche textuelle par nom"),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Explore le catalogue complet d'un ami spécifique."""
    friend = db.get_user_by_id(target_user_id)
    if not friend:
        raise HTTPException(status_code=404, detail="Ami introuvable")

    items = db.get_food_items(
        item_type=type,
        query=q,
        user_id=current_user.id,
        source="mine",
        friend_id=target_user_id
    )
    return {
        "friend": {
            "id": friend["id"],
            "name": friend.get("name"),
            "email": friend.get("email"),
            "picture": friend.get("picture")
        },
        "is_subscribed": db.is_subscribed_to_catalog(current_user.id, target_user_id),
        "items": [it.model_dump() for it in items]
    }


@router.get("/api/catalog/items/{item_id}/benefits")
def get_catalog_item_benefits(
    item_id: int,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Récupère les bienfaits associés à un aliment/plat donné."""
    item = db.get_food_item_by_id(item_id, user_id=current_user.id)
    if not item:
        raise HTTPException(status_code=404, detail="Élément de catalogue introuvable")
    benefits = db.get_food_item_benefits(item_id)
    return [b.model_dump() for b in benefits]


@router.put("/api/catalog/items/{item_id}/benefits")
def update_catalog_item_benefits(
    item_id: int,
    req: UpdateCatalogItemBenefitsRequest,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Met à jour les bienfaits associés à un aliment/plat donné (sélection manuelle ou auto)."""
    item = db.get_food_item_by_id(item_id, user_id=current_user.id)
    if not item:
        raise HTTPException(status_code=404, detail="Élément de catalogue introuvable")
    if item.is_public or item.user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Accès refusé : vous ne pouvez modifier que vos propres aliments",
        )
    updated_benefits = db.set_food_item_benefits(item_id, req.benefits)
    return [b.model_dump() for b in updated_benefits]


@router.get("/api/nutrition/benefits")
def get_nutrition_benefits(db: Database = Depends(get_db)):
    """Récupère la liste de tous les bienfaits disponibles dans le référentiel expert groupés par catégorie."""
    all_benefits = db.get_all_nutrition_benefits()
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for b in all_benefits:
        if b.category not in grouped:
            grouped[b.category] = []
        grouped[b.category].append(b.model_dump())
    return {
        "count": len(all_benefits),
        "benefits": [b.model_dump() for b in all_benefits],
        "categories": grouped
    }


@router.post("/api/nutrition/evaluate")
def evaluate_nutrition_benefits(req: NutritionEvaluateRequest):
    """Évalue instantanément un ensemble de valeurs nutritionnelles et retourne les bienfaits qualifiés (règles EFSA/ANSES)."""
    data = req.model_dump()
    results = evaluate_dish_benefits(data)
    return {
        "matched_count": len(results),
        "results": [r.model_dump() for r in results]
    }
