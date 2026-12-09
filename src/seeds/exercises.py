"""Seed initial du catalogue d'exercices publics et de la routine Full Body par défaut."""

import json
from typing import Any, Dict, List


PUBLIC_EXERCISES: List[Dict[str, Any]] = [
    {
        "name": "Squat gobelet",
        "muscle_groups_primary": ["Quadriceps", "Fessiers"],
        "muscle_groups_secondary": [],
        "equipment": "Haltère",
        "metric_type": "reps",
        "load_mode": "total_kg",
        "default_sets": 3,
        "default_reps_min": 12,
        "default_reps_max": 15,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 12.0,
        "default_rest_sec": 90,
        "cues": "Descente lente 3s, dos droit",
    },
    {
        "name": "Développé couché au sol",
        "muscle_groups_primary": ["Pectoraux"],
        "muscle_groups_secondary": ["Triceps"],
        "equipment": "Haltères",
        "metric_type": "reps",
        "load_mode": "per_hand_kg",
        "default_sets": 3,
        "default_reps_min": 10,
        "default_reps_max": 12,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 10.0,
        "default_rest_sec": 90,
        "cues": "Coudes à 45°",
    },
    {
        "name": "Rowing bûcheron",
        "muscle_groups_primary": ["Grand dorsal", "Rhomboïdes"],
        "muscle_groups_secondary": ["Biceps"],
        "equipment": "Haltère",
        "metric_type": "reps_per_side",
        "load_mode": "total_kg",
        "default_sets": 3,
        "default_reps_min": 10,
        "default_reps_max": 12,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 12.0,
        "default_rest_sec": 60,
        "cues": "Tirer le coude vers la hanche",
    },
    {
        "name": "Soulevé de terre jambes tendues",
        "muscle_groups_primary": ["Ischio-jambiers", "Fessiers"],
        "muscle_groups_secondary": [],
        "equipment": "Haltères",
        "metric_type": "reps",
        "load_mode": "per_hand_kg",
        "default_sets": 3,
        "default_reps_min": 12,
        "default_reps_max": 12,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 8.0,
        "default_rest_sec": 90,
        "cues": "Dos neutre, charnière hanches",
    },
    {
        "name": "Développé militaire assis",
        "muscle_groups_primary": ["Épaules"],
        "muscle_groups_secondary": ["Triceps"],
        "equipment": "Haltères",
        "metric_type": "reps",
        "load_mode": "per_hand_kg",
        "default_sets": 3,
        "default_reps_min": 10,
        "default_reps_max": 12,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 6.0,
        "default_rest_sec": 75,
        "cues": "Abdos gainés, sans cambrer",
    },
    {
        "name": "Curl biceps",
        "muscle_groups_primary": ["Biceps"],
        "muscle_groups_secondary": [],
        "equipment": "Haltères",
        "metric_type": "reps",
        "load_mode": "per_hand_kg",
        "default_sets": 3,
        "default_reps_min": 10,
        "default_reps_max": 12,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 6.0,
        "default_rest_sec": 60,
        "cues": "Coudes fixes",
    },
    {
        "name": "Planche au sol",
        "muscle_groups_primary": ["Abdos", "Gainage"],
        "muscle_groups_secondary": ["Épaules"],
        "equipment": "Poids du corps",
        "metric_type": "duration_sec",
        "load_mode": "bodyweight",
        "default_sets": 3,
        "default_reps_min": None,
        "default_reps_max": None,
        "default_duration_sec_min": 30,
        "default_duration_sec_max": 45,
        "default_weight_kg": None,
        "default_rest_sec": 60,
        "cues": "Corps aligné, bassin neutre",
    },
    # ~15 exercices classiques supplémentaires
    {
        "name": "Développé couché barre",
        "muscle_groups_primary": ["Pectoraux"],
        "muscle_groups_secondary": ["Triceps", "Épaules"],
        "equipment": "Barre",
        "metric_type": "reps",
        "load_mode": "total_kg",
        "default_sets": 4,
        "default_reps_min": 8,
        "default_reps_max": 10,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 40.0,
        "default_rest_sec": 120,
        "cues": "Omoplates serrées, pieds ancrés",
    },
    {
        "name": "Tractions pronation",
        "muscle_groups_primary": ["Grand dorsal"],
        "muscle_groups_secondary": ["Biceps", "Rhomboïdes"],
        "equipment": "Barre de traction",
        "metric_type": "reps",
        "load_mode": "bodyweight",
        "default_sets": 3,
        "default_reps_min": 6,
        "default_reps_max": 10,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": None,
        "default_rest_sec": 90,
        "cues": "Poitrine vers la barre, contrôle en descente",
    },
    {
        "name": "Fentes bulgares",
        "muscle_groups_primary": ["Quadriceps", "Fessiers"],
        "muscle_groups_secondary": ["Ischio-jambiers"],
        "equipment": "Haltères",
        "metric_type": "reps_per_side",
        "load_mode": "per_hand_kg",
        "default_sets": 3,
        "default_reps_min": 8,
        "default_reps_max": 12,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 8.0,
        "default_rest_sec": 75,
        "cues": "Buste légèrement incliné, genou aligné",
    },
    {
        "name": "Pompes classiques",
        "muscle_groups_primary": ["Pectoraux"],
        "muscle_groups_secondary": ["Triceps", "Épaules"],
        "equipment": "Poids du corps",
        "metric_type": "reps",
        "load_mode": "bodyweight",
        "default_sets": 3,
        "default_reps_min": 12,
        "default_reps_max": 20,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": None,
        "default_rest_sec": 60,
        "cues": "Gainage strict, coudes à 45°",
    },
    {
        "name": "Hip thrust barre",
        "muscle_groups_primary": ["Fessiers"],
        "muscle_groups_secondary": ["Ischio-jambiers"],
        "equipment": "Barre",
        "metric_type": "reps",
        "load_mode": "total_kg",
        "default_sets": 3,
        "default_reps_min": 10,
        "default_reps_max": 12,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 40.0,
        "default_rest_sec": 90,
        "cues": "Pause 1s en haut, menton rentré",
    },
    {
        "name": "Élévations latérales",
        "muscle_groups_primary": ["Épaules"],
        "muscle_groups_secondary": [],
        "equipment": "Haltères",
        "metric_type": "reps",
        "load_mode": "per_hand_kg",
        "default_sets": 3,
        "default_reps_min": 12,
        "default_reps_max": 15,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 4.0,
        "default_rest_sec": 60,
        "cues": "Coudes souples, monter à hauteur d'épaules",
    },
    {
        "name": "Squat barre",
        "muscle_groups_primary": ["Quadriceps", "Fessiers"],
        "muscle_groups_secondary": ["Lombaires"],
        "equipment": "Barre",
        "metric_type": "reps",
        "load_mode": "total_kg",
        "default_sets": 4,
        "default_reps_min": 6,
        "default_reps_max": 10,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 50.0,
        "default_rest_sec": 120,
        "cues": "Pousser les genoux vers l'extérieur",
    },
    {
        "name": "Soulevé de terre classique",
        "muscle_groups_primary": ["Ischio-jambiers", "Fessiers", "Lombaires"],
        "muscle_groups_secondary": ["Trapèzes"],
        "equipment": "Barre",
        "metric_type": "reps",
        "load_mode": "total_kg",
        "default_sets": 3,
        "default_reps_min": 5,
        "default_reps_max": 8,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 60.0,
        "default_rest_sec": 150,
        "cues": "Barre collée aux tibias, dos plat",
    },
    {
        "name": "Rowing barre",
        "muscle_groups_primary": ["Grand dorsal", "Rhomboïdes"],
        "muscle_groups_secondary": ["Biceps"],
        "equipment": "Barre",
        "metric_type": "reps",
        "load_mode": "total_kg",
        "default_sets": 3,
        "default_reps_min": 8,
        "default_reps_max": 12,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 35.0,
        "default_rest_sec": 90,
        "cues": "Buste à 45°, tirer vers le nombril",
    },
    {
        "name": "Dips aux barres parallèles",
        "muscle_groups_primary": ["Pectoraux", "Triceps"],
        "muscle_groups_secondary": ["Épaules"],
        "equipment": "Barres parallèles",
        "metric_type": "reps",
        "load_mode": "bodyweight",
        "default_sets": 3,
        "default_reps_min": 8,
        "default_reps_max": 12,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": None,
        "default_rest_sec": 90,
        "cues": "Épaules basses, amplitude contrôlée",
    },
    {
        "name": "Extension triceps poulie",
        "muscle_groups_primary": ["Triceps"],
        "muscle_groups_secondary": [],
        "equipment": "Poulie",
        "metric_type": "reps",
        "load_mode": "total_kg",
        "default_sets": 3,
        "default_reps_min": 12,
        "default_reps_max": 15,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 15.0,
        "default_rest_sec": 60,
        "cues": "Coudes collés au corps",
    },
    {
        "name": "Crunch au sol",
        "muscle_groups_primary": ["Abdos"],
        "muscle_groups_secondary": [],
        "equipment": "Poids du corps",
        "metric_type": "reps",
        "load_mode": "bodyweight",
        "default_sets": 3,
        "default_reps_min": 15,
        "default_reps_max": 20,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": None,
        "default_rest_sec": 45,
        "cues": "Expirer en montant, sans tirer la nuque",
    },
    {
        "name": "Leg curl allongé",
        "muscle_groups_primary": ["Ischio-jambiers"],
        "muscle_groups_secondary": [],
        "equipment": "Machine",
        "metric_type": "reps",
        "load_mode": "total_kg",
        "default_sets": 3,
        "default_reps_min": 10,
        "default_reps_max": 15,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 25.0,
        "default_rest_sec": 60,
        "cues": "Bassin plaqué sur le banc",
    },
    {
        "name": "Mollets debout",
        "muscle_groups_primary": ["Mollets"],
        "muscle_groups_secondary": [],
        "equipment": "Poids du corps",
        "metric_type": "reps",
        "load_mode": "bodyweight",
        "default_sets": 3,
        "default_reps_min": 15,
        "default_reps_max": 20,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": None,
        "default_rest_sec": 45,
        "cues": "Amplitude complète, pause en haut",
    },
    {
        "name": "Face pull poulie",
        "muscle_groups_primary": ["Épaules", "Rhomboïdes"],
        "muscle_groups_secondary": ["Trapèzes"],
        "equipment": "Poulie",
        "metric_type": "reps",
        "load_mode": "total_kg",
        "default_sets": 3,
        "default_reps_min": 12,
        "default_reps_max": 15,
        "default_duration_sec_min": None,
        "default_duration_sec_max": None,
        "default_weight_kg": 12.0,
        "default_rest_sec": 60,
        "cues": "Tirer vers le front, rotation externe",
    },
]


