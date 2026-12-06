"""Repository pour le journal quotidien des repas (`meals`, `meal_logs`, `meal_log_items`)."""

import json
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from src.models import FoodItem, MealEntry, MealLog, MealLogItem
from src.repositories.base import BaseRepository


class MealJournalRepository(BaseRepository):
    """Gestion des repas rapides (`meals`) et du journal quotidien 4 créneaux (`meal_logs` / `meal_log_items`).

    Architecture Nutrition (VTR-106) :
    - Domaine Repas Rapides & Historique Global (`meals` / `MealEntry`) :
      Enregistrement de repas complets (photo, description IA, estimation globale), consultation d'historique
      récent, et calculs d'agrégation calorique/macronutritionnelle pour le bilan métabolique journalier.
    - Domaine Journal Quotidien Interactif (`meal_logs` & `meal_log_items` / `MealLog` & `MealLogItem`) :
      Gestion granulaire des 4 créneaux de repas quotidiens (petit-déjeuner, déjeuner, dîner, collation),
      avec ajout/retrait d'aliments du catalogue au prorata des portions.
    - Synchronisation automatique & transactionnelle :
      Toute mutation sur `meal_logs` recalcule les totaux et synchronise l'agrégat dans la table `meals`
      afin de préserver l'intégrité du moteur métabolique sans rupture de compatibilité.
    """

    def insert_meal(self, entry: MealEntry, user_id: int = 1) -> MealEntry:
        """Insère un repas pour user_id avec ses aliments décomposés."""
        now_str = datetime.now(timezone.utc).isoformat()
        date_str = entry.date.isoformat()
        items_json = json.dumps([item.model_dump() for item in entry.items])

        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            if self.is_postgres:
                cursor.execute("""
                    INSERT INTO meals (user_id, date, meal_type, total_calories_kcal, protein_g, carbs_g, fat_g, fiber_g, photo_data_url, items_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    RETURNING id;
                """, (
                    user_id, date_str, entry.meal_type, entry.total_calories_kcal,
                    entry.protein_g, entry.carbs_g, entry.fat_g, entry.fiber_g,
                    entry.photo_data_url, items_json, now_str
                ))
                res = cursor.fetchone()
                entry_id = res["id"] if res else None
            else:
                cursor.execute("""
                    INSERT INTO meals (user_id, date, meal_type, total_calories_kcal, protein_g, carbs_g, fat_g, fiber_g, photo_data_url, items_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    user_id, date_str, entry.meal_type, entry.total_calories_kcal,
                    entry.protein_g, entry.carbs_g, entry.fat_g, entry.fiber_g,
                    entry.photo_data_url, items_json, now_str
                ))
                entry_id = cursor.lastrowid
            conn.commit()

        entry_dict = entry.model_dump()
        entry_dict["id"] = entry_id
        entry_dict["created_at"] = datetime.fromisoformat(now_str)
        return MealEntry(**entry_dict)

    def get_meals_for_date(self, target_date: date, user_id: int = 1) -> List[MealEntry]:
        """Récupère tous les repas d'une date spécifique pour user_id."""
        date_str = target_date.isoformat()
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM meals
                WHERE user_id = ? AND date = ?
                ORDER BY id ASC
            """, (user_id, date_str))
            rows = cursor.fetchall()

        results = []
        for r in rows:
            raw_items = json.loads(r["items_json"]) if r.get("items_json") else []
            items = [FoodItem(**item) for item in raw_items]
            results.append(MealEntry(
                id=r["id"],
                date=date.fromisoformat(r["date"][:10]),
                meal_type=r["meal_type"],
                total_calories_kcal=r["total_calories_kcal"],
                protein_g=r["protein_g"],
                carbs_g=r["carbs_g"],
                fat_g=r["fat_g"],
                fiber_g=r["fiber_g"],
                photo_data_url=r["photo_data_url"],
                items=items,
                created_at=datetime.fromisoformat(r["created_at"]) if r["created_at"] else None
            ))
        return results

    def get_meals(self, limit: int = 50, user_id: int = 1) -> List[MealEntry]:
        """Récupère l'historique récent des repas pour user_id."""
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM (
                    SELECT * FROM meals WHERE user_id = ? ORDER BY date DESC, id DESC LIMIT ?
                ) sub ORDER BY date ASC, id ASC
            """, (user_id, limit))
            rows = cursor.fetchall()

        results = []
        for r in rows:
            raw_items = json.loads(r["items_json"]) if r.get("items_json") else []
            items = [FoodItem(**item) for item in raw_items]
            results.append(MealEntry(
                id=r["id"],
                date=date.fromisoformat(r["date"][:10]),
                meal_type=r["meal_type"],
                total_calories_kcal=r["total_calories_kcal"],
                protein_g=r["protein_g"],
                carbs_g=r["carbs_g"],
                fat_g=r["fat_g"],
                fiber_g=r["fiber_g"],
                photo_data_url=r["photo_data_url"],
                items=items,
                created_at=datetime.fromisoformat(r["created_at"]) if r["created_at"] else None
            ))
        return results

    def get_meal_by_id(self, meal_id: int, user_id: int = 1) -> Optional[MealEntry]:
        """Récupère un repas spécifique par son ID pour user_id."""
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM meals WHERE id = ? AND user_id = ?", (meal_id, user_id))
            r = cursor.fetchone()
        if not r:
            return None
        raw_items = json.loads(r["items_json"]) if r.get("items_json") else []
        items = [FoodItem(**item) for item in raw_items]
        return MealEntry(
            id=r["id"],
            date=date.fromisoformat(r["date"][:10]),
            meal_type=r["meal_type"],
            total_calories_kcal=r["total_calories_kcal"],
            protein_g=r["protein_g"],
            carbs_g=r["carbs_g"],
            fat_g=r["fat_g"],
            fiber_g=r["fiber_g"],
            photo_data_url=r["photo_data_url"],
            items=items,
            created_at=datetime.fromisoformat(r["created_at"]) if r["created_at"] else None
        )

    def update_meal(self, meal_id: int, entry: MealEntry, user_id: int = 1) -> Optional[MealEntry]:
        """Met à jour un repas existant pour user_id."""
        existing = self.get_meal_by_id(meal_id, user_id=user_id)
        if not existing:
            return None

        items_json = json.dumps([item.model_dump() for item in entry.items])
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE meals
                SET date = ?, meal_type = ?, total_calories_kcal = ?, protein_g = ?,
                    carbs_g = ?, fat_g = ?, fiber_g = ?, photo_data_url = ?, items_json = ?
                WHERE id = ? AND user_id = ?
            """, (
                entry.date.isoformat(), entry.meal_type, entry.total_calories_kcal,
                entry.protein_g, entry.carbs_g, entry.fat_g, entry.fiber_g,
                entry.photo_data_url or existing.photo_data_url, items_json, meal_id, user_id
            ))
            conn.commit()

        entry_dict = entry.model_dump()
        entry_dict["id"] = meal_id
        entry_dict["created_at"] = existing.created_at
        return MealEntry(**entry_dict)

    def delete_meal(self, meal_id: int, user_id: int = 1) -> bool:
        """Supprime un repas pour user_id."""
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM meals WHERE id = ? AND user_id = ?", (meal_id, user_id))
            if not cursor.fetchone():
                return False
            cursor.execute("DELETE FROM meals WHERE id = ? AND user_id = ?", (meal_id, user_id))
            conn.commit()
            return True

    def get_or_create_meal_log(self, date_val: date, meal_type: str, user_id: int = 1) -> MealLog:
        """Récupère l'instance de repas pour une date et un type, ou la crée si inexistante."""
        date_str = date_val.isoformat()
        now_str = datetime.now(timezone.utc).isoformat()
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM meal_logs
                WHERE user_id = ? AND date = ? AND meal_type = ?
            """, (user_id, date_str, meal_type))
            row = cursor.fetchone()

            if not row:
                if self.is_postgres:
                    cursor.execute("""
                        INSERT INTO meal_logs (user_id, date, meal_type, total_calories, total_protein_g, total_carbs_g, total_fat_g, total_fiber_g, created_at, updated_at)
                        VALUES (?, ?, ?, 0.0, 0.0, 0.0, 0.0, 0.0, ?, ?)
                        ON CONFLICT (user_id, date, meal_type) DO NOTHING
                        RETURNING id, date, meal_type, photo_url, total_calories, total_protein_g, total_carbs_g, total_fat_g, total_fiber_g, created_at, updated_at;
                    """, (user_id, date_str, meal_type, now_str, now_str))
                    row = cursor.fetchone()
                else:
                    cursor.execute("""
                        INSERT OR IGNORE INTO meal_logs (user_id, date, meal_type, total_calories, total_protein_g, total_carbs_g, total_fat_g, total_fiber_g, created_at, updated_at)
                        VALUES (?, ?, ?, 0.0, 0.0, 0.0, 0.0, 0.0, ?, ?)
                    """, (user_id, date_str, meal_type, now_str, now_str))
                conn.commit()

                if not row:
                    cursor.execute("""
                        SELECT * FROM meal_logs
                        WHERE user_id = ? AND date = ? AND meal_type = ?
                    """, (user_id, date_str, meal_type))
                    row = cursor.fetchone()

        return self._build_meal_log(dict(row), user_id=user_id)

    def _build_meal_log(self, row: Dict[str, Any], user_id: int = 1) -> MealLog:
        """Construit un objet MealLog avec tous ses MealLogItem associés."""
        meal_log_id = row["id"]
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM meal_log_items
                WHERE meal_log_id = ?
                ORDER BY id ASC
            """, (meal_log_id,))
            item_rows = cursor.fetchall()

        items = [
            MealLogItem(
                id=it["id"],
                meal_log_id=it["meal_log_id"],
                food_item_id=it.get("food_item_id"),
                name=it["name"],
                quantity=float(it["quantity"]),
                unit=it["unit"],
                calories=float(it["calories"]),
                protein_g=float(it.get("protein_g") or 0.0),
                carbs_g=float(it.get("carbs_g") or 0.0),
                fat_g=float(it.get("fat_g") or 0.0),
                fiber_g=float(it["fiber_g"]) if it.get("fiber_g") is not None else 0.0,
                created_at=datetime.fromisoformat(it["created_at"]) if it.get("created_at") else None,
            )
            for it in item_rows
        ]

        return MealLog(
            id=row["id"],
            user_id=row["user_id"],
            date=date.fromisoformat(row["date"][:10]),
            meal_type=row["meal_type"],
            photo_url=row.get("photo_url"),
            total_calories=float(row.get("total_calories") or 0.0),
            total_protein_g=float(row.get("total_protein_g") or 0.0),
            total_carbs_g=float(row.get("total_carbs_g") or 0.0),
            total_fat_g=float(row.get("total_fat_g") or 0.0),
            total_fiber_g=float(row["total_fiber_g"]) if row.get("total_fiber_g") is not None else 0.0,
            items=items,
            created_at=datetime.fromisoformat(row["created_at"]) if row.get("created_at") else None,
            updated_at=datetime.fromisoformat(row["updated_at"]) if row.get("updated_at") else None,
        )

    def get_meal_logs_for_date(self, target_date: date, user_id: int = 1) -> List[MealLog]:
        """Récupère les 4 repas d'une date (avec les instances existantes et leurs items) en 1 seule requête SQL."""
        date_str = target_date.isoformat()
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    m.id AS m_id,
                    m.user_id AS m_user_id,
                    m.date AS m_date,
                    m.meal_type AS m_meal_type,
                    m.photo_url AS m_photo_url,
                    m.total_calories AS m_total_calories,
                    m.total_protein_g AS m_total_protein_g,
                    m.total_carbs_g AS m_total_carbs_g,
                    m.total_fat_g AS m_total_fat_g,
                    m.total_fiber_g AS m_total_fiber_g,
                    m.created_at AS m_created_at,
                    m.updated_at AS m_updated_at,
                    it.id AS it_id,
                    it.meal_log_id AS it_meal_log_id,
                    it.food_item_id AS it_food_item_id,
                    it.name AS it_name,
                    it.quantity AS it_quantity,
                    it.unit AS it_unit,
                    it.calories AS it_calories,
                    it.protein_g AS it_protein_g,
                    it.carbs_g AS it_carbs_g,
                    it.fat_g AS it_fat_g,
                    it.fiber_g AS it_fiber_g,
                    it.created_at AS it_created_at
                FROM meal_logs m
                LEFT JOIN meal_log_items it ON m.id = it.meal_log_id
                WHERE m.user_id = ? AND m.date = ?
                ORDER BY m.id ASC, it.id ASC
            """, (user_id, date_str))
            rows = cursor.fetchall()

        logs_dict: Dict[int, MealLog] = {}
        for r in rows:
            m_id = r["m_id"]
            if m_id not in logs_dict:
                logs_dict[m_id] = MealLog(
                    id=m_id,
                    user_id=r["m_user_id"],
                    date=date.fromisoformat(r["m_date"][:10]),
                    meal_type=r["m_meal_type"],
                    photo_url=r.get("m_photo_url"),
                    total_calories=float(r.get("m_total_calories") or 0.0),
                    total_protein_g=float(r.get("m_total_protein_g") or 0.0),
                    total_carbs_g=float(r.get("m_total_carbs_g") or 0.0),
                    total_fat_g=float(r.get("m_total_fat_g") or 0.0),
                    total_fiber_g=float(r["m_total_fiber_g"]) if r.get("m_total_fiber_g") is not None else 0.0,
                    items=[],
                    created_at=datetime.fromisoformat(r["m_created_at"]) if r.get("m_created_at") else None,
                    updated_at=datetime.fromisoformat(r["m_updated_at"]) if r.get("m_updated_at") else None,
                )

            if r.get("it_id") is not None:
                logs_dict[m_id].items.append(
                    MealLogItem(
                        id=r["it_id"],
                        meal_log_id=r["it_meal_log_id"],
                        food_item_id=r.get("it_food_item_id"),
                        name=r["it_name"],
                        quantity=float(r["it_quantity"]),
                        unit=r["it_unit"],
                        calories=float(r["it_calories"]),
                        protein_g=float(r.get("it_protein_g") or 0.0),
                        carbs_g=float(r.get("it_carbs_g") or 0.0),
                        fat_g=float(r.get("it_fat_g") or 0.0),
                        fiber_g=float(r["it_fiber_g"]) if r.get("it_fiber_g") is not None else 0.0,
                        created_at=datetime.fromisoformat(r["it_created_at"]) if r.get("it_created_at") else None,
                    )
                )

        return list(logs_dict.values())

    def _atomic_recalculate_and_sync(self, cursor: Any, meal_log_id: int, user_id: int = 1):
        """Recalcule les totaux du MealLog et synchronise vers meals en utilisant le même curseur/connexion."""
        now_str = datetime.now(timezone.utc).isoformat()
        cursor.execute("""
            SELECT
                COALESCE(SUM(calories), 0.0) AS total_cal,
                COALESCE(SUM(protein_g), 0.0) AS total_prot,
                COALESCE(SUM(carbs_g), 0.0) AS total_carbs,
                COALESCE(SUM(fat_g), 0.0) AS total_fat,
                COALESCE(SUM(fiber_g), 0.0) AS total_fiber
            FROM meal_log_items
            WHERE meal_log_id = ?
        """, (meal_log_id,))
        totals = cursor.fetchone()

        cal = round(float(totals["total_cal"]), 1)
        prot = round(float(totals["total_prot"]), 1)
        carbs = round(float(totals["total_carbs"]), 1)
        fat = round(float(totals["total_fat"]), 1)
        fiber = round(float(totals["total_fiber"]), 1)

        cursor.execute("""
            UPDATE meal_logs
            SET total_calories = ?, total_protein_g = ?, total_carbs_g = ?,
                total_fat_g = ?, total_fiber_g = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
        """, (cal, prot, carbs, fat, fiber, now_str, meal_log_id, user_id))

        cursor.execute("SELECT date, meal_type FROM meal_logs WHERE id = ? AND user_id = ?", (meal_log_id, user_id))
        ml = cursor.fetchone()
        if not ml:
            return

        date_str = ml["date"][:10]
        meal_type = ml["meal_type"]

        cursor.execute("""
            SELECT name, quantity, unit, calories, protein_g, carbs_g, fat_g, fiber_g
            FROM meal_log_items
            WHERE meal_log_id = ?
            ORDER BY id ASC
        """, (meal_log_id,))
        items_rows = cursor.fetchall()
        items_list = [
            {
                "name": r["name"],
                "portion_g": float(r["quantity"]) if r["unit"] == "g" else 100.0,
                "calories_kcal": float(r["calories"] or 0.0),
                "protein_g": float(r["protein_g"] or 0.0),
                "carbs_g": float(r["carbs_g"] or 0.0),
                "fat_g": float(r["fat_g"] or 0.0),
                "fiber_g": float(r["fiber_g"] or 0.0),
                "confidence_score": 1.0
            }
            for r in items_rows
        ]
        items_json = json.dumps(items_list)

        cursor.execute("""
            SELECT id FROM meals
            WHERE user_id = ? AND date = ? AND meal_type = ?
            ORDER BY id DESC LIMIT 1
        """, (user_id, date_str, meal_type))
        existing = cursor.fetchone()

        if cal > 0:
            if existing:
                cursor.execute("""
                    UPDATE meals
                    SET total_calories_kcal = ?, protein_g = ?, carbs_g = ?,
                        fat_g = ?, fiber_g = ?, items_json = ?
                    WHERE id = ?
                """, (cal, prot, carbs, fat, fiber, items_json, existing["id"]))
                cursor.execute("""
                    DELETE FROM meals
                    WHERE user_id = ? AND date = ? AND meal_type = ? AND id != ?
                """, (user_id, date_str, meal_type, existing["id"]))
            else:
                cursor.execute("""
                    INSERT INTO meals (
                        user_id, date, meal_type, total_calories_kcal,
                        protein_g, carbs_g, fat_g, fiber_g, photo_data_url, items_json, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    user_id, date_str, meal_type, cal,
                    prot, carbs, fat, fiber,
                    None, items_json, now_str
                ))
        else:
            if existing:
                cursor.execute("DELETE FROM meals WHERE id = ?", (existing["id"],))

    def _fetch_meal_log_with_cursor(self, cursor: Any, meal_log_id: int, user_id: int = 1) -> Optional[MealLog]:
        """Charge un MealLog complet avec ses items en utilisant un curseur existant."""
        cursor.execute("""
            SELECT * FROM meal_logs
            WHERE id = ? AND user_id = ?
        """, (meal_log_id, user_id))
        ml_row = cursor.fetchone()
        if not ml_row:
            return None

        cursor.execute("""
            SELECT * FROM meal_log_items
            WHERE meal_log_id = ?
            ORDER BY id ASC
        """, (meal_log_id,))
        item_rows = cursor.fetchall()
        items = [
            MealLogItem(
                id=it["id"],
                meal_log_id=it["meal_log_id"],
                food_item_id=it.get("food_item_id"),
                name=it["name"],
                quantity=float(it["quantity"]),
                unit=it["unit"],
                calories=float(it["calories"]),
                protein_g=float(it.get("protein_g") or 0.0),
                carbs_g=float(it.get("carbs_g") or 0.0),
                fat_g=float(it.get("fat_g") or 0.0),
                fiber_g=float(it["fiber_g"]) if it.get("fiber_g") is not None else 0.0,
                created_at=datetime.fromisoformat(it["created_at"]) if it.get("created_at") else None,
            )
            for it in item_rows
        ]
        return MealLog(
            id=ml_row["id"],
            user_id=ml_row["user_id"],
            date=date.fromisoformat(ml_row["date"][:10]),
            meal_type=ml_row["meal_type"],
            photo_url=ml_row.get("photo_url"),
            total_calories=float(ml_row.get("total_calories") or 0.0),
            total_protein_g=float(ml_row.get("total_protein_g") or 0.0),
            total_carbs_g=float(ml_row.get("total_carbs_g") or 0.0),
            total_fat_g=float(ml_row.get("total_fat_g") or 0.0),
            total_fiber_g=float(ml_row["total_fiber_g"]) if ml_row.get("total_fiber_g") is not None else 0.0,
            items=items,
            created_at=datetime.fromisoformat(ml_row["created_at"]) if ml_row.get("created_at") else None,
            updated_at=datetime.fromisoformat(ml_row["updated_at"]) if ml_row.get("updated_at") else None,
        )

    def add_item_to_meal_log(
        self,
        date_val: date,
        meal_type: str,
        name: str,
        quantity: float,
        unit: str,
        calories: float,
        protein_g: float = 0.0,
        carbs_g: float = 0.0,
        fat_g: float = 0.0,
        fiber_g: float = 0.0,
        food_item_id: Optional[int] = None,
        user_id: int = 1
    ) -> MealLog:
        """Ajoute un aliment/plat à un repas pour une date et recalcule les totaux dans une seule transaction atomique."""
        date_str = date_val.isoformat()
        now_str = datetime.now(timezone.utc).isoformat()

        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id FROM meal_logs
                WHERE user_id = ? AND date = ? AND meal_type = ?
            """, (user_id, date_str, meal_type))
            row = cursor.fetchone()

            if not row:
                if self.is_postgres:
                    cursor.execute("""
                        INSERT INTO meal_logs (user_id, date, meal_type, total_calories, total_protein_g, total_carbs_g, total_fat_g, total_fiber_g, created_at, updated_at)
                        VALUES (?, ?, ?, 0.0, 0.0, 0.0, 0.0, 0.0, ?, ?)
                        ON CONFLICT (user_id, date, meal_type) DO NOTHING
                        RETURNING id;
                    """, (user_id, date_str, meal_type, now_str, now_str))
                    row = cursor.fetchone()
                else:
                    cursor.execute("""
                        INSERT OR IGNORE INTO meal_logs (user_id, date, meal_type, total_calories, total_protein_g, total_carbs_g, total_fat_g, total_fiber_g, created_at, updated_at)
                        VALUES (?, ?, ?, 0.0, 0.0, 0.0, 0.0, 0.0, ?, ?)
                    """, (user_id, date_str, meal_type, now_str, now_str))

                if not row:
                    cursor.execute("""
                        SELECT id FROM meal_logs
                        WHERE user_id = ? AND date = ? AND meal_type = ?
                    """, (user_id, date_str, meal_type))
                    row = cursor.fetchone()

            meal_log_id = row["id"]

            cursor.execute("""
                INSERT INTO meal_log_items (
                    meal_log_id, food_item_id, name, quantity, unit,
                    calories, protein_g, carbs_g, fat_g, fiber_g, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                meal_log_id, food_item_id, name, quantity, unit,
                calories, protein_g, carbs_g, fat_g, fiber_g, now_str
            ))

            self._atomic_recalculate_and_sync(cursor, meal_log_id, user_id=user_id)
            conn.commit()

            result_log = self._fetch_meal_log_with_cursor(cursor, meal_log_id, user_id=user_id)

        return result_log

    def batch_add_items_to_meal_log(
        self,
        date_val: date,
        meal_type: str,
        items: List[Dict[str, Any]],
        user_id: int = 1
    ) -> MealLog:
        """Ajoute une liste d'aliments/plats à un repas dans une seule transaction atomique et avec un seul recalcul."""
        if not items:
            return self.get_or_create_meal_log(date_val, meal_type, user_id=user_id)
        date_str = date_val.isoformat()
        now_str = datetime.now(timezone.utc).isoformat()

        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id FROM meal_logs
                WHERE user_id = ? AND date = ? AND meal_type = ?
            """, (user_id, date_str, meal_type))
            row = cursor.fetchone()

            if not row:
                if self.is_postgres:
                    cursor.execute("""
                        INSERT INTO meal_logs (user_id, date, meal_type, total_calories, total_protein_g, total_carbs_g, total_fat_g, total_fiber_g, created_at, updated_at)
                        VALUES (?, ?, ?, 0.0, 0.0, 0.0, 0.0, 0.0, ?, ?)
                        ON CONFLICT (user_id, date, meal_type) DO NOTHING
                        RETURNING id;
                    """, (user_id, date_str, meal_type, now_str, now_str))
                    row = cursor.fetchone()
                else:
                    cursor.execute("""
                        INSERT OR IGNORE INTO meal_logs (user_id, date, meal_type, total_calories, total_protein_g, total_carbs_g, total_fat_g, total_fiber_g, created_at, updated_at)
                        VALUES (?, ?, ?, 0.0, 0.0, 0.0, 0.0, 0.0, ?, ?)
                    """, (user_id, date_str, meal_type, now_str, now_str))

                if not row:
                    cursor.execute("""
                        SELECT id FROM meal_logs
                        WHERE user_id = ? AND date = ? AND meal_type = ?
                    """, (user_id, date_str, meal_type))
                    row = cursor.fetchone()

            meal_log_id = row["id"]

            params_list = []
            for it in items:
                params_list.append((
                    meal_log_id,
                    it.get("food_item_id"),
                    it.get("name", "Aliment"),
                    float(it.get("quantity", 100.0)),
                    it.get("unit", "g"),
                    float(it.get("calories", 0.0)),
                    float(it.get("protein_g", 0.0)),
                    float(it.get("carbs_g", 0.0)),
                    float(it.get("fat_g", 0.0)),
                    float(it.get("fiber_g", 0.0)),
                    now_str
                ))

            sql = """
                INSERT INTO meal_log_items (
                    meal_log_id, food_item_id, name, quantity, unit,
                    calories, protein_g, carbs_g, fat_g, fiber_g, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            cursor.executemany(sql, params_list)

            self._atomic_recalculate_and_sync(cursor, meal_log_id, user_id=user_id)
            conn.commit()

            result_log = self._fetch_meal_log_with_cursor(cursor, meal_log_id, user_id=user_id)

        return result_log

    def delete_meal_log_item(self, item_id: int, user_id: int = 1) -> Optional[MealLog]:
        """Supprime une ligne d'aliment consommée et recalcule le repas parent dans une seule transaction atomique."""
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT m.id AS meal_log_id
                FROM meal_log_items it
                JOIN meal_logs m ON it.meal_log_id = m.id
                WHERE it.id = ? AND m.user_id = ?
            """, (item_id, user_id))
            row = cursor.fetchone()
            if not row:
                return None

            meal_log_id = row["meal_log_id"]
            cursor.execute("DELETE FROM meal_log_items WHERE id = ?", (item_id,))

            self._atomic_recalculate_and_sync(cursor, meal_log_id, user_id=user_id)
            conn.commit()

            result_log = self._fetch_meal_log_with_cursor(cursor, meal_log_id, user_id=user_id)

        return result_log

    def _recalculate_meal_log_totals(self, meal_log_id: int, user_id: int = 1):
        """Recalcule et met à jour les totaux d'un MealLog."""
        now_str = datetime.now(timezone.utc).isoformat()
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    COALESCE(SUM(calories), 0.0) AS total_cal,
                    COALESCE(SUM(protein_g), 0.0) AS total_prot,
                    COALESCE(SUM(carbs_g), 0.0) AS total_carbs,
                    COALESCE(SUM(fat_g), 0.0) AS total_fat,
                    COALESCE(SUM(fiber_g), 0.0) AS total_fiber
                FROM meal_log_items
                WHERE meal_log_id = ?
            """, (meal_log_id,))
            totals = cursor.fetchone()

            cursor.execute("""
                UPDATE meal_logs
                SET total_calories = ?, total_protein_g = ?, total_carbs_g = ?,
                    total_fat_g = ?, total_fiber_g = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
            """, (
                round(float(totals["total_cal"]), 1),
                round(float(totals["total_prot"]), 1),
                round(float(totals["total_carbs"]), 1),
                round(float(totals["total_fat"]), 1),
                round(float(totals["total_fiber"]), 1),
                now_str, meal_log_id, user_id
            ))
            conn.commit()

    def sync_meal_items_to_meal_log(
        self,
        date_val: date,
        meal_type: str,
        items: List[Dict[str, Any]],
        user_id: int = 1,
        append: bool = False
    ) -> MealLog:
        """Synchronise une liste d'aliments dans meal_logs/meal_log_items.

        Si append=False, remplace les items existants pour ce créneau de repas.
        Recalcule atomiquement les totaux et synchronise la table meals.
        """
        date_str = date_val.isoformat()
        now_str = datetime.now(timezone.utc).isoformat()

        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id FROM meal_logs
                WHERE user_id = ? AND date = ? AND meal_type = ?
            """, (user_id, date_str, meal_type))
            row = cursor.fetchone()

            if not row:
                if self.is_postgres:
                    cursor.execute("""
                        INSERT INTO meal_logs (user_id, date, meal_type, total_calories, total_protein_g, total_carbs_g, total_fat_g, total_fiber_g, created_at, updated_at)
                        VALUES (?, ?, ?, 0.0, 0.0, 0.0, 0.0, 0.0, ?, ?)
                        ON CONFLICT (user_id, date, meal_type) DO NOTHING
                        RETURNING id;
                    """, (user_id, date_str, meal_type, now_str, now_str))
                    row = cursor.fetchone()
                else:
                    cursor.execute("""
                        INSERT OR IGNORE INTO meal_logs (user_id, date, meal_type, total_calories, total_protein_g, total_carbs_g, total_fat_g, total_fiber_g, created_at, updated_at)
                        VALUES (?, ?, ?, 0.0, 0.0, 0.0, 0.0, 0.0, ?, ?)
                    """, (user_id, date_str, meal_type, now_str, now_str))

                if not row:
                    cursor.execute("""
                        SELECT id FROM meal_logs
                        WHERE user_id = ? AND date = ? AND meal_type = ?
                    """, (user_id, date_str, meal_type))
                    row = cursor.fetchone()

            meal_log_id = row["id"]

            if not append:
                cursor.execute("DELETE FROM meal_log_items WHERE meal_log_id = ?", (meal_log_id,))

            if items:
                params_list = []
                for it in items:
                    params_list.append((
                        meal_log_id,
                        it.get("food_item_id"),
                        it.get("name", "Aliment"),
                        float(it.get("quantity") or it.get("portion_g") or 100.0),
                        it.get("unit", "g"),
                        float(it.get("calories") or it.get("calories_kcal") or 0.0),
                        float(it.get("protein_g", 0.0)),
                        float(it.get("carbs_g", 0.0)),
                        float(it.get("fat_g", 0.0)),
                        float(it.get("fiber_g", 0.0)),
                        now_str
                    ))
                sql = """
                    INSERT INTO meal_log_items (
                        meal_log_id, food_item_id, name, quantity, unit,
                        calories, protein_g, carbs_g, fat_g, fiber_g, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                cursor.executemany(sql, params_list)

            self._atomic_recalculate_and_sync(cursor, meal_log_id, user_id=user_id)
            conn.commit()

            result_log = self._fetch_meal_log_with_cursor(cursor, meal_log_id, user_id=user_id)

        return result_log

    def get_daily_summary(self, target_date: date, user_id: int = 1) -> Dict[str, Any]:
        """Source de vérité unique pour le résumé nutritionnel quotidien consolidé."""
        logs = self.get_meal_logs_for_date(target_date, user_id=user_id)
        logs_by_type = {log.meal_type: log for log in logs}

        meal_types = ["breakfast", "lunch", "snack", "dinner"]
        by_meal = {}
        day_total_cal = 0.0
        day_total_prot = 0.0
        day_total_carbs = 0.0
        day_total_fat = 0.0
        day_total_fiber = 0.0

        for mt in meal_types:
            mlog = logs_by_type.get(mt)
            if mlog:
                by_meal[mt] = {
                    "id": mlog.id,
                    "total_calories": mlog.total_calories,
                    "protein_g": mlog.total_protein_g,
                    "carbs_g": mlog.total_carbs_g,
                    "fat_g": mlog.total_fat_g,
                    "fiber_g": mlog.total_fiber_g,
                    "items": [it.model_dump() for it in mlog.items]
                }
                day_total_cal += mlog.total_calories
                day_total_prot += mlog.total_protein_g
                day_total_carbs += mlog.total_carbs_g
                day_total_fat += mlog.total_fat_g
                day_total_fiber += (mlog.total_fiber_g or 0.0)
            else:
                by_meal[mt] = {
                    "id": None,
                    "total_calories": 0.0,
                    "protein_g": 0.0,
                    "carbs_g": 0.0,
                    "fat_g": 0.0,
                    "fiber_g": 0.0,
                    "items": []
                }

        cal_p = day_total_prot * 4.0
        cal_c = day_total_carbs * 4.0
        cal_f = day_total_fat * 9.0
        sum_macro_cal = cal_p + cal_c + cal_f
        macros_pct = {
            "protein_pct": round((cal_p / sum_macro_cal) * 100.0, 1) if sum_macro_cal > 0 else 0.0,
            "carbs_pct": round((cal_c / sum_macro_cal) * 100.0, 1) if sum_macro_cal > 0 else 0.0,
            "fat_pct": round((cal_f / sum_macro_cal) * 100.0, 1) if sum_macro_cal > 0 else 0.0
        }

        return {
            "date": target_date.isoformat(),
            "calories_consumed_kcal": round(day_total_cal, 1),
            "total_calories": round(day_total_cal, 1),
            "protein_g": round(day_total_prot, 1),
            "carbs_g": round(day_total_carbs, 1),
            "fat_g": round(day_total_fat, 1),
            "fiber_g": round(day_total_fiber, 1),
            "macros_pct": macros_pct,
            "by_meal": by_meal
        }

    def _sync_meal_log_to_meals(self, meal_log_id: int, user_id: int = 1):
        """Synchronise un meal_log avec la table meals pour alimenter l'historique et les calories journalières."""
        now_str = datetime.now(timezone.utc).isoformat()
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT date, meal_type, total_calories, total_protein_g, total_carbs_g, total_fat_g, total_fiber_g FROM meal_logs WHERE id = ? AND user_id = ?", (meal_log_id, user_id))
            ml = cursor.fetchone()
            if not ml:
                return

            date_str = ml["date"][:10]
            meal_type = ml["meal_type"]
            total_cals = round(float(ml["total_calories"] or 0.0), 1)
            total_prot = round(float(ml["total_protein_g"] or 0.0), 1)
            total_carbs = round(float(ml["total_carbs_g"] or 0.0), 1)
            total_fat = round(float(ml["total_fat_g"] or 0.0), 1)
            total_fiber = round(float(ml["total_fiber_g"] or 0.0), 1)

            cursor.execute("""
                SELECT name, quantity, unit, calories, protein_g, carbs_g, fat_g, fiber_g
                FROM meal_log_items
                WHERE meal_log_id = ?
                ORDER BY id ASC
            """, (meal_log_id,))
            items_rows = cursor.fetchall()
            items_list = [
                {
                    "name": r["name"],
                    "portion_g": float(r["quantity"]) if r["unit"] == "g" else 100.0,
                    "calories_kcal": float(r["calories"] or 0.0),
                    "protein_g": float(r["protein_g"] or 0.0),
                    "carbs_g": float(r["carbs_g"] or 0.0),
                    "fat_g": float(r["fat_g"] or 0.0),
                    "fiber_g": float(r["fiber_g"] or 0.0),
                    "confidence_score": 1.0
                }
                for r in items_rows
            ]
            items_json = json.dumps(items_list)

            cursor.execute("""
                SELECT id FROM meals
                WHERE user_id = ? AND date = ? AND meal_type = ?
                ORDER BY id DESC LIMIT 1
            """, (user_id, date_str, meal_type))
            existing = cursor.fetchone()

            if total_cals > 0:
                if existing:
                    cursor.execute("""
                        UPDATE meals
                        SET total_calories_kcal = ?, protein_g = ?, carbs_g = ?,
                            fat_g = ?, fiber_g = ?, items_json = ?
                        WHERE id = ?
                    """, (total_cals, total_prot, total_carbs, total_fat, total_fiber, items_json, existing["id"]))
                else:
                    cursor.execute("""
                        INSERT INTO meals (
                            user_id, date, meal_type, total_calories_kcal,
                            protein_g, carbs_g, fat_g, fiber_g, photo_data_url, items_json, created_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        user_id, date_str, meal_type, total_cals,
                        total_prot, total_carbs, total_fat, total_fiber,
                        None, items_json, now_str
                    ))
            else:
                if existing:
                    cursor.execute("DELETE FROM meals WHERE id = ?", (existing["id"],))
            conn.commit()

    def sync_all_meal_logs_to_meals(self, user_id: Optional[int] = None):
        """Synchronise l'ensemble des meal_logs existants vers la table meals."""
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            if user_id:
                cursor.execute("SELECT id, user_id FROM meal_logs WHERE user_id = ?", (user_id,))
            else:
                cursor.execute("SELECT id, user_id FROM meal_logs")
            rows = cursor.fetchall()
        for r in rows:
            self._sync_meal_log_to_meals(r["id"], user_id=r["user_id"])

    def _get_meal_log_by_id(self, meal_log_id: int, user_id: int = 1) -> MealLog:
        """Récupère un MealLog complet par son ID."""
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM meal_logs WHERE id = ? AND user_id = ?", (meal_log_id, user_id))
            row = cursor.fetchone()
        return self._build_meal_log(dict(row), user_id=user_id)

    def delete_demo_meals(self, user_id: Optional[int] = None) -> int:
        """Supprime les repas de démonstration insérés par seed_demo."""
        demo_calories = (430.0, 685.0, 195.0, 560.0)
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            if user_id is not None:
                cursor.execute("""
                    DELETE FROM meals
                    WHERE user_id = ?
                      AND total_calories_kcal IN (?, ?, ?, ?)
                      AND (
                          items_json LIKE '%Flocons d%'
                          OR items_json LIKE '%Blanc de poulet rôti%'
                          OR items_json LIKE '%Pavé de saumon%'
                          OR items_json LIKE '%Myrtilles fraîches%'
                          OR items_json LIKE '%Pomme%'
                      )
                """, (user_id, *demo_calories))
            else:
                cursor.execute("""
                    DELETE FROM meals
                    WHERE total_calories_kcal IN (?, ?, ?, ?)
                      AND (
                          items_json LIKE '%Flocons d%'
                          OR items_json LIKE '%Blanc de poulet rôti%'
                          OR items_json LIKE '%Pavé de saumon%'
                          OR items_json LIKE '%Myrtilles fraîches%'
                          OR items_json LIKE '%Pomme%'
                      )
                """, demo_calories)
            count = cursor.rowcount if cursor.rowcount != -1 else 0
            conn.commit()
            return count
