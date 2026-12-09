"""Repository pour le module Musculation (catalogue, routines, séances, séries)."""

import json
from typing import Any, Dict, List, Optional

from src.repositories.base import BaseRepository
from src.seeds.exercises import seed_default_full_body_routine, seed_public_exercises


class StrengthRepository(BaseRepository):
    """CRUD isolé par user_id pour les tables du planificateur de musculation."""

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self.is_postgres else query

    def _row_to_dict(self, row: Any) -> Optional[Dict[str, Any]]:
        if row is None:
            return None
        if isinstance(row, dict):
            return dict(row)
        return dict(row)

    def _rows_to_dicts(self, rows: List[Any]) -> List[Dict[str, Any]]:
        return [dict(r) if not isinstance(r, dict) else dict(r) for r in rows]

    def _insert_returning_id(self, cur: Any, sql: str, params: tuple) -> int:
        if self.is_postgres:
            cur.execute(self._sql(sql) + " RETURNING id", params)
            row = cur.fetchone()
            return row["id"] if isinstance(row, dict) else row[0]
        cur.execute(sql, params)
        return int(cur.lastrowid)

    # ------------------------------------------------------------------
    # Exercise Catalog
    # ------------------------------------------------------------------

    def list_exercises(
        self,
        user_id: Optional[int] = None,
        search: Optional[str] = None,
        q: Optional[str] = None,
        muscle: Optional[str] = None,
        equipment: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if not getattr(self, "_public_seeded", False):
            try:
                seed_public_exercises(self.db)
                self._public_seeded = True
            except Exception as seed_err:
                print(f"[VitalTrack Strength Warning] Échec seed_public_exercises: {seed_err}")
        bool_true = self._pg_bool_true()
        query_text = q or search
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            if user_id is not None:
                where = f"(is_public = {bool_true} OR user_id = ?)"
                params: List[Any] = [user_id]
            else:
                where = f"is_public = {bool_true}"
                params = []

            if query_text:
                where += " AND LOWER(name) LIKE ?"
                params.append(f"%{query_text.strip().lower()}%")
            if muscle:
                where += " AND (LOWER(COALESCE(muscle_groups_primary, '')) LIKE ? OR LOWER(COALESCE(muscle_groups_secondary, '')) LIKE ?)"
                m_like = f"%{muscle.strip().lower()}%"
                params.extend([m_like, m_like])
            if equipment:
                where += " AND LOWER(COALESCE(equipment, '')) = ?"
                params.append(equipment.strip().lower())

            sql = f"SELECT * FROM exercise_catalog WHERE {where} ORDER BY is_public DESC, name ASC"
            cur.execute(self._sql(sql), tuple(params))
            return self._rows_to_dicts(cur.fetchall())

    def get_exercise(
        self, exercise_id: int, user_id: Optional[int] = None
    ) -> Optional[Dict[str, Any]]:
        bool_true = self._pg_bool_true()
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            if user_id is not None:
                sql = f"SELECT * FROM exercise_catalog WHERE id = ? AND (is_public = {bool_true} OR user_id = ?)"
                cur.execute(self._sql(sql), (exercise_id, user_id))
            else:
                sql = f"SELECT * FROM exercise_catalog WHERE id = ? AND is_public = {bool_true}"
                cur.execute(self._sql(sql), (exercise_id,))
            return self._row_to_dict(cur.fetchone())

    def create_exercise(self, user_id: int, data: Dict[str, Any]) -> int:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            sql = (
                "INSERT INTO exercise_catalog ("
                "user_id, name, muscle_groups_primary, muscle_groups_secondary, "
                "equipment, metric_type, load_mode, default_sets, "
                "default_reps_min, default_reps_max, default_duration_sec_min, default_duration_sec_max, "
                "default_weight_kg, default_rest_sec, cues, is_public"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            )
            primary = data.get("muscle_groups_primary", [])
            secondary = data.get("muscle_groups_secondary", [])
            params = (
                user_id,
                data["name"],
                json.dumps(primary, ensure_ascii=False) if not isinstance(primary, str) else primary,
                json.dumps(secondary, ensure_ascii=False) if not isinstance(secondary, str) else secondary,
                data.get("equipment"),
                data.get("metric_type", "reps"),
                data.get("load_mode", "total_kg"),
                data.get("default_sets", 3),
                data.get("default_reps_min"),
                data.get("default_reps_max"),
                data.get("default_duration_sec_min"),
                data.get("default_duration_sec_max"),
                data.get("default_weight_kg"),
                data.get("default_rest_sec", 60),
                data.get("cues"),
                False if self.is_postgres else 0,
            )
            ex_id = self._insert_returning_id(cur, sql, params)
            conn.commit()
            return ex_id

    def update_exercise(
        self, exercise_id: int, user_id: int, data: Dict[str, Any]
    ) -> bool:
        allowed = {
            "name", "muscle_groups_primary", "muscle_groups_secondary",
            "equipment", "metric_type", "load_mode", "default_sets",
            "default_reps_min", "default_reps_max", "default_duration_sec_min",
            "default_duration_sec_max", "default_weight_kg", "default_rest_sec", "cues",
        }
        fields = []
        params: List[Any] = []
        for k, v in data.items():
            if k not in allowed:
                continue
            if k in ("muscle_groups_primary", "muscle_groups_secondary") and not isinstance(v, str):
                v = json.dumps(v, ensure_ascii=False)
            fields.append(f"{k} = ?")
            params.append(v)

        if not fields:
            return False

        params.extend([exercise_id, user_id])
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            sql = f"UPDATE exercise_catalog SET {', '.join(fields)} WHERE id = ? AND user_id = ?"
            cur.execute(self._sql(sql), tuple(params))
            conn.commit()
            return cur.rowcount > 0

    def delete_exercise(self, exercise_id: int, user_id: int) -> bool:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            cur.execute(
                self._sql("SELECT id FROM exercise_catalog WHERE id = ? AND user_id = ?"),
                (exercise_id, user_id),
            )
            if not cur.fetchone():
                return False
            cur.execute(
                self._sql("SELECT 1 FROM workout_routine_items WHERE exercise_id = ? LIMIT 1"),
                (exercise_id,),
            )
            if cur.fetchone():
                raise ValueError("foreign key: exercise in use in routine")
            cur.execute(
                self._sql("SELECT 1 FROM workout_session_sets WHERE exercise_id = ? LIMIT 1"),
                (exercise_id,),
            )
            if cur.fetchone():
                raise ValueError("foreign key: exercise in use in session")
            cur.execute(
                self._sql("DELETE FROM exercise_catalog WHERE id = ? AND user_id = ?"),
                (exercise_id, user_id),
            )
            conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Workout Routines & Items
    # ------------------------------------------------------------------

    def list_routines(
        self, user_id: int, active_only: bool = False
    ) -> List[Dict[str, Any]]:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            if active_only:
                sql = f"SELECT * FROM workout_routines WHERE user_id = ? AND is_active = {self._pg_bool_true()} ORDER BY id ASC"
            else:
                sql = "SELECT * FROM workout_routines WHERE user_id = ? ORDER BY id ASC"
            cur.execute(self._sql(sql), (user_id,))
            routines = self._rows_to_dicts(cur.fetchall())
            for r in routines:
                cur.execute(
                    self._sql(
                        "SELECT ri.*, ec.name AS exercise_name, ec.load_mode, ec.metric_type, "
                        "ec.muscle_groups_primary, ec.cues "
                        "FROM workout_routine_items ri "
                        "LEFT JOIN exercise_catalog ec ON ri.exercise_id = ec.id "
                        "WHERE ri.routine_id = ? ORDER BY ri.order_index ASC, ri.id ASC"
                    ),
                    (r["id"],),
                )
                r["items"] = self._rows_to_dicts(cur.fetchall())
            return routines

    def get_routine(
        self, routine_id: int, user_id: int
    ) -> Optional[Dict[str, Any]]:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            cur.execute(
                self._sql("SELECT * FROM workout_routines WHERE id = ? AND user_id = ?"),
                (routine_id, user_id),
            )
            routine = self._row_to_dict(cur.fetchone())
            if not routine:
                return None

            cur.execute(
                self._sql(
                    "SELECT * FROM workout_routine_items WHERE routine_id = ? ORDER BY order_index ASC, id ASC"
                ),
                (routine_id,),
            )
            routine["items"] = self._rows_to_dicts(cur.fetchall())
            return routine

    def create_routine(self, user_id: int, data: Dict[str, Any]) -> int:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            scheduled = data.get("scheduled_days", [])
            is_active = data.get("is_active", True)
            sql = (
                "INSERT INTO workout_routines (user_id, name, description, scheduled_days, is_active) "
                "VALUES (?, ?, ?, ?, ?)"
            )
            params = (
                user_id,
                data["name"],
                data.get("description"),
                json.dumps(scheduled, ensure_ascii=False) if not isinstance(scheduled, str) else scheduled,
                bool(is_active) if self.is_postgres else (1 if is_active else 0),
            )
            routine_id = self._insert_returning_id(cur, sql, params)
            conn.commit()
            return routine_id

    def update_routine(
        self, routine_id: int, user_id: int, data: Dict[str, Any]
    ) -> bool:
        allowed = {"name", "description", "scheduled_days", "is_active"}
        fields = []
        params: List[Any] = []
        for k, v in data.items():
            if k not in allowed:
                continue
            if k == "scheduled_days" and not isinstance(v, str):
                v = json.dumps(v, ensure_ascii=False)
            elif k == "is_active":
                v = bool(v) if self.is_postgres else (1 if v else 0)
            fields.append(f"{k} = ?")
            params.append(v)

        if not fields:
            return False

        params.extend([routine_id, user_id])
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            sql = f"UPDATE workout_routines SET {', '.join(fields)} WHERE id = ? AND user_id = ?"
            cur.execute(self._sql(sql), tuple(params))
            conn.commit()
            return cur.rowcount > 0

    def delete_routine(self, routine_id: int, user_id: int) -> bool:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            cur.execute(
                self._sql("DELETE FROM workout_routines WHERE id = ? AND user_id = ?"),
                (routine_id, user_id),
            )
            conn.commit()
            return cur.rowcount > 0

    def _exercise_accessible(self, cur: Any, exercise_id: int, user_id: int) -> bool:
        bool_true = self._pg_bool_true()
        cur.execute(
            self._sql(
                f"SELECT id FROM exercise_catalog WHERE id = ? AND (is_public = {bool_true} OR user_id = ?)"
            ),
            (exercise_id, user_id),
        )
        return cur.fetchone() is not None

    def add_routine_item(
        self, routine_id: int, user_id: int, data: Dict[str, Any]
    ) -> Optional[int]:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            cur.execute(
                self._sql("SELECT id FROM workout_routines WHERE id = ? AND user_id = ?"),
                (routine_id, user_id),
            )
            if not cur.fetchone():
                return None
            if not self._exercise_accessible(cur, data["exercise_id"], user_id):
                raise ValueError("Exercice introuvable ou non accessible")

            sql = (
                "INSERT INTO workout_routine_items ("
                "routine_id, exercise_id, order_index, superset_group, target_sets, "
                "target_reps_min, target_reps_max, target_duration_sec_min, target_duration_sec_max, "
                "target_weight_kg, rest_sec, notes"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            )
            params = (
                routine_id,
                data["exercise_id"],
                data.get("order_index", 0),
                data.get("superset_group"),
                data.get("target_sets", 3),
                data.get("target_reps_min"),
                data.get("target_reps_max"),
                data.get("target_duration_sec_min"),
                data.get("target_duration_sec_max"),
                data.get("target_weight_kg"),
                data.get("rest_sec", 60),
                data.get("notes"),
            )
            item_id = self._insert_returning_id(cur, sql, params)
            conn.commit()
            return item_id

    def replace_routine_items(
        self, routine_id: int, user_id: int, items: List[Dict[str, Any]]
    ) -> bool:
        """Atomically replace all items of a routine owned by user_id."""
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            cur.execute(
                self._sql("SELECT id FROM workout_routines WHERE id = ? AND user_id = ?"),
                (routine_id, user_id),
            )
            if not cur.fetchone():
                return False

            for item in items:
                if not self._exercise_accessible(cur, item["exercise_id"], user_id):
                    raise ValueError("Exercice introuvable ou non accessible")

            cur.execute(
                self._sql("DELETE FROM workout_routine_items WHERE routine_id = ?"),
                (routine_id,),
            )

            sql = (
                "INSERT INTO workout_routine_items ("
                "routine_id, exercise_id, order_index, superset_group, target_sets, "
                "target_reps_min, target_reps_max, target_duration_sec_min, target_duration_sec_max, "
                "target_weight_kg, rest_sec, notes"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            )
            for idx, data in enumerate(items, start=1):
                params = (
                    routine_id,
                    data["exercise_id"],
                    data.get("order_index", idx),
                    data.get("superset_group"),
                    data.get("target_sets", 3),
                    data.get("target_reps_min"),
                    data.get("target_reps_max"),
                    data.get("target_duration_sec_min"),
                    data.get("target_duration_sec_max"),
                    data.get("target_weight_kg"),
                    data.get("rest_sec", 60),
                    data.get("notes"),
                )
                cur.execute(self._sql(sql), params)

            conn.commit()
            return True

    def update_routine_item(
        self, item_id: int, user_id: int, data: Dict[str, Any]
    ) -> bool:
        allowed = {
            "order_index", "superset_group", "target_sets",
            "target_reps_min", "target_reps_max", "target_duration_sec_min",
            "target_duration_sec_max", "target_weight_kg", "rest_sec", "notes",
        }
        fields = [f"{k} = ?" for k in data if k in allowed]
        params: List[Any] = [data[k] for k in data if k in allowed]
        if not fields:
            return False

        params.extend([item_id, user_id])
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            sql = (
                f"UPDATE workout_routine_items SET {', '.join(fields)} "
                "WHERE id = ? AND routine_id IN (SELECT id FROM workout_routines WHERE user_id = ?)"
            )
            cur.execute(self._sql(sql), tuple(params))
            conn.commit()
            return cur.rowcount > 0

    def delete_routine_item(self, item_id: int, user_id: int) -> bool:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            sql = (
                "DELETE FROM workout_routine_items "
                "WHERE id = ? AND routine_id IN (SELECT id FROM workout_routines WHERE user_id = ?)"
            )
            cur.execute(self._sql(sql), (item_id, user_id))
            conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Workout Sessions & Sets
    # ------------------------------------------------------------------

    def list_sessions(
        self,
        user_id: int,
        status: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            where = "user_id = ?"
            params: List[Any] = [user_id]
            if status:
                where += " AND status = ?"
                params.append(status)
            sql = (
                f"SELECT * FROM workout_sessions WHERE {where} "
                "ORDER BY started_at DESC, id DESC LIMIT ? OFFSET ?"
            )
            params.extend([limit, offset])
            cur.execute(self._sql(sql), tuple(params))
            return self._rows_to_dicts(cur.fetchall())

    def get_session(
        self, session_id: int, user_id: int
    ) -> Optional[Dict[str, Any]]:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            cur.execute(
                self._sql("SELECT * FROM workout_sessions WHERE id = ? AND user_id = ?"),
                (session_id, user_id),
            )
            session = self._row_to_dict(cur.fetchone())
            if not session:
                return None

            cur.execute(
                self._sql(
                    "SELECT s.*, e.name AS exercise_name, e.load_mode, e.metric_type, "
                    "e.cues, e.muscle_groups_primary, e.muscle_groups_secondary, "
                    "COALESCE(ri.rest_sec, e.default_rest_sec, 60) AS rest_sec "
                    "FROM workout_session_sets s "
                    "LEFT JOIN exercise_catalog e ON s.exercise_id = e.id "
                    "LEFT JOIN workout_routine_items ri ON s.routine_item_id = ri.id "
                    "WHERE s.session_id = ? ORDER BY s.id ASC"
                ),
                (session_id,),
            )
            session["sets"] = self._rows_to_dicts(cur.fetchall())
            return session

    def create_session(self, user_id: int, data: Dict[str, Any]) -> int:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            sql = (
                "INSERT INTO workout_sessions ("
                "user_id, routine_id, title, started_at, status, notes"
                ") VALUES (?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP), ?, ?)"
            )
            params = (
                user_id,
                data.get("routine_id"),
                data["title"],
                data.get("started_at"),
                data.get("status", "in_progress"),
                data.get("notes"),
            )
            session_id = self._insert_returning_id(cur, sql, params)
            conn.commit()
            return session_id

    def update_session(
        self, session_id: int, user_id: int, data: Dict[str, Any]
    ) -> bool:
        allowed = {
            "title", "finished_at", "status", "duration_minutes",
            "estimated_kcal", "total_tonnage_kg", "notes", "linked_activity_id",
        }
        fields = [f"{k} = ?" for k in data if k in allowed]
        params: List[Any] = [data[k] for k in data if k in allowed]
        if not fields:
            return False

        params.extend([session_id, user_id])
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            sql = f"UPDATE workout_sessions SET {', '.join(fields)} WHERE id = ? AND user_id = ?"
            cur.execute(self._sql(sql), tuple(params))
            conn.commit()
            return cur.rowcount > 0

    def delete_session(self, session_id: int, user_id: int) -> bool:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            cur.execute(
                self._sql("DELETE FROM workout_sessions WHERE id = ? AND user_id = ?"),
                (session_id, user_id),
            )
            conn.commit()
            return cur.rowcount > 0

    def add_session_set(
        self, session_id: int, user_id: int, data: Dict[str, Any]
    ) -> Optional[int]:
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            cur.execute(
                self._sql("SELECT id FROM workout_sessions WHERE id = ? AND user_id = ?"),
                (session_id, user_id),
            )
            if not cur.fetchone():
                return None
            if not self._exercise_accessible(cur, data["exercise_id"], user_id):
                raise ValueError("Exercice introuvable ou non accessible")

            completed = data.get("completed", False)
            sql = (
                "INSERT INTO workout_session_sets ("
                "session_id, exercise_id, routine_item_id, set_number, superset_group, "
                "planned_reps_min, planned_reps_max, planned_duration_sec, planned_weight_kg, "
                "actual_reps, actual_duration_sec, actual_weight_kg, rpe, completed, notes, logged_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            )
            params = (
                session_id,
                data["exercise_id"],
                data.get("routine_item_id"),
                data["set_number"],
                data.get("superset_group"),
                data.get("planned_reps_min"),
                data.get("planned_reps_max"),
                data.get("planned_duration_sec"),
                data.get("planned_weight_kg"),
                data.get("actual_reps"),
                data.get("actual_duration_sec"),
                data.get("actual_weight_kg"),
                data.get("rpe"),
                bool(completed) if self.is_postgres else (1 if completed else 0),
                data.get("notes"),
                data.get("logged_at"),
            )
            set_id = self._insert_returning_id(cur, sql, params)
            conn.commit()
            return set_id

    def update_session_set(
        self,
        set_id: int,
        user_id: int,
        data: Dict[str, Any],
        session_id: Optional[int] = None,
    ) -> bool:
        allowed = {
            "actual_reps", "actual_duration_sec", "actual_weight_kg",
            "rpe", "completed", "notes", "logged_at",
        }
        fields = []
        params: List[Any] = []
        for k, v in data.items():
            if k not in allowed:
                continue
            if k == "completed":
                v = bool(v) if self.is_postgres else (1 if v else 0)
            fields.append(f"{k} = ?")
            params.append(v)

        if not fields:
            return False

        params.extend([set_id, user_id])
        where_extra = ""
        if session_id is not None:
            where_extra = " AND session_id = ?"
            params.append(session_id)
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            sql = (
                f"UPDATE workout_session_sets SET {', '.join(fields)} "
                f"WHERE id = ? AND session_id IN (SELECT id FROM workout_sessions WHERE user_id = ?){where_extra}"
            )
            cur.execute(self._sql(sql), tuple(params))
            conn.commit()
            return cur.rowcount > 0

    def delete_session_set(
        self, set_id: int, user_id: int, session_id: Optional[int] = None
    ) -> bool:
        params: List[Any] = [set_id, user_id]
        where_extra = ""
        if session_id is not None:
            where_extra = " AND session_id = ?"
            params.append(session_id)
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            sql = (
                "DELETE FROM workout_session_sets "
                f"WHERE id = ? AND session_id IN (SELECT id FROM workout_sessions WHERE user_id = ?){where_extra}"
            )
            cur.execute(self._sql(sql), tuple(params))
            conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Historique N-1 (dernière séance completed par exercise_id)
    # ------------------------------------------------------------------

    def get_last_completed_sets_for_exercise(
        self, user_id: int, exercise_id: int
    ) -> List[Dict[str, Any]]:
        """Retourne les séries de la dernière séance completed contenant exercise_id pour user_id."""
        with self.get_connection(user_id=user_id) as conn:
            cur = conn.cursor()
            sql_session = (
                "SELECT s.id FROM workout_sessions s "
                "JOIN workout_session_sets ss ON ss.session_id = s.id "
                "WHERE s.user_id = ? AND s.status = 'completed' AND ss.exercise_id = ? "
                "ORDER BY s.started_at DESC, s.id DESC LIMIT 1"
            )
            cur.execute(self._sql(sql_session), (user_id, exercise_id))
            row = cur.fetchone()
            if not row:
                return []

            last_session_id = row["id"] if isinstance(row, dict) else row[0]
            sql_sets = (
                "SELECT * FROM workout_session_sets "
                "WHERE session_id = ? AND exercise_id = ? "
                "ORDER BY set_number ASC, id ASC"
            )
            cur.execute(self._sql(sql_sets), (last_session_id, exercise_id))
            return self._rows_to_dicts(cur.fetchall())
