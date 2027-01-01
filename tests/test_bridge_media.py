import json
import threading
import urllib.error
import urllib.request

import pytest

from tools import mini_bridge_api as mb

AUTH = "tok"


@pytest.fixture()
def root(tmp_path):
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "x.PNG").write_bytes(b"\x89PNGdata")
    (tmp_path / "s.jpg").write_bytes(b"jpgdata")
    (tmp_path / "t.mp4").write_bytes(b"mp4data")
    (tmp_path / "n.txt").write_text("no")
    return tmp_path


def test_ok_types(root):
    assert mb.get_media(root, "s.jpg") == (200, b"jpgdata", "image/jpeg")
    code, _, ctype = mb.get_media(root, "a/b/x.PNG")
    assert (code, ctype) == (200, "image/png")
    assert mb.get_media(root, "t.mp4")[2] == "video/mp4"


@pytest.mark.parametrize("rel", ["", "/s.jpg", "C:/s.jpg", "../s.jpg", "a/../s.jpg", "a\\b\\x.PNG", "s.jpg\x00.png", "n.txt"])
def test_bad_request(root, rel):
    assert mb.get_media(root, rel)[0] == 400


def test_missing_and_dir(root):
    assert mb.get_media(root, "none.jpg")[0] == 404
    (root / "d.png").mkdir()
    assert mb.get_media(root, "d.png")[0] == 404


def test_symlink_escape(root, tmp_path_factory):
    out = tmp_path_factory.mktemp("out")
    (out / "secret.png").write_bytes(b"x")
    try:
        (root / "lnk.png").symlink_to(out / "secret.png")
    except OSError:
        pytest.skip("symlink not permitted")
    assert mb.get_media(root, "lnk.png")[0] == 404


def test_too_big(root, monkeypatch):
    monkeypatch.setattr(mb, "MAX_MEDIA", 3)
    assert mb.get_media(root, "s.jpg")[0] == 413


def test_error_body_has_no_path(root):
    code, body, ctype = mb.get_media(root, "none.jpg")
    assert ctype == "application/json" and str(root) not in body.decode()
    assert "error" in json.loads(body)


def _serve(media_root, bridge_root):
    srv = mb.make_server(0, root=bridge_root, token=AUTH, media_root=media_root)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _req(srv, path, auth=AUTH, method="GET", data=None):
    req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{path}", data=data, method=method)
    if auth:
        req.add_header("Authorization", "Bearer " + auth)
    try:
        r = urllib.request.urlopen(req, timeout=5)
        return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def test_http(root, tmp_path_factory):
    srv = _serve(root, tmp_path_factory.mktemp("r"))
    try:
        assert _req(srv, "/media/s.jpg", auth=None)[0] == 401
        assert _req(srv, "/media/s.jpg", auth="bad")[0] == 401
        code, body, h = _req(srv, "/media/a/b/x.PNG")
        assert (code, body) == (200, b"\x89PNGdata")
        assert h["Content-Type"] == "image/png" and h["Cache-Control"] == "no-store"
        assert h["X-Content-Type-Options"] == "nosniff"
        assert _req(srv, "/media/%2e%2e/s.jpg")[0] == 400
        assert _req(srv, "/media/n.txt")[0] == 400
        assert _req(srv, "/media/")[0] in (400, 404)
        assert _req(srv, "/media/s.jpg", method="POST", data=b"{}")[0] == 404
    finally:
        srv.shutdown()
