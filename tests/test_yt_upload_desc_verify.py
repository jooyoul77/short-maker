"""게시 직후 설명란 재조회 검증(verify_saved_description): 링크·대가성 문구가 저장 안 되면 성공으로 넘기지 않는다."""
import pytest

import youtube_uploader as yu

WANT = "쿠팡 파트너스 활동의 일환으로 수수료를 받을 수 있습니다\nhttps://link.coupang.com/a/x"


class _Box:
    def __init__(self, texts):
        self.texts = list(texts)

    def inner_text(self):
        return self.texts.pop(0) if len(self.texts) > 1 else self.texts[0]


class _Page:
    def reload(self, **k): pass
    def wait_for_timeout(self, ms): pass


def _patch(monkeypatch, box, fills):
    monkeypatch.setattr(yu, "must", lambda page, sels, label, t=10: box)
    monkeypatch.setattr(yu, "fill_textbox", lambda page, b, text: fills.append(text))
    monkeypatch.setattr(yu, "robust_click", lambda page, el: None)
    monkeypatch.setattr(yu, "is_enabled", lambda el: False)
    monkeypatch.setattr(yu, "close_popups", lambda page: None)


def test_match_passes_without_repair(monkeypatch):
    fills = []
    _patch(monkeypatch, _Box([yu.norm(WANT)]), fills)
    yu.verify_saved_description(_Page(), "abcdefghijk", WANT)
    assert fills == []


def test_mismatch_then_repaired(monkeypatch):
    fills = []
    _patch(monkeypatch, _Box(["링크 없는 옛 설명", yu.norm(WANT)]), fills)
    yu.verify_saved_description(_Page(), "abcdefghijk", WANT)
    assert fills == [WANT]


def test_mismatch_after_repair_raises(monkeypatch):
    fills = []
    _patch(monkeypatch, _Box(["링크 없는 옛 설명"]), fills)
    with pytest.raises(yu.UploadError):
        yu.verify_saved_description(_Page(), "abcdefghijk", WANT)
    assert fills == [WANT]
