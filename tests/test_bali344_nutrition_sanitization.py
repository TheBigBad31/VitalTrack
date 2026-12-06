"""Tests unitaires BALI-344 : assainissement Vision/Nutrition, code-barres, plateau et répartition."""

import json
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from src.analytics import detect_metabolic_plateau
from src.meal_recommendations import compute_weighted_meal_recommendations
from src.vision_nutrition import PhotoCalorieEstimator


def test_analyze_meal_raises_without_gemini_or_description():
    estimator = PhotoCalorieEstimator()
    estimator.gemini_api_key = ""
    with pytest.raises(ValueError):
        estimator.analyze_meal(image_bytes=None, description=None, meal_type="lunch")


def test_estimate_from_description_raises_on_unknown_food():
    estimator = PhotoCalorieEstimator()
    with patch.object(estimator, "lookup_ingredient", return_value=None):
        res = estimator.estimate_from_description("aliment_completement_inconnu_xyz")
    assert res["items"] == []
    assert res["total_calories_kcal"] == 0.0
    assert "Aliment_completement_inconnu_xyz" in res["unrecognized_items"]


def test_fetch_openfoodfacts_barcode_with_kcal_present():
    estimator = PhotoCalorieEstimator()
    fake_payload = {
        "status": 1,
        "product": {
            "product_name_fr": "Yaourt Nature",
            "brands": "BioCoop",
            "nutriscore_grade": "A",
            "serving_quantity": "125",
            "nutriments": {
                "energy-kcal_100g": 62.0,
                "proteins_100g": 4.5,
                "carbohydrates_100g": 5.0,
                "fat_g": 2.5,
                "fat_100g": 2.5,
                "fiber_100g": 0.0,
            },
        },
    }
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = fake_payload

    with patch("src.vision_nutrition._HTTP_CLIENT.get", return_value=mock_resp):
        res = estimator.fetch_openfoodfacts_barcode("3017620422003")

    assert res is not None
    assert res["cal_100g"] > 0
    assert "protein_g" in res
    assert "carbs_g" in res
    assert "fat_g" in res


def test_detect_metabolic_plateau_uses_active_calories_kcal():
    today = date.today()
    weights = [
        {"date": (today - timedelta(days=i)).isoformat(), "weight_kg": 75.0}
        for i in range(14)
    ]
    meals = [
        {"date": (today - timedelta(days=i)).isoformat(), "total_calories_kcal": 1500.0}
        for i in range(5)
    ]
    activities = [
        SimpleNamespace(
            date=(today - timedelta(days=i)).isoformat(),
            active_calories_kcal=600.0,
            total_burned_kcal=600.0,
        )
        for i in range(5)
    ]
    res = detect_metabolic_plateau(
        weights=weights,
        meals=meals,
        activities=activities,
        profile={"height_cm": 178.0, "age": 35, "gender": "male"},
    )
    assert res["avg_deficit_kcal"] is not None
    assert res["avg_deficit_kcal"] > 500.0


def test_compute_weighted_meal_recommendations_uses_user_meal_distribution():
    meals_response = [
        {"meal_type": "breakfast", "total_calories": 0.0, "items": []},
        {"meal_type": "lunch", "total_calories": 0.0, "items": []},
    ]
    day_summary = {
        "total_calories": 0.0,
        "total_protein_g": 0.0,
        "total_carbs_g": 0.0,
        "total_fat_g": 0.0,
        "total_fiber_g": 0.0,
    }
    targets = {
        "calories": 2000.0,
        "protein_g": 150.0,
        "carbs_g": 200.0,
        "fat_g": 65.0,
        "fiber_g": 25.0,
    }
    user_profile = SimpleNamespace(
        meal_distribution={"breakfast": 0.50, "lunch": 0.50}
    )
    res = compute_weighted_meal_recommendations(
        meals_response=meals_response,
        day_summary=day_summary,
        targets=targets,
        meal_averages={},
        user_profile=user_profile,
    )
    assert res["recommendations"]["breakfast"]["calories"]["target"] == 1000.0
    assert res["recommendations"]["lunch"]["calories"]["target"] == 1000.0
