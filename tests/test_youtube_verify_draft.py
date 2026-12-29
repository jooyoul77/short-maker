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
