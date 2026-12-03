"""Repository pour la bibliothèque de plats sauvegardés/réutilisables (`saved_meals`)."""

import json
from datetime import datetime, timezone
from typing import Any, List, Optional

from src.models import FoodItem, SavedMeal
from src.repositories.base import BaseRepository


class SavedMealsRepository(BaseRepository):
    """Gestion CRUD des plats sauvegardés / favoris réutilisables (`saved_meals`)."""

    def insert_saved_meal(self, saved_meal: SavedMeal, user_id: int = 1) -> SavedMeal:
        """Enregistre un nouveau plat type dans la bibliothèque réutilisable."""
        now_str = datetime.now(timezone.utc).isoformat()
        items_json = json.dumps([item.model_dump() for item in saved_meal.items]) if saved_meal.items else "[]"

        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            if self.is_postgres:
                cursor.execute("""
                    INSERT INTO saved_meals (
                        user_id, name, meal_type, serving_size, quantity_grams,
                        calories, protein_g, carbs_g, fat_g, fiber_g,
                        ingredients, items_json, photo_url, is_favorite,
                        created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    RETURNING id, created_at, updated_at;
                """, (
                    user_id, saved_meal.name, saved_meal.meal_type, saved_meal.serving_size or "1 portion",
                    saved_meal.quantity_grams, saved_meal.calories, saved_meal.protein_g,
                    saved_meal.carbs_g, saved_meal.fat_g, saved_meal.fiber_g or 0.0,
                    saved_meal.ingredients, items_json, saved_meal.photo_url,
                    1 if saved_meal.is_favorite else 0, now_str, now_str
                ))
                row = cursor.fetchone()
                meal_id = row["id"]
                created_at = row["created_at"]
            else:
                cursor.execute("""
                    INSERT INTO saved_meals (
                        user_id, name, meal_type, serving_size, quantity_grams,
                        calories, protein_g, carbs_g, fat_g, fiber_g,
                        ingredients, items_json, photo_url, is_favorite,
                        created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    user_id, saved_meal.name, saved_meal.meal_type, saved_meal.serving_size or "1 portion",
                    saved_meal.quantity_grams, saved_meal.calories, saved_meal.protein_g,
                    saved_meal.carbs_g, saved_meal.fat_g, saved_meal.fiber_g or 0.0,
                    saved_meal.ingredients, items_json, saved_meal.photo_url,
                    1 if saved_meal.is_favorite else 0, now_str, now_str
                ))
                meal_id = cursor.lastrowid
                created_at = now_str
            conn.commit()

        result = saved_meal.model_copy()
        result.id = meal_id
        result.user_id = user_id
        result.created_at = datetime.fromisoformat(created_at) if isinstance(created_at, str) else created_at
        result.updated_at = datetime.fromisoformat(now_str)
        return result

    def get_saved_meals(
        self,
        meal_type: Optional[str] = None,
        is_favorite: Optional[bool] = None,
        user_id: int = 1
    ) -> List[SavedMeal]:
        """Récupère les plats sauvegardés d'un utilisateur avec filtres optionnels."""
        query = "SELECT * FROM saved_meals WHERE user_id = ?"
        params: List[Any] = [user_id]

        if meal_type:
            query += " AND meal_type = ?"
            params.append(meal_type)
        if is_favorite is not None:
            query += " AND is_favorite = ?"
            params.append(1 if is_favorite else 0)

        query += " ORDER BY is_favorite DESC, updated_at DESC, id DESC"

        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()

        results = []
        for r in rows:
            raw_items = json.loads(r["items_json"]) if r.get("items_json") else []
            items = [FoodItem(**item) for item in raw_items]
            results.append(SavedMeal(
                id=r["id"],
                user_id=r["user_id"],
                name=r["name"],
                meal_type=r["meal_type"],
                serving_size=r["serving_size"],
                quantity_grams=r["quantity_grams"],
                calories=r["calories"],
                protein_g=r["protein_g"],
                carbs_g=r["carbs_g"],
                fat_g=r["fat_g"],
                fiber_g=r["fiber_g"],
                ingredients=r["ingredients"],
                items=items,
                photo_url=r["photo_url"],
                is_favorite=bool(r["is_favorite"]),
                created_at=datetime.fromisoformat(r["created_at"]) if r.get("created_at") else None,
                updated_at=datetime.fromisoformat(r["updated_at"]) if r.get("updated_at") else None
            ))
        return results

    def get_saved_meal_by_id(self, meal_id: int, user_id: int = 1) -> Optional[SavedMeal]:
        """Récupère un plat réutilisable précis par son ID."""
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM saved_meals WHERE id = ? AND user_id = ?", (meal_id, user_id))
            r = cursor.fetchone()
        if not r:
            return None
        raw_items = json.loads(r["items_json"]) if r.get("items_json") else []
        items = [FoodItem(**item) for item in raw_items]
        return SavedMeal(
            id=r["id"],
            user_id=r["user_id"],
            name=r["name"],
            meal_type=r["meal_type"],
            serving_size=r["serving_size"],
            quantity_grams=r["quantity_grams"],
            calories=r["calories"],
            protein_g=r["protein_g"],
            carbs_g=r["carbs_g"],
            fat_g=r["fat_g"],
            fiber_g=r["fiber_g"],
            ingredients=r["ingredients"],
            items=items,
            photo_url=r["photo_url"],
            is_favorite=bool(r["is_favorite"]),
            created_at=datetime.fromisoformat(r["created_at"]) if r.get("created_at") else None,
            updated_at=datetime.fromisoformat(r["updated_at"]) if r.get("updated_at") else None
        )

    def update_saved_meal(self, meal_id: int, saved_meal: SavedMeal, user_id: int = 1) -> Optional[SavedMeal]:
        """Met à jour un plat type réutilisable."""
        existing = self.get_saved_meal_by_id(meal_id, user_id=user_id)
        if not existing:
            return None

        now_str = datetime.now(timezone.utc).isoformat()
        items_json = json.dumps([item.model_dump() for item in saved_meal.items]) if saved_meal.items else "[]"

        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE saved_meals
                SET name = ?, meal_type = ?, serving_size = ?, quantity_grams = ?,
                    calories = ?, protein_g = ?, carbs_g = ?, fat_g = ?, fiber_g = ?,
                    ingredients = ?, items_json = ?, photo_url = ?, is_favorite = ?,
                    updated_at = ?
                WHERE id = ? AND user_id = ?
            """, (
                saved_meal.name, saved_meal.meal_type, saved_meal.serving_size,
                saved_meal.quantity_grams, saved_meal.calories, saved_meal.protein_g,
                saved_meal.carbs_g, saved_meal.fat_g, saved_meal.fiber_g or 0.0,
                saved_meal.ingredients, items_json,
                saved_meal.photo_url if saved_meal.photo_url is not None else existing.photo_url,
                1 if saved_meal.is_favorite else 0, now_str, meal_id, user_id
            ))
            conn.commit()

        updated = saved_meal.model_copy()
        updated.id = meal_id
        updated.user_id = user_id
        updated.created_at = existing.created_at
        updated.updated_at = datetime.fromisoformat(now_str)
        return updated

    def delete_saved_meal(self, meal_id: int, user_id: int = 1) -> bool:
        """Supprime un plat réutilisable de la bibliothèque."""
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM saved_meals WHERE id = ? AND user_id = ?", (meal_id, user_id))
            if not cursor.fetchone():
                return False
            cursor.execute("DELETE FROM saved_meals WHERE id = ? AND user_id = ?", (meal_id, user_id))
            conn.commit()
            return True
