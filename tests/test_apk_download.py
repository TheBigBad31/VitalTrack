"""Tests de non-régression pour le téléchargement de l'APK Android Health Bridge."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_device_wizard_points_to_api_apk_endpoint():
    wizard_js = (ROOT / "static" / "modules" / "device_wizard.js").read_text(encoding="utf-8")
    assert 'href="/api/downloads/android-bridge"' in wizard_js
    assert 'href="/static/downloads/vitaltrack-health-bridge.apk"' not in wizard_js


def test_sw_skips_apk_and_downloads_interception():
    sw_js = (ROOT / "static" / "sw.js").read_text(encoding="utf-8")
    assert "url.pathname.endsWith('.apk')" in sw_js
    assert "downloads" in sw_js


def test_vercel_json_rewrites_legacy_apk_path_to_api():
    vercel = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    rewrites = vercel.get("rewrites", [])
    sources = [r.get("source") for r in rewrites]
    assert "/static/downloads/vitaltrack-health-bridge.apk" in sources
    legacy_idx = sources.index("/static/downloads/vitaltrack-health-bridge.apk")
    static_idx = sources.index("/static/(.*)")
    assert legacy_idx < static_idx
    assert rewrites[legacy_idx]["destination"] == "/api/index.py?__path=downloads/android-bridge"
