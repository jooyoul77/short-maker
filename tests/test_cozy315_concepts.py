"""#315 코지 시안 시안 생성기 테스트 — 네트워크 0·GPU 0."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "cozy_lofi"))

import generate_cozy315_concepts as k  # noqa: E402
from ai_gateway.adapters.base import ImageResult  # noqa: E402

PIL = pytest.importorskip("PIL.Image")


def model(mid, installed=True, commercial=True, steps=8):
    return {"id": mid, "kind": "image", "installed": installed, "commercial_ok": commercial,
            "license": "apache-2.0", "default_steps": steps, "missing": []}


ALL = [model("z_image_turbo"), model("flux2_klein_4b", steps=4), model("flux1_schnell", steps=4),
       model("anima", commercial=False)]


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
        PIL.new("RGB", (req.width, req.height), (90 + len(self.calls), 80, 70)).save(out)
        return ImageResult(ok=True, model=m["id"], path=str(out), elapsed_sec=1.5, peak_vram_mb=9000,
                           extra={"steps": m["default_steps"]})


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(k, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(k, "DRIVE_DIR", tmp_path / "drive" / "shorts-queue" / "cozy_lofi_315")
    (tmp_path / "drive" / "shorts-queue").mkdir(parents=True)
    monkeypatch.setattr(k, "_installed_models", lambda: ALL)
    monkeypatch.setattr(k, "_comfy_url", lambda: "http://127.0.0.1:8188")
    monkeypatch.setattr(k, "_ensure_comfy", lambda a, wait_s=120: a.is_up())
    monkeypatch.delenv("COZY315_COMFY_MODEL", raising=False)

    def use(adapter):
        monkeypatch.setattr(k, "_comfy_adapter", lambda url: adapter)
        return adapter
    return tmp_path, use


def report(tmp):
    return json.loads((tmp / "out" / "cozy315_report.json").read_text(encoding="utf-8"))


def test_parse_args_comfy_only():
    a = k.parse_args([])
    assert not hasattr(a, "backend") and a.comfy_model is None


def test_prompts_fixed_and_clean():
    assert tuple(k.PROMPTS) == k.THEME_ORDER and len(k.PROMPTS) == 3
    for t in k.THEME_ORDER:
        assert k.PROMPTS[t] == k.STYLE + "\n\n" + k.THEMES[t]
        assert not k.FORBIDDEN_RE.search(k.PROMPTS[t])


def test_no_banned_theme():
    assert k.THEME_ORDER == ("forest", "greenhouse", "observatory")
    assert not any("kyoto" in p.lower() or "교토" in p for p in k.PROMPTS.values())


def test_choose():
    assert k._choose(ALL, None, None)["id"] == "z_image_turbo"
    no_z = [model("z_image_turbo", installed=False)] + ALL[1:]
    assert k._choose(no_z, None, None)["id"] == "flux2_klein_4b"
    none = [model(i, installed=False) for i in k.CHAIN]
    assert k._choose(none, None, None) is None


def test_comfy_request():
    r = k.comfy_request("forest", 1, "z_image_turbo", "abc123abc123")
    assert (r.width, r.height, r.seed) == (1344, 768, 315)
    assert r.steps is None and r.prompt == k.PROMPTS["forest"]
    assert Path(r.out_path).name == "cozy315_1_forest_z_image_turbo_abc123abc123_raw.png"


def test_three_flow(env):
    tmp, use = env
    ad = use(FakeAdapter())
    assert k.main([]) == 0
    r = report(tmp)
    assert r["schema"] == "cozy315_concepts_v1" and r["seed"] == 315
    assert len(r["concepts"]) == 3 and len(r["attempts"]) == 3 and len(ad.calls) == 3
    for c in r["concepts"]:
        assert Path(c["final_path"]).exists() and (c["width"], c["height"]) == (1920, 1080)
    assert r["sheet"] and Path(r["sheet"]).exists()
    assert r["drive"]["status"] == "copied" and len(r["drive"]["files"]) == 4
    # 재사용: 두 번째 실행은 GPU 0회
    assert k.main([]) == 0 and len(ad.calls) == 3


def test_comfy_down(env):
    tmp, use = env
    ad = use(FakeAdapter(up=False))
    assert k.main([]) == 3
    assert ad.calls == []
    assert any("ComfyUI 꺼짐" in n for n in report(tmp)["notes"])


def test_fallback(env):
    tmp, use = env
    ad = use(FakeAdapter(fail={"z_image_turbo"}))
    assert k.main([]) == 0
    r = report(tmp)
    assert ad.calls == ["z_image_turbo", "flux2_klein_4b", "flux2_klein_4b", "flux2_klein_4b"]
    assert r["attempts"][0]["status"] == "fail" and r["attempts"][0]["reason"]
    assert r["model_used"] == "flux2_klein_4b"


def test_all_fail(env):
    tmp, use = env
    use(FakeAdapter(fail={"z_image_turbo", "flux2_klein_4b"}))
    assert k.main([]) in (3, 4)


def test_dry_run(env):
    tmp, use = env
    ad = use(FakeAdapter())
    assert k.main(["--dry-run"]) == 0
    assert ad.calls == [] and not (tmp / "out").exists()


def test_selftest_with_comfy_down(env):
    _, use = env
    use(FakeAdapter(up=False))
    assert k.main(["--selftest"]) == 0


def test_drive_missing(env, monkeypatch):
    tmp, use = env
    use(FakeAdapter())
    monkeypatch.setattr(k, "DRIVE_DIR", tmp / "nodrive" / "shorts-queue" / "cozy_lofi_315")
    assert k.main([]) == 0
    d = report(tmp)["drive"]
    assert d["status"] == "skipped" and d["reason"]
