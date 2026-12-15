"""#355 생활 대비 이미지 모듈 테스트 — 네트워크 0·GPU 0."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "studio" / "tools"))

import contrast_visual as cv  # noqa: E402
from ai_gateway.adapters.base import ImageResult  # noqa: E402

PIL = pytest.importorskip("PIL.Image")
SEED = json.loads((ROOT / "docs" / "specs" / "contrast_355_seed.json").read_text(encoding="utf-8"))


def model(mid, installed=True, commercial=True, steps=8):
    return {"id": mid, "kind": "image", "installed": installed, "commercial_ok": commercial,
            "license": "apache-2.0", "default_steps": steps, "missing": []}


ALL = [model("z_image_turbo"), model("flux2_klein_4b", steps=4), model("flux1_schnell", steps=4)]


class FakeAdapter:
    def __init__(self, up=True, fail=()):
        self.up, self.fail, self.calls, self.reqs = up, set(fail), [], []

    def is_up(self):
        return self.up

    def generate(self, m, req):
        self.calls.append(m["id"])
        self.reqs.append(req)
        if m["id"] in self.fail:
            return ImageResult(ok=False, model=m["id"], error="boom")
        out = Path(req.out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        PIL.new("RGB", (req.width, req.height), (120, 110, 100)).save(out)
        return ImageResult(ok=True, model=m["id"], path=str(out), elapsed_sec=1.0)


def spec(**kw):
    d = json.loads(json.dumps(SEED))
    d.update(kw)
    return d


def test_validate_ok():
    assert cv.validate_spec(spec()) == []


def test_validate_violations():
    assert cv.validate_spec(spec(candidates=SEED["candidates"][:2]))
    assert any("headline" in e for e in cv.validate_spec(spec(headline_ko="가" * 17)))
    assert any("숫자" in e for e in cv.validate_spec(spec(summary_ko="99% 독식")))
    s = spec()
    s["candidates"][1]["left_scene_en"] = "a man's hand holding a bill"
    assert any("손" in e for e in cv.validate_spec(s))


def test_assemble_prompt():
    p = cv.assemble_prompt(spec())
    assert "LEFT HALF" in p and "RIGHT HALF" in p and "No text" in p and len(p) <= 1200
    assert p == cv.assemble_prompt(spec())


def test_build_spec_fenced():
    body = {"facts": ["만 원"], "candidates": SEED["candidates"], "chosen": 2, "headline_ko": "만 원으로 뭐가 살까?",
            "summary_ko": "같은 만 원", "badges": {"left_ko": "내 만 원", "right_ko": "상위"}}
    n = []

    def gen(p):
        n.append(1)
        return "설명입니다\n```json\n" + json.dumps(body, ensure_ascii=False) + "\n```\n끝"
    s = cv.build_spec("t", "만 원", "c", generate=gen)
    assert len(n) == 1 and s["chosen"] == 2 and cv.validate_spec(s) == []


def test_generate_plate(tmp_path):
    a = FakeAdapter()
    p, meta = cv.generate_plate("x", spec(), tmp_path, adapter=a, models=ALL)
    assert (a.reqs[0].width, a.reqs[0].height) == (1344, 768) and meta["model"] == "z_image_turbo"
    a = FakeAdapter(fail={"z_image_turbo"})
    _, meta = cv.generate_plate("x", spec(), tmp_path, adapter=a, models=ALL)
    assert meta["model"] == "flux2_klein_4b" and a.calls == ["z_image_turbo", "flux2_klein_4b"]
    with pytest.raises(RuntimeError):
        cv.generate_plate("x", spec(), tmp_path, adapter=FakeAdapter(fail={m["id"] for m in ALL}), models=ALL)


def test_compose_and_check(tmp_path):
    plate = tmp_path / "plate.png"
    # 좌 청색조·우 적색조 플레이트
    im = PIL.new("RGB", (1344, 768), (110, 110, 110))
    PIL.new("RGB", (672, 768), (90, 110, 140))
    from PIL import Image
    im = Image.new("RGB", (1344, 768))
    im.paste((90, 110, 150), (0, 0, 672, 768))
    im.paste((170, 130, 80), (672, 0, 1344, 768))
    im.save(plate)
    for w, h in ((1920, 1080), (1280, 720)):
        out = cv.compose(plate, spec(), w, h, tmp_path)
        assert Image.open(out).size == (w, h)
        assert cv.check_image(out, w, h) == []


def test_selftest_and_dry_run(tmp_path, monkeypatch):
    assert cv.selftest() == 0
    a = FakeAdapter()
    monkeypatch.setattr(cv, "_comfy_adapter", lambda: a)
    rc = cv.main(["--spec", str(ROOT / "docs" / "specs" / "contrast_355_seed.json"), "--out", str(tmp_path),
                  "--dry-run"])
    assert rc == 0 and a.calls == []
