"""Integration tests for /api/strength/... and /api/v1/strength/... endpoints."""

from fastapi.testclient import TestClient

from src.app import app
from src.auth import AuthUser
from src.dependencies import get_current_user, get_db


def _make_client(db, user_id: int = 1, email: str = "u1@example.com"):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: AuthUser(id=user_id, uuid=f"uuid-{user_id}", email=email)
    return TestClient(app)


def test_strength_full_workflow_and_activity_sync(tmp_path):
    from src.db import Database

    db = Database(str(tmp_path / "strength_test.db"))
    try:
        client = _make_client(db, user_id=1)

        # 1. Seed default Full Body routine
        res = client.post("/api/strength/routines/seed-default")
        assert res.status_code == 201
        routine = res.json()
        assert routine["name"] == "Séance Full Body"
        assert len(routine["items"]) > 0

        # 2. Also accessible under /api/v1/strength/routines
        res_v1 = client.get("/api/v1/strength/routines")
        assert res_v1.status_code == 200
        assert len(res_v1.json()) == 1

        # 3. Start session from routine
        start_res = client.post("/api/strength/sessions/start", json={"routine_id": routine["id"]})
        assert start_res.status_code == 201
        session = start_res.json()
        assert session["status"] == "in_progress"
        assert len(session["sets"]) > 0

        # 4. Patch first set
        first_set = session["sets"][0]
        patch_res = client.patch(
            f"/api/strength/sessions/{session['id']}/sets/{first_set['id']}",
            json={"actual_weight_kg": 40.0, "actual_reps": 12, "completed": True},
        )
        assert patch_res.status_code == 200

        # 5. Finish session with log_activity=True
        finish_res = client.post(
            f"/api/strength/sessions/{session['id']}/finish",
            json={"duration_minutes": 45, "log_activity": True, "sync_routine_weights": True},
        )
        assert finish_res.status_code == 200
        finished = finish_res.json()
        assert finished["status"] == "completed"
        assert finished["total_tonnage_kg"] > 0
        assert finished["estimated_kcal"] > 0

        # Verify activity was logged
        acts = db.get_activities(limit=10, user_id=1)
        assert len(acts) == 1
        assert acts[0].workout_type.startswith("Musculation - ")
        assert acts[0].workout_minutes == 45

        # 6. Start a second session -> N-1 prefill & progression suggestion
        start2 = client.post("/api/strength/sessions/start", json={"routine_id": routine["id"]})
        assert start2.status_code == 201
        s2 = start2.json()
        ex_id = str(first_set["exercise_id"])
        assert ex_id in s2["progression_suggestion"]
        assert s2["progression_suggestion"][ex_id] is not None
    finally:
        app.dependency_overrides.clear()


