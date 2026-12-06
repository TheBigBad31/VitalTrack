"""Tests unitaires pour l'assainissement Vision/Nutrition, OpenFoodFacts barcode et meal_distribution (BALI-345)."""

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from src.app import app
from src.auth import AuthUser
from src.dependencies import get_current_user
from src.meal_recommendations import compute_weighted_meal_recommendations
from src.vision_nutrition import GeminiVisionUnavailableError, PhotoCalorieEstimator


@pytest.fixture
def authed_client():
    app.dependency_overrides[get_current_user] = lambda: AuthUser(id=1, uuid="00000000-0000-0000-0000-000000000001", email="test@vitaltrack.app")
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


def test_analyze_photo_without_gemini_returns_503_no_demo(authed_client):
    """Photo sans clé Gemini (ou en échec) sans description doit renvoyer HTTP 503, jamais un repas démo."""
    fake_estimator = PhotoCalorieEstimator(api_key="")
    with (
        patch("src.routers.meals_photo.get_calorie_estimator", return_value=fake_estimator),
        patch("src.routers.meals_photo._record_photo_metric") as mock_metric,
    ):
        # Override dependency directly on app
        from src.dependencies import get_calorie_estimator
        app.dependency_overrides[get_calorie_estimator] = lambda: fake_estimator
        try:
            resp = authed_client.post(
                "/api/meals/analyze-photo",
                json={
                    "photo_data_url": "data:image/jpeg;base64,/9j/4AAQSkZJRg==",
                    "meal_type": "lunch",
                },
            )
        finally:
            app.dependency_overrides.pop(get_calorie_estimator, None)

    assert resp.status_code == 503
    assert "indisponible" in resp.json()["detail"].lower()
    mock_metric.assert_called_once_with(engine="gemini_vision", status="error")


def test_analyze_photo_empty_request_returns_422(authed_client):
    """Requête vide (ni photo, ni description, ni code-barres) doit renvoyer HTTP 422."""
    resp = authed_client.post("/api/meals/analyze-photo", json={"meal_type": "lunch"})
    assert resp.status_code == 422


def test_estimate_from_description_unknown_food_not_fabricated():
    """Un aliment inconnu ne doit pas recevoir 180 kcal inventés, mais figurer dans unrecognized_items."""
    estimator = PhotoCalorieEstimator(api_key="")
    with patch.object(estimator, "lookup_ingredient", return_value=None):
        res = estimator.estimate_from_description("xylophagemystere", meal_type="lunch")

    assert res["items"] == []
    assert res["total_calories_kcal"] == 0.0
    assert res["confidence_score"] == 0.0
    assert "Xylophagemystere" in res["unrecognized_items"]


def test_fetch_openfoodfacts_barcode_with_energy_kcal_100g():
    """fetch_openfoodfacts_barcode doit retourner le produit quand energy-kcal_100g est présent."""
    estimator = PhotoCalorieEstimator(api_key="")
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "status": 1,
        "product": {
            "product_name_fr": "Yaourt Nature",
            "brands": "Danone",
            "nutriscore_grade": "A",
            "serving_quantity": "125",
            "nutriments": {
                "energy-kcal_100g": 62.0,
                "proteins_100g": 4.5,
                "carbohydrates_100g": 5.0,
                "fat_100g": 2.5,
                "fiber_100g": 0.0,
            },
        },
    }

    with patch("src.vision_nutrition._HTTP_CLIENT.get", return_value=mock_resp):
        prod = estimator.fetch_openfoodfacts_barcode("9999999999991")

    assert prod is not None
    assert prod["name"] == "Yaourt Nature"
    assert prod["cal_100g"] == 62.0
    assert prod["protein_g"] == 4.5
    assert prod["nutriscore"] == "a"
    assert prod["portion_g"] == 125.0


def test_fetch_openfoodfacts_barcode_handles_httpx_error():
    """fetch_openfoodfacts_barcode doit gérer httpx.HTTPError proprement et renvoyer None."""
    estimator = PhotoCalorieEstimator(api_key="")
    with patch("src.vision_nutrition._HTTP_CLIENT.get", side_effect=httpx.ConnectError("network down")):
        prod = estimator.fetch_openfoodfacts_barcode("9999999999991")
    assert prod is None


def test_compute_weighted_meal_recommendations_uses_meal_distribution():
    """compute_weighted_meal_recommendations doit pondérer selon user_profile.meal_distribution."""
    targets = {"calories": 2000.0, "protein_g": 150.0, "carbs_g": 200.0, "fat_g": 65.0, "fiber_g": 25.0}
    day_summary = {"calories": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0, "fiber_g": 0.0}
    custom_dist = json.dumps({"breakfast": 50, "lunch": 25, "snack": 5, "dinner": 20})

    res = compute_weighted_meal_recommendations(
        meals_response=[{"meal_type": mt, "calories": 0.0} for mt in ("breakfast", "lunch", "snack", "dinner")],
        day_summary=day_summary,
        targets=targets,
        meal_averages={},
        meal_distribution=custom_dist,
    )

    assert res["recommendations"]["breakfast"]["calories"]["target"] == 1000.0
    assert res["recommendations"]["lunch"]["calories"]["target"] == 500.0
    assert res["recommendations"]["snack"]["calories"]["target"] == 100.0
    assert res["recommendations"]["dinner"]["calories"]["target"] == 400.0
