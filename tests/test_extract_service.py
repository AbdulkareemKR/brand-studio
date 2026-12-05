"""API tests for the brand.sadaorg.com backend (Flask test client, no network, no OpenAI key)."""

import io
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BRAND_DATA", str(tmp_path / "packs"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    sys.modules.pop("extract_service", None)
    import extract_service

    extract_service.rate.clear()
    return extract_service.app.test_client()


def lockup_png():
    # opaque white-paper export
    im = Image.new("RGBA", (400, 120), (255, 255, 255, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([20, 40, 220, 80], fill=(0x12, 0x1E, 0x3C, 255))
    d.rectangle([300, 20, 380, 100], fill=(0x35, 0xCA, 0x66, 255))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def test_health_reports_no_ai_without_key(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.get_json() == {"ok": True, "ai": False}


def test_extract_returns_palette_previews_and_a_downloadable_pack(client):
    r = client.post(
        "/api/extract",
        data={"logo": (io.BytesIO(lockup_png()), "logo.png", "image/png")},
    )
    assert r.status_code == 200, r.get_data(as_text=True)
    d = r.get_json()
    assert d["ok"] is True
    # most saturated swatch = the green symbol (the palette sampler quantizes colours slightly)
    primary = tuple(int(d["primary"][i : i + 2], 16) for i in (1, 3, 5))
    assert all(abs(a - b) <= 12 for a, b in zip(primary, (0x35, 0xCA, 0x66))), d[
        "primary"
    ]
    assert set(d["previews"]) == {
        "logo",
        "logo_white",
        "mark",
        "mark_white",
        "app_badge",
    }
    assert all(v.startswith("data:image/png;base64,") for v in d["previews"].values())

    z = client.get(d["download"])
    assert z.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(z.data)).namelist()
    assert (
        "brand-assets/palette.json" in names and "brand-assets/mark-navy.png" in names
    )


def test_extract_rejects_bad_uploads(client):
    assert client.post("/api/extract", data={}).status_code == 400
    r = client.post(
        "/api/extract",
        data={"logo": (io.BytesIO(b"<svg/>"), "logo.svg", "image/svg+xml")},
    )
    assert r.status_code == 415
    r = client.post(
        "/api/extract",
        data={"logo": (io.BytesIO(b"not an image"), "logo.png", "image/png")},
    )
    assert r.status_code == 400
