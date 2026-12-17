"""벤치마크 A안 「비 오는 다락방 창가」 파이프라인 테스트 (2026-12-18) — 네트워크 0·GPU 0·ComfyUI 0.

검사하는 계약
  · BGM 프리셋 `rain_attic_sleep`: 64 BPM·드럼 없음·빗소리 1.4·−18 LUFS + 긴 루프에서 구간이 길어지는가
  · 메타: 소문자 문장형 훅 + 괄호 소리 목록, AI 고지 한 줄, `[NO AI]` 금지
  · 썸네일: 소문자 감성 문구 + A안 장면 프롬프트·시드
  · 쇼츠: 45~90초 허용, 화면 자막에 광고 문구 없음
  · 8시간 조립: 유닛 길이·반복 횟수·copy 반복 ffmpeg 명령
"""
import shutil
from argparse import Namespace
from pathlib import Path

import numpy as np
import pytest

from cozy_lofi import make_cozy317_thumb as T
from cozy_lofi import metadata_en as M
from cozy_lofi import rain_attic_ep as R
from cozy_lofi import short_ep as S
from cozy_lofi.audio import make_lofi_bgm as B

PIL = pytest.importorskip("PIL.Image")


# ---------------------------------------------------------------- BGM
def test_rain_attic_preset():
    cfg = B.resolve_settings(Namespace(preset="rain_attic_sleep"))
    assert cfg["bpm"] == 64.0 and cfg["no_drums"] is True and cfg["style"] == "lofi"
    assert cfg["rain"] == 1.4 and cfg["vinyl"] == 0.30 and cfg["night"] == 0.25 and cfg["music"] == 0.85
    assert cfg["lufs"] == -18.0 and cfg["drums"] == 0.0 and cfg["fire"] == 0.5


def test_print_preset_cli():
    import subprocess
    import sys
    r = subprocess.run([sys.executable, str(Path(B.__file__)), "--print-preset", "rain_attic_sleep"],
                       capture_output=True, text=True)
    assert r.returncode == 0 and '"bpm": 64.0' in r.stdout and '"no_drums": true' in r.stdout


def test_long_loop_segments_get_longer():
    assert B.seg_scale_for(3) == 1.0 and B.seg_scale_for(8) == 1.5 and B.seg_scale_for(20) == 2.0
    rng = np.random.default_rng(7)
    short = B.plan_song(3, 64.0, rng, drums_on=False)
    long = B.plan_song(12, 64.0, np.random.default_rng(7), drums_on=False)
    assert long.bars % 4 == 0 and long.bars > short.bars
    assert max(s.bars for s in long.segments) >= 40          # 8분 이상은 한 구간이 40마디 이상
    assert all(s.bars % 8 == 0 for s in long.segments[1:-1])
    assert abs(sum(s.bars for s in long.segments) - long.bars) == 0


# ---------------------------------------------------------------- 메타
def test_meta_format_a_title():
    md = M.build_meta("rain_attic_8h")
    title = md.splitlines()[1]
    assert title.startswith("it's raining on the attic window")
    assert title.endswith("(cozy lofi, soft rain & fireplace, 8 hours)")
    assert title[:1].islower() and "rain" in title and "hours" in title
    assert "AI-supported composition, human-led creative direction and editing." in md
    assert "NO AI" not in md and "no ai" not in md.lower()
    import youtube_uploader as yu
    assert yu.validate_meta(yu.parse_meta(md)) == []


def test_meta_hook_and_hours_swap():
    a = M.build_meta("rain_attic_8h", hook="nothing else is expected of you tonight")
    assert a.splitlines()[1].startswith("nothing else is expected of you tonight...")
    assert M.build_meta("rain_attic_8h", hours=3).splitlines()[1].endswith("3 hours)")
    assert M.build_meta("rain_attic_8h", hours=1).splitlines()[1].endswith("1 hour)")


def test_title_rules_catch_bad_titles():
    assert M.title_problems("Rain On The Window (8 hours)")           # 대문자 시작 금지
    assert M.title_problems("rain [NO AI] on the window (8 hours)")   # NO AI 금지
    assert M.title_problems("비 오는 다락방 (8 hours)")                    # 한글 금지
    assert not M.title_problems("rain on the attic window… (cozy lofi, 8 hours)")


# ---------------------------------------------------------------- 썸네일·장면
def test_thumb_scene_rain_attic():
    sc = T.SCENES["rain_attic"]
    assert sc["lower"] is True and sc["title"] == "rainy attic"
    spec = T.scene_spec("rain_attic")
    assert spec["seed"] == 318 and spec["size"] == [1344, 768] and spec["model"] == "z_image_turbo"
    p = spec["prompt"].lower()
    for w in ("rain", "window", "attic", "voxel", "no text", "no people", "no hands"):
        assert w in p, w


def test_title_words_limits():
    assert T.title_words("rainy attic", T.MAX_WORDS_LOWER) == 2
    assert T.title_words("Silent Forest Path") == 3
    with pytest.raises(ValueError):
        T.title_words("a b c d")
    with pytest.raises(ValueError):
        T.title_words("one two three four five six seven", T.MAX_WORDS_LOWER)


