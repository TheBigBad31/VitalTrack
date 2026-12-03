"""Repository pour le catalogue alimentaire, les abonnements amis et les bienfaits EFSA/ANSES."""

import json
import unicodedata
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from src.models import AssociatedBenefit, CatalogItem, NutritionBenefitItem
from src.repositories.base import BaseRepository
from src.seeds.ciqual import PUBLIC_BASE_ITEMS


FOOD_CATEGORY_ORDER: Dict[str, int] = {
    "viandes": 1,
    "poissons_oeufs": 2,
    "legumes": 3,
    "fruits": 4,
    "feculents": 5,
    "laitages": 6,
    "legumineuses_oleagineux": 7,
    "matieres_grasses": 8,
    "plats_composes": 9,
    "boissons": 10,
    "sucre_snacks": 11,
    "autre": 12,
}

VALID_FOOD_CATEGORIES = set(FOOD_CATEGORY_ORDER.keys())

_CATEGORY_ALIASES: Dict[str, str] = {
    "viande": "viandes",
    "viandes": "viandes",
    "poisson": "poissons_oeufs",
    "poissons": "poissons_oeufs",
    "oeuf": "poissons_oeufs",
    "oeufs": "poissons_oeufs",
    "legume": "legumes",
    "legumes": "legumes",
    "fruit": "fruits",
    "fruits": "fruits",
    "feculent": "feculents",
    "feculents": "feculents",
    "cereales": "feculents",
    "laitage": "laitages",
    "laitages": "laitages",
    "produits_laitiers": "laitages",
    "oleagineux": "legumineuses_oleagineux",
    "legumineuses": "legumineuses_oleagineux",
    "matiere_grasse": "matieres_grasses",
    "matieres_grasses": "matieres_grasses",
    "plat": "plats_composes",
    "plats": "plats_composes",
    "plats_composes": "plats_composes",
    "boisson": "boissons",
    "boissons": "boissons",
    "snack": "sucre_snacks",
    "snacks": "sucre_snacks",
    "sucre": "sucre_snacks",
    "autres": "autre",
    "autre": "autre",
}

_CATEGORY_KEYWORDS: List[tuple] = [
    ("matieres_grasses", ("huile", "beurre", "margarine", "creme fraiche", "mayonnaise", "vinaigrette", "saindoux")),
    ("boissons", ("lait d'amande", "lait d'avoine", "lait de soja", " eau ", "eau minerale", "eau plate", "eau gazeuse", "cafe", " the ", "the vert", "the noir", "tisane", "infusion", " jus ", "jus d", "soda", "smoothie", "biere", " vin ", "boisson", "kombucha", "limonade")),
    ("sucre_snacks", ("chocolat", "sucre", "miel", "confiture", "biscuit", "gateau", "patisserie", "bonbon", "glace", "chips", "brioche", "croissant", "viennoiserie", "compote")),
    ("viandes", ("poulet", "dinde", "boeuf", "steak", "veau", "porc", "jambon", "agneau", "canard", "lardon", "saucisse", "viande", "bacon", "escalope", "magret", "bavette", "entrecote")),
    ("poissons_oeufs", ("saumon", "thon", "cabillaud", "truite", "maquereau", "sardine", "crevette", "moule", "poisson", "colin", "merlu", "dorade", "oeuf", "omelette")),
    ("laitages", ("yaourt", "yogourt", "fromage", " lait ", "skyr", "petit suisse", "mozzarella", "emmental", " comte ", "parmesan", "ricotta", "cottage", "kefir", "faisselle")),
    ("legumineuses_oleagineux", ("amande", "noix", "noisette", "cajou", "pistache", "cacahuete", "lentille", "pois chiche", "haricot rouge", "haricot blanc", "soja", "tofu", "tempeh", "edamame", "graine", "chia", " lin ")),
    ("feculents", ("avoine", " riz ", "riz ", "pates", "spaghetti", "tagliatelle", " pain", "baguette", "tartine", "quinoa", "semoule", "boulgour", "patate", "pomme de terre", "farine", " ble ", "sarrasin", " mais ", "muesli", "granola", "biscotte", "gnocchi")),
    ("fruits", ("banane", " pomme ", "pommes", " poire ", "poires", "fraise", "framboise", "myrtille", "orange", "clementine", "mandarine", "kiwi", "mangue", "ananas", "raisin", "peche", "abricot", "melon", "pasteque", "cerise", "citron", "figue", " datte", "prune", "fruit")),
    ("legumes", ("avocat", "tomate", "carotte", "brocoli", "haricot vert", "courgette", "aubergine", "poivron", "concombre", "salade", "laitue", "epinard", "chou", "oignon", " ail ", "champignon", "poireau", "radis", "betterave", "celeri", "asperge", "petit pois", "legume")),
    ("plats_composes", ("bowl", "pizza", "burger", "sandwich", "quiche", "gratin", "curry", "wok", "soupe", "potage", "lasagne", "couscous", "paella", "wrap", "poke")),
]


