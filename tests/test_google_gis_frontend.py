"""Tests de non-régression pour le chargement Google Identity Services (GIS) côté frontend et SW."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_auth_js_handles_async_gis_loading():
    auth_js = (ROOT / "static" / "modules" / "auth.js").read_text(encoding="utf-8")

    assert "_gsiInitializedClientId" in auth_js
    assert "_gsiRetryTimer" in auth_js
    assert 'accounts.google.com/gsi/client' in auth_js
    assert "addEventListener('load'" in auth_js
    assert "google.accounts.id.initialize" in auth_js
    assert "google.accounts.id.renderButton" in auth_js


def test_sw_js_ignores_cross_origin_requests():
    sw_js = (ROOT / "static" / "sw.js").read_text(encoding="utf-8")

    fetch_idx = sw_js.index("self.addEventListener('fetch'")
    origin_guard_idx = sw_js.index("url.origin !== self.location.origin", fetch_idx)
    api_branch_idx = sw_js.index("url.pathname.startsWith('/api/')", fetch_idx)

    assert origin_guard_idx < api_branch_idx, (
        "Le Service Worker doit ignorer les requêtes cross-origin (ex: Google GIS) "
        "avant toute interception réseau/cache."
    )
