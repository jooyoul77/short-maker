"""#294 코지 도서관 시안 ComfyUI 백엔드 테스트 — 네트워크 0·GPU 0."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "cozy_lofi"))

import generate_library_concepts as g  # noqa: E402
from ai_gateway.adapters.base import ImageResult  # noqa: E402

PIL = pytest.importorskip("PIL.Image")
cv2 = pytest.importorskip("cv2")


def model(mid, installed=True, commercial=True, steps=8):
    return {"id": mid, "kind": "image", "installed": installed, "commercial_ok": commercial,
            "license": "apache-2.0", "default_steps": steps, "missing": []}


ALL = [model("z_image_turbo"), model("flux2_klein_4b", steps=4), model("flux1_schnell", steps=4),
       model("anima", commercial=False), model("illustrious_xl", installed=False, steps=24)]


class FakeAdapter:
    def __init__(self, up=True, fail=()):
        self.up, self.fail, self.calls = up, set(fail), []

    def is_up(self):
        return self.up

    def generate(self, m, req):
        self.calls.append(m["id"])
        if m["id"] in self.fail:
            return ImageResult(ok=False, model=m["id"], error="WorkflowError: boom")
        out = Path(req.out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        PIL.new("RGB", (req.width, req.height), (n := 90 + len(self.calls), 80, 70)).save(out)
        return ImageResult(ok=True, model=m["id"], path=str(out), elapsed_sec=1.5, peak_vram_mb=9000,
                           extra={"steps": m["default_steps"]})


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "OUT_COMFY_DIR", tmp_path / "comfy")
    monkeypatch.setattr(g, "GEMINI_DIR", tmp_path / "gem")
    monkeypatch.setattr(g, "DRIVE_ROOT", tmp_path / "drive")
    monkeypatch.setattr(g, "DRIVE_COMFY_DIR", tmp_path / "drive" / "shorts-queue" / "cozy_concepts_comfy")
    monkeypatch.setattr(g, "_installed_models", lambda: ALL)
    monkeypatch.setattr(g, "_ensure_comfy", lambda a, wait_s=120: a.is_up())
    monkeypatch.delenv("COZY_COMFY_MODEL", raising=False)

    def use(adapter):
        monkeypatch.setattr(g, "_comfy_adapter", lambda url: adapter)
        return adapter
    return tmp_path, use


def report(tmp):
    return json.loads((tmp / "comfy" / "concepts_report.json").read_text(encoding="utf-8"))


def test_default_backend_is_gemini():
    assert g.parse_args([]).backend == "gemini"
    assert g.parse_args(["--backend", "comfyui"]).backend == "comfyui"


def test_choose_model_rules():
    assert g.choose_comfy_model(ALL)["id"] == "z_image_turbo"
    assert g.choose_comfy_model(ALL, prefer="flux1_schnell")["id"] == "flux1_schnell"
    assert g.choose_comfy_model(ALL, env="flux2_klein_4b")["id"] == "flux2_klein_4b"
    assert g.choose_comfy_model(ALL, prefer="flux1_schnell", env="flux2_klein_4b")["id"] == "flux1_schnell"
    no_z = [model("z_image_turbo", installed=False)] + ALL[1:]
    assert g.choose_comfy_model(no_z)["id"] == "flux2_klein_4b"
    only_anima = [model("anima", commercial=False)]
    assert g.choose_comfy_model(only_anima) is None
    assert g.choose_comfy_model(ALL, prefer="illustrious_xl")["id"] == "z_image_turbo"  # 미설치 강제는 무시


def test_no_models_check_rc3(env, monkeypatch, capsys):
    monkeypatch.setattr(g, "_installed_models", lambda: [model("z_image_turbo", installed=False)])
    env[1](FakeAdapter())
    assert g.main(["--comfy-check"]) == 3
    assert "없음" in capsys.readouterr().out


def test_request_fields():
    r = g.comfy_request("spiral", 1, "z_image_turbo", "abc123abc123")
    assert (r.width, r.height, r.seed, r.steps) == (1344, 768, 294, None)
    assert r.prompt == g.PROMPTS["spiral"]
    assert Path(r.out_path).name == "cozy_library_1_spiral_z_image_turbo_abc123abc123_raw.png"


def test_prompts_preserved():
    for t, th in g.THEMES.items():
        assert g.PROMPTS[t] == g.STYLE + "\n\n" + th
        assert not g.FORBIDDEN_RE.search(g.PROMPTS[t])
    assert len(g.PROMPTS) == 3


def test_three_images_flow(env):
    tmp, use = env
    ad = use(FakeAdapter())
    assert g.main(["--backend", "comfyui"]) == 0
    r = report(tmp)
    assert r["schema"] == "cozy_concepts_comfy_v1" and r["model_used"] == "z_image_turbo"
    assert len(r["attempts"]) == 3 and len(r["concepts"]) == 3 and len(ad.calls) == 3
    for c in r["concepts"]:
        assert (c["width"], c["height"]) == (1920, 1080) and Path(c["final_path"]).exists()
    assert r["sheet"] and r["compare_sheet"] is None
    assert any("Gemini 시안 파일 없음" in n for n in r["notes"])
    assert r["drive"]["status"] == "skipped"
    # 재사용: 두 번째 실행은 GPU 0회
    ad.calls.clear()
    assert g.main(["--backend", "comfyui"]) == 0
    assert ad.calls == []


def test_comfy_down(env):
    tmp, use = env
    ad = use(FakeAdapter(up=False))
    assert g.main(["--backend", "comfyui"]) == 3
    assert ad.calls == []
    assert any("ComfyUI 꺼짐" in n for n in report(tmp)["notes"])


def test_fallback_to_next_model(env):
    tmp, use = env
    ad = use(FakeAdapter(fail={"z_image_turbo"}))
    assert g.main(["--backend", "comfyui"]) == 0
    r = report(tmp)
    assert r["model_used"] == "flux2_klein_4b"
    assert r["attempts"][0]["status"] == "fail" and "WorkflowError" in r["attempts"][0]["reason"]
    assert ad.calls == ["z_image_turbo", "flux2_klein_4b", "flux2_klein_4b", "flux2_klein_4b"]


def test_all_models_fail(env):
    tmp, use = env
    use(FakeAdapter(fail={"z_image_turbo", "flux2_klein_4b"}))
    assert g.main(["--backend", "comfyui"]) == 4
    r = report(tmp)
    assert r["concepts"] == [] and r["notes"]


def test_dry_run_no_generation(env, capsys):
    tmp, use = env
    ad = use(FakeAdapter())
    assert g.main(["--backend", "comfyui", "--dry-run"]) == 0
    assert ad.calls == [] and not (tmp / "comfy").exists()
    assert "z_image_turbo" in capsys.readouterr().out


def test_compare_sheet_with_gemini(env):
    tmp, use = env
    use(FakeAdapter())
    gem = tmp / "gem"
    gem.mkdir()
    for n, t in enumerate(g.THEME_ORDER, 1):
        PIL.new("RGB", (1920, 1080), (10, 20, 30)).save(gem / f"cozy_library_{n}_{t}_x_abc_1920x1080.png")
    assert g.main(["--backend", "comfyui"]) == 0
    r = report(tmp)
    assert r["compare_sheet"] and PIL.open(r["compare_sheet"]).size == (1920, 1620)


def test_compare_models(env):
    tmp, use = env
    ad = use(FakeAdapter())
    assert g.main(["--backend", "comfyui", "--compare-models"]) == 0
    r = report(tmp)
    assert r["compare_models"] and PIL.open(r["compare_models"]).size == (1920, 540)
    assert ad.calls.count("flux2_klein_4b") == 1


def test_compare_models_single_model(env, monkeypatch):
    tmp, use = env
    monkeypatch.setattr(g, "_installed_models", lambda: [model("flux1_schnell", steps=4)])
    ad = use(FakeAdapter())
    assert g.main(["--backend", "comfyui", "--compare-models"]) == 0
    r = report(tmp)
    assert r["compare_models"] is None and len(ad.calls) == 3
    assert any("compare_models: null" in n for n in r["notes"])


def test_drive_copy(env):
    tmp, use = env
    use(FakeAdapter())
    (tmp / "drive" / "shorts-queue").mkdir(parents=True)
    assert g.main(["--backend", "comfyui"]) == 0
    d = report(tmp)["drive"]
    assert d["status"] == "copied" and len(d["files"]) == 4


def test_selftest():
    assert g.selftest() == 0
