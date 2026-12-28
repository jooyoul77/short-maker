from pathlib import Path

from tools import google_official_api as g
from studio.uploaders import naver_clip_uploader as nc


class _Exec:
    def __init__(self, log, name, out=None):
        self.log, self.name, self.out = log, name, out or {}

    def execute(self):
        self.log.append(self.name)
        return self.out


class _Res:
    def __init__(self, log, kind):
        self.log, self.kind = log, kind

    def __getattr__(self, m):
        return lambda **kw: _Exec(self.log, f"{self.kind}.{m}",
                                  {"id": "X1", "url": "u", "items": [{"snippet": {"title": "t"}}]})


class _Svc:
    def __init__(self):
        self.log = []

    def videos(self):
        return _Res(self.log, "videos")

    def posts(self):
        return _Res(self.log, "posts")


def test_needs_oauth_without_files(tmp_path):
    p = dict(client_secret=tmp_path / "a.json", token=tmp_path / "b.json")
    r = g.youtube_upload(tmp_path / "v.mp4", "제목", **p)
    assert r["status"] == "blocked"  # 영상 파일 없음 먼저
    (tmp_path / "v.mp4").write_bytes(b"x")
    r = g.youtube_upload(tmp_path / "v.mp4", "제목", **p)
    assert r["status"] == "needs_oauth" and r["missing"] == "client_secret.json"
    (tmp_path / "a.json").write_text("{}")
    assert g.oauth_status(**p)["missing"] == "token.json"
    (tmp_path / "b.json").write_text("{}")
    assert g.oauth_status(**p)["ok"]


def test_youtube_delete_guard_blocks_public_and_mismatch():
    s = _Svc()
    assert g.youtube_delete("v", "A", "A", "공개", service=s)["status"] == "blocked"
    assert g.youtube_delete("v", "A", "B", "비공개", service=s)["status"] == "blocked"
    assert g.youtube_delete("v", "A", "A", None, service=s)["status"] == "blocked"
    assert s.log == []
    assert g.youtube_delete("v", "A", "A", "비공개", service=s)["status"] == "deleted"
    assert s.log == ["videos.delete"]
    s2 = _Svc()  # API 영문 privacyStatus 도 같은 가드로 환산된다(private 만 통과)
    assert g.youtube_delete("v", "A", "A", "public", service=s2)["status"] == "blocked"
    assert g.youtube_delete("v", "A", "A", "private", service=s2)["status"] == "deleted"


def test_youtube_update_and_upload_private_default():
    s = _Svc()
    assert g.youtube_update("v", "A", "B", "N", service=s)["status"] == "blocked"
    assert g.youtube_update("v", "A", "A", "N", service=s)["status"] == "updated"
    assert g.youtube_upload(Path("x.mp4"), "제목", service=s)["privacy"] == "private"
    assert g.youtube_upload(Path("x.mp4"), "제목", privacy="all", service=s)["status"] == "blocked"


def test_blogger_draft_default_and_duplicate_block():
    s = _Svc()
    assert g.blogger_insert("b", "T", "<p>x</p>", service=s)["status"] == "draft"
    r = g.blogger_insert("b", "T", "<p>x</p>", is_draft=False, service=s, feed_checker=lambda t: True)
    assert r["status"] == "blocked"
    r = g.blogger_insert("b", "T", "<p>x</p>", is_draft=False, service=s, feed_checker=lambda t: False)
    assert r["status"] == "published"
    assert g.blogger_delete("b", "p", "A", "B", service=s)["status"] == "blocked"
    assert g.blogger_delete("b", "p", "A", "A", service=s)["status"] == "deleted"
    assert g.blogger_update("b", "p", "A", "A", service=s)["status"] == "blocked"


class _Page:
    url = "https://clip.naver.com/x"

    def __init__(self, v):
        self.v = v

    def evaluate(self, js):
        if isinstance(self.v, Exception):
            raise self.v
        return self.v


def test_offline_guard():
    assert nc.offline_guard(_Page(False)) is True
    assert nc.offline_guard(_Page(True)) is False
    assert nc.offline_guard(_Page(RuntimeError("x"))) is False
    ok, info = nc.open_upload(_Page(False), {})
    assert ok is False and info["reason"] == "offline"