def seed_public_exercises(db: Any) -> Dict[str, int]:
    """Insère de manière idempotente les exercices publics dans exercise_catalog.

    Retourne un dictionnaire {nom_exercice: id}.
    """
    bool_true = db._pg_bool_true()
    with db.get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            f"SELECT id, name FROM exercise_catalog WHERE is_public = {bool_true}"
        )
        rows = cur.fetchall()
        existing: Dict[str, int] = {}
        for row in rows:
            if isinstance(row, dict):
                existing[row["name"]] = row["id"]
            else:
                existing[row[1]] = row[0]

        for ex in PUBLIC_EXERCISES:
            if ex["name"] in existing:
                continue
            sql = (
                "INSERT INTO exercise_catalog ("
                "user_id, name, muscle_groups_primary, muscle_groups_secondary, "
                "equipment, metric_type, load_mode, default_sets, "
                "default_reps_min, default_reps_max, default_duration_sec_min, default_duration_sec_max, "
                "default_weight_kg, default_rest_sec, cues, is_public"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            )
            params = (
                None,
                ex["name"],
                json.dumps(ex["muscle_groups_primary"], ensure_ascii=False),
                json.dumps(ex["muscle_groups_secondary"], ensure_ascii=False),
                ex["equipment"],
                ex["metric_type"],
                ex["load_mode"],
                ex["default_sets"],
                ex["default_reps_min"],
                ex["default_reps_max"],
                ex["default_duration_sec_min"],
                ex["default_duration_sec_max"],
                ex["default_weight_kg"],
                ex["default_rest_sec"],
                ex["cues"],
                True if db.is_postgres else 1,
            )
            if db.is_postgres:
                cur.execute(sql.replace("?", "%s") + " RETURNING id", params)
                new_id = cur.fetchone()["id"]
            else:
                cur.execute(sql, params)
                new_id = cur.lastrowid
            existing[ex["name"]] = new_id

        conn.commit()
    return existing


