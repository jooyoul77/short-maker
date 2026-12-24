from PIL import Image

from blog_auto import drive_drafts
from tools import check_large_files


def test_copy_draft(tmp_path):
    ms = tmp_path / "manuscript.md"
    ms.write_text("본문", encoding="utf-8")
    img = tmp_path / "a.png"
    Image.new("RGB", (1200, 900)).save(img)
    d = drive_drafts.copy_draft(ms, [("hero", img)], "2026-12-24", "naver_1030", root=tmp_path / "drv")
    assert d.name == "20261224_naver_1030"
    assert (d / "manuscript.md").read_text(encoding="utf-8") == "본문"
    t = d / "thumbs" / "a.jpg"
    assert t.exists() and Image.open(t).width <= 480


def test_copy_draft_missing_drive_is_noop(monkeypatch, tmp_path):
    monkeypatch.setattr(drive_drafts, "DRIVE_DRAFTS", tmp_path / "no" / "rendered" / "blog_drafts")
    monkeypatch.setenv("BLOG_DRIVE_COPY", "1")
    assert drive_drafts.copy_draft("x", [], "2026-12-24", "s") is None


def test_large_check_importable():
    assert check_large_files.LIMIT == 50 * 1024 * 1024
