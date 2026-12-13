"""#292 도서관+동물 Gemini 시안 생성기 — 네트워크 0회(가짜 transport)."""
import base64
import importlib.util
import json
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "cozy_lofi" / "generate_library_concepts.py"
spec = importlib.util.spec_from_file_location("gen_lib_concepts", SRC)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

PNG_B64 = base64.b64encode(b"fakepng-bytes").decode()
OK = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": PNG_B64}}]}}]}


@pytest.fixture
def env(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(g, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(g, "DRIVE_ROOT", tmp_path / "nodrive")
    monkeypatch.setattr(g, "DRIVE_DIR", tmp_path / "nodrive" / "cozy")
    monkeypatch.setattr(g, "api_key", lambda: "AIzaFAKEKEY0123456789abcdef")
    monkeypatch.setattr(g, "_get", lambda *a, **k: (200, {"models": []}))
    monkeypatch.setattr(g, "_sleep", lambda s: calls.append(("sleep", s)))
    monkeypatch.setattr(g, "convert_1920", lambda raw, out: (out.write_bytes(raw), {"resized": False, "reason": "t"})[1])
    monkeypatch.setattr(g, "make_sheet", lambda f, o: False)
    monkeypatch.setattr(g, "image_size", lambda p: (1920, 1080))
    return calls


def set_post(monkeypatch, responses, seen=None):
    it = iter(responses)

    def fake(url, headers, body, timeout):
        if seen is not None:
            seen.append((url, body))
        return next(it)
    monkeypatch.setattr(g, "_post", fake)


def test_prompts():
    assert len(g.PROMPTS) == 3
    for p in g.PROMPTS.values():
        for s in ("16:9", "no text", "no hands", "no people"):
            assert s in p
        assert not g.FORBIDDEN_RE.search(p)
    assert g.FORBIDDEN_RE.search("a hand holding a cup")
    assert g.PROMPTS["spiral"] == g.STYLE + "\n\n" + g.THEMES["spiral"]


def test_build_body():
    b = g.build_body("P")
    assert b["generationConfig"]["responseModalities"] == ["TEXT", "IMAGE"]
    assert b["generationConfig"]["imageConfig"]["aspectRatio"] == "16:9"
    assert b["contents"][0]["parts"][0]["text"] == "P"


def test_choose_model():
    mj = {"models": [
        {"name": "models/gemini-3-pro-image", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-flash-image", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3-flash-image", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/imagen-x-image", "supportedGenerationMethods": ["predict"]},
        {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
    ]}
    assert g.choose_model(mj)[0] == "gemini-3-flash-image"
    assert g.choose_model(mj, env="my-model")[0] == "my-model"
    assert g.choose_model(mj, arg="a")[0] == "a"
    assert g.choose_model({}) == list(g.DEFAULT_CHAIN)


def test_parse_image():
    assert g.parse_image(OK)[0] == (b"fakepng-bytes", "image/png")
    snake = {"candidates": [{"content": {"parts": [{"inline_data": {"mime_type": "image/jpeg", "data": PNG_B64}}]}}]}
    assert g.parse_image(snake)[0] == (b"fakepng-bytes", "image/jpeg")


def test_parse_no_image():
    img, why = g.parse_image({"candidates": [{"finishReason": "IMAGE_SAFETY",
                                              "content": {"parts": [{"text": "sorry"}]}}]})
    assert img is None and "IMAGE_SAFETY" in why
    assert g.parse_image({})[0] is None


def test_retry_429_then_ok(env, monkeypatch):
    set_post(monkeypatch, [(429, {}), (200, OK)])
    rc = g.main(["--theme", "spiral", "--force"])
    rep = json.loads((g.OUT_DIR / "concepts_report.json").read_text(encoding="utf-8"))
    assert rc == 0
    assert len(rep["attempts"]) == 2 and ("sleep", 5) in env
    assert "AIzaFAKEKEY0123456789abcdef" not in json.dumps(rep)


def test_quota_stop(env, monkeypatch):
    seen = []
    set_post(monkeypatch, [(429, {}), (429, {}), (200, OK)], seen)
    rc = g.main(["--force"])
    rep = json.loads((g.OUT_DIR / "concepts_report.json").read_text(encoding="utf-8"))
    assert rc == 4 and len(seen) == 2
    assert any("quota" in n for n in rep["notes"])
    assert any("greenhouse" in n and "건너뜀" in n for n in rep["notes"])
    assert "AIzaFAKEKEY0123456789abcdef" not in json.dumps(rep)


def test_imageconfig_400_retry(env, monkeypatch):
    seen = []
    set_post(monkeypatch, [(400, {"error": {"message": "Unknown name imageConfig"}}), (200, OK)], seen)
    assert g.main(["--theme", "nordic", "--force"]) == 0
    assert "imageConfig" in seen[0][1]["generationConfig"]
    assert "imageConfig" not in seen[1][1]["generationConfig"]
    assert seen[1][1]["generationConfig"]["responseModalities"] == ["TEXT", "IMAGE"]


def test_model_not_found_next(env, monkeypatch):
    seen = []
    set_post(monkeypatch, [(404, {"error": {"message": "models/x not found"}}), (200, OK)], seen)
    assert g.main(["--theme", "spiral", "--force"]) == 0
    assert seen[0][0] != seen[1][0]


def test_all_three_and_reuse(env, monkeypatch):
    set_post(monkeypatch, [(200, OK)] * 3)
    assert g.main([]) == 0
    assert len(list(g.OUT_DIR.glob("*_1920x1080.png"))) == 3
    seen = []
    set_post(monkeypatch, [], seen)       # 재호출하면 StopIteration
    assert g.main([]) == 0 and seen == []


def test_fit():
    assert g.fit_1920x1080((1344, 768))[1] == (1920, 1080)
    assert g.fit_1920x1080((1024, 1024)) == ((0, 224, 1024, 800), (1920, 1080))
    assert g.fit_1920x1080((1920, 1080))[0] == (0, 0, 1920, 1080)


def test_dry_run(env, monkeypatch, tmp_path):
    def boom(*a, **k):
        raise AssertionError("API 호출 금지")
    monkeypatch.setattr(g, "_post", boom)
    monkeypatch.setattr(g, "_get", boom)
    assert g.main(["--dry-run"]) == 0
    assert not g.OUT_DIR.exists()


def test_selftest_without_key(monkeypatch):
    monkeypatch.setattr(g, "api_key", lambda: None)
    assert g.main(["--selftest"]) == 0


def test_no_key(monkeypatch):
    monkeypatch.setattr(g, "api_key", lambda: None)
    assert g.main([]) == 2
