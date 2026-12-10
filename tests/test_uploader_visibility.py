import pytest

import youtube_uploader as u


def test_visibility_tables():
    assert set(u.VISIBILITY_SELECTORS) == {"public", "unlisted", "private"}
    assert any("UNLISTED" in s for s in u.VISIBILITY_SELECTORS["unlisted"])
    assert any("일부 공개" in s for s in u.VISIBILITY_SELECTORS["unlisted"])
    assert u.VISIBILITY_LABEL["unlisted"] == "일부 공개"


def test_select_public_delegates(monkeypatch):
    called = {}
    monkeypatch.setattr(u, "select_visibility", lambda page, v="public": called.setdefault("v", v))
    u.select_public(object())
    assert called["v"] == "public"


def test_cli_rejects_unknown_visibility():
    with pytest.raises(SystemExit):
        u.main(["--video", "x.mp4", "--meta", "x.txt", "--channel", "숫자로 읽는 세상",
                "--visibility", "bogus"])
