"""Router FastAPI pour l'analyse photo IA, l'estimation calorique et le scan code-barres."""

import base64
import binascii
import logging
import sys
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import src.otel as _otel
from src.auth import AuthUser
from src.dependencies import get_calorie_estimator, get_current_user
from src.models import FoodItem, MealType
from src.otel import record_photo_analysis_metric
from src.rate_limit import rate_limit_photo_analysis
from src.vision_nutrition import GeminiVisionUnavailableError, PhotoCalorieEstimator

logger = logging.getLogger("vitaltrack.meals")

router = APIRouter(tags=["meals"])


def _record_photo_metric(engine: str, status: str) -> None:
    """Enregistre la métrique d'analyse photo en préservant les patchs sur meals_photo et meals."""
    if record_photo_analysis_metric is not _otel.record_photo_analysis_metric:
        record_photo_analysis_metric(engine=engine, status=status)
        return
    meals_mod = sys.modules.get("src.routers.meals")
    if meals_mod is not None:
        facade_fn = getattr(meals_mod, "record_photo_analysis_metric", None)
        if facade_fn is not None and facade_fn is not _otel.record_photo_analysis_metric:
            facade_fn(engine=engine, status=status)
            return
    record_photo_analysis_metric(engine=engine, status=status)


class MealEstimateRequest(BaseModel):
    photo_data_url: Optional[str] = None
    description: Optional[str] = None
    meal_type: Optional[MealType] = None
    portion_scale: float = Field(1.0, ge=0.5, le=2.0, description="Curseur de portion (0.5x à 2.0x)")
    barcode: Optional[str] = Field(None, description="Code-barres EAN-13 scanné")


@router.get("/api/meals/barcode/{barcode}")
def get_barcode_product(
    barcode: str,
    current_user: AuthUser = Depends(get_current_user),
    calorie_estimator: PhotoCalorieEstimator = Depends(get_calorie_estimator),
):
    """Recherche un produit par code-barres EAN-13 via OpenFoodFacts."""
    clean_code = barcode.strip().replace(" ", "").replace("-", "")
    if not clean_code or not clean_code.isdigit() or len(clean_code) < 8:
        raise HTTPException(status_code=400, detail="Code-barres EAN-13 invalide (doit contenir au moins 8 chiffres)")

    product = calorie_estimator.fetch_openfoodfacts_barcode(clean_code)
    if not product:
        raise HTTPException(status_code=404, detail="Produit non trouvé sur OpenFoodFacts pour ce code-barres")

    return product


@router.get("/api/meals/analyze-photo")
def get_analyze_photo_info():
    """Information et métadonnées sur le moteur d'analyse photo de repas."""
    return {
        "status": "available",
        "description": "Moteur multimodal IA Gemini Vision et fallback hybride OpenFoodFacts",
        "supported_formats": ["image/jpeg", "image/png", "image/webp"],
        "max_size_mb": 10,
        "portion_scale_range": [0.5, 2.0]
    }


@router.post("/api/meals/analyze-photo", dependencies=[Depends(rate_limit_photo_analysis)])
@router.post("/api/meals/estimate", dependencies=[Depends(rate_limit_photo_analysis)])
def estimate_meal_calories(
    req: MealEstimateRequest,
    current_user: AuthUser = Depends(get_current_user),
    calorie_estimator: PhotoCalorieEstimator = Depends(get_calorie_estimator),
):
    """Estime les calories et macronutriments à partir d'une photo ou d'une description.

    Prend en compte le curseur d'ajustement de portion interactive (0.5x - 2.0x).
    """
    scale = max(0.5, min(2.0, req.portion_scale))

    image_bytes = None
    mime_type = "image/jpeg"
    if req.photo_data_url and "base64," in req.photo_data_url:
        try:
            header, encoded = req.photo_data_url.split("base64,", 1)
            if "image/png" in header:
                mime_type = "image/png"
            elif "image/webp" in header:
                mime_type = "image/webp"
            image_bytes = base64.b64decode(encoded)
        except (binascii.Error, ValueError):
            logger.exception("Échec du décodage base64 de la photo de repas")
            image_bytes = None

    if req.barcode:
        barcode_prod = calorie_estimator.fetch_openfoodfacts_barcode(req.barcode)
        if barcode_prod:
            ratio = (barcode_prod["portion_g"] / 100.0) * scale
            item = FoodItem(
                name=barcode_prod["name"],
                portion_g=round(barcode_prod["portion_g"] * scale, 1),
                calories_kcal=round(barcode_prod["cal_100g"] * ratio, 1),
                protein_g=round(barcode_prod["protein_g"] * ratio, 1),
                carbs_g=round(barcode_prod["carbs_g"] * ratio, 1),
                fat_g=round(barcode_prod["fat_g"] * ratio, 1),
                fiber_g=round(barcode_prod["fiber_g"] * ratio, 1),
                confidence_score=0.99,
            )
            _record_photo_metric(engine="openfoodfacts_barcode", status="success")
            return {
                "source": "openfoodfacts_barcode",
                "barcode": req.barcode,
                "product_name": barcode_prod["name"],
                "nutriscore": barcode_prod.get("nutriscore"),
                "portion_scale": scale,
                "total_calories_kcal": item.calories_kcal,
                "calories": item.calories_kcal,
                "protein_g": item.protein_g,
                "carbs_g": item.carbs_g,
                "fat_g": item.fat_g,
                "fiber_g": item.fiber_g,
                "items": [item.model_dump()],
                "macros": {
                    "protein_g": item.protein_g,
                    "carbs_g": item.carbs_g,
                    "fat_g": item.fat_g,
                    "fiber_g": item.fiber_g,
                }
            }

    if not image_bytes and not (req.description and req.description.strip()) and not req.barcode:
        raise HTTPException(
            status_code=422,
            detail="Veuillez fournir une photo, une description ou un code-barres.",
        )

    try:
        result = calorie_estimator.analyze_meal(
            image_bytes=image_bytes,
            mime_type=mime_type,
            description=req.description,
            portion_scale=scale,
            meal_type=req.meal_type
        )
    except GeminiVisionUnavailableError as exc:
        _record_photo_metric(engine="gemini_vision", status="error")
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        _record_photo_metric(engine="none", status="error")
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    engine_used = (
        result.get("source")
        if isinstance(result, dict) and result.get("source")
        else ("gemini_vision" if image_bytes else "local_database")
    )
    _record_photo_metric(engine=engine_used, status="success")
    if isinstance(result, dict) and "macros" in result and isinstance(result["macros"], dict):
        macros = result["macros"]
        result.setdefault("protein_g", macros.get("protein_g", 0.0))
        result.setdefault("carbs_g", macros.get("carbs_g", 0.0))
        result.setdefault("fat_g", macros.get("fat_g", 0.0))
        result.setdefault("fiber_g", macros.get("fiber_g", 0.0))
    return result
