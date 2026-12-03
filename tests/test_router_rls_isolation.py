"""Tests de régression pour l'isolation SQL/RLS des routeurs (BALI-328)."""
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient


def test_no_cursor_execute_in_routers():
    """Aucun routeur ne doit exécuter de SQL brut via cursor.execute."""
    routers_dir = Path(__file__).resolve().parent.parent / "src" / "routers"
    offenders = []
    for path in sorted(routers_dir.glob("*.py")):
        content = path.read_text(encoding="utf-8")
        if "cursor.execute" in content:
            offenders.append(path.name)
    assert offenders == [], f"cursor.execute détecté dans src/routers/: {offenders}"


def test_health_connect_diagnostics_propagates_user_id(tmp_path):
    """GET /api/devices/health-connect/diagnostics propage user_id à get_connection."""
    from src.app import app
    from src.auth import AuthUser
    from src.db import Database
    from src.routers.devices import get_current_user, get_db

    db = Database(db_path=str(tmp_path / "test_rls.db"))
    calls = []
    orig_get_conn = db.devices.get_connection

    def tracked_get_connection(*args, **kwargs):
        calls.append(kwargs.get("user_id"))
        return orig_get_conn(*args, **kwargs)

    db.devices.get_connection = tracked_get_connection
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: AuthUser(
        id=42, uuid="u-42", email="u42@example.com", name="User 42"
    )
    try:
        client = TestClient(app)
        res = client.get("/api/devices/health-connect/diagnostics")
        assert res.status_code == 200
        assert 42 in calls
    finally:
        app.dependency_overrides.clear()
