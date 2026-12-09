"""Router FastAPI pour le module Musculation (catalogue, routines, séances live, progression & synchro Activité)."""

import datetime as dt_module
import html
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from src.auth import AuthUser
from src.db import Database
from src.dependencies import get_current_user, get_db, invalidate_dashboard_cache
from src.domain.nutrition import calculate_bmr_mifflin_st_jeor
from src.domain.strength import (
    aggregate_muscle_volume,
    compute_estimated_1rm,
    compute_progressive_overload_suggestion,
    compute_session_tonnage,
    compute_set_tonnage,
    estimate_strength_kcal,
)
from src.models import ActivityEntry
from src.seeds.exercises import seed_default_full_body_routine

router = APIRouter(tags=["strength"])


def _sanitize(val: Optional[str]) -> Optional[str]:
    if val is None:
        return None
    return html.escape(val.strip(), quote=True)


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------


class ExerciseCreateInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    muscles: Optional[List[str]] = None
    primary_muscle: Optional[str] = Field(None, min_length=1, max_length=200)
    secondary_muscles: List[str] = Field(default_factory=list)
    equipment: str = Field("bodyweight", min_length=1, max_length=60)
    load_mode: str = Field("total_kg", pattern="^(total_kg|per_hand_kg|bodyweight)$")
    metric_type: str = Field("reps", pattern="^(reps|reps_per_side|duration_sec)$")
    default_sets: int = Field(3, ge=1, le=30)
    default_reps_min: Optional[int] = Field(None, ge=1, le=500)
    default_reps_max: Optional[int] = Field(None, ge=1, le=500)
    default_duration_sec_min: Optional[int] = Field(None, ge=1, le=7200)
    default_duration_sec_max: Optional[int] = Field(None, ge=1, le=7200)
    default_weight_kg: Optional[float] = Field(None, ge=0, le=1000)
    default_rest_sec: int = Field(90, ge=0, le=3600)
    notes: Optional[str] = Field(None, max_length=500)

    @field_validator("name", "primary_muscle", "equipment", "notes", mode="before")
    @classmethod
    def sanitize_strings(cls, v: Optional[str]) -> Optional[str]:
        return _sanitize(v) if isinstance(v, str) else v


