"""#317 숲길 프리뷰 생성기 테스트 (GPU 0·네트워크 0)."""
import numpy as np
import pytest

from ai_gateway.adapters.comfyui_video import frames_for, sanitize_prompt
from cozy_lofi import live_i2v_forest as F
from cozy_lofi import make_cozy317_thumb as T


def test_prompt():
    for P in (F.PROMPT_V2, F.PROMPT_V3):
        assert sanitize_prompt(P) == P
        assert "perfectly still" not in P and "locked-off camera" in P
        for w in ("fireflies", "breathing", "fog"):
            assert w in P
    assert F.PROMPT is F.PROMPT_V2
    assert "camera movement" in F.NEGATIVE and "hands" in F.NEGATIVE


def test_frames():
    assert frames_for(5.0, 24) == 121
    assert F.loop_frames(121, 24, 1.0) == 97
    assert F.total_frames(97) == 194
    assert round(194 / 24, 3) == 8.083


def test_crop_box():
    x0, y0, x1, y1 = T.crop_box(1920, 1080, 0.50, 0.60, 0.78)
    assert abs((x1 - x0) * 9 - (y1 - y0) * 16) <= 32
    assert 0 <= x0 and x1 <= 1920 and 0 <= y0 and y1 <= 1080
    c = T.crop_box(1920, 1080, 1.0, 1.0, 0.78)
    assert c[2] <= 1920 and c[3] <= 1080


def test_title_words():
    assert T.title_words("Silent Forest Path") == 3
    assert T.title_words("Forest Lofi") == 2
    with pytest.raises(ValueError):
        T.title_words("a b c d")


def test_mount_sizes():
    assert F.mount_sizes() == [(1152, 640), (1024, 576), (896, 512)]
    assert all(w % 32 == 0 and h % 32 == 0 for w, h in F.mount_sizes())


def test_drive_copy(tmp_path):
    r = F.drive_copy([tmp_path / "없음.mp4"])
    assert r["status"] == "skipped" and r["reason"]
    f = tmp_path / "a.bin"
    f.write_bytes(b"x" * 10)
    assert F.drive_copy([f], tmp_path / "새폴더")["status"] == "copied"
    r = F.drive_copy([f], tmp_path / "a.bin" / "x")   # 만들 수 없는 경로도 예외 없음
    assert r["status"] == "skipped"


def test_fold_audio():
    u = F.fold_audio(np.zeros((int(8.6 * 44100), 2), np.float32))
    assert abs(len(u) - F.AUD_SEC * 44100) <= 1
    assert np.abs(u).max() <= 0.95
