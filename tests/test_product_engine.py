"""제품 쇼츠 합성 엔진 선택(remotion 기본 / ffmpeg 롤백)과 props 계약. 네트워크·Remotion 렌더 불필요."""
import json
from pathlib import Path

from studio.pipeline import focus_short as fs
from studio.pipeline import product_engine as pe


def test_default_engine_is_remotion(monkeypatch):
    monkeypatch.delenv("SHORTS_VIDEO_ENGINE", raising=False)
    assert pe.resolve_engine({}) == "remotion"


def test_rollback_priority(monkeypatch):
    monkeypatch.setenv("SHORTS_VIDEO_ENGINE", "ffmpeg")
    assert pe.resolve_engine({}) == "ffmpeg"                              # 환경변수
    assert pe.resolve_engine({"video_engine": "remotion"}) == "remotion"  # 주문서 > 환경변수
    assert pe.resolve_engine({"video_engine": "remotion"}, "ffmpeg") == "ffmpeg"  # CLI > 주문서
    assert pe.resolve_engine({"video_engine": "bogus"}) == "ffmpeg"       # 잘못된 값은 무시


def test_cli_has_engine_flag():
    src = Path(fs.__file__).read_text(encoding="utf-8")
    assert '"--engine"' in src and 'choices=["remotion", "ffmpeg"]' in src


def test_build_props_contract(tmp_path, monkeypatch):
    monkeypatch.setenv("SHORTS_KB_ENGINE", "css")   # 떨림 수정(#8047997981) 이후 기본은 cv2 → 옛 still+kb 경로는 css 로 검증
    from PIL import Image
    for n in ("a", "b"):
        Image.new("RGB", (64, 64)).save(tmp_path / f"{n}.png")
    vis = {"a": {"path": str(tmp_path / "a.png")}, "b": {"path": str(tmp_path / "b.png")}}
    kb = {"z0": 1.0, "z1": 1.2, "move": "pan_left", "pan": 0.05, "fx": 0.4, "fy": 0.6}
    shots = [{"i": 0, "visual": "a", "source": "photo", "dur": 1.0, "kb": kb},
             {"i": 1, "visual": "a", "source": "photo", "dur": 0.5, "kb": {}},
             {"i": 2, "visual": "b", "source": "external_clip", "dur": 2.0, "clip_in": 1.0, "clip_out": 2.0, "kb": {}}]
    p = pe.build_props(shots, vis, tmp_path / "stage", "_t", 1080, 1920, 30)
    json.dumps(p)
    assert (p["width"], p["height"], p["fps"]) == (1080, 1920, 30)
    s = p["shots"]
    assert [x["frames"] for x in s] == [30, 15, 60]
    assert s[0]["kind"] == "still" and s[0]["kb"] == kb
    assert s[0]["src"] == s[1]["src"]                       # 같은 사진은 한 번만 복사
    assert s[2] == {"kind": "video", "src": s[2]["src"], "frames": 60, "inFrame": 30, "playFrames": 30}
    assert len(list((tmp_path / "stage").iterdir())) == 2


def test_remotion_failure_falls_back_to_ffmpeg(monkeypatch, tmp_path):
    called = {}
    monkeypatch.setattr(pe, "render_shots", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    monkeypatch.setattr(fs, "_run", lambda args, cwd=None: called.setdefault("ff", 0) or called.update(ff=1))
    fs.render_segments([], {}, tmp_path, engine="remotion")
    assert called["ff"] == 1


def test_build_props_kb_cv2_renders_video_clip(tmp_path, monkeypatch):
    """기본(cv2) 엔진: 확대·이동(kb) 사진 컷은 미리 렌더한 영상 컷(kind=video)으로 넘어간다."""
    from PIL import Image
    monkeypatch.delenv("SHORTS_KB_ENGINE", raising=False)
    rendered = []
    monkeypatch.setattr(pe, "render_kb_clip", lambda src, dst, kb, frames, w, h, fps: rendered.append((dst.name, frames)))
    Image.new("RGB", (64, 64)).save(tmp_path / "a.png")
    kb = {"z0": 1.0, "z1": 1.2, "move": "pan_left", "pan": 0.05, "fx": 0.4, "fy": 0.6}
    shots = [{"i": 0, "visual": "a", "source": "photo", "dur": 1.0, "kb": kb}]
    p = pe.build_props(shots, {"a": {"path": str(tmp_path / "a.png")}}, tmp_path / "stage", "_t", 1080, 1920, 30)
    assert p["shots"][0]["kind"] == "video" and p["shots"][0]["frames"] == 30
    assert rendered == [("kb000.mp4", 30)]