class ExerciseUpdateInput(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    muscles: Optional[List[str]] = None
    primary_muscle: Optional[str] = Field(None, min_length=1, max_length=200)
    secondary_muscles: Optional[List[str]] = None
    equipment: Optional[str] = Field(None, min_length=1, max_length=60)
    load_mode: Optional[str] = Field(None, pattern="^(total_kg|per_hand_kg|bodyweight)$")
    metric_type: Optional[str] = Field(None, pattern="^(reps|reps_per_side|duration_sec)$")
    default_sets: Optional[int] = Field(None, ge=1, le=30)
    default_reps_min: Optional[int] = Field(None, ge=1, le=500)
    default_reps_max: Optional[int] = Field(None, ge=1, le=500)
    default_duration_sec_min: Optional[int] = Field(None, ge=1, le=7200)
    default_duration_sec_max: Optional[int] = Field(None, ge=1, le=7200)
    default_weight_kg: Optional[float] = Field(None, ge=0, le=1000)
    default_rest_sec: Optional[int] = Field(None, ge=0, le=3600)
    notes: Optional[str] = Field(None, max_length=500)

    @field_validator("name", "primary_muscle", "equipment", "notes", mode="before")
    @classmethod
    def sanitize_strings(cls, v: Optional[str]) -> Optional[str]:
        return _sanitize(v) if isinstance(v, str) else v


class RoutineCreateInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: Optional[str] = Field(None, max_length=500)

    @field_validator("name", "description", mode="before")
    @classmethod
    def sanitize_strings(cls, v: Optional[str]) -> Optional[str]:
        return _sanitize(v) if isinstance(v, str) else v


class RoutineUpdateInput(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    description: Optional[str] = Field(None, max_length=500)

    @field_validator("name", "description", mode="before")
    @classmethod
    def sanitize_strings(cls, v: Optional[str]) -> Optional[str]:
        return _sanitize(v) if isinstance(v, str) else v


class RoutineItemInput(BaseModel):
    exercise_id: int = Field(..., ge=1)
    superset_group: Optional[str] = Field(None, max_length=32)
    target_sets: int = Field(3, ge=1, le=20)
    target_reps_min: Optional[int] = Field(None, ge=1, le=200)
    target_reps_max: Optional[int] = Field(None, ge=1, le=200)
    target_duration_sec_min: Optional[int] = Field(None, ge=1, le=3600)
    target_duration_sec_max: Optional[int] = Field(None, ge=1, le=3600)
    target_weight_kg: Optional[float] = Field(None, ge=0.0, le=1000.0)
    rest_sec: int = Field(90, ge=0, le=600)
    notes: Optional[str] = Field(None, max_length=300)

    @field_validator("superset_group", "notes", mode="before")
    @classmethod
    def sanitize_strings(cls, v: Optional[str]) -> Optional[str]:
        return _sanitize(v) if isinstance(v, str) else v


class RoutineItemsReplaceInput(BaseModel):
    items: List[RoutineItemInput]


class SessionStartInput(BaseModel):
    routine_id: Optional[int] = Field(None, ge=1)
    title: Optional[str] = Field(None, min_length=1, max_length=120)

    @field_validator("title", mode="before")
    @classmethod
    def sanitize_strings(cls, v: Optional[str]) -> Optional[str]:
        return _sanitize(v) if isinstance(v, str) else v


class SessionSetCreateInput(BaseModel):
    exercise_id: int = Field(..., ge=1)
    set_number: int = Field(1, ge=1, le=50)
    superset_group: Optional[str] = Field(None, max_length=32)
    target_reps: Optional[int] = Field(None, ge=1, le=200)
    target_duration_sec: Optional[int] = Field(None, ge=1, le=3600)
    target_weight_kg: Optional[float] = Field(None, ge=0.0, le=1000.0)
    actual_reps: Optional[int] = Field(None, ge=0, le=200)
    actual_duration_sec: Optional[int] = Field(None, ge=0, le=3600)
    actual_weight_kg: Optional[float] = Field(None, ge=0.0, le=1000.0)
    rpe: Optional[float] = Field(None, ge=1.0, le=10.0)
    completed: bool = False
    notes: Optional[str] = Field(None, max_length=300)

    @field_validator("superset_group", "notes", mode="before")
    @classmethod
    def sanitize_strings(cls, v: Optional[str]) -> Optional[str]:
        return _sanitize(v) if isinstance(v, str) else v


class SessionSetPatchInput(BaseModel):
    actual_reps: Optional[int] = Field(None, ge=0, le=200)
    actual_duration_sec: Optional[int] = Field(None, ge=0, le=3600)
    actual_weight_kg: Optional[float] = Field(None, ge=0.0, le=1000.0)
    rpe: Optional[float] = Field(None, ge=1.0, le=10.0)
    completed: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=300)

    @field_validator("notes", mode="before")
    @classmethod
    def sanitize_strings(cls, v: Optional[str]) -> Optional[str]:
        return _sanitize(v) if isinstance(v, str) else v


class SessionFinishInput(BaseModel):
    duration_minutes: Optional[int] = Field(None, ge=1, le=600)
    estimated_kcal: Optional[float] = Field(None, ge=0.0, le=5000.0)
    notes: Optional[str] = Field(None, max_length=500)
    log_activity: bool = True
    sync_routine_weights: bool = False

    @field_validator("notes", mode="before")
    @classmethod
    def sanitize_strings(cls, v: Optional[str]) -> Optional[str]:
        return _sanitize(v) if isinstance(v, str) else v


# ---------------------------------------------------------------------------
# Catalogue Exercices
# ---------------------------------------------------------------------------


@router.get("/api/strength/exercises")
def list_exercises(
    muscle: Optional[str] = Query(None),
    equipment: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    return db.strength.list_exercises(user_id=current_user.id, muscle=muscle, equipment=equipment, q=q)


@router.post("/api/strength/exercises", status_code=201)
def create_exercise(
    payload: ExerciseCreateInput,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    import json

    data = payload.model_dump()
    muscles = data.pop("muscles", None)
    pm = data.pop("primary_muscle", None)
    sec = data.pop("secondary_muscles", [])
    if muscles is not None:
        prim_list = [_sanitize(str(m).strip()) for m in muscles if str(m).strip()]
        sec_list = []
    else:
        prim_list = pm if isinstance(pm, list) else ([m.strip() for m in str(pm).split(",") if m.strip()] if pm else [])
        sec_list = sec if isinstance(sec, list) else ([m.strip() for m in str(sec).split(",") if m.strip()] if sec else [])
    if not prim_list:
        prim_list = ["Général"]
    data["muscle_groups_primary"] = json.dumps(prim_list, ensure_ascii=False)
    data["muscle_groups_secondary"] = json.dumps(sec_list, ensure_ascii=False)
    data["cues"] = data.pop("notes", None)
    ex_id = db.strength.create_exercise(user_id=current_user.id, data=data)
    return db.strength.get_exercise(ex_id, user_id=current_user.id)


@router.put("/api/strength/exercises/{exercise_id}")
def update_exercise(
    exercise_id: int,
    payload: ExerciseUpdateInput,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    import json

    updates = payload.model_dump(exclude_unset=True)
    if "muscles" in updates:
        muscles = updates.pop("muscles")
        if muscles is not None:
            prim_list = [_sanitize(str(m).strip()) for m in muscles if str(m).strip()]
            updates["muscle_groups_primary"] = json.dumps(prim_list or ["Général"], ensure_ascii=False)
            if "secondary_muscles" not in updates:
                updates["muscle_groups_secondary"] = json.dumps([], ensure_ascii=False)
    if "primary_muscle" in updates:
        pm = updates.pop("primary_muscle")
        prim_list = pm if isinstance(pm, list) else ([m.strip() for m in str(pm).split(",") if m.strip()] if pm else [])
        updates["muscle_groups_primary"] = json.dumps(prim_list, ensure_ascii=False)
    if "secondary_muscles" in updates:
        sec = updates.pop("secondary_muscles")
        sec_list = sec if isinstance(sec, list) else ([m.strip() for m in str(sec).split(",") if m.strip()] if sec else [])
        updates["muscle_groups_secondary"] = json.dumps(sec_list, ensure_ascii=False)
    if "notes" in updates:
        updates["cues"] = updates.pop("notes")
    ok = db.strength.update_exercise(exercise_id=exercise_id, user_id=current_user.id, data=updates)
    if not ok:
        raise HTTPException(status_code=404, detail="Exercice introuvable ou non modifiable")
    return db.strength.get_exercise(exercise_id, user_id=current_user.id)


@router.delete("/api/strength/exercises/{exercise_id}")
def delete_exercise(
    exercise_id: int,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    try:
        ok = db.strength.delete_exercise(exercise_id=exercise_id, user_id=current_user.id)
    except Exception as exc:
        if "foreign key" in str(exc).lower() or "constraint" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Exercice utilisé dans une routine ou séance")
        raise
    if not ok:
        raise HTTPException(status_code=404, detail="Exercice introuvable ou non supprimable")
    return {"deleted": True, "id": exercise_id}


# ---------------------------------------------------------------------------
# Routines
# ---------------------------------------------------------------------------


@router.get("/api/strength/routines")
def list_routines(
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    return db.strength.list_routines(user_id=current_user.id)


@router.post("/api/strength/routines", status_code=201)
def create_routine(
    payload: RoutineCreateInput,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    routine_id = db.strength.create_routine(user_id=current_user.id, data=payload.model_dump())
    return db.strength.get_routine(routine_id, user_id=current_user.id)


@router.post("/api/strength/routines/seed-default", status_code=201)
def seed_default_routine(
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    routine_id = seed_default_full_body_routine(db.strength, user_id=current_user.id)
    return db.strength.get_routine(routine_id, user_id=current_user.id)


@router.put("/api/strength/routines/{routine_id}")
def update_routine(
    routine_id: int,
    payload: RoutineUpdateInput,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    ok = db.strength.update_routine(routine_id=routine_id, user_id=current_user.id, data=payload.model_dump(exclude_unset=True))
    if not ok:
        raise HTTPException(status_code=404, detail="Routine introuvable")
    return db.strength.get_routine(routine_id, user_id=current_user.id)


@router.delete("/api/strength/routines/{routine_id}")
def delete_routine(
    routine_id: int,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    ok = db.strength.delete_routine(routine_id=routine_id, user_id=current_user.id)
    if not ok:
        raise HTTPException(status_code=404, detail="Routine introuvable")
    return {"deleted": True, "id": routine_id}


@router.put("/api/strength/routines/{routine_id}/items")
def replace_routine_items(
    routine_id: int,
    payload: RoutineItemsReplaceInput,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    items_data = []
    for idx, item in enumerate(payload.items, start=1):
        data = item.model_dump()
        data["order_index"] = idx
        items_data.append(data)

    try:
        ok = db.strength.replace_routine_items(
            routine_id=routine_id, user_id=current_user.id, items=items_data
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    if not ok:
        raise HTTPException(status_code=404, detail="Routine introuvable")

    return db.strength.get_routine(routine_id, user_id=current_user.id)


# ---------------------------------------------------------------------------
# Séances (Instanciation & Live)
# ---------------------------------------------------------------------------


def _enrich_session_with_progression(
    db: Database, user_id: int, session: Dict[str, Any], routine: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Attach last_perf and progression_suggestion per exercise_id on the session."""
    routine_items_by_ex: Dict[int, Dict[str, Any]] = {}
    if routine:
        for item in routine.get("items", []):
            routine_items_by_ex[item["exercise_id"]] = item

    exercise_ids = list({s["exercise_id"] for s in session.get("sets", [])})
    progression_by_exercise: Dict[int, Any] = {}
    last_perf_by_exercise: Dict[int, List[Dict[str, Any]]] = {}

    for ex_id in exercise_ids:
        ex = db.strength.get_exercise(ex_id, user_id=user_id) or {}
        last_sets = db.strength.get_last_completed_sets_for_exercise(user_id=user_id, exercise_id=ex_id)
        last_perf_by_exercise[ex_id] = last_sets
        r_item = routine_items_by_ex.get(ex_id, {})
        suggestion = compute_progressive_overload_suggestion(
            last_sets=last_sets,
            metric_type=ex.get("metric_type") or "reps",
            load_mode=ex.get("load_mode") or "total_kg",
            target_reps_min=r_item.get("target_reps_min"),
            target_reps_max=r_item.get("target_reps_max"),
            target_duration_sec_max=r_item.get("target_duration_sec_max"),
        )
        progression_by_exercise[ex_id] = suggestion

    session["last_perf"] = last_perf_by_exercise
    session["progression_suggestion"] = progression_by_exercise
    return session


@router.post("/api/strength/sessions/start", status_code=201)
def start_session(
    payload: SessionStartInput,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    routine = None
    title = payload.title
    if payload.routine_id is not None:
        routine = db.strength.get_routine(payload.routine_id, user_id=current_user.id)
        if not routine:
            raise HTTPException(status_code=404, detail="Routine introuvable")
        if not title:
            title = routine["name"]

    if not title:
        title = "Séance libre"

    session_id = db.strength.create_session(
        user_id=current_user.id,
        data={
            "routine_id": payload.routine_id,
            "title": title,
            "status": "in_progress",
        },
    )

    if routine:
        for item in routine.get("items", []):
            ex_id = item["exercise_id"]
            last_sets = db.strength.get_last_completed_sets_for_exercise(user_id=current_user.id, exercise_id=ex_id)
            target_sets = int(item.get("target_sets") or 3)
            for set_num in range(1, target_sets + 1):
                prev = last_sets[set_num - 1] if set_num - 1 < len(last_sets) else None
                db.strength.add_session_set(
                    session_id=session_id,
                    user_id=current_user.id,
                    data={
                        "exercise_id": ex_id,
                        "routine_item_id": item.get("id"),
                        "set_number": set_num,
                        "superset_group": item.get("superset_group"),
                        "planned_reps_min": item.get("target_reps_min"),
                        "planned_reps_max": item.get("target_reps_max"),
                        "planned_duration_sec": item.get("target_duration_sec_max") or item.get("target_duration_sec_min"),
                        "planned_weight_kg": item.get("target_weight_kg"),
                        "actual_reps": prev.get("actual_reps") if prev else item.get("target_reps_min"),
                        "actual_duration_sec": prev.get("actual_duration_sec") if prev else item.get("target_duration_sec_min"),
                        "actual_weight_kg": prev.get("actual_weight_kg") if prev else item.get("target_weight_kg"),
                        "completed": False,
                    },
                )

    session = db.strength.get_session(session_id, user_id=current_user.id)
    return _enrich_session_with_progression(db, current_user.id, session, routine=routine)


@router.get("/api/strength/sessions")
def list_sessions(
    status: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    return db.strength.list_sessions(user_id=current_user.id, status=status, limit=limit, offset=offset)


@router.get("/api/strength/sessions/{session_id}")
def get_session(
    session_id: int,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    session = db.strength.get_session(session_id, user_id=current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Séance introuvable")
    routine = None
    if session.get("routine_id"):
        routine = db.strength.get_routine(session["routine_id"], user_id=current_user.id)
    return _enrich_session_with_progression(db, current_user.id, session, routine=routine)


@router.patch("/api/strength/sessions/{session_id}/sets/{set_id}")
def patch_session_set(
    session_id: int,
    set_id: int,
    payload: SessionSetPatchInput,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    session = db.strength.get_session(session_id, user_id=current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Séance introuvable")
    ok = db.strength.update_session_set(
        set_id=set_id,
        user_id=current_user.id,
        data=payload.model_dump(exclude_unset=True),
        session_id=session_id,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Série introuvable")
    return db.strength.get_session(session_id, user_id=current_user.id)


@router.post("/api/strength/sessions/{session_id}/sets", status_code=201)
def add_session_set(
    session_id: int,
    payload: SessionSetCreateInput,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    session = db.strength.get_session(session_id, user_id=current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Séance introuvable")
    set_data = payload.model_dump()
    if "target_reps" in set_data:
        tr = set_data.pop("target_reps")
        set_data.setdefault("planned_reps_min", tr)
        set_data.setdefault("planned_reps_max", tr)
    if "target_duration_sec" in set_data:
        set_data.setdefault("planned_duration_sec", set_data.pop("target_duration_sec"))
    if "target_weight_kg" in set_data:
        set_data.setdefault("planned_weight_kg", set_data.pop("target_weight_kg"))
    try:
        set_id = db.strength.add_session_set(session_id=session_id, user_id=current_user.id, data=set_data)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"id": set_id, "session": db.strength.get_session(session_id, user_id=current_user.id)}


@router.delete("/api/strength/sessions/{session_id}/sets/{set_id}")
def delete_session_set(
    session_id: int,
    set_id: int,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    session = db.strength.get_session(session_id, user_id=current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Séance introuvable")
    ok = db.strength.delete_session_set(set_id=set_id, user_id=current_user.id, session_id=session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Série introuvable")
    return {"deleted": True, "id": set_id}


@router.post("/api/strength/sessions/{session_id}/finish")
def finish_session(
    session_id: int,
    payload: SessionFinishInput,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    session = db.strength.get_session(session_id, user_id=current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Séance introuvable")

    sets = session.get("sets", [])
    total_tonnage = compute_session_tonnage(sets)
    completed_sets = [s for s in sets if s.get("completed")]

    # Detect PRs (1RM or max weight compared to previous completed sessions)
    prs: List[Dict[str, Any]] = []
    seen_ex = set()
    for s in completed_sets:
        ex_id = s["exercise_id"]
        if ex_id in seen_ex:
            continue
        seen_ex.add(ex_id)
        ex_sets = [x for x in completed_sets if x["exercise_id"] == ex_id]
        best_1rm = max((compute_estimated_1rm(x.get("actual_weight_kg"), x.get("actual_reps")) or 0.0) for x in ex_sets)
        if best_1rm > 0:
            prev_sets = db.strength.get_last_completed_sets_for_exercise(user_id=current_user.id, exercise_id=ex_id)
            prev_best_1rm = max(
                ((compute_estimated_1rm(x.get("actual_weight_kg"), x.get("actual_reps")) or 0.0) for x in prev_sets),
                default=0.0,
            )
            if best_1rm > prev_best_1rm:
                prs.append({"exercise_id": ex_id, "estimated_1rm": best_1rm, "previous_1rm": prev_best_1rm})

    duration_minutes = payload.duration_minutes or max(15, len(completed_sets) * 3)
    profile = db.get_user_profile(user_id=current_user.id) or {}
    weights = db.get_weights(limit=1, user_id=current_user.id, exclude_simulation=not bool(profile.get("is_demo_profile")))
    user_weight_kg = weights[-1].weight_kg if weights else (profile.get("current_weight_kg") or profile.get("target_weight_kg"))

    kcal = payload.estimated_kcal
    if kcal is None:
        kcal = estimate_strength_kcal(
            duration_minutes=duration_minutes,
            user_weight_kg=float(user_weight_kg) if user_weight_kg else None,
            completed_sets_count=len(completed_sets),
            total_sets_count=len(sets),
        )

    linked_activity_id = None
    if payload.log_activity:
        height_cm = profile.get("height_cm")
        age = profile.get("age")
        if user_weight_kg and height_cm and age:
            bmr = calculate_bmr_mifflin_st_jeor(
                weight_kg=float(user_weight_kg),
                height_cm=float(height_cm),
                age=int(age),
                gender=profile.get("gender") if profile.get("gender") in ("male", "female") else "male",
            )
        else:
            bmr = 0.0
        entry = ActivityEntry(
            date=dt_module.date.today(),
            steps=0,
            active_calories_kcal=round(float(kcal), 1),
            bmr_kcal=round(bmr, 1),
            total_calories_burned_kcal=round(bmr + float(kcal), 1),
            workout_minutes=duration_minutes,
            workout_type=f"Musculation - {session.get('title', 'Séance')}",
            source="manual",
        )
        saved_act = db.insert_activity(entry, user_id=current_user.id)
        linked_activity_id = saved_act if isinstance(saved_act, int) else getattr(saved_act, "id", None)
        invalidate_dashboard_cache(current_user.id)

    now_iso = dt_module.datetime.now(dt_module.timezone.utc).isoformat()
    db.strength.update_session(
        session_id=session_id,
        user_id=current_user.id,
        data={
            "status": "completed",
            "finished_at": now_iso,
            "duration_minutes": duration_minutes,
            "total_tonnage_kg": total_tonnage,
            "estimated_kcal": kcal,
            "linked_activity_id": linked_activity_id,
            "notes": payload.notes if payload.notes is not None else session.get("notes"),
        },
    )

    if payload.sync_routine_weights and session.get("routine_id"):
        routine = db.strength.get_routine(session["routine_id"], user_id=current_user.id)
        if routine:
            max_w_by_ex: Dict[int, float] = {}
            for s in completed_sets:
                w = float(s.get("actual_weight_kg") or 0.0)
                if w > max_w_by_ex.get(s["exercise_id"], 0.0):
                    max_w_by_ex[s["exercise_id"]] = w
            for item in routine.get("items", []):
                if item["exercise_id"] in max_w_by_ex:
                    db.strength.update_routine_item(
                        item_id=item["id"],
                        user_id=current_user.id,
                        data={"target_weight_kg": max_w_by_ex[item["exercise_id"]]},
                    )

    updated = db.strength.get_session(session_id, user_id=current_user.id)
    updated["prs"] = prs
    return updated


# ---------------------------------------------------------------------------
# Progression & Stats
# ---------------------------------------------------------------------------


@router.get("/api/strength/exercises/{exercise_id}/progress")
def get_exercise_progress(
    exercise_id: int,
    days: int = Query(90, ge=7, le=365),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    ex = db.strength.get_exercise(exercise_id, user_id=current_user.id)
    if not ex:
        raise HTTPException(status_code=404, detail="Exercice introuvable")

    cutoff = (dt_module.datetime.now(dt_module.timezone.utc) - dt_module.timedelta(days=days)).isoformat()
    sessions = db.strength.list_sessions(user_id=current_user.id, status="completed", limit=100, offset=0)

    history: List[Dict[str, Any]] = []
    for sess_summary in sessions:
        started_at = (sess_summary.get("started_at") or "").replace(" ", "T")
        if started_at and started_at < cutoff:
            continue
        sess = db.strength.get_session(sess_summary["id"], user_id=current_user.id)
        if not sess:
            continue
        ex_sets = [s for s in sess.get("sets", []) if s["exercise_id"] == exercise_id and s.get("completed")]
        if not ex_sets:
            continue

        max_weight = max(float(s.get("actual_weight_kg") or 0.0) for s in ex_sets)
        tonnage = sum(
            compute_set_tonnage(
                s.get("actual_weight_kg"),
                s.get("actual_reps"),
                load_mode=ex.get("load_mode") or "total_kg",
                metric_type=ex.get("metric_type") or "reps",
            )
            for s in ex_sets
        )
        best_1rm = max((compute_estimated_1rm(s.get("actual_weight_kg"), s.get("actual_reps")) or 0.0) for s in ex_sets)
        reps_vals = [int(s.get("actual_reps") or 0) for s in ex_sets if s.get("actual_reps")]
        avg_reps = round(sum(reps_vals) / len(reps_vals), 1) if reps_vals else 0.0

        history.append(
            {
                "session_id": sess["id"],
                "date": started_at,
                "max_weight_kg": max_weight,
                "tonnage_kg": round(tonnage, 2),
                "estimated_1rm": best_1rm,
                "avg_reps": avg_reps,
            }
        )

    return {"exercise_id": exercise_id, "days": days, "history": history}


@router.get("/api/strength/stats/muscles")
def get_muscle_stats(
    days: int = Query(7, ge=1, le=90),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    cutoff = (dt_module.datetime.now(dt_module.timezone.utc) - dt_module.timedelta(days=days)).isoformat()
    sessions = db.strength.list_sessions(user_id=current_user.id, status="completed", limit=100, offset=0)

    all_sets: List[Dict[str, Any]] = []
    for sess_summary in sessions:
        started_at = (sess_summary.get("started_at") or "").replace(" ", "T")
        if started_at and started_at < cutoff:
            continue
        sess = db.strength.get_session(sess_summary["id"], user_id=current_user.id)
        if sess:
            all_sets.extend([s for s in sess.get("sets", []) if s.get("completed")])

    stats = aggregate_muscle_volume(all_sets)
    return {"days": days, "muscles": list(stats.values())}
