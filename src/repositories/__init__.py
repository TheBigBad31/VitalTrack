"""Module repositories par domaine pour VitalTrack."""

from src.repositories.base import BaseRepository
from src.repositories.catalog import CatalogRepository
from src.repositories.devices import DevicesRepository
from src.repositories.meal_journal import MealJournalRepository
from src.repositories.meals import MealsRepository
from src.repositories.metrics import MetricsRepository
from src.repositories.saved_meals import SavedMealsRepository
from src.repositories.strength import StrengthRepository
from src.repositories.users import UsersRepository
from src.repositories.weights import WeightsRepository

__all__ = [
    "BaseRepository",
    "CatalogRepository",
    "DevicesRepository",
    "MealJournalRepository",
    "MealsRepository",
    "MetricsRepository",
    "SavedMealsRepository",
    "StrengthRepository",
    "UsersRepository",
    "WeightsRepository",
]
