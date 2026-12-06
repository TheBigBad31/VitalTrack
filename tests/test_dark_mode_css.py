"""Tests de non-régression pour le mode sombre des champs de formulaire (Tailwind + theme.css)."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_tailwind_contains_dark_input_background():
    tw_css = (ROOT / "static" / "modules" / "tailwind.min.css").read_text(encoding="utf-8")
    assert "13132b" in tw_css.lower(), (
        "bg-[#13132B] doit être compilé dans static/modules/tailwind.min.css (relancer npm run build:css)."
    )


def test_theme_css_enforces_dark_form_controls():
    theme_css = (ROOT / "static" / "modules" / "theme.css").read_text(encoding="utf-8")
    assert "color-scheme: dark;" in theme_css
    assert "select option" in theme_css
    assert "-webkit-autofill" in theme_css
