from pathlib import Path

from scripts import littly_sync as ls


def test_normalize_image():
    assert ls.normalize_image("/images/abc") == {"url": "/images/abc"}
    assert ls.normalize_image("http://images/abc") == {"url": "/images/abc"}
    assert ls.normalize_image("https://x.com/a.jpg") == "https://x.com/a.jpg"
    assert ls.normalize_image({"url": "/images/z", "mediaId": 1}) == {"url": "/images/z", "mediaId": 1}
    assert ls.normalize_image(None) is None


def test_upload_image_returns_dict(monkeypatch):
    monkeypatch.setattr(ls, "api_upload", lambda *a, **k: {"data": {"url": "/images/q", "mediaId": 7, "presignedPost": {}}})
    monkeypatch.setattr(ls, "presigned_post", lambda *a, **k: None)
    assert ls.upload_image(Path("x.png"), "t") == {"url": "/images/q", "mediaId": 7}


def test_new_block_image_dict():
    b = ls.new_block("[01] a", "https://x", image="/images/k")
    assert b["image"] == {"url": "/images/k"}
