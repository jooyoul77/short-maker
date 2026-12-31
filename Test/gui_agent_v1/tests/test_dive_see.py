"""계약 테스트: docs/specs/dive_see.md. 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_see as ds  # noqa: E402


def _snap(*names, found=True, title="YouTube Studio - Chrome"):
    return {"found": found, "title": title,
            "elements": [{"type": t, "name": n, "id": "", "rect": [0, 0, 1, 1]} for t, n in names]}


def test_mask_hides_email_and_long_digits_only():
    assert "a@b.com" not in ds.mask("계정 a@b.com 입니다")
    assert "***" in ds.mask("계정 a@b.com 입니다")
    assert "01012345678" not in ds.mask("전화 01012345678")
    assert ds.mask("2026년 1.16% 상승") == "2026년 1.16% 상승"
    assert ds.mask("공개 상태: 일부 공개") == "공개 상태: 일부 공개"


def test_visible_lines_dedup_trim_limit():
    snap = _snap(("TextControl", "  공개 상태  "), ("ButtonControl", "저장"), ("TextControl", "공개 상태"),
                 ("TextControl", ""), ("EditControl", "x" * 200))
    lines = ds.visible_lines(snap)
    assert lines[0] == "Text: 공개 상태"
    assert lines[1] == "Button: 저장"
    assert len(lines) == 3                              # 5개 중 중복 1·빈 이름 1 제외
    assert all(len(l) <= 80 + len("Edit: ") for l in lines)
    assert len(ds.visible_lines(snap, limit=2)) == 2


def test_visible_lines_masks():
    snap = _snap(("TextControl", "채널 me@example.com"))
    assert "me@example.com" not in ds.visible_lines(snap)[0]


def test_has_text_case_insensitive():
    snap = _snap(("TextControl", "[TEST] 20261228 FULL E2E"), ("ButtonControl", "Save"))
    assert ds.has_text(snap, "test") is True
    assert ds.has_text(snap, "save") is True
    assert ds.has_text(snap, "삭제") is False


def test_report_found_and_not_found():
    snap = _snap(("TextControl", "공개 상태: 공개"))
    r = ds.report(snap, needle="공개 상태")
    assert r["found"] is True and r["has_needle"] is True and r["lines"] == ["Text: 공개 상태: 공개"]
    r2 = ds.report(_snap(found=False), needle="공개")
    assert r2 == {"found": False, "title": "YouTube Studio - Chrome", "lines": [], "needle": "공개", "has_needle": False}
    assert ds.report(_snap(found=False))["has_needle"] is None
