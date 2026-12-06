"""Router FastAPI pour les endpoints de métriques biométriques et visualisations avancées (Palier 3) (VitalTrack).

Endpoints :
- GET /api/daily-metrics : liste des métriques quotidiennes biométriques (pas, sommeil, HRV, etc.)
- GET /api/metrics       : agrégat biométrique complet pour les visualisations Palier 3
"""

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from src.auth import AuthUser
from src.biometrics_math import DailyBiometrics
from src.db import Database
from src.dependencies import get_current_user, get_db, invalidate_dashboard_cache
from src.models import HydrationLogEntry
from src.routers.friends import verify_view_access
from src.analytics import BiometricsAnalyticsService


router = APIRouter(tags=["metrics"])


@router.get("/api/daily-metrics")
def get_daily_metrics_list(
    limit: int = Query(30, ge=1, le=180, description="Nombre d'entrées"),
    source: Optional[str] = Query(None, description="Filtre source"),
    user_id: Optional[int] = Query(None, description="Identifiant optionnel d'un utilisateur ami pour consultation en lecture seule"),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Retourne la liste des métriques quotidiennes biométriques (pas, sommeil, HRV, etc.)."""
    target_uid = current_user.id if user_id is None else user_id
    verify_view_access(target_uid, current_user, database=db)
    metrics = db.get_daily_metrics(limit=limit, source=source, user_id=target_uid)
    return [m.model_dump() for m in metrics]


@router.get("/api/metrics")
def get_biometrics_metrics(
    days: int = Query(30, ge=7, le=90, description="Nombre de jours d'historique (30 à 90)"),
    date_str: Optional[str] = Query(None, alias="date", description="Date cible au format YYYY-MM-DD pour les échantillons intraday"),
    user_id: Optional[int] = Query(None, description="Identifiant optionnel d'un utilisateur ami pour consultation en lecture seule"),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Agrégat biométrique complet pour les visualisations Palier 3 pour l'utilisateur connecté ou un ami."""
    target_uid = current_user.id if user_id is None else user_id
    verify_view_access(target_uid, current_user, database=db)
    user_id = target_uid

    profile = db.get_user_profile(user_id=user_id)
    is_demo = bool(profile.get("is_demo_profile"))

    # Récupération des données brutes
    daily_metrics_list = db.get_daily_metrics(limit=days, user_id=user_id)
    workouts_list = db.get_workouts(limit=days, user_id=user_id)
    sleep_sessions_list = db.get_sleep_sessions(limit=days, user_id=user_id)
    
    start_time_iso = f"{date_str}T00:00:00" if date_str else None
    end_time_iso = f"{date_str}T23:59:59" if date_str else None
    intraday_hr_samples = db.get_intraday_samples(metric_type="hr", start_time=start_time_iso, end_time=end_time_iso, limit=288, user_id=user_id)
    # Fallback si aucune donnée sur la date sélectionnée sans date spécifiée
    if not intraday_hr_samples and not date_str:
        intraday_hr_samples = db.get_intraday_samples(metric_type="hr", limit=288, user_id=user_id)

    # Pesées et activités pour corrélations
    weights_list = db.get_weights(limit=days, user_id=user_id, exclude_simulation=not is_demo)
    activities_list = db.get_activities(limit=days, user_id=user_id, exclude_simulation=not is_demo)

    # Convertir en DailyBiometrics pour le moteur mathématique
    # Agréger daily_metrics par jour (max/somme) au lieu d'émettre une ligne par (date, source)
    bio_history = []
    # Map date -> weight
    weights_by_date = {w.date.isoformat(): w.weight_kg for w in weights_list}
    # Map date -> activity
    acts_by_date = {a.date.isoformat(): a for a in activities_list}
    # Map date -> sleep session
    sleep_by_date = {s.date.isoformat(): s for s in sleep_sessions_list}

    # Agréger daily_metrics par date
    metrics_by_date: Dict[str, List] = {}
    for m in daily_metrics_list:
        d_str = m.date.isoformat()
        if d_str not in metrics_by_date:
            metrics_by_date[d_str] = []
        metrics_by_date[d_str].append(m)

    for d_str, metrics in metrics_by_date.items():
        w_val = weights_by_date.get(d_str)
        act_val = acts_by_date.get(d_str)
        
        # Agréger: max pour HRV/RHR/SpO2/Temp/Sleep, somme pour steps/calories
        max_hrv = max((m.hrv_rmssd_ms for m in metrics if m.hrv_rmssd_ms is not None), default=None)
        max_sdnn = max((m.hrv_sdnn_ms for m in metrics if m.hrv_sdnn_ms is not None), default=None)
        max_rhr = max((m.resting_hr_bpm for m in metrics if m.resting_hr_bpm is not None), default=None)
        max_spo2 = max((m.spo2_pct for m in metrics if m.spo2_pct is not None), default=None)
        max_temp = max((m.skin_temperature_c for m in metrics if m.skin_temperature_c is not None), default=None)
        max_sleep = max((m.sleep_score for m in metrics if m.sleep_score is not None), default=None)
        max_recovery = max((m.recovery_score for m in metrics if m.recovery_score is not None), default=None)
        
        sum_steps = sum(m.steps for m in metrics)
        sum_active_cal = sum(m.active_calories_kcal for m in metrics)
        sum_total_cal = sum(m.total_calories_kcal for m in metrics)
        
        # Fallback sur activities si daily_metrics vide pour ces champs
        act_load = sum_active_cal or (act_val.active_calories_kcal if act_val else None)
        if max_rhr is None and act_val and act_val.resting_hr_bpm:
            max_rhr = act_val.resting_hr_bpm
        if max_sleep is None and act_val and act_val.sleep_score:
            max_sleep = act_val.sleep_score
        if max_hrv is None and act_val and act_val.hrv_ms:
            max_hrv = act_val.hrv_ms

        sleep_val = sleep_by_date.get(d_str)
        bio_history.append(DailyBiometrics(
            date=date.fromisoformat(d_str),
            hrv_rmssd_ms=max_hrv,
            resting_hr_bpm=float(max_rhr) if max_rhr is not None else None,
            sleep_score=float(max_sleep) if max_sleep is not None else None,
            sleep_duration_hours=(sleep_val.duration_minutes / 60.0) if (sleep_val and sleep_val.duration_minutes is not None) else None,
            sleep_efficiency_pct=sleep_val.efficiency_pct if sleep_val else None,
            deep_sleep_hours=(sleep_val.deep_minutes / 60.0) if (sleep_val and sleep_val.deep_minutes is not None) else None,
            rem_sleep_hours=(sleep_val.rem_minutes / 60.0) if (sleep_val and sleep_val.rem_minutes is not None) else None,
            light_sleep_hours=(sleep_val.light_minutes / 60.0) if (sleep_val and sleep_val.light_minutes is not None) else None,
            awake_hours=(sleep_val.awake_minutes / 60.0) if (sleep_val and sleep_val.awake_minutes is not None) else None,
            spo2_pct=max_spo2,
            skin_temp_deviation_c=max_temp,
            weight_kg=w_val,
            activity_load=act_load
        ))
    
    # Trier par date
    bio_history.sort(key=lambda b: b.date)

    analytics_svc = BiometricsAnalyticsService(target_sleep_hours=float(profile.get("target_sleep_hours", 8.0) or 8.0))

    # Dernier jour disponible
    today_bio = bio_history[-1] if bio_history else None
    prior_history = bio_history[:-1] if len(bio_history) > 1 else bio_history

    # Score de Récupération & Bandes de normalité
    recovery_data = None
    corridors_data = {}
    anomalies_data = []

    if today_bio and prior_history:
        rec_res = analytics_svc.analyze_recovery(today_bio, prior_history)
        recovery_data = {
            "score": round(rec_res.score, 1),
            "category": rec_res.category,
            "confidence": round(rec_res.confidence, 2),
            "factors_summary": rec_res.factors_summary,
            "hrv_contribution": rec_res.hrv_contribution,
            "rhr_contribution": rec_res.rhr_contribution,
            "sleep_contribution": rec_res.sleep_contribution,
            "load_contribution": rec_res.load_contribution
        }

        corrs = analytics_svc.compute_all_corridors(today_bio, prior_history)
        for k, c in corrs.items():
            corridors_data[k] = {
                "metric_name": c.metric_name,
                "median": round(c.median, 2),
                "lower_bound": round(c.lower_bound, 2),
                "upper_bound": round(c.upper_bound, 2),
                "p15": round(c.p15, 2),
                "p85": round(c.p85, 2),
                "current_value": round(c.current_value, 2) if c.current_value is not None else None,
                "is_in_corridor": c.is_in_corridor
            }

        anomalies_res = analytics_svc.detect_anomalies(today_bio, prior_history)
        anomalies_data = [
            {
                "severity": a.severity,
                "category": a.category,
                "title": a.title,
                "explanation": a.explanation,
                "actionable_insight": a.actionable_insight,
                "trigger_metrics": a.trigger_metrics
            }
            for a in anomalies_res
        ]
    elif today_bio:
        recovery_data = {
            "score": None,
            "category": "insufficient_data",
            "confidence": 0.0,
            "factors_summary": "Données insuffisantes pour calculer la récupération (historique requis).",
            "hrv_contribution": None,
            "rhr_contribution": None,
            "sleep_contribution": None,
            "load_contribution": None
        }

    # Sommeil & Hypnogramme de la dernière session
    latest_sleep = sleep_sessions_list[-1] if sleep_sessions_list else None
    sleep_analysis = None
    if latest_sleep:
        total_h = (latest_sleep.duration_minutes or 0) / 60.0
        eff = latest_sleep.efficiency_pct
        deep_h = (latest_sleep.deep_minutes or 0) / 60.0
        rem_h = (latest_sleep.rem_minutes or 0) / 60.0
        light_h = (latest_sleep.light_minutes or 0) / 60.0
        awake_h = (latest_sleep.awake_minutes or 0) / 60.0

        sleep_history_tuples = [
            (s.date, (s.duration_minutes or 0) / 60.0, s.efficiency_pct)
            for s in sleep_sessions_list
        ]
        curr_daily_sleep = DailyBiometrics(
            date=latest_sleep.date,
            sleep_duration_hours=total_h,
            sleep_efficiency_pct=eff,
            deep_sleep_hours=deep_h,
            rem_sleep_hours=rem_h,
            light_sleep_hours=light_h,
            awake_hours=awake_h
        )
        analyzed_sleep = analytics_svc.analyze_sleep(curr_daily_sleep, sleep_history_tuples)
        arch = analyzed_sleep["architecture"]
        debt = analyzed_sleep["debt"]

        sleep_analysis = {
            "latest_session": {
                "id": latest_sleep.id,
                "date": latest_sleep.date.isoformat(),
                "start_time": latest_sleep.start_time,
                "end_time": latest_sleep.end_time,
                "duration_minutes": latest_sleep.duration_minutes,
                "efficiency_pct": latest_sleep.efficiency_pct,
                "sleep_score": latest_sleep.sleep_score,
                "deep_minutes": latest_sleep.deep_minutes,
                "light_minutes": latest_sleep.light_minutes,
                "rem_minutes": latest_sleep.rem_minutes,
                "awake_minutes": latest_sleep.awake_minutes,
                "stages": [
                    {
                        "stage": st.stage,
                        "start_time": st.start_time,
                        "end_time": st.end_time,
                        "duration_seconds": st.duration_seconds
                    }
                    for st in latest_sleep.stages
                ]
            },
            "architecture": {
                "score": round(arch.architecture_score, 1),
                "is_restorative": arch.is_restorative,
                "deep_pct": round(arch.deep_sleep_pct, 1),
                "rem_pct": round(arch.rem_sleep_pct, 1),
                "light_pct": round(arch.light_sleep_pct, 1),
                "awake_pct": round(arch.awake_pct, 1),
                "warnings": list(arch.warnings)
            },
            "debt": {
                "target_hours": debt.target_sleep_hours,
                "cumulative_debt_hours": round(debt.cumulative_debt_hours, 2),
                "debt_level": debt.debt_level,
                "description": debt.description
            }
        }

    # Série temporelle Trends (RHR & HRV) - utiliser les données agrégées
    trends = []
    for bio in bio_history:
        d_iso = bio.date.isoformat()
        metrics_for_date = metrics_by_date.get(d_iso, [])
        trends.append({
            "date": d_iso,
            "resting_hr_bpm": bio.resting_hr_bpm,
            "hrv_rmssd_ms": bio.hrv_rmssd_ms,
            "hrv_sdnn_ms": max((m.hrv_sdnn_ms for m in metrics_for_date if m.hrv_sdnn_ms is not None), default=None),
            "spo2_pct": bio.spo2_pct,
            "skin_temperature_c": bio.skin_temp_deviation_c,
            "sleep_score": bio.sleep_score,
            "recovery_score": next((m.recovery_score for m in daily_metrics_list if m.date.isoformat() == d_iso and m.recovery_score is not None), None)
        })

    # Intraday FC 24h
    intraday_hr = [
        {
            "timestamp": s.timestamp,
            "value": s.value,
            "source": s.source
        }
        for s in intraday_hr_samples
    ]

    # Dernières métriques physiologiques du jour
    today_dt = date.today()
    latest_daily = daily_metrics_list[-1] if daily_metrics_list else None
    today_iso = today_dt.isoformat()
    today_metrics_list = metrics_by_date.get(today_iso, [])
    latest_metrics_list = metrics_by_date.get(bio_history[-1].date.isoformat(), []) if bio_history else []
    active_m_list = today_metrics_list or latest_metrics_list

    current_spo2 = max((m.spo2_pct for m in active_m_list if m.spo2_pct is not None), default=None)
    current_skin_temp = max((m.skin_temperature_c for m in active_m_list if m.skin_temperature_c is not None), default=None)
    current_hrv_sdnn = max((m.hrv_sdnn_ms for m in active_m_list if m.hrv_sdnn_ms is not None), default=None)
    current_hrv_rmssd = max((m.hrv_rmssd_ms for m in active_m_list if m.hrv_rmssd_ms is not None), default=None)
    current_resting_hr = max((m.resting_hr_bpm for m in active_m_list if m.resting_hr_bpm is not None), default=None)

    # Hydratation journalière du jour
    today_hydration_total = db.get_daily_hydration_total(target_date=today_dt, user_id=user_id)
    daily_water_target = float(profile.get("daily_water_target_ml", 2000.0) or 2000.0)

    # Séances / Workouts
    workouts_data = [w.model_dump() for w in workouts_list]

    # Analyse Croisée & Corrélations (Poids vs Calories, Sommeil vs HRV)
    correlations_weight_calories = []
    # Créer un map des calories consommées ou brûlées
    for d_iso, w_kg in weights_by_date.items():
        act = acts_by_date.get(d_iso)
        if act and w_kg is not None:
            correlations_weight_calories.append({
                "date": d_iso,
                "weight_kg": w_kg,
                "calories_burned": act.total_burned_kcal,
                "active_calories": act.active_calories_kcal
            })

    correlations_sleep_hrv = []
    for tr in trends:
        if tr["sleep_score"] is not None and tr["hrv_rmssd_ms"] is not None:
            correlations_sleep_hrv.append({
                "date": tr["date"],
                "sleep_score": tr["sleep_score"],
                "hrv_rmssd_ms": tr["hrv_rmssd_ms"]
            })

    # Heatmap d'assiduité (30 à 90 jours : activité quotidienne présente)
    heatmap = []
    today_dt = date.today()
    for day_idx in range(days - 1, -1, -1):
        d_val = today_dt - timedelta(days=day_idx)
        d_str = d_val.isoformat()
        act = acts_by_date.get(d_str)
        # Utiliser les métriques agrégées (somme des steps sur toutes les sources)
        metrics_today = metrics_by_date.get(d_str, [])
        sum_steps = sum(m.steps for m in metrics_today)
        has_workout = any(w.start_time.startswith(d_str) for w in workouts_list)

        steps = sum_steps or (act.steps if act else 0)
        intensity = 0
        if steps >= 10000 or has_workout:
            intensity = 3  # Haut
        elif steps >= 6000:
            intensity = 2  # Moyen
        elif steps > 0:
            intensity = 1  # Faible

        heatmap.append({
            "date": d_str,
            "steps": steps,
            "has_workout": has_workout,
            "intensity": intensity
        })

    # Objectifs / Anneaux du jour
    target_steps = int(profile.get("target_steps", 10000) or 10000)
    target_calories = float(profile.get("target_calories_intake", 2000.0) or 2000.0)
    target_sleep_h = float(profile.get("target_sleep_hours", 8.0) or 8.0)

    today_str = today_dt.isoformat()
    today_act = acts_by_date.get(today_str)
    # Utiliser les métriques agrégées pour aujourd'hui
    today_metrics = metrics_by_date.get(today_str, [])
    today_sum_steps = sum(m.steps for m in today_metrics)
    today_sum_active_cal = sum(m.active_calories_kcal for m in today_metrics)

    current_steps = today_sum_steps or (today_act.steps if today_act else 0)
    current_active_cals = today_sum_active_cal or (today_act.active_calories_kcal if today_act else 0.0)
    current_sleep_h = (latest_sleep.duration_minutes / 60.0) if latest_sleep else 0.0
    current_rec_score = recovery_data["score"] if recovery_data else None

    rings = {
        "steps": {
            "current": current_steps,
            "target": target_steps,
            "pct": min(100.0, round((current_steps / target_steps) * 100, 1)) if target_steps > 0 else 0.0
        },
        "active_calories": {
            "current": round(current_active_cals, 1),
            "target": 500.0,  # Cible d'exercice actif standard 500 kcal
            "pct": min(100.0, round((current_active_cals / 500.0) * 100, 1))
        },
        "sleep_recovery": {
            "current_sleep_hours": round(current_sleep_h, 1),
            "target_sleep_hours": round(target_sleep_h, 1),
            "recovery_score": current_rec_score,
            "pct": min(100.0, round((current_rec_score or (current_sleep_h / target_sleep_h * 100) if target_sleep_h > 0 else 0.0), 1))
        }
    }

    has_real_data = bool(
        daily_metrics_list or workouts_list or sleep_sessions_list or
        intraday_hr_samples or (weights_list and not is_demo) or (activities_list and not is_demo)
        or (today_hydration_total > 0)
    )

    return {
        "status": "success",
        "has_real_data": has_real_data,
        "is_demo_profile": is_demo,
        "rings": rings,
        "recovery": recovery_data,
        "corridors": corridors_data,
        "anomalies": anomalies_data,
        "sleep": sleep_analysis,
        "trends": trends,
        "intraday_hr": intraday_hr,
        "current_biometrics": {
            "spo2_pct": current_spo2,
            "skin_temperature_c": current_skin_temp,
            "hrv_sdnn_ms": current_hrv_sdnn,
            "hrv_rmssd_ms": current_hrv_rmssd,
            "resting_hr_bpm": current_resting_hr,
        },
        "hydration": {
            "total_ml": today_hydration_total,
            "target_ml": daily_water_target,
            "glasses_count": round(today_hydration_total / 250.0, 1),
            "target_glasses": round(daily_water_target / 250.0, 1),
            "pct": min(100.0, round((today_hydration_total / daily_water_target) * 100, 1)) if daily_water_target > 0 else 0.0
        },
        "workouts": workouts_data,
        "correlations": {
            "weight_vs_calories": correlations_weight_calories,
            "sleep_vs_hrv": correlations_sleep_hrv
        },
        "heatmap": heatmap,
        "generated_at": datetime.now(timezone.utc).isoformat()
    }


class HydrationCreateIn(BaseModel):
    volume_ml: float = Field(..., gt=0, le=5000, description="Volume d'eau en millilitres")
    date: Optional[str] = Field(None, description="Date (YYYY-MM-DD), par défaut aujourd'hui")
    source: str = Field("manual", description="Source (manual, health_connect, smart_bottle)")


@router.get("/api/metrics/hydration")
def get_hydration(
    target_date: Optional[str] = Query(None, alias="date", description="Date au format YYYY-MM-DD (par défaut aujourd'hui)"),
    user_id: Optional[int] = Query(None, description="Identifiant optionnel d'un utilisateur ami pour consultation en lecture seule"),
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Retourne les logs d'hydratation et le total pour la date sélectionnée."""
    target_uid = current_user.id if user_id is None else user_id
    verify_view_access(target_uid, current_user, database=db)

    selected_date = date.fromisoformat(target_date) if target_date else date.today()
    profile = db.get_user_profile(user_id=target_uid)
    daily_water_target = float(profile.get("daily_water_target_ml", 2000.0) or 2000.0)

    logs = db.get_hydration_logs(target_date=selected_date, user_id=target_uid)
    total_ml = sum(l.volume_ml for l in logs)

    return {
        "status": "success",
        "date": selected_date.isoformat(),
        "total_ml": round(total_ml, 1),
        "target_ml": round(daily_water_target, 1),
        "glasses_count": round(total_ml / 250.0, 1),
        "target_glasses": round(daily_water_target / 250.0, 1),
        "percentage": min(100.0, round((total_ml / daily_water_target) * 100, 1)) if daily_water_target > 0 else 0.0,
        "logs": [l.model_dump() for l in logs]
    }


@router.post("/api/metrics/hydration")
def add_hydration(
    payload: HydrationCreateIn,
    current_user: AuthUser = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Enregistre un apport hydrique journalier."""
    target_date = payload.date
    if isinstance(target_date, str):
        log_date = date.fromisoformat(target_date[:10])
    elif isinstance(target_date, date):
        log_date = target_date
    else:
        log_date = date.today()

    entry = HydrationLogEntry(
        user_id=current_user.id,
        date=log_date,
        timestamp=datetime.now(timezone.utc).isoformat(),
        volume_ml=payload.volume_ml,
        source=payload.source
    )
    saved = db.insert_hydration_log(entry, user_id=current_user.id)
    invalidate_dashboard_cache(current_user.id)
    total_ml = db.get_daily_hydration_total(target_date=log_date, user_id=current_user.id)

    profile = db.get_user_profile(user_id=current_user.id)
    daily_water_target = float(profile.get("daily_water_target_ml", 2000.0) or 2000.0)

    return {
        "status": "success",
        "entry": saved.model_dump(),
        "total_ml": round(total_ml, 1),
        "target_ml": round(daily_water_target, 1),
        "glasses_count": round(total_ml / 250.0, 1),
        "percentage": min(100.0, round((total_ml / daily_water_target) * 100, 1)) if daily_water_target > 0 else 0.0
    }
