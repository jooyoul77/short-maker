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


def test_tidy_prices_on_edit():
    blocks = [{"title": "[01] a", "price": "", "originalPrice": "", "url": "u"},
              {"title": "[02] b", "price": 1000, "originalPrice": None, "url": "u"}]
    out, _ = ls.plan_edit(blocks, 2, {"price": 2000})
    assert out[0]["price"] is None and out[0]["originalPrice"] is None
    assert out[1]["price"] == 2000


def test_upload_image_uses_numeric_id_as_media_id(monkeypatch):
    # 실제 /media 응답 모양: data 래퍼 없이 최상위에 id(숫자)·url·presignedPost
    monkeypatch.setattr(ls, "api_upload", lambda *a, **k: {"id": 4431957, "url": "/images/vVOB", "presignedPost": {}, "createdAt": "x"})
    monkeypatch.setattr(ls, "presigned_post", lambda *a, **k: None)
    assert ls.upload_image(Path("x.png"), "t") == {"url": "/images/vVOB", "mediaId": 4431957}


def test_new_block_image_dict():
    b = ls.new_block("[01] a", "https://x", image="/images/k")
    assert b["image"] == {"url": "/images/k"}
