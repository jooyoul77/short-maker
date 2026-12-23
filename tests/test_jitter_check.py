"""떨림 검출 게이트: 정수 반올림 계단 줌은 FAIL, 서브픽셀 부드러운 줌은 PASS (합성 영상, 네트워크·GPU 불필요)."""
import shutil
import subprocess
import pytest
from ai_gateway import jitter_check as J

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg 필요")


def _make(tmp, name, zoom_expr):
    src = tmp / "src.png"
    if not src.exists():
        import numpy as np
        from PIL import Image
        rng = np.random.default_rng(1)
        Image.fromarray(rng.integers(0, 255, (96, 54, 3), dtype=np.uint8)).resize((1080, 1920), Image.BICUBIC).save(src)
    out = tmp / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", "30", "-t", "4", "-i", str(src),
                    "-vf", zoom_expr, "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def test_staircase_zoom_fails_smooth_passes(tmp_path):
    z = "(1+0.05*t/4)"
    bad = _make(tmp_path, "bad.mp4", f"scale=w='trunc(1080*{z}/2)*2':h=-2:eval=frame,crop=1080:1920")
    good = _make(tmp_path, "good.mp4", f"scale=w='round(4320*{z})':h='round(7680*{z})':eval=frame,crop=4320:7680,scale=1080:1920:flags=area")
    assert not J.analyze(bad)["ok"]
    assert J.analyze(good)["ok"]