def test_thumb_build_lowercase(tmp_path):
    src = tmp_path / "scene.png"
    PIL.new("RGB", (640, 360), (40, 60, 90)).save(src)
    out = tmp_path / "thumb.png"
    rep = T.build((0.5, 0.54, 0.80), "Rainy Attic", src, out, None, True)
    assert rep["title"] == "rainy attic" and rep["lower"] is True
    assert out.is_file() and rep["size"] == [1280, 720]
    assert rep["cat_bbox"] is None and rep["overlap"] is False


# ---------------------------------------------------------------- 쇼츠
def test_shorts_allow_45_to_90():
    assert (S.MIN_SEC, S.MAX_SEC) == (15.0, 90.0)


def test_short_texts_have_no_ad_copy():
    for _, top, bottom in R.SHORTS:
        assert "on our channel" not in (top + bottom).lower()
        assert len(top) < 60 and len(bottom) < 80


def test_short_meta_rain_attic():
    md = S.build_short_meta("https://www.youtube.com/watch?v=xxxxxxxxxxx", "rain_attic_8h")
    assert "Full 8-hour version" in md and "https://" in md
    assert "AI-supported composition" in md and "NO AI" not in md
    plain = S.build_short_meta(key="rain_attic_8h")
    assert "https://" not in plain and "AI-supported composition" in plain


# ---------------------------------------------------------------- 8시간 조립
def test_unit_and_long_plan():
    assert abs(R.unit_seconds(8.083333) - 45.5) < 0.01
    reps, total = R.plan_long(480.0, 45.5)
    assert total == 28800.0 and reps * 45.5 >= total and reps * 45.5 - total < 45.5


def test_ffmpeg_commands_copy_loop():
    v = R.unit_cmd(Path("c.mp4"), Path("u.mp4"), 8.083333)
    assert v.count("-i") == R.UNIT_COPIES + 1 and v[-1] == "u.mp4"
    assert "xfade=transition=fade" in " ".join(v) and "-crf" in v
    x, a, m = R.long_cmds(Path("u.mp4"), Path("b.wav"), Path("v.mp4"), Path("a.m4a"), Path("o.mp4"), 28800.0, 633)
    assert "-stream_loop" in x and "copy" in x and "-an" in x
    assert a[a.index("-stream_loop") + 1] == "-1" and "aac" in a
    assert m[m.index("-c") + 1] == "copy" and "-shortest" in m


def test_long_paths():
    assert R.long_path(480).name == "cozy_rain_attic_8h.mp4"
    assert R.long_path(180).name == "cozy_rain_attic_180min.mp4"
    assert R.meta_path(480).name == "cozy_rain_attic_480min_meta.txt"


def test_image_loop_is_seamless(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg 없음")
    import cv2
    img = tmp_path / "scene.png"
    cv2.imwrite(str(img), np.full((360, 640, 3), 80, np.uint8))
    out = tmp_path / "loop.mp4"
    R.build_image_loop(img, out, sec=1.0, fps=12)
    assert out.is_file() and abs(R.dur(out) - 1.0) < 0.2


def test_episode_selftest():
    assert R.selftest() == 0


def test_generate_scene_uses_prompt_and_seed(tmp_path, monkeypatch):
    """`scene` 모드가 A안 프롬프트·시드·크기를 ComfyUI 요청에 그대로 넘기는지(가짜 어댑터)."""
    import sys
    from pathlib import Path as P
    root = P(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "cozy_lofi"))
    import generate_cozy315_concepts as k                      # noqa: E402
    from ai_gateway.adapters.base import ImageResult           # noqa: E402

    calls = {}

    class FakeAdapter:
        def is_up(self):
            return True

        def generate(self, model, req):
            calls.update(model=model["id"], prompt=req.prompt, seed=req.seed,
                         size=(req.width, req.height))
            p = tmp_path / "raw.png"
            PIL.new("RGB", (req.width, req.height), (60, 80, 100)).save(p)
            return ImageResult(ok=True, model=model["id"], path=str(p), elapsed_sec=1.0)

    monkeypatch.setattr(k, "_installed_models", lambda: [
        {"id": "z_image_turbo", "kind": "image", "installed": True, "commercial_ok": True, "default_steps": 8}])
    monkeypatch.setattr(k, "_comfy_url", lambda: "http://127.0.0.1:8188")
    monkeypatch.setattr(k, "_comfy_adapter", lambda url: FakeAdapter())
    monkeypatch.setattr(R, "IMAGE", tmp_path / "scene.png")
    monkeypatch.setattr(R, "OUT", tmp_path)
    out = R.generate_scene()
    assert out.is_file() and out == tmp_path / "scene.png"
    assert calls["model"] == "z_image_turbo" and calls["seed"] == 318 and calls["size"] == (1344, 768)
    assert calls["prompt"] == T.SCENES["rain_attic"]["prompt"]
    assert R.generate_scene() == out           # 이미 있으면 재사용(생성 0회)
