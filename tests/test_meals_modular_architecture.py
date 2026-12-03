"""Tests d'architecture modulaire pour le découpage de meals (BALI-334)."""

from fastapi.routing import APIRoute

from src.repositories import (
    CatalogRepository,
    MealJournalRepository,
    MealsRepository,
    SavedMealsRepository,
)
from src.routers import catalog, meals, meals_journal, meals_photo, saved_meals


def test_meals_repository_inherits_sub_repositories():
    assert issubclass(MealsRepository, MealJournalRepository)
    assert issubclass(MealsRepository, CatalogRepository)
    assert issubclass(MealsRepository, SavedMealsRepository)


def test_meals_router_aggregates_all_sub_routers():
    expected_routes = set()
    for sub in (meals_photo.router, saved_meals.router, catalog.router, meals_journal.router):
        for route in sub.routes:
            if isinstance(route, APIRoute):
                for method in route.methods:
                    expected_routes.add((method, route.path))

    aggregated_routes = set()
    for route in meals.router.routes:
        if isinstance(route, APIRoute):
            for method in route.methods:
                aggregated_routes.add((method, route.path))

    assert expected_routes == aggregated_routes
    assert len(aggregated_routes) == 31


def test_meals_v1_router_exposes_all_sub_router_routes():
    from src.routers.v1 import create_v1_router

    v1 = create_v1_router(meals.router)
    v1_paths = {route.path for route in v1.routes if isinstance(route, APIRoute)}
    assert "/api/v1/meals" in v1_paths
    assert "/api/v1/meals/analyze-photo" in v1_paths
    assert "/api/v1/meals/saved" in v1_paths
    assert "/api/v1/catalog/items" in v1_paths
    assert "/api/v1/meals/journal" in v1_paths


def test_meals_router_backwards_compatible_reexports():
    assert meals.determine_meal_type is meals_journal.determine_meal_type
    assert meals.calculate_day_summary is meals_journal.calculate_day_summary
    assert meals.MealEstimateRequest is meals_photo.MealEstimateRequest
    assert meals.SavedMealCreateRequest is saved_meals.SavedMealCreateRequest
    assert meals.CatalogItemCreateRequest is catalog.CatalogItemCreateRequest
    assert meals.MealSaveRequest is meals_journal.MealSaveRequest