def test_strength_multi_user_isolation_and_xss(tmp_path):
    from src.db import Database

    db = Database(str(tmp_path / "strength_iso.db"))
    try:
        c1 = _make_client(db, user_id=10, email="u10@example.com")
        ex_res = c1.post(
            "/api/strength/exercises",
            json={
                "name": "<script>alert(1)</script>Curl",
                "primary_muscle": "biceps",
                "equipment": "dumbbell",
                "load_mode": "per_hand_kg",
                "metric_type": "reps",
            },
        )
        assert ex_res.status_code == 201
        ex = ex_res.json()
        assert "<script>" not in ex["name"]

        # Switch to user 20
        c2 = _make_client(db, user_id=20, email="u20@example.com")
        del_res = c2.delete(f"/api/strength/exercises/{ex['id']}")
        assert del_res.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_strength_list_and_progress_endpoints(tmp_path):
    from src.app import app
    from src.db import Database

    db = Database(str(tmp_path / "strength_list.db"))
    try:
        client = _make_client(db, user_id=1, email="list@example.com")
        # GET /api/strength/exercises with filters
        ex_list = client.get("/api/strength/exercises?q=planche&muscle=abdos&equipment=bodyweight")
        assert ex_list.status_code == 200
        assert isinstance(ex_list.json(), list)

        # GET /api/strength/sessions?status=in_progress
        sess_list = client.get("/api/strength/sessions?status=in_progress")
        assert sess_list.status_code == 200
        assert isinstance(sess_list.json(), list)

        # GET /api/strength/stats/muscles
        muscles = client.get("/api/strength/stats/muscles?days=7")
        assert muscles.status_code == 200
        assert "muscles" in muscles.json()

        # GET /api/strength/routines includes items
        r_res = client.post("/api/strength/routines", json={"name": "Push Day", "description": "Test"})
        assert r_res.status_code == 201
        r_id = r_res.json()["id"]
        ex_id = client.post(
            "/api/strength/exercises",
            json={"name": "Développé couché", "primary_muscle": "pectoraux", "equipment": "barbell", "load_mode": "total_kg", "metric_type": "reps"},
        ).json()["id"]
        put_items = client.put(
            f"/api/strength/routines/{r_id}/items",
            json={"items": [{"exercise_id": ex_id, "order_index": 0, "target_sets": 3, "rest_sec": 60}]},
        )
        assert put_items.status_code == 200
        routines = client.get("/api/strength/routines").json()
        assert len(routines) >= 1
        assert "items" in routines[0]
        assert len(routines[0]["items"]) == 1
    finally:
        app.dependency_overrides.clear()


def test_strength_e2e_muscles_scoping_fk_and_atomic_replace(tmp_path):
    from src.app import app
    from src.db import Database

    db = Database(str(tmp_path / "strength_e2e.db"))
    try:
        client = _make_client(db, user_id=1, email="e2e@example.com")

        # 1. Create custom exercise (per_hand_kg + primary & secondary muscles)
        ex_res = client.post(
            "/api/strength/exercises",
            json={
                "name": "Curl Haltères",
                "primary_muscle": "Biceps",
                "secondary_muscles": ["Avant-bras"],
                "equipment": "dumbbells",
                "load_mode": "per_hand_kg",
                "metric_type": "reps",
                "default_sets": 2,
                "default_reps_min": 10,
                "default_reps_max": 12,
                "default_weight_kg": 10.0,
                "default_rest_sec": 75,
                "notes": "Coudes fixes",
            },
        )
        assert ex_res.status_code == 201
        ex = ex_res.json()
        ex_id = ex["id"]
        assert ex["cues"] == "Coudes fixes"

        # 2. Routine + atomic replace items + FK 409 on delete
        r_id = client.post("/api/strength/routines", json={"name": "Bras"}).json()["id"]
        put_ok = client.put(
            f"/api/strength/routines/{r_id}/items",
            json={
                "items": [
                    {
                        "exercise_id": ex_id,
                        "order_index": 1,
                        "target_sets": 2,
                        "target_reps_min": 10,
                        "target_reps_max": 12,
                        "target_weight_kg": 10.0,
                        "rest_sec": 75,
                    }
                ]
            },
        )
        assert put_ok.status_code == 200
        assert len(put_ok.json()["items"]) == 1

        # Atomic rollback check: invalid exercise_id -> 404 and existing items preserved
        put_bad = client.put(
            f"/api/strength/routines/{r_id}/items",
            json={"items": [{"exercise_id": 999999, "order_index": 1, "target_sets": 3, "rest_sec": 60}]},
        )
        assert put_bad.status_code == 404
        routines_after = client.get("/api/strength/routines").json()
        assert len(routines_after[0]["items"]) == 1

        # FK RESTRICT -> 409 Conflict
        del_fk = client.delete(f"/api/strength/exercises/{ex_id}")
        assert del_fk.status_code == 409

        # 3. Start session -> rest_sec populated via routine_item_id JOIN
        s_res = client.post("/api/strength/sessions/start", json={"routine_id": r_id})
        assert s_res.status_code == 201
        sess = s_res.json()
        assert len(sess["sets"]) == 2
        assert sess["sets"][0]["rest_sec"] == 75
        set_id = sess["sets"][0]["id"]

        # 4. Cross-session set scoping -> 404
        s2_id = client.post("/api/strength/sessions/start", json={"title": "Autre séance"}).json()["id"]
        cross_patch = client.patch(f"/api/strength/sessions/{s2_id}/sets/{set_id}", json={"completed": True})
        assert cross_patch.status_code == 404
        cross_del = client.delete(f"/api/strength/sessions/{s2_id}/sets/{set_id}")
        assert cross_del.status_code == 404

        # 5. Complete set & finish session -> tonnage x2 (per_hand_kg: 10*2*10 = 200 kg), finished_at, linked_activity_id
        p_res = client.patch(
            f"/api/strength/sessions/{sess['id']}/sets/{set_id}",
            json={"actual_weight_kg": 10.0, "actual_reps": 10, "completed": True},
        )
        assert p_res.status_code == 200
        f_res = client.post(
            f"/api/strength/sessions/{sess['id']}/finish",
            json={"duration_minutes": 30, "estimated_kcal": 180, "log_activity": True},
        )
        assert f_res.status_code == 200
        finished = f_res.json()
        assert finished["finished_at"] is not None
        assert finished["linked_activity_id"] is not None
        assert finished["total_tonnage_kg"] == 200.0

        # 6. Progress & Muscle stats non-empty
        prog = client.get(f"/api/strength/exercises/{ex_id}/progress?days=30")
        assert prog.status_code == 200
        assert len(prog.json()["history"]) == 1

        m_stats = client.get("/api/strength/stats/muscles?days=7")
        assert m_stats.status_code == 200
        muscles_by_name = {m["muscle"]: m for m in m_stats.json()["muscles"]}
        assert "Biceps" in muscles_by_name
        assert muscles_by_name["Biceps"]["effective_sets"] == 1.0
        assert muscles_by_name["Biceps"]["tonnage_kg"] == 200.0
        assert "Avant-bras" in muscles_by_name
        assert muscles_by_name["Avant-bras"]["effective_sets"] == 0.5
    finally:
        app.dependency_overrides.clear()


