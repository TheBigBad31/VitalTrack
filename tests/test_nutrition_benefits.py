"""Tests unitaires du référentiel NutritionScore (EFSA / ANSES)."""

from src.models import FoodItem
from src.nutrition_benefits import (
    NUTRITION_BENEFITS_REFERENTIAL,
    evaluate_nutrition_benefits,
    validate_and_normalize_benefits,
)
from src.vision_nutrition import PhotoCalorieEstimator


def test_referential_has_21_benefits():
    assert len(NUTRITION_BENEFITS_REFERENTIAL) == 21


def test_satiety_threshold_efsa():
    items = [FoodItem(name="Poulet et lentilles", portion_g=300, calories_kcal=400, protein_g=32.0, carbs_g=30.0, fat_g=5.0, fiber_g=7.0)]
    benefits = evaluate_nutrition_benefits(items, 400.0, 32.0, 30.0, 5.0, 7.0)
    tags = [b["tag"] for b in benefits]
    assert "Satiété et contrôle de l'appétit" in tags


def test_glycemic_regulation_ratio_threshold():
    # Ratio fibres / glucides > 0.15 (ex: 6g / 30g = 0.20)
    items = [FoodItem(name="Brocoli et avocat", portion_g=200, calories_kcal=200, protein_g=5.0, carbs_g=30.0, fat_g=10.0, fiber_g=6.0)]
    benefits = evaluate_nutrition_benefits(items, 200.0, 5.0, 30.0, 10.0, 6.0)
    tags = [b["tag"] for b in benefits]
    assert "Régulation glycémique" in tags
    assert "Transit et confort intestinal" in tags


def test_cardio_and_cholesterol_olive_oil():
    items = [FoodItem(name="Salade et huile d'olive", portion_g=150, calories_kcal=150, protein_g=2.0, carbs_g=5.0, fat_g=12.0, fiber_g=2.0)]
    benefits = evaluate_nutrition_benefits(items, 150.0, 2.0, 5.0, 12.0, 2.0)
    tags = [b["tag"] for b in benefits]
    assert "Protection cardiovasculaire" in tags
    assert "Régulation du cholestérol (Hypocholestérolémiant)" in tags
    assert "Hydratation cellulaire et tissulaire" in tags


def test_validate_and_normalize_benefits_filters_unknown():
    fallback = [{"tag": "Transit et confort intestinal", "category": "Digestion", "description": "..."}]
    res = validate_and_normalize_benefits(["Tag bidon inexistant", "Régulation glycémique"], fallback)
    assert len(res) == 1
    assert res[0]["tag"] == "Régulation glycémique"


def test_offline_estimator_returns_nutritionscore_fields():
    estimator = PhotoCalorieEstimator(api_key="")
    res = estimator.analyze_meal(description="Blanc de poulet 150g, brocoli 200g, avocat 80g", meal_type="lunch")
    assert "nutritional_quality" in res and len(res["nutritional_quality"]) > 10
    assert "key_benefits" in res and 1 <= len(res["key_benefits"]) <= 4
    assert "dietary_advice" in res
    assert "items" in res and len(res["items"]) >= 1


def test_put_catalog_item_benefits_idor_forbidden():
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from fastapi.testclient import TestClient
    from src.app import app
    from src.auth import AuthUser
    from src.dependencies import get_current_user, get_db

    user_b = AuthUser(id=2, uuid="00000000-0000-0000-0000-000000000002", email="b@example.com", name="User B")
    mock_db = MagicMock()

    app.dependency_overrides[get_current_user] = lambda: user_b
    app.dependency_overrides[get_db] = lambda: mock_db

    try:
        client = TestClient(app)

        payload = {"benefits": [{"benefit_id": 1, "source": "manual"}]}

        # Cas 1 : item public (is_public=True) -> 403
        mock_db.get_food_item_by_id.return_value = SimpleNamespace(id=10, user_id=1, is_public=True)
        resp_public = client.put("/api/catalog/items/10/benefits", json=payload)
        assert resp_public.status_code == 403
        mock_db.set_food_item_benefits.assert_not_called()

        # Cas 2 : item privé appartenant à l'utilisateur A (user_id=1 != 2) -> 403
        mock_db.get_food_item_by_id.return_value = SimpleNamespace(id=11, user_id=1, is_public=False)
        resp_other = client.put("/api/catalog/items/11/benefits", json=payload)
        assert resp_other.status_code == 403
        mock_db.set_food_item_benefits.assert_not_called()

        # Cas 3 : item privé appartenant à l'utilisateur B (user_id=2) -> 200
        mock_db.get_food_item_by_id.return_value = SimpleNamespace(id=12, user_id=2, is_public=False)
        mock_db.set_food_item_benefits.return_value = []
        resp_own = client.put("/api/catalog/items/12/benefits", json=payload)
        assert resp_own.status_code == 200
        mock_db.set_food_item_benefits.assert_called_once_with(12, payload["benefits"])
    finally:
        app.dependency_overrides.clear()