def seed_default_full_body_routine(db: Any, user_id: int) -> int:
    """Crée de manière idempotente la routine 'Séance Full Body' pour un utilisateur.

    Inclut les 6 blocs (7 exercices dont superset_group=1 pour Curl biceps + Planche au sol).
    Retourne l'ID de la routine.
    """
    exercise_ids = seed_public_exercises(db)

    with db.get_connection(user_id=user_id) as conn:
        cur = conn.cursor()
        q = "SELECT id FROM workout_routines WHERE user_id = ? AND name = ?"
        if db.is_postgres:
            cur.execute(q.replace("?", "%s"), (user_id, "Séance Full Body"))
        else:
            cur.execute(q, (user_id, "Séance Full Body"))
        row = cur.fetchone()
        if row:
            return row["id"] if isinstance(row, dict) else row[0]

        insert_routine = (
            "INSERT INTO workout_routines (user_id, name, description, scheduled_days, is_active) "
            "VALUES (?, ?, ?, ?, ?)"
        )
        routine_params = (
            user_id,
            "Séance Full Body",
            "Routine Full Body équilibrée en 6 blocs avec superset gainage/biceps.",
            json.dumps(["mon", "wed", "fri"]),
            True if db.is_postgres else 1,
        )
        if db.is_postgres:
            cur.execute(insert_routine.replace("?", "%s") + " RETURNING id", routine_params)
            routine_id = cur.fetchone()["id"]
        else:
            cur.execute(insert_routine, routine_params)
            routine_id = cur.lastrowid

        blocks = [
            # (name, order_index, superset_group, sets, reps_min, reps_max, dur_min, dur_max, weight_kg, rest_sec, notes)
            ("Squat gobelet", 0, None, 3, 12, 15, None, None, 12.0, 90, "Descente lente 3s, dos droit"),
            ("Développé couché au sol", 1, None, 3, 10, 12, None, None, 10.0, 90, "Coudes à 45°"),
            ("Rowing bûcheron", 2, None, 3, 10, 12, None, None, 12.0, 60, "Tirer le coude vers la hanche"),
            ("Soulevé de terre jambes tendues", 3, None, 3, 12, 12, None, None, 8.0, 90, "Dos neutre, charnière hanches"),
            ("Développé militaire assis", 4, None, 3, 10, 12, None, None, 6.0, 75, "Abdos gainés, sans cambrer"),
            ("Curl biceps", 5, 1, 3, 10, 12, None, None, 6.0, 0, "Superset 1A : Coudes fixes"),
            ("Planche au sol", 6, 1, 3, None, None, 30, 45, None, 60, "Superset 1B : Corps aligné, bassin neutre"),
        ]

        insert_item = (
            "INSERT INTO workout_routine_items ("
            "routine_id, exercise_id, order_index, superset_group, target_sets, "
            "target_reps_min, target_reps_max, target_duration_sec_min, target_duration_sec_max, "
            "target_weight_kg, rest_sec, notes"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )
        for name, order_idx, ss_group, sets, r_min, r_max, d_min, d_max, w_kg, rest, notes in blocks:
            item_params = (
                routine_id,
                exercise_ids[name],
                order_idx,
                ss_group,
                sets,
                r_min,
                r_max,
                d_min,
                d_max,
                w_kg,
                rest,
                notes,
            )
            if db.is_postgres:
                cur.execute(insert_item.replace("?", "%s"), item_params)
            else:
                cur.execute(insert_item, item_params)

        conn.commit()
    return routine_id
