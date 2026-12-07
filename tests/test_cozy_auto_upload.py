"""작업 지시서 #112 — Cozy Block Lofi 자동 업로드 (네트워크·브라우저 불필요)."""
import pytest

import youtube_uploader as yu
from cozy_lofi import auto_upload as au
from cozy_lofi.metadata_en import build_meta

URL = "https://www.youtube.com/watch?v=AbCdEfGhIj_"


def test_meta_has_language_and_tags():
    m = yu.parse_meta(build_meta())
    assert m["language"] == "English" and "lofi" in m["tags"] and yu.validate_meta(m) == []


def test_long_probe_gate():
    ok = {"streams": [{"codec_type": "video"}, {"codec_type": "audio"}], "format": {"duration": "36000.0"}}
    assert au.long_ok(ok) is None
    assert au.long_ok({**ok, "format": {"duration": "30"}})
    assert au.long_ok({**ok, "streams": [{"codec_type": "video"}]})


class Page:
    url = "https://studio.youtube.com/"

    def __init__(self, labels):
        self.labels = list(labels)

    def wait_for_timeout(self, ms):
        if len(self.labels) > 1:
            self.labels.pop(0)


def test_wait_upload_complete(monkeypatch):
    monkeypatch.setattr(yu, "progress_text", lambda p: p.labels[0])
    monkeypatch.setattr(yu, "dialog_text", lambda p: "")
    p = Page(["업로드 중 12% · 2시간 남음", "업로드 완료 · 처리가 곧 시작됩니다"])
    assert "업로드 완료" in yu.wait_upload_complete(p, 5, poll_ms=1)
    with pytest.raises(yu.UploadError):
        yu.wait_upload_complete(Page(["업로드 실패"]), 5, poll_ms=1)
    with pytest.raises(yu.UploadError):
        yu.wait_upload_complete(Page(["업로드 중 50%"]), 0, poll_ms=1)


@pytest.mark.parametrize("long_url", [URL, None])
def test_run_links_short_to_long(monkeypatch, tmp_path, long_url):
    from cozy_lofi import short_ep
    long_v, short_v = tmp_path / "x_10h.mp4", tmp_path / "x_short.mp4"
    long_v.write_bytes(b"0"), short_v.write_bytes(b"0")
    calls, reports = [], {}
    monkeypatch.setattr(au, "probe", lambda v: {})
    monkeypatch.setattr(au, "long_ok", lambda i: None)
    monkeypatch.setattr(au, "upload_one", lambda v, m, landscape: calls.append((v, m, landscape)) or
                        {"url": long_url, "pinned_comment": True, "exit_code": 0 if long_url else 1})
    monkeypatch.setattr(yu, "write_report", lambda k, d: reports.update({k: d}))
    rc = au.run(long_v, short_v)
    if long_url:
        assert rc == 0 and [c[2] for c in calls] == [True, False]
        smeta = yu.parse_meta(calls[1][1].read_text(encoding="utf-8"))
        assert URL in smeta["description"] and URL in smeta["pinned_comment"]
        assert short_ep.build_short_meta().count(URL) == 0
    else:
        assert rc == 1 and len(calls) == 1          # 본편 실패면 쇼츠는 올리지 않음
    assert au.REPORT_KEY in reports
