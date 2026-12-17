"""시안 -> 영상 직행 조립기(`scripts/sian_to_video.py`) 단위 테스트.

GPU·TTS·ffmpeg 없이 도는 부분만 검사한다: 시안 파싱, 그림 고르기, 자막 PNG, 켄번즈 필터, SRT, dry-run 게이트.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sian_to_video", ROOT / "scripts" / "sian_to_video.py")
s2v = importlib.util.module_from_spec(SPEC)
sys.modules["sian_to_video"] = s2v
SPEC.loader.exec_module(s2v)  # type: ignore[union-attr]


def _png(path: Path, color=(200, 120, 60), size=(108, 192)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


SHOTS = {
    "project": {"title": "테스트", "duration_s": 6.0},
    "shots": [
        {"id": "shot_01", "beat": "hook", "start": 0.0, "end": 3.0, "motion": "push", "vo": "첫 대사"},
        {"id": "shot_02", "beat": "proof", "start": 3.0, "end": 6.0, "motion": "static", "vo": ""},
    ],
}
OVERLAYS = {"overlays": [{"id": "text_01", "shot_id": "shot_01", "content": "문 열면 다 보여",
                          "kicker": "띵동", "size": "display", "position": "center",
                          "color": "#E1683C", "emphasis": "다 보여",
                          "enter": {"at": 0.2}, "exit": {"at": 2.7}}]}


def test_parse_shots_requires_list():
    with pytest.raises(ValueError):
        s2v.parse_shots({})


def test_parse_shots_duration_and_defaults():
    shots = s2v.parse_shots({"shots": [{"id": "a", "start": 0, "end": 2.5}, {"id": "b", "duration": 1.5}]})
    assert [s.id for s in shots] == ["a", "b"]
    assert shots[0].dur == pytest.approx(2.5)
    assert shots[1].start == pytest.approx(2.5) and shots[1].end == pytest.approx(4.0)


def test_parse_shots_rejects_backwards_time():
    with pytest.raises(ValueError):
        s2v.parse_shots({"shots": [{"id": "a", "start": 3, "end": 1}]})


def test_parse_overlays_indexed_by_shot():
    ov = s2v.parse_overlays(OVERLAYS)
    assert ov["shot_01"]["content"] == "문 열면 다 보여"
    assert ov["#0"]["content"] == "문 열면 다 보여"


def test_resolve_visual_prefers_explicit_image(tmp_path):
    img = _png(tmp_path / "a.png")
    shot = s2v.parse_shots(SHOTS)[0]
    vis = s2v.resolve_visual(shot, spec={"image": str(img)}, asset_kit=None, character="x",
                             real_dir=None, real_cursor=0)
    assert vis["kind"] == "still" and vis["sources"] == [img]


def test_resolve_visual_split_keeps_order(tmp_path):
    a, b = _png(tmp_path / "before.png"), _png(tmp_path / "after.png")
    shot = s2v.parse_shots(SHOTS)[1]
    vis = s2v.resolve_visual(shot, spec={"split": [str(a), str(b)], "labels": ["전", "후"]},
                             asset_kit=None, character="x", real_dir=None, real_cursor=0)
    assert vis["kind"] == "split" and vis["sources"] == [a, b] and vis["labels"] == ["전", "후"]


def test_resolve_visual_auto_real_split_for_proof(tmp_path):
    _png(tmp_path / "before.png")
    _png(tmp_path / "after.png")
    shot = s2v.parse_shots(SHOTS)[1]
    vis = s2v.resolve_visual(shot, spec={}, asset_kit=None, character="x", real_dir=tmp_path, real_cursor=0)
    assert vis["kind"] == "split" and "auto:real" in vis["origin"]


def test_resolve_visual_auto_asset_pose_by_index(tmp_path):
    kit = tmp_path / "kit"
    _png(kit / "characters" / "rabbit" / "poses" / "pose_01.png")
    _png(kit / "characters" / "rabbit" / "poses" / "pose_02.png")
    shots = s2v.parse_shots(SHOTS)
    v0 = s2v.resolve_visual(shots[0], spec={}, asset_kit=kit, character="rabbit", real_dir=None, real_cursor=0)
    v1 = s2v.resolve_visual(shots[1], spec={}, asset_kit=kit, character="rabbit", real_dir=None, real_cursor=0)
    assert v0["sources"][0].name == "pose_01.png"
    assert v1["sources"][0].name == "pose_02.png"


def test_resolve_visual_pose_by_name(tmp_path):
    kit = tmp_path / "kit"
    _png(kit / "characters" / "rabbit" / "poses" / "pose_05_relief.png")
    shot = s2v.parse_shots(SHOTS)[0]
    vis = s2v.resolve_visual(shot, spec={"pose": "relief"}, asset_kit=kit, character="rabbit",
                             real_dir=None, real_cursor=0)
    assert vis["sources"][0].name == "pose_05_relief.png"


def test_resolve_visual_missing_source(tmp_path):
    shot = s2v.parse_shots(SHOTS)[0]
    vis = s2v.resolve_visual(shot, spec={}, asset_kit=tmp_path / "none", character="x", real_dir=None, real_cursor=0)
    assert vis["kind"] == "still"
    assert vis["sources"] == []


def test_plan_shots_maps_camera_and_weights(tmp_path):
    kit = tmp_path / "kit"
    _png(kit / "characters" / "rabbit" / "poses" / "pose_01.png")
    plan = s2v.plan_shots(s2v.parse_shots(SHOTS), visuals={}, asset_kit=kit, character="rabbit", real_dir=None)
    assert plan[0][1]["camera"] == "push_in"      # shot.motion = push
    assert plan[1][1]["camera"] == "static"


def test_overlay_png_is_transparent_with_pixels(tmp_path):
    out = tmp_path / "t.png"
    s2v.render_overlay_png(OVERLAYS["overlays"][0], out, 1080, 1920, font_path=None, scale=1.0)
    im = Image.open(out)
    assert im.size == (1080, 1920) and im.mode == "RGBA"
    alpha = im.getchannel("A")
    assert alpha.getextrema()[1] > 0                # 글자가 실제로 그려졌다


def test_overlay_png_empty_is_blank(tmp_path):
    out = tmp_path / "e.png"
    s2v.render_overlay_png({"content": "", "kicker": ""}, out, 540, 960)
    assert Image.open(out).getchannel("A").getextrema()[1] == 0


def test_compose_still_and_split_sizes(tmp_path):
    src = _png(tmp_path / "s.png", size=(720, 1280))
    still = s2v.compose_still(src, tmp_path / "o.png", 1080, 1920)
    assert Image.open(still).size == (1080, 1920)
    a = _png(tmp_path / "a.png", color=(10, 20, 30))
    b = _png(tmp_path / "b.png", color=(30, 20, 10))
    split = s2v.compose_split([a, b], tmp_path / "sp.png", 1080, 1920, ["전", "후"])
    assert Image.open(split).size == (1080, 1920)


def test_kenburns_filter_has_zoompan():
    vf = s2v.kenburns_filter("push_in", 3.0, 30, 1080, 1920)
    assert "zoompan" in vf and "fps=30" in vf and "1080x1920" in vf and "d=90" in vf


def test_write_srt_orders_and_formats(tmp_path):
    ov = s2v.parse_overlays({"overlays": [
        {"shot_id": "b", "content": "둘", "enter": {"at": 4.0}, "exit": {"at": 5.0}, "kicker": "킥"},
        {"shot_id": "a", "content": "하나", "enter": {"at": 1.0}, "exit": {"at": 2.5}},
    ]})
    p = s2v.write_srt(ov, tmp_path / "x.srt")
    body = p.read_text(encoding="utf-8")
    assert body.count("하나") == 1 and body.count("둘") == 1   # 같은 자막을 두 번 쓰지 않는다
    assert body.index("하나") < body.index("둘")
    assert "00:00:01,000 --> 00:00:02,500" in body
    assert "킥 · 둘" in body


def test_dry_run_ok_and_missing(tmp_path, capsys):
    img = _png(tmp_path / "a.png", size=(1080, 1920))
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps({"project": {"duration_s": 3.0}, "shots": [
        {"id": "shot_01", "start": 0, "end": 3, "image": str(img)}]}, ensure_ascii=False), encoding="utf-8")
    assert s2v.main(["--shots", str(shots), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert json.loads(out[out.index("{"):])["ok"] is True

    shots.write_text(json.dumps({"shots": [{"id": "shot_01", "start": 0, "end": 3,
                                            "image": str(tmp_path / "nope.png")}]}, ensure_ascii=False),
                     encoding="utf-8")
    assert s2v.main(["--shots", str(shots), "--dry-run"]) == 3


def test_hex_and_emphasis_words():
    assert s2v._hex("#E1683C", (0, 0, 0)) == (225, 104, 60)
    assert s2v._hex("bad", (1, 2, 3)) == (1, 2, 3)
    words = s2v._emph_words("문 열면 방이 다 보여", "다 보여")
    assert words[-2] == ("다", True) and words[-1] == ("보여", True)
    assert words[0] == ("문", False)


# ---------------------------------------------------------------- I2V + 켄번즈 연결 (ffmpeg 필요)
@pytest.mark.skipif(s2v.shutil.which("ffmpeg") is None, reason="ffmpeg 없음")
def test_blend_i2v_shot_uses_head_and_tail(tmp_path):
    import subprocess
    still = _png(tmp_path / "still.png", size=(270, 480))
    clip = tmp_path / "clip.mp4"
    subprocess.run([s2v.ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                    "-i", "color=c=red:s=270x480:d=2:r=24", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    str(clip)], check=True)
    out = tmp_path / "blend.mp4"
    meta = s2v.blend_i2v_shot(clip, still, out, duration=3.0, hold=1.3, w=270, h=480, fps=24, camera="push_in")
    assert meta["mode"] == "i2v+kenburns" and meta["hold"] == pytest.approx(1.3)
    assert out.is_file() and abs(s2v.media_duration(out) - 3.0) < 0.35


@pytest.mark.skipif(s2v.shutil.which("ffmpeg") is None, reason="ffmpeg 없음")
def test_blend_i2v_shot_short_shot_uses_clip_only(tmp_path):
    import subprocess
    still = _png(tmp_path / "still.png", size=(270, 480))
    clip = tmp_path / "clip.mp4"
    subprocess.run([s2v.ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                    "-i", "color=c=blue:s=270x480:d=2:r=24", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    str(clip)], check=True)
    out = tmp_path / "short.mp4"
    meta = s2v.blend_i2v_shot(clip, still, out, duration=1.4, hold=1.3, w=270, h=480, fps=24, camera="static")
    assert meta["mode"] == "i2v" and meta["tail"] == 0.0
    assert out.is_file() and abs(s2v.media_duration(out) - 1.4) < 0.3


def test_sanitize_text_replaces_missing_glyphs():
    font = s2v.find_font()
    if not font:
        pytest.skip("폰트 없음")
    assert s2v.sanitize_text("프로필 → litt.ly [27번]", font) == "프로필 > litt.ly [27번]"
    assert s2v.sanitize_text("가나다", font) == "가나다"
