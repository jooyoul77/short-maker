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
