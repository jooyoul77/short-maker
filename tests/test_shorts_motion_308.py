"""#308: 쇼츠 정지 화면 보완(컷별 Ken Burns + 그레인) 순수 함수 테스트. 렌더·ffmpeg 없음."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402

from stats_longform import shorts_02 as s2  # noqa: E402

CUES = [{"start": 0.0, "end": 3.0, "card": ("a", "1", "x")},
        {"start": 3.0, "end": 7.5, "card": ("b", "2", "y")},
        {"start": 7.5, "end": 12.0, "card": ("c", "3", "z")}]


def test_zoom_resets_at_every_cut():
    z0, _, i0 = s2._cam(0.0, CUES, 15.0)
    z1, _, _ = s2._cam(2.9, CUES, 15.0)
    z2, _, i2 = s2._cam(3.0, CUES, 15.0)
    assert (z0, i0, i2) == (s2.CAM_ZOOM[0], 0, 1)
    assert z1 > z0                      # 컷 안에서는 계속 확대
    assert abs(z2 - s2.CAM_ZOOM[0]) < 1e-9   # 새 컷에서 1.015 로 리셋


def test_zoom_never_stops_inside_a_cut():
    zs = [s2._cam(t, CUES, 15.0)[0] for t in (7.5, 8.5, 9.5, 10.5, 11.5)]
    assert all(b > a for a, b in zip(zs, zs[1:]))


def test_pan_direction_alternates_by_cut():
    assert s2._cam(0.0, CUES, 15.0)[1] == -s2.CAM_PAN_PX
    assert s2._cam(3.0, CUES, 15.0)[1] == s2.CAM_PAN_PX
    assert s2._cam(7.5, CUES, 15.0)[1] == -s2.CAM_PAN_PX


def test_cta_tail_is_its_own_cut():
    z, _, idx = s2._cam(12.0, CUES, 15.0)      # total-CTA_SEC = 12.0 에서 새 컷처럼 리셋
    assert idx == len(CUES)
    assert abs(z - s2.CAM_ZOOM[0]) < 1e-9
    z2, _, idx2 = s2._cam(14.9, CUES, 15.0)
    assert idx2 == len(CUES) and z2 > z


def test_grain_moves_every_frame_but_is_deterministic():
    im = Image.new("RGB", (64, 48), (10, 16, 34))
    a, b = s2._grain(im, 0), s2._grain(im, 1)
    assert a.tobytes() != b.tobytes()
    assert a.tobytes() == s2._grain(im, 0).tobytes()


def test_card_grows_and_shifts_inside_the_frame():
    card = ("일본 금리", "1.25% → 1.50%", "31년 만에 최고")
    base = s2.card_layer(card, 10.0)
    moved = s2.card_layer(card, 10.0, grow=1.03, dx=16)
    assert base.size == moved.size == (s2.SW, s2.SH)
    assert base.tobytes() != moved.tobytes()
