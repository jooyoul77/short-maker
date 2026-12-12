"""작업 지시서 #185 — 앵커 아이들 루프·오프닝·PIP (네트워크·GPU 없음)."""
import subprocess
import time

import numpy as np
import pytest
from PIL import Image

from studio.pipeline import anchor_loop as al
from studio.pipeline.ffmpeg import probe_duration


def _ff(*args):
    al._ff(list(args))


@pytest.fixture(scope="module")
def src(tmp_path_factory):
    p = tmp_path_factory.mktemp("anchor") / "grad.png"
    yy, xx = np.mgrid[0:480, 0:270]
    a = np.stack([(xx * 3 + yy) % 256, (yy * 2) % 256, (xx + yy * 3) % 256], -1).astype(np.uint8)
    Image.fromarray(a).save(p)
    return p


@pytest.fixture(scope="module")
def loop5(src):
    out = src.with_name("loop5.mp4")
    al.make_loop(src, out)
    return out


def test_make_loop_short(src, tmp_path):
    r = al.make_loop(src, tmp_path / "l.mp4", seconds=1.0, fps=30)
    assert r["frames"] == 30 and r["size"] == [1080, 1920] and r["source"] == "pil"
    assert r["motion"]["consec_mean"] > 0 and r["motion"]["dups"] <= 2


def test_loop_metrics_seam(loop5):
    m = al.loop_metrics(loop5)
    assert m["frames"] == 150
    assert m["seam"] <= m["consec_max"] * 3


def _tone_video(path, seconds):
    _ff("-f", "lavfi", "-i", f"color=c=0x1b2a41:s=1080x1920:r=30:d={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={seconds}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path)


def test_prepend_opening(loop5, tmp_path):
    v = tmp_path / "v.mp4"
    _tone_video(v, 3)
    r = al.prepend_opening(v, loop5, tmp_path / "o.mp4", opening_seconds=3.6, hook_text="FOMC 전 체크 3가지")
    assert abs(probe_duration(r["out"]) - 6.6) <= 0.15
    assert r["audio_offset"] == pytest.approx(3.6)
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", r["out"], "-ac", "1", "-ar", "8000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, np.int16).astype(np.float32)
    first_sound = int(np.argmax(np.abs(x) > 500)) / 8000
    assert abs(first_sound - 3.6) <= 0.1
    with pytest.raises(ValueError):
        al.prepend_opening(v, loop5, tmp_path / "x.mp4", opening_seconds=4.5)


def _frame(path, at):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(1920, 1080, 3).astype(np.int16)


def test_compose_pip(loop5, tmp_path):
    v = tmp_path / "v.mp4"
    _tone_video(v, 2)
    r = al.compose_pip(v, loop5, tmp_path / "p.mp4")
    assert r["pos"] == [680, 1060]
    a, b = _frame(v, 1.0), _frame(r["out"], 1.0)
    cx, cy = 680 + 170, 1060 + 170
    assert np.abs(a[cy, cx] - b[cy, cx]).max() > 20
    assert np.abs(a[:1000] - b[:1000]).max() <= 3
    assert np.abs(a[1062:1070, 682:690] - b[1062:1070, 682:690]).max() <= 3   # 원 밖 모서리


def test_pip_sprite_matches_loop_crop(loop5):
    """홀수 한 변(605px) 크롭이 밀리지 않는지: PIP 첫 장 = 루프 첫 프레임의 같은 영역."""
    full = Image.fromarray(_frame(loop5, 0).astype(np.uint8))
    want = np.asarray(full.crop((237, 192, 842, 797)).resize((340, 340), Image.LANCZOS), np.int16)
    got = np.asarray(al._pip_sprites(loop5, 340, None, 30)[0].convert("RGB"), np.int16)
    assert np.abs(got[70:270, 70:270] - want[70:270, 70:270]).mean() < 4


def test_try_i2v_closed_port(src, tmp_path):
    t = time.monotonic()
    assert al.try_i2v(src, tmp_path / "i.mp4", server="127.0.0.1:9") is None
    assert time.monotonic() - t < 2.5


@pytest.mark.parametrize("argv,vtuber,anchor", [
    ([], 1, []), (["--anchor", "pip"], 0, ["pip"]), (["--anchor", "opening"], 1, ["opening"]),
])
def test_shorts_02_anchor_wiring(monkeypatch, tmp_path, argv, vtuber, anchor):
    import vtuber_overlay
    from stats_longform import shorts_02 as s2
    calls = {"vtuber": 0, "anchor": []}

    def overlay(*a, **k):
        calls["vtuber"] += 1

    monkeypatch.setattr(s2, "WORK", tmp_path)
    monkeypatch.setattr(s2, "check_short_facts", lambda *_: True)
    monkeypatch.setattr(s2, "make_voice", lambda *_: {"cues": [], "total": 30.5, "narration": tmp_path / "n.wav"})
    monkeypatch.setattr(s2, "vbg", lambda *_: None)
    monkeypatch.setattr(s2, "render", lambda *_: None)
    monkeypatch.setattr(s2.lr, "ff", lambda *a, **k: None)
    monkeypatch.setattr(s2.lr, "publish", lambda *a, **k: {})
    monkeypatch.setattr(vtuber_overlay, "overlay_in_place", overlay)
    # none 이면 apply_anchor(= anchor_loop 호출 지점)를 아예 부르지 않는다
    monkeypatch.setattr(s2, "apply_anchor", lambda final, mode, loop: calls["anchor"].append(mode))
    assert s2.main(argv) == 0
    assert calls == {"vtuber": vtuber, "anchor": anchor}


# ── #243: 그래프 컷 구간에는 PIP 를 잠깐 숨긴다 ─────────────────────────
def test_visible_windows_subtracts_hide_spans():
    assert al.visible_windows(0, 10, None) == [(0, 10)]
    assert al.visible_windows(0, 10, [(3, 6)]) == [(0, 3), (6, 10)]
    assert al.visible_windows(0, 10, [(0, 4), (8, 10)]) == [(4, 8)]
    assert al.visible_windows(0, 10, [(0, 10)]) == []
    assert al.visible_windows(2, 8, [(1, 3)]) == [(3, 8)]


def test_compose_pip_hide_window(loop5, tmp_path):
    v = tmp_path / "v.mp4"
    _tone_video(v, 2)
    r = al.compose_pip(v, loop5, tmp_path / "p.mp4", hide=[(0.6, 1.4)])
    assert r["windows"] == [[0.0, 0.6], [1.4, 2.0]]
    a, b = _frame(v, 0.3), _frame(r["out"], 0.3)
    cx, cy = 680 + 170, 1060 + 170
    assert np.abs(a[cy, cx] - b[cy, cx]).max() > 20          # 숨김 구간 밖은 PIP 그대로
    a, b = _frame(v, 1.0), _frame(r["out"], 1.0)
    assert np.abs(a[cy, cx] - b[cy, cx]).max() <= 6          # 숨김 구간 안은 원본 그대로