def test_strength_create_and_update_exercise_with_muscles_and_defaults(tmp_path):
    import json
    from src.db import Database

    db = Database(str(tmp_path / "test_ex.db"))
    client = _make_client(db, user_id=1)
    try:
        res = client.post(
            "/api/strength/exercises",
            json={
                "name": "Développé couché haltères",
                "muscles": ["Pectoraux", "Triceps", "Épaules"],
                "equipment": "Haltères",
                "metric_type": "reps",
                "load_mode": "per_hand_kg",
                "default_sets": 4,
                "default_reps_min": 8,
                "default_reps_max": 12,
                "default_weight_kg": 22.5,
                "default_rest_sec": 90,
                "notes": "Coudes à 45 degrés",
            },
        )
        assert res.status_code == 201
        created = res.json()
        assert created["name"] == "Développé couché haltères"
        assert json.loads(created["muscle_groups_primary"]) == ["Pectoraux", "Triceps", "Épaules"]
        assert json.loads(created["muscle_groups_secondary"]) == []
        assert created["default_sets"] == 4
        assert created["default_reps_min"] == 8
        assert created["default_reps_max"] == 12
        assert created["default_weight_kg"] == 22.5
        assert created["default_rest_sec"] == 90
        assert created["cues"] == "Coudes à 45 degrés"

        upd = client.put(
            f"/api/strength/exercises/{created['id']}",
            json={
                "muscles": ["Pectoraux", "Grand dorsal"],
                "default_sets": 5,
                "default_rest_sec": 120,
            },
        )
        assert upd.status_code == 200
        updated = upd.json()
        assert json.loads(updated["muscle_groups_primary"]) == ["Pectoraux", "Grand dorsal"]
        assert json.loads(updated["muscle_groups_secondary"]) == []
        assert updated["default_sets"] == 5
        assert updated["default_rest_sec"] == 120
    finally:
        app.dependency_overrides.clear()
