import pytest
from pathlib import Path
from tools import audio_dropout_gate as G

OLD = Path("shorts-queue/rendered/econ_us10y_20261224_cnn_v4_preview.mp4")
EARS = [14.85, 26.75, 35.60, 46.4]   # 주열님 귀 정답지


@pytest.mark.skipif(not OLD.exists(), reason="기존 본 없음")
def test_old_us10y_v4_four_spots_fail():
    rows = G.scan(OLD)
    for t in EARS:
        assert any(s - 0.15 <= t <= s + ms / 1000 + 0.15 for s, ms, _ in rows), f"{t}s 미탐지"
