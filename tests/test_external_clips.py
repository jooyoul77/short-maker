"""Phase 73: 외부 실사 클립 브리지 — 워터마크 크롭 계산·구간 커서 (ffmpeg·GPU 불필요)."""
from studio.pipeline import external_clips as xc


def test_landscape_center_crop_removes_corner_watermarks():
    c = xc.watermark_crop(1120, 832)
    assert (c["mode"], c["w"], c["h"], c["x"], c["y"]) == ("center_9x16", 468, 832, 326, 0)
    chk = xc.watermark_check(1120, 832, c)
    assert chk["removed"] and not chk["overlapping_corners"]


def test_crop_x_is_clamped_away_from_watermark_zone():
    c = xc.watermark_crop(1120, 832, crop_x=1.0)       # 오른쪽 끝으로 옮겨도 우하단 워터마크 구역 밖
    assert c["x"] + c["w"] <= 1120 * 0.75 + 2
    assert xc.watermark_check(1120, 832, c)["removed"]


def test_square_also_trims_top_bottom():
    c = xc.watermark_crop(1024, 1024)
    assert c["y"] > 0 and abs(c["w"] / c["h"] - 9 / 16) < 0.01
    assert xc.watermark_check(1024, 1024, c)["removed"]


def test_portrait_safe_6pct_crop():
    c = xc.watermark_crop(1080, 1920)
    assert c["mode"] == "safe_6pct"
    assert c["x"] >= 1080 * 0.06 - 1 and c["y"] >= 1920 * 0.06 - 1
    assert abs(c["w"] / c["h"] - 9 / 16) < 0.01
    assert xc.watermark_check(1080, 1920, c)["removed"]


def test_cursor_takes_non_repeating_segments_and_snaps_tail():
    cur = xc.ClipCursor()
    segs = [cur.take("a", d, 5.03) for d in (1.0, 1.4, 1.4, 1.4)]
    assert segs[0] == (0.0, 1.0) and segs[1] == (1.0, 2.4) and segs[2] == (2.4, 3.8)
    a, b = segs[3]
    assert a > 3.0 and b <= 5.03                       # 처음으로 되돌아가지 않고 끝에 맞춘다


def test_dreamina_3x4_portrait_avoids_bottom_logo_and_top_left_ai():
    """Phase 75: 832x1120(3:4 세로) — 가운데 9:16 은 하단 로고 구역에 걸리고, 안전 크롭은 0%."""
    center = {"mode": "center", "w": 630, "h": 1120, "x": 101, "y": 0}
    assert not xc.watermark_check(832, 1120, center)["removed"]
    c = xc.watermark_crop(832, 1120)
    assert c["mode"] == "portrait_3x4_safe" and c["y"] == 0
    assert c["y"] + c["h"] <= 1120 * (1 - 0.065) and c["x"] >= 832 * 0.10
    assert abs(c["w"] / c["h"] - 9 / 16) < 0.01
    chk = xc.watermark_check(832, 1120, c)
    assert chk["removed"] and set(chk["overlap_pct"].values()) == {0.0}


def test_manual_crop_spec_from_order():
    c = xc.parse_crop("585:1040:85:0")
    assert (c["mode"], c["w"], c["h"], c["x"], c["y"]) == ("manual", 585, 1040, 85, 0)
    assert xc.parse_crop([576, 1024, 85, 0])["h"] == 1024
    assert xc.watermark_check(832, 1120, c)["removed"]
