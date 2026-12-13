"""#264 D — --pin-only --video-url. 브라우저 0."""
import json
from pathlib import Path

import pytest

import youtube_uploader as yu

VID = "abcdefghijk"


def test_video_id_three_forms():
    for u in (f"https://youtube.com/shorts/{VID}", f"https://youtu.be/{VID}", f"https://www.youtube.com/watch?v={VID}"):
        assert yu.video_id_of(u) == VID
    assert yu.video_id_of("https://example.com") is None


def test_episode_for_priority():
    assert yu.episode_for(None, f"https://youtu.be/{VID}", None) == VID
    assert yu.episode_for(Path("a_final.mp4"), f"https://youtu.be/{VID}", None) == "a"
    assert yu.episode_for(None, None, "ep1") == "ep1"
    with pytest.raises(ValueError):
        yu.episode_for(None, None, None)


def _args(*extra):
    return yu.build_parser().parse_args(["--pin-only", "--channel", "오늘의 리빙픽", "--no-drive", *extra])


def test_no_meta_no_order_fails_before_browser(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(yu, "REPORT_DIR", tmp_path)
    monkeypatch.setattr(yu, "launch", lambda *a, **k: pytest.fail("브라우저를 열면 안 됨"), raising=False)
    rc = yu.run(_args("--video-url", f"https://youtu.be/{VID}"))
    assert rc == yu.EXIT_FAIL and "고정댓글 본문이 없습니다" in capsys.readouterr().out


def test_bad_url_fails(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(yu, "REPORT_DIR", tmp_path)
    assert yu.run(_args("--video-url", "https://example.com/x", "--order", "o.json")) == yu.EXIT_FAIL


def test_video_url_beats_report_and_merges_old_report(monkeypatch, tmp_path):
    monkeypatch.setattr(yu, "REPORT_DIR", tmp_path)
    (tmp_path / f"{VID}_upload_report.json").write_text(json.dumps(
        {"url": "https://youtu.be/zzzzzzzzzzz", "aspect": {"width": 1080}, "popup_attempts": [1], "product_number": "7", "error": "old"}),
        encoding="utf-8")
    meta = tmp_path / "m.txt"
    meta.write_text("t", encoding="utf-8")
    seen = {}

    def fake_parse(_):
        return {"title": "t", "description": "d", "pinned_comment": "c"}
    monkeypatch.setattr(yu, "parse_meta", fake_parse)
    monkeypatch.setattr(yu, "validate_meta", lambda m: [])

    def fake_launch(*a, **k):
        raise yu.UploadError("stop-before-browser")
    monkeypatch.setattr(yu, "launch", fake_launch)
    monkeypatch.setattr(yu, "write_report", lambda ep, rep, **kw: seen.update(rep=rep, ep=ep))
    assert yu.run(_args("--video-url", f"https://youtu.be/{VID}", "--meta", str(meta))) == yu.EXIT_FAIL
    rep = seen["rep"]
    assert seen["ep"] == VID
    assert rep["aspect"] == {"width": 1080} and rep["popup_attempts"] == [1] and rep["product_number"] == "7"
    assert rep["url"] == f"https://youtu.be/{VID}" and rep["error"] == "stop-before-browser"