def _normalize_text_for_category(value: Optional[str]) -> str:
    raw = str(value or "").strip().lower()
    normalized = unicodedata.normalize("NFD", raw)
    stripped = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return stripped.replace("œ", "oe").replace("æ", "ae")


def infer_food_category(
    name: Optional[str],
    item_type: Optional[str] = "food",
    explicit_category: Optional[str] = None,
) -> str:
    """Normalise la catégorie explicite ou l'infère depuis le nom et le type d'élément."""
    if explicit_category:
        slug = _normalize_text_for_category(explicit_category).replace(" ", "_")
        if slug in VALID_FOOD_CATEGORIES:
            return slug
        if slug in _CATEGORY_ALIASES:
            return _CATEGORY_ALIASES[slug]

    if item_type == "dish":
        return "plats_composes"

    norm_name = f" {_normalize_text_for_category(name)} "
    for category_slug, keywords in _CATEGORY_KEYWORDS:
        if any(kw in norm_name for kw in keywords):
            return category_slug

    return "autre"


class CatalogRepository(BaseRepository):
    """Gestion du catalogue alimentaire (`food_items`), abonnements amis et bienfaits nutritionnels."""

    def insert_food_item(self, item: CatalogItem, user_id: int = 1) -> CatalogItem:
        """Crée un aliment ou un plat dans le catalogue de l'utilisateur."""
        now_str = datetime.now(timezone.utc).isoformat()
        is_pub = item.is_public if self.is_postgres else (1 if item.is_public else 0)
        category = infer_food_category(item.name, item.item_type, item.category)
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            if self.is_postgres:
                cursor.execute("""
                    INSERT INTO food_items (
                        user_id, name, item_type, category, default_unit, default_quantity,
                        calories_per_unit, protein_per_unit_g, carbs_per_unit_g,
                        fat_per_unit_g, fiber_per_unit_g, photo_url, recipe_items_json,
                        is_public, barcode, nutriscore, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    RETURNING id, created_at, updated_at;
                """, (
                    user_id, item.name, item.item_type, category, item.default_unit or "g",
                    item.default_quantity or 100.0, item.calories_per_unit,
                    item.protein_per_unit_g or 0.0, item.carbs_per_unit_g or 0.0,
                    item.fat_per_unit_g or 0.0, item.fiber_per_unit_g or 0.0,
                    item.photo_url, json.dumps(item.recipe_items) if item.recipe_items else None,
                    is_pub, item.barcode, item.nutriscore, now_str, now_str
                ))
                row = cursor.fetchone()
                item_id = row["id"]
                created_at = row["created_at"]
                updated_at = row["updated_at"]
            else:
                cursor.execute("""
                    INSERT INTO food_items (
                        user_id, name, item_type, category, default_unit, default_quantity,
                        calories_per_unit, protein_per_unit_g, carbs_per_unit_g,
                        fat_per_unit_g, fiber_per_unit_g, photo_url, recipe_items_json,
                        is_public, barcode, nutriscore, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    user_id, item.name, item.item_type, category, item.default_unit or "g",
                    item.default_quantity or 100.0, item.calories_per_unit,
                    item.protein_per_unit_g or 0.0, item.carbs_per_unit_g or 0.0,
                    item.fat_per_unit_g or 0.0, item.fiber_per_unit_g or 0.0,
                    item.photo_url, json.dumps(item.recipe_items) if item.recipe_items else None,
                    is_pub, item.barcode, item.nutriscore, now_str, now_str
                ))
                item_id = cursor.lastrowid
                created_at = now_str
                updated_at = now_str
            conn.commit()

        res = item.model_copy()
        res.id = item_id
        res.user_id = user_id
        res.category = category
        res.created_at = datetime.fromisoformat(created_at) if isinstance(created_at, str) else created_at
        res.updated_at = datetime.fromisoformat(updated_at) if isinstance(updated_at, str) else updated_at
        if item.benefits:
            self.set_food_item_benefits(item_id, [b.model_dump() for b in item.benefits])
            res.benefits = self.get_food_item_benefits(item_id)
        else:
            res.benefits = []
        return res

    def get_food_items(
        self,
        item_type: Optional[str] = None,
        query: Optional[str] = None,
        user_id: int = 1,
        source: str = "mine",
        friend_id: Optional[int] = None,
        limit: Optional[int] = None,
        offset: int = 0,
        category: Optional[str] = None,
        sort: Optional[str] = None,
    ) -> List[CatalogItem]:
        """Récupère les éléments du catalogue selon la source, le type, la catégorie et le tri demandés."""
        params: List[Any] = []
        where_clauses: List[str] = []

        if friend_id is not None:
            where_clauses.append("user_id = ?")
            params.append(friend_id)
        elif source == "mine":
            where_clauses.append("user_id = ?")
            params.append(user_id)
        elif source == "public":
            where_clauses.append("is_public = ?")
            params.append(self._pg_bool_true())
        elif source == "friends":
            where_clauses.append("user_id IN (SELECT target_user_id FROM catalog_subscriptions WHERE subscriber_id = ?)")
            params.append(user_id)
        elif source == "all":
            where_clauses.append("(user_id = ? OR is_public = ? OR user_id IN (SELECT target_user_id FROM catalog_subscriptions WHERE subscriber_id = ?))")
            params.extend([user_id, self._pg_bool_true(), user_id])
        else:
            where_clauses.append("user_id = ?")
            params.append(user_id)

        if item_type:
            where_clauses.append("item_type = ?")
            params.append(item_type)

        if query:
            where_clauses.append("LOWER(name) LIKE ?")
            params.append(f"%{query.strip().lower()}%")

        sql = f"SELECT * FROM food_items WHERE {' AND '.join(where_clauses)} ORDER BY is_public DESC, name ASC"
        if limit is not None and not category and not sort:
            sql += f" LIMIT {int(limit)} OFFSET {int(offset)}"

        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute(sql, tuple(params))
            rows = cursor.fetchall()

            food_ids = [r["id"] for r in rows]
            benefits_by_food_id: Dict[int, List[AssociatedBenefit]] = {fid: [] for fid in food_ids}

            if food_ids:
                placeholders = ", ".join(["?"] * len(food_ids))
                cursor.execute(f"""
                    SELECT fib.food_item_id, nb.id, nb.category, nb.category_id, nb.title, nb.description, nb.icon,
                           fib.source, fib.explanation
                    FROM food_item_benefits fib
                    JOIN nutrition_benefits nb ON fib.benefit_id = nb.id
                    WHERE fib.food_item_id IN ({placeholders})
                    ORDER BY nb.category_id ASC, nb.title ASC
                """, tuple(food_ids))
                b_rows = cursor.fetchall()
                for br in b_rows:
                    fid = br["food_item_id"]
                    if fid in benefits_by_food_id:
                        benefits_by_food_id[fid].append(AssociatedBenefit(
                            benefit_id=br["id"],
                            category=br["category"],
                            category_id=int(br["category_id"]),
                            title=br["title"],
                            description=br["description"],
                            icon=br["icon"],
                            source=br["source"],
                            explanation=br.get("explanation")
                        ))

        items = []
        for r in rows:
            resolved_cat = infer_food_category(r["name"], r["item_type"], r.get("category"))
            it = CatalogItem(
                id=r["id"],
                user_id=r["user_id"],
                name=r["name"],
                item_type=r["item_type"],
                category=resolved_cat,
                default_unit=r["default_unit"],
                default_quantity=float(r["default_quantity"]),
                calories_per_unit=float(r["calories_per_unit"]),
                protein_per_unit_g=float(r.get("protein_per_unit_g") or 0.0),
                carbs_per_unit_g=float(r.get("carbs_per_unit_g") or 0.0),
                fat_per_unit_g=float(r.get("fat_per_unit_g") or 0.0),
                fiber_per_unit_g=float(r["fiber_per_unit_g"]) if r.get("fiber_per_unit_g") is not None else 0.0,
                photo_url=r.get("photo_url"),
                recipe_items=json.loads(r["recipe_items_json"]) if r.get("recipe_items_json") else [],
                benefits=benefits_by_food_id.get(r["id"], []),
                is_public=bool(r.get("is_public")),
                barcode=r.get("barcode"),
                nutriscore=r.get("nutriscore"),
                created_at=datetime.fromisoformat(r["created_at"]) if r.get("created_at") else None,
                updated_at=datetime.fromisoformat(r["updated_at"]) if r.get("updated_at") else None,
            )
            items.append(it)

        if category:
            norm_cat = infer_food_category(None, "food", category)
            items = [it for it in items if it.category == norm_cat]

        if sort == "category":
            items.sort(key=lambda it: (FOOD_CATEGORY_ORDER.get(it.category or "autre", 99), (it.name or "").lower()))
        elif sort in ("name", "name_asc"):
            items.sort(key=lambda it: (it.name or "").lower())
        elif sort == "calories_asc":
            items.sort(key=lambda it: (it.calories_per_unit or 0.0, (it.name or "").lower()))
        elif sort == "calories_desc":
            items.sort(key=lambda it: (-(it.calories_per_unit or 0.0), (it.name or "").lower()))
        elif sort == "protein_desc":
            items.sort(key=lambda it: (-(it.protein_per_unit_g or 0.0), (it.name or "").lower()))

        if limit is not None and (category or sort):
            items = items[int(offset):int(offset) + int(limit)]

        return items

    def get_food_item_by_id(self, item_id: int, user_id: Optional[int] = None) -> Optional[CatalogItem]:
        """Récupère un élément du catalogue par son ID pour user_id ou s'il est public."""
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            if user_id is not None:
                cursor.execute("""
                    SELECT * FROM food_items
                    WHERE id = ? AND (
                        user_id = ? OR is_public = ?
                        OR user_id IN (SELECT target_user_id FROM catalog_subscriptions WHERE subscriber_id = ?)
                    )
                """, (item_id, user_id, self._pg_bool_true(), user_id))
            else:
                cursor.execute("SELECT * FROM food_items WHERE id = ?", (item_id,))
            r = cursor.fetchone()
            if not r:
                return None
            return CatalogItem(
                id=r["id"],
                user_id=r["user_id"],
                name=r["name"],
                item_type=r["item_type"],
                category=infer_food_category(r["name"], r["item_type"], r.get("category")),
                default_unit=r["default_unit"],
                default_quantity=float(r["default_quantity"]),
                calories_per_unit=float(r["calories_per_unit"]),
                protein_per_unit_g=float(r.get("protein_per_unit_g") or 0.0),
                carbs_per_unit_g=float(r.get("carbs_per_unit_g") or 0.0),
                fat_per_unit_g=float(r.get("fat_per_unit_g") or 0.0),
                fiber_per_unit_g=float(r["fiber_per_unit_g"]) if r.get("fiber_per_unit_g") is not None else 0.0,
                photo_url=r.get("photo_url"),
                recipe_items=json.loads(r["recipe_items_json"]) if r.get("recipe_items_json") else [],
                benefits=self.get_food_item_benefits(r["id"]),
                is_public=bool(r.get("is_public")),
                barcode=r.get("barcode"),
                nutriscore=r.get("nutriscore"),
                created_at=datetime.fromisoformat(r["created_at"]) if r.get("created_at") else None,
                updated_at=datetime.fromisoformat(r["updated_at"]) if r.get("updated_at") else None,
            )

    def update_food_item(self, item_id: int, data: Dict[str, Any], user_id: int = 1) -> Optional[CatalogItem]:
        """Met à jour un aliment ou plat du catalogue (uniquement si l'utilisateur en est propriétaire)."""
        existing = self.get_food_item_by_id(item_id, user_id=user_id)
        if not existing or existing.user_id != user_id:
            return None

        now_str = datetime.now(timezone.utc).isoformat()
        name = data.get("name", existing.name)
        item_type = data.get("item_type", existing.item_type)
        category = infer_food_category(name, item_type, data.get("category", existing.category))
        default_unit = data.get("default_unit", existing.default_unit)
        default_quantity = data.get("default_quantity", existing.default_quantity)
        calories_per_unit = data.get("calories_per_unit", existing.calories_per_unit)
        protein_per_unit_g = data.get("protein_per_unit_g", existing.protein_per_unit_g)
        carbs_per_unit_g = data.get("carbs_per_unit_g", existing.carbs_per_unit_g)
        fat_per_unit_g = data.get("fat_per_unit_g", existing.fat_per_unit_g)
        fiber_per_unit_g = data.get("fiber_per_unit_g", existing.fiber_per_unit_g)
        photo_url = data.get("photo_url", existing.photo_url)
        recipe_items = data.get("recipe_items", existing.recipe_items)
        recipe_items_json = json.dumps(recipe_items) if recipe_items is not None else None
        is_public = data.get("is_public", existing.is_public)
        is_pub = is_public if self.is_postgres else (1 if is_public else 0)
        barcode = data.get("barcode", existing.barcode)
        nutriscore = data.get("nutriscore", existing.nutriscore)

        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE food_items
                SET name = ?, item_type = ?, category = ?, default_unit = ?, default_quantity = ?,
                    calories_per_unit = ?, protein_per_unit_g = ?, carbs_per_unit_g = ?,
                    fat_per_unit_g = ?, fiber_per_unit_g = ?, photo_url = ?, recipe_items_json = ?,
                    is_public = ?, barcode = ?, nutriscore = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
            """, (
                name, item_type, category, default_unit, default_quantity,
                calories_per_unit, protein_per_unit_g, carbs_per_unit_g,
                fat_per_unit_g, fiber_per_unit_g, photo_url, recipe_items_json,
                is_pub, barcode, nutriscore, now_str, item_id, user_id
            ))
            conn.commit()

        updated = existing.model_copy()
        updated.name = name
        updated.item_type = item_type
        updated.category = category
        updated.recipe_items = recipe_items or []
        updated.default_unit = default_unit
        updated.default_quantity = default_quantity
        updated.calories_per_unit = calories_per_unit
        updated.protein_per_unit_g = protein_per_unit_g
        updated.carbs_per_unit_g = carbs_per_unit_g
        updated.fat_per_unit_g = fat_per_unit_g
        updated.fiber_per_unit_g = fiber_per_unit_g
        updated.photo_url = photo_url
        updated.is_public = bool(is_public)
        updated.barcode = barcode
        updated.nutriscore = nutriscore
        updated.updated_at = datetime.fromisoformat(now_str)
        return updated

    def delete_food_item(self, item_id: int, user_id: int = 1) -> bool:
        """Supprime un aliment ou plat du catalogue de l'utilisateur."""
        with self.get_connection(user_id=user_id) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM food_items WHERE id = ? AND user_id = ?", (item_id, user_id))
            if not cursor.fetchone():
                return False
            cursor.execute("DELETE FROM food_items WHERE id = ? AND user_id = ?", (item_id, user_id))
            conn.commit()
            return True

    def add_catalog_subscription(self, subscriber_id: int, target_user_id: int) -> bool:
        """Abonne un utilisateur au catalogue d'un autre utilisateur."""
        if subscriber_id == target_user_id:
            raise ValueError("Impossible de s'abonner à son propre catalogue")

        now_str = datetime.now(timezone.utc).isoformat()
        with self.get_connection(user_id=subscriber_id) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM users WHERE id = ?", (target_user_id,))
            if not cursor.fetchone():
                return False

            if self.is_postgres:
                cursor.execute("""
                    INSERT INTO catalog_subscriptions (subscriber_id, target_user_id, created_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT (subscriber_id, target_user_id) DO NOTHING;
                """, (subscriber_id, target_user_id, now_str))
            else:
                cursor.execute("""
                    INSERT OR IGNORE INTO catalog_subscriptions (subscriber_id, target_user_id, created_at)
                    VALUES (?, ?, ?);
                """, (subscriber_id, target_user_id, now_str))
            conn.commit()
            return True

    def remove_catalog_subscription(self, subscriber_id: int, target_user_id: int) -> bool:
        """Désabonne un utilisateur du catalogue d'un ami."""
        with self.get_connection(user_id=subscriber_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                DELETE FROM catalog_subscriptions
                WHERE subscriber_id = ? AND target_user_id = ?
            """, (subscriber_id, target_user_id))
            affected = cursor.rowcount > 0
            conn.commit()
            return affected

    def get_catalog_subscriptions(self, subscriber_id: int) -> List[Dict[str, Any]]:
        """Liste les catalogues d'amis auxquels l'utilisateur est abonné avec les infos de l'ami."""
        sql = """
            SELECT cs.subscriber_id, cs.target_user_id, cs.created_at,
                   u.name AS target_user_name, u.email AS target_user_email
            FROM catalog_subscriptions cs
            JOIN users u ON u.id = cs.target_user_id
            WHERE cs.subscriber_id = ?
            ORDER BY u.name ASC
        """
        with self.get_connection(user_id=subscriber_id) as conn:
            cursor = conn.cursor()
            cursor.execute(sql, (subscriber_id,))
            rows = cursor.fetchall()
            return [dict(r) for r in rows]

    def is_subscribed_to_catalog(self, subscriber_id: int, target_user_id: int) -> bool:
        """Vérifie si subscriber_id est abonné au catalogue de target_user_id."""
        with self.get_connection(user_id=subscriber_id) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 1 FROM catalog_subscriptions
                WHERE subscriber_id = ? AND target_user_id = ?
            """, (subscriber_id, target_user_id))
            return cursor.fetchone() is not None

    def _seed_public_food_items(self):
        """Seede le socle d'aliments publics communs de base (CIQUAL / OpenFoodFacts)."""
        now_str = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) AS cnt FROM food_items WHERE is_public = ?", (self._pg_bool_true(),))
            row = cursor.fetchone()
            cnt = row["cnt"] if isinstance(row, dict) else row[0]
            if cnt >= len(PUBLIC_BASE_ITEMS):
                return
            for it in PUBLIC_BASE_ITEMS:
                cat = infer_food_category(it["name"], it["item_type"], it.get("category"))
                cursor.execute("SELECT id, category FROM food_items WHERE name = ? AND is_public = ?", (it["name"], self._pg_bool_true()))
                existing = cursor.fetchone()
                if not existing:
                    is_pub_val = True if self.is_postgres else 1
                    cursor.execute("""
                        INSERT INTO food_items (
                            user_id, name, item_type, category, default_unit, default_quantity,
                            calories_per_unit, protein_per_unit_g, carbs_per_unit_g,
                            fat_per_unit_g, fiber_per_unit_g, photo_url, recipe_items_json,
                            is_public, created_at, updated_at
                        )
                        VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)
                    """, (
                        it["name"], it["item_type"], cat, it["default_unit"], it["default_quantity"],
                        it["calories_per_unit"], it["protein_per_unit_g"], it["carbs_per_unit_g"],
                        it["fat_per_unit_g"], it["fiber_per_unit_g"], is_pub_val, now_str, now_str
                    ))
                elif not existing.get("category"):
                    cursor.execute(
                        "UPDATE food_items SET category = ? WHERE id = ?",
                        (cat, existing["id"])
                    )
            conn.commit()

    def _seed_nutrition_benefits(self):
        """Seede le référentiel des bienfaits nutritionnels depuis le catalogue expert."""
        from src.nutrition_rules import EXPERT_BENEFITS_CATALOG

        now_str = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) AS cnt FROM nutrition_benefits")
            row = cursor.fetchone()
            cnt = row["cnt"] if isinstance(row, dict) else row[0]
            if cnt >= len(EXPERT_BENEFITS_CATALOG):
                return
            for b in EXPERT_BENEFITS_CATALOG:
                rule_cfg = json.dumps(b.get("rule_config") or {})
                if self.is_postgres:
                    cursor.execute("""
                        INSERT INTO nutrition_benefits (id, category, category_id, title, description, icon, rule_config, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT (id) DO UPDATE SET
                            category = EXCLUDED.category,
                            category_id = EXCLUDED.category_id,
                            title = EXCLUDED.title,
                            description = EXCLUDED.description,
                            icon = EXCLUDED.icon,
                            rule_config = EXCLUDED.rule_config;
                    """, (
                        b["id"], b["category"], b["category_id"], b["title"],
                        b["description"], b["icon"], rule_cfg, now_str
                    ))
                else:
                    cursor.execute("""
                        INSERT INTO nutrition_benefits (id, category, category_id, title, description, icon, rule_config, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT (id) DO UPDATE SET
                            category = excluded.category,
                            category_id = excluded.category_id,
                            title = excluded.title,
                            description = excluded.description,
                            icon = excluded.icon,
                            rule_config = excluded.rule_config;
                    """, (
                        b["id"], b["category"], b["category_id"], b["title"],
                        b["description"], b["icon"], rule_cfg, now_str
                    ))
            conn.commit()

    def get_all_nutrition_benefits(self) -> List[NutritionBenefitItem]:
        """Retourne la liste de tous les bienfaits disponibles ordonnés par catégorie."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM nutrition_benefits ORDER BY category_id ASC, title ASC")
            rows = cursor.fetchall()

        benefits = []
        for r in rows:
            cfg = None
            if r.get("rule_config"):
                try:
                    cfg = json.loads(r["rule_config"])
                except Exception:
                    cfg = None
            benefits.append(NutritionBenefitItem(
                id=r["id"],
                category=r["category"],
                category_id=int(r["category_id"]),
                title=r["title"],
                description=r["description"],
                icon=r["icon"],
                rule_config=cfg
            ))
        return benefits

    def get_food_item_benefits(self, food_item_id: int) -> List[AssociatedBenefit]:
        """Récupère les bienfaits associés à un aliment/plat du catalogue."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT nb.id, nb.category, nb.category_id, nb.title, nb.description, nb.icon,
                       fib.source, fib.explanation
                FROM food_item_benefits fib
                JOIN nutrition_benefits nb ON fib.benefit_id = nb.id
                WHERE fib.food_item_id = ?
                ORDER BY nb.category_id ASC, nb.title ASC
            """, (food_item_id,))
            rows = cursor.fetchall()

        results = []
        for r in rows:
            results.append(AssociatedBenefit(
                benefit_id=r["id"],
                category=r["category"],
                category_id=int(r["category_id"]),
                title=r["title"],
                description=r["description"],
                icon=r["icon"],
                source=r["source"],
                explanation=r.get("explanation")
            ))
        return results

    def set_food_item_benefits(
        self,
        food_item_id: int,
        benefits_data: List[Dict[str, Any]]
    ) -> List[AssociatedBenefit]:
        """Associe ou remplace l'ensemble des bienfaits d'un aliment/plat."""
        now_str = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM food_item_benefits WHERE food_item_id = ?", (food_item_id,))

            for b in benefits_data:
                benefit_id = b.get("benefit_id") or b.get("id")
                if not benefit_id:
                    continue
                source = b.get("source", "manual")
                explanation = b.get("explanation", "")
                cursor.execute("""
                    INSERT INTO food_item_benefits (food_item_id, benefit_id, source, explanation, created_at)
                    VALUES (?, ?, ?, ?, ?)
                """, (food_item_id, benefit_id, source, explanation, now_str))
            conn.commit()

        return self.get_food_item_benefits(food_item_id)
