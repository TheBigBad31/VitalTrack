import json
from pathlib import Path


def test_vercel_json_gis_headers():
    vercel_path = Path(__file__).resolve().parent.parent / "vercel.json"
    data = json.loads(vercel_path.read_text(encoding="utf-8"))

    catch_all_blocks = [
        block for block in data.get("headers", []) if block.get("source") == "/(.*)"
    ]
    assert catch_all_blocks, "Expected a '/(.*)' headers block in vercel.json"

    headers = {h["key"]: h["value"] for h in catch_all_blocks[0]["headers"]}

    csp = headers.get("Content-Security-Policy", "")
    style_src_part = next(
        (part.strip() for part in csp.split(";") if part.strip().startswith("style-src")),
        "",
    )
    assert "https://accounts.google.com" in style_src_part, (
        f"Expected https://accounts.google.com in style-src, got: {style_src_part}"
    )

    assert headers.get("Cross-Origin-Opener-Policy") == "same-origin-allow-popups"


def test_vercel_json_static_cache_control_missing_v():
    vercel_path = Path(__file__).resolve().parent.parent / "vercel.json"
    data = json.loads(vercel_path.read_text(encoding="utf-8"))

    static_blocks = [
        block for block in data.get("headers", []) if block.get("source") == "/static/(.*)"
    ]
    assert len(static_blocks) == 2, f"Expected 2 '/static/(.*)' blocks, got {len(static_blocks)}"

    immutable_block, fallback_block = static_blocks
    assert immutable_block.get("has") == [{"type": "query", "key": "v"}]
    assert fallback_block.get("missing") == [{"type": "query", "key": "v"}]
