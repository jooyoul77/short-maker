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


def _raw_video(tmp, name, frames):
    import numpy as np
    out = tmp / name
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "540x960",
                          "-r", "30", "-i", "-", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(np.ascontiguousarray(f, dtype=np.uint8).tobytes())
    p.stdin.close()
    assert p.wait() == 0
    return out


def _bg():
    import numpy as np
    rng = np.random.default_rng(3)
    base = np.kron(rng.integers(60, 200, (24, 14)), np.ones((40, 40)))   # 질감 있는 배경
    return base[:960, :540]


def test_bar_growth_animation_passes(tmp_path):
    """막대그래프 성장(국소·연속 변화)은 가속도가 커 보여도 오탐 분리 → PASS."""
    import numpy as np
    bg = np.full((960, 540), 235.0)
    fr = []
    for t in range(120):
        f = bg.copy()
        for k, x in enumerate((120, 240, 360)):
            hgt = int(min(1.0, t / (80 + 10 * k)) ** 2 * (300 + 60 * k))
            f[600 - hgt:600, x:x + 70] = 40 + 30 * k
        fr.append(f)
    r = J.analyze(_raw_video(tmp_path, "grow.mp4", fr))
    assert r["ok"], r


def test_real_shake_still_fails(tmp_path):
    """화면 전체 무작위 흔들림(카메라 지터)은 기준 3% 그대로 FAIL."""
    import numpy as np
    bg = _bg()
    rng = np.random.default_rng(5)
    fr = []
    for _ in range(120):
        dx, dy = rng.integers(-6, 7, 2)
        fr.append(np.roll(bg, (int(dy), int(dx)), (0, 1)))
    assert not J.analyze(_raw_video(tmp_path, "shake.mp4", fr))["ok"]


def test_shake_on_flat_chart_with_bars_still_fails(tmp_path):
    """막대 그래프 화면 전체가 좌우로 떨리면(성장 아님) FAIL."""
    import numpy as np
    base = np.full((960, 540), 235.0)
    for x in (120, 240, 360):
        base[300:600, x:x + 70] = 50
    base[100:130, 50:490] = 90
    rng = np.random.default_rng(9)
    fr = [np.roll(base, (0, int(rng.integers(-5, 6))), (0, 1)) for _ in range(120)]
    assert not J.analyze(_raw_video(tmp_path, "shake2.mp4", fr))["ok"]
