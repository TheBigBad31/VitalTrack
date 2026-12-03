"""Façade rétrocompatible agrégeant MealJournalRepository, CatalogRepository et SavedMealsRepository."""

from src.repositories.catalog import (
    CatalogRepository,
    FOOD_CATEGORY_ORDER,
    VALID_FOOD_CATEGORIES,
    _CATEGORY_ALIASES,
    _CATEGORY_KEYWORDS,
    _normalize_text_for_category,
    infer_food_category,
)
from src.repositories.meal_journal import MealJournalRepository
from src.repositories.saved_meals import SavedMealsRepository


class MealsRepository(MealJournalRepository, CatalogRepository, SavedMealsRepository):
    """Agrégateur rétrocompatible regroupant journal des repas, catalogue alimentaire et plats sauvegardés."""


__all__ = [
    "CatalogRepository",
    "FOOD_CATEGORY_ORDER",
    "MealJournalRepository",
    "MealsRepository",
    "SavedMealsRepository",
    "VALID_FOOD_CATEGORIES",
    "_CATEGORY_ALIASES",
    "_CATEGORY_KEYWORDS",
    "_normalize_text_for_category",
    "infer_food_category",
]
