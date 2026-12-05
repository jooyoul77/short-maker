"""Phase 66: product_short 실제 상품 사진 모드(real_photo_mode) — 네트워크·GPU 불필요."""
from __future__ import annotations

import json

import pytest

from studio.core import timeline
from studio.core.paths import ROOT
from studio.pipeline import ffmpeg as ff
from studio.pipeline import real_photo as rp

RH = {**rp.DEFAULT_RHYTHM, "hook_cut_target_sec": 1.0, "body_cut_target_sec": 1.4}


def _project(durs, subs=None):
    scenes = [{"id": f"s{i + 1:02d}", "narration": "x", "est_seconds": d, "prompt_image": "", "prompt_i2v": "",
               "prompt_source": "draft", "seed": 1, "image": None} for i, d in enumerate(durs)]
    clips = [{"id": f"c{i + 1:03d}", "scene_id": f"s{i + 1:02d}", "kind": "video", "src": "input/x.mp4", "in": 0.0,
              "out": d, "speed": 1.0, "freeze_tail": 0.0, "transition": {"type": "cut", "duration": 0.0}}
             for i, d in enumerate(durs)]
    return {"meta": {"fps": 30, "width": 1080, "height": 1920, "duration": sum(durs)}, "scenes": scenes,
            "clips": clips, "subtitles": subs or [], "export": {}}


@pytest.fixture()
def photos(tmp_path):
    from PIL import Image
    out = []
    for i, size in enumerate([(1600, 1200), (800, 800)]):
        p = tmp_path / f"p{i}.jpg"
        Image.new("RGB", size, (200, 60 * i, 40)).save(p)
        out.append(p)
    return out


def test_preset_file_valid():
    data = json.loads((ROOT / "ai_gateway" / "presets" / "coupang_rhythm.json").read_text(encoding="utf-8"))
    assert data["schema"] == "coupang_rhythm_v1"
    lo, hi = data["hook_cut_sec"]
    assert 0.9 <= lo < hi <= 1.2           # Phase 72: 첫 컷 0.9~1.2초
    lo, hi = data["body_cut_sec"]
    assert 1.2 <= lo < hi <= 1.6           # Phase 72: 본문 1.2~1.6초
    assert data["sfx"]["kind"] == "kitchen_snap"
    assert "focus_detail" in data["motion"]["cycle"]


def test_enabled_requires_images():
    assert not rp.enabled({"real_photo_mode": True})
    assert not rp.enabled({"reference_images": ["a.jpg"]})
    assert rp.enabled({"real_photo_mode": True, "reference_images": ["a.jpg"]})


def test_fit_9x16(photos, tmp_path):
    from PIL import Image
    for bg in ("blur", "white"):
        out = rp.fit_9x16(photos[0], tmp_path / f"o_{bg}.png", bg=bg)
        assert Image.open(out).size == (1080, 1920)


@pytest.mark.parametrize("dur", [1.4, 2.6, 3.3, 4.2, 5.0, 7.7, 12.0])
def test_plan_scene_sum_and_ranges(dur):
    for hook in (True, False):
        fr = rp.plan_scene(dur, 30, RH, hook=hook)
        assert sum(fr) == round(dur * 30)
        assert all(f >= int(rp.MIN_CUT * 30) or len(fr) == 1 for f in fr)
        assert all(f <= round(1.6 * 30) + 9 for f in fr)
        if hook and dur >= 2.5:
            assert 0.9 * 30 <= fr[0] <= 1.2 * 30
        if dur >= 5.0:   # 평균 컷 1.2~1.6초 근처
            assert 0.9 <= dur / len(fr) <= 1.6


def test_plan_scene_prefers_caption_starts():
    fr = rp.plan_scene(4.4, 30, RH, hook=False, cues=[int(1.6 * 30), int(3.0 * 30)])
    bounds = [sum(fr[:k]) for k in range(1, len(fr))]
    assert int(1.6 * 30) in bounds


def test_apply_order_and_expand(photos, tmp_path):
    subs = [{"id": "t001", "start": 0.0, "end": 1.7, "text": "a", "style": "d", "timing_source": "manual"},
            {"id": "t002", "start": 1.7, "end": 3.0, "text": "b", "style": "d", "timing_source": "manual"}]
    p = _project([2.6, 4.2, 3.4], subs)
    # 저장소 밖 tmp 경로는 ROOT 상대 경로로 바꿀 수 없으므로 저장소 안 output/ 에 맞춤 사진을 만든다
    img_dir = ROOT / "output" / "pytest_real_photo"
    ids, warns = rp.apply_order(p, {"real_photo_mode": True, "reference_images": [str(x) for x in photos] + ["nope.jpg"]},
                                img_dir=img_dir)
    assert ids == ["s01", "s02", "s03"]
    assert any("nope.jpg" in w for w in warns)
    assert all(s["mode"] == "real_photo" and s["skip_generate"] for s in p["scenes"])
    assert all(c["kind"] == "still" for c in p["clips"])
    p2, applied, sw = rp.expand(p, RH)
    assert applied == ["s01", "s02", "s03"]
    durs = [timeline.clip_duration(c) for c in p2["clips"]]
    assert abs(sum(durs) - 10.2) < 1e-6
    assert len(sw) == len(p2["clips"]) - 1
    srcs = [c["src"] for c in p2["clips"]]
    assert all(a != b for a, b in zip(srcs, srcs[1:]))      # 사진 2장 이상이면 연속 컷은 다른 사진
    assert all(c.get("kb", {}).get("move") for c in p2["clips"])
    assert all(c.get("_sub") for c in p2["clips"] if "_rp" in c["id"])


def test_expand_noop_without_rp():
    p = _project([2.0, 3.0])
    p2, ids, sw = rp.expand(p)
    assert p2 is p and ids == [] and sw == []


def test_segment_args_kb_filter():
    clip = {"id": "c001", "kind": "still", "src": "x.png", "in": 0.0, "out": 1.5,
            "kb": {"move": "pan_left", "z0": 1.12, "z1": 1.14, "pan": 0.05}}
    args, _ = ff.segment_args(clip, "o.mp4", 1080, 1920, 30)
    fc = args[args.index("-filter_complex") + 1]
    assert "zoompan" in fc and "max(0,min(iw-iw/zoom" in fc
    assert args[args.index("-frames:v") + 1] == "45"


def test_clip_ids_skip_real_photo():
    from types import SimpleNamespace
    from studio.cli import _clip_ids
    p = _project([2.0, 3.0])
    p["scenes"][0]["mode"] = "real_photo"
    for c in p["clips"]:
        c["kind"] = "still"
    assert _clip_ids(SimpleNamespace(all_stills=True, scene=None), p) == ["s02"]
