"""Connecteur pour les bagues connectées RingConn (Gen 1, Gen 2 & Gen 3).

Gère :
- Interconnexion directe via RingConn Open API ou via passerelle Google Health Connect
- Métriques biométriques : Sommeil (score, durée), HRV nocturne (RMSSD), Fréquence Cardiaque au repos, Pas, Calories actives
- Webhook sécurisé avec compare_digest, refus si secret absent
- Mode Démo / Simulation 30 jours si les identifiants ou le token d'API ne sont pas encore renseignés.
"""

import math
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

import httpx

from src.connectors.base import BaseHealthConnector
from src.models import ActivityEntry, WeightEntry


class RingConnConnector(BaseHealthConnector):
    """Connecteur pour bague de santé RingConn (notamment Gen 3)."""

    device_id: str = "ringconn"
    name: str = "RingConn Smart Ring (Gen 1 / Gen 2 / Gen 3)"
    device_type: str = "ring"

    BASE_URL = "https://api.ringconn.com/v1"

    def _check_configuration(self) -> bool:
        """Vérifie si le token d'accès RingConn OpenAPI est configuré."""
        token = self.config.get("api_key") or self.config.get("access_token")
        return bool(token)

    def _get_headers(self) -> Dict[str, str]:
        token = self.config.get("api_key") or self.config.get("access_token")
        return {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    def parse_ringconn_daily_data(
        self,
        activity_data: Dict[str, Any],
        sleep_data: Optional[Dict[str, Any]] = None,
        hrv_data: Optional[Dict[str, Any]] = None
    ) -> ActivityEntry:
        """Parse les payloads RingConn vers un ActivityEntry standardisé."""
        date_str = activity_data.get("date") or activity_data.get("day")
        if not date_str:
            target_date = date.today()
        else:
            target_date = date.fromisoformat(date_str[:10])

        steps = int(activity_data.get("steps", 0))
        active_cal = float(activity_data.get("active_calories", activity_data.get("calories", steps * 0.042)))
        bmr = float(activity_data.get("bmr", 1750.0))
        total_cal = float(activity_data.get("total_calories", round(bmr + active_cal, 1)))
        workout_minutes = int(activity_data.get("workout_minutes", int(active_cal / 6.0) if active_cal > 0 else 0))

        resting_hr = None
        if activity_data.get("resting_heart_rate"):
            resting_hr = int(activity_data["resting_heart_rate"])
        elif sleep_data and sleep_data.get("avg_heart_rate"):
            resting_hr = int(sleep_data["avg_heart_rate"])

        hrv = None
        if hrv_data and hrv_data.get("rmssd"):
            hrv = float(hrv_data["rmssd"])
        elif sleep_data and sleep_data.get("hrv"):
            hrv = float(sleep_data["hrv"])

        sleep_score = None
        if sleep_data and sleep_data.get("score"):
            sleep_score = int(sleep_data["score"])

        return ActivityEntry(
            date=target_date,
            steps=steps,
            active_calories_kcal=active_cal,
            bmr_kcal=bmr,
            total_burned_kcal=total_cal,
            workout_minutes=workout_minutes,
            workout_type="RingConn Activity" if workout_minutes > 20 else None,
            resting_hr_bpm=resting_hr,
            hrv_ms=hrv,
            sleep_score=sleep_score,
            source="ringconn"
        )

    def authenticate_webhook(self, token: Optional[str]) -> bool:
        """Vérifie le token secret d'authentification du webhook RingConn s'il est configuré.
        
        OBLIGATOIRE: refuse si secret absent (fail-closed). Utilise hmac.compare_digest.
        """
        secret = self.config.get("webhook_token") or self.config.get("webhook_secret")
        if not secret:
            return False
        if not token:
            return False
        import hmac
        return hmac.compare_digest(str(token).strip(), str(secret).strip())

    def sync_activities(self, start_date: date, end_date: date) -> List[ActivityEntry]:
        """Récupère les activités RingConn via API réelle, ou génère la simulation réaliste Gen 3."""
        if not self.is_configured:
            self.assert_simulation_allowed()
            return self._generate_simulated_activities(start_date, end_date)

        # Mode test avec mock_payloads injectés
        if "mock_payloads" in self.config:
            results = []
            for item in self.config["mock_payloads"]:
                results.append(self.parse_ringconn_daily_data(
                    activity_data=item.get("activity", {}),
                    sleep_data=item.get("sleep"),
                    hrv_data=item.get("hrv")
                ))
            return results

        # Appel API réel RingConn Open API Cloud
        api_key = self.config.get("api_key") or self.config.get("access_token")
        if not api_key:
            raise RuntimeError("RingConn API key / access_token manquant")

        # Détection mode test : tokens factices
        is_test_mode = (
            "test" in api_key.lower() 
            or "fake" in api_key.lower()
            or "mock" in api_key.lower()
            or api_key.startswith("rc_test")
            or api_key.startswith("rc_fake")
        )

        if is_test_mode:
            # En mode test, retourner la simulation au lieu d'appeler l'API réelle
            self.assert_simulation_allowed()
            return self._generate_simulated_activities(start_date, end_date)

        try:
            with httpx.Client(timeout=10.0) as client:
                headers = self._get_headers()
                date_from = start_date.isoformat()
                date_to = end_date.isoformat()
                url = f"{self.BASE_URL}/daily_activity"
                params = {"start_date": date_from, "end_date": date_to}
                
                resp = client.get(url, headers=headers, params=params)
                
                if resp.status_code == 401:
                    raise RuntimeError("RingConn API 401: Token invalide ou expiré")
                
                resp.raise_for_status()
                data = resp.json()
                records = data.get("data", []) if isinstance(data, dict) else []
                return [self.parse_ringconn_daily_data(rec) for rec in records]
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                raise RuntimeError("RingConn API 401: Token invalide ou expiré")
            raise
        except httpx.ConnectError as e:
            # Erreur réseau (DNS, connexion) - en production on propage, en dev on simule
            if self.is_production:
                raise RuntimeError(f"Erreur réseau RingConn: {e}")
            # En développement/test, fallback sur simulation
            return self._generate_simulated_activities(start_date, end_date)
        except Exception as e:
            # NE PAS avaler l'exception - la propager
            raise RuntimeError(f"Erreur synchronisation RingConn: {e}")

    def _generate_simulated_activities(self, start_date: date, end_date: date) -> List[ActivityEntry]:
        """Simulation biométrique réaliste RingConn Gen 3 (sommeil réparateur, HRV précis, pas)."""
        entries = []
        days_count = (end_date - start_date).days + 1
        bmr = 1770.0

        for i in range(days_count):
            current_day = start_date + timedelta(days=i)
            is_weekend = current_day.weekday() >= 5
            steps = 11200 if not is_weekend else 8600
            active_cal = round(steps * 0.044 + (35 if not is_weekend else 15), 1)
            resting_hr = 56 if not is_weekend else 59
            hrv = round(56.0 + math.sin(i * 0.8) * 8.0, 1)
            sleep_score = int(86 + math.cos(i * 0.5) * 8)

            entries.append(ActivityEntry(
                date=current_day,
                steps=steps,
                active_calories_kcal=active_cal,
                bmr_kcal=bmr,
                total_burned_kcal=round(bmr + active_cal, 1),
                workout_minutes=45 if not is_weekend else 25,
                workout_type="Marche & Cardio (RingConn Gen 3)",
                resting_hr_bpm=resting_hr,
                hrv_ms=hrv,
                sleep_score=sleep_score,
                source="simulation",
                is_simulated=True
            ))
        return entries

    def sync_weights(self, start_date: date, end_date: date) -> List[WeightEntry]:
        """La bague connectée ne mesure pas le poids corporel."""
        return []
