import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import youtube_uploader as yu  # noqa: E402


def test_edit_page_draft_error_detected():
    assert yu.edit_page_is_draft_error("오류가 발생했습니다.\n다시 시도")
    assert yu.edit_page_is_draft_error("Something went wrong")
    assert not yu.edit_page_is_draft_error("동영상 세부정보\n제목(필수)\n[TEST] 영상")
    assert not yu.edit_page_is_draft_error("")


class _Loc:
    def __init__(self, t):
        self.t = t

    def inner_text(self, timeout=0):
        return self.t


class _Page:
    def __init__(self, texts):
        self.texts, self.i = texts, 0

    def goto(self, *a, **k):
        self.i += 1

    def wait_for_timeout(self, ms):
        pass

    def locator(self, sel):
        return _Loc(self.texts[min(self.i - 1, len(self.texts) - 1)])


def test_verify_raises_only_on_two_consecutive_errors():
    with pytest.raises(yu.UploadError):
        yu.verify_not_draft(_Page(["오류가 발생했습니다", "오류가 발생했습니다"]), "abc")
    yu.verify_not_draft(_Page(["오류가 발생했습니다", "동영상 세부정보"]), "abc")   # 일시 오류 후 정상 → 통과
    yu.verify_not_draft(_Page(["동영상 세부정보"]), "abc")


def test_verify_skips_when_page_unusable():
    class Boom(_Page):
        def goto(self, *a, **k):
            raise RuntimeError("closed")

    yu.verify_not_draft(Boom([""]), "abc")   # 확인 불가 → 통과(업로드를 막지 않음)


def test_verify_skips_navigation_while_still_uploading(monkeypatch):
    monkeypatch.setattr(yu, "progress_text", lambda page: "업로드 중 ... 남은 시간 12분")

    class NoGoto(_Page):
        def goto(self, *a, **k):
            raise AssertionError("전송 중에는 화면을 옮기면 안 됨")

    yu.verify_not_draft(NoGoto(["오류가 발생했습니다"]), "abc")


def test_classify_check_label_observed_messages():
    c = yu.classify_check_label
    assert c("검사가 완료되었습니다. 발견된 문제가 없습니다.") == "clean"
    assert c("검사가 완료되었습니다. 소유권 주장이 제기된 콘텐츠가 발견되었습니다.") == "claim"
    assert c("검사 중 1% ... 10분 남음") == "pending"
    assert c("Copyright claim found") == "claim"
    assert c("처리 중") == "unknown"
    assert c("") == "none"


def test_note_yt_message_accumulates_classified_messages():
    ex = {}
    yu.note_yt_message(ex, "transfer_done", "검사가 완료되었습니다. 소유권 주장이 제기된 콘텐츠가 발견되었습니다.")
    yu.note_yt_message(ex, "x", "   ")   # 빈 문구는 기록 안 함
    yu.note_yt_message(None, "x", "무시")   # extras 없음 → 무시
    assert [m["class"] for m in ex["yt_messages"]] == ["claim"] and ex["yt_messages"][0]["phase"] == "transfer_done"


def test_wait_check_result_waits_until_decisive(monkeypatch):
    seq = iter(["업로드 완료 ... 곧 처리 시작됨", "검사 중 40% ... 1분 남음", "검사가 완료되었습니다. 소유권 주장이 제기된 콘텐츠가 발견되었습니다."])
    monkeypatch.setattr(yu, "progress_text", lambda page: next(seq))
    got = yu.wait_check_result(_Page([""]), 60, poll_ms=1)
    assert yu.classify_check_label(got) == "claim"


def test_wait_check_result_timeout_returns_last_and_does_not_raise(monkeypatch):
    monkeypatch.setattr(yu, "progress_text", lambda page: "업로드 완료 ... 곧 처리 시작됨")
    monkeypatch.setattr(yu.time, "time", iter([0, 0, 1, 2, 3, 999]).__next__)
    assert "처리 시작" in yu.wait_check_result(_Page([""]), 5, poll_ms=1)
