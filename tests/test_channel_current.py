import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import channel_current as cc  # noqa: E402


@pytest.fixture
def src(tmp_path):
    p = tmp_path / "post.html"
    p.write_text("<p>v1</p>", encoding="utf-8")
    return p


def test_product_needs_link_first(tmp_path, src):
    with pytest.raises(ValueError):
        cc.set_draft("naver_blog", source_file=src, product=True, base=tmp_path / "c")
    assert cc.load("naver_blog", base=tmp_path / "c") is None


def test_link_check_false_blocks(tmp_path, src):
    with pytest.raises(ValueError):
        cc.set_draft("naver_blog", source_file=src, product=True, partners_link="https://x",
                     link_check=lambda l: False, base=tmp_path / "c")


def test_missing_source(tmp_path):
    with pytest.raises(FileNotFoundError):
        cc.set_draft("blogger", source_file=tmp_path / "nope.html", base=tmp_path / "c")


def test_flow_publish_requires_matching_preview(tmp_path, src):
    b = tmp_path / "c"
    cc.set_draft("blogger", source_file=src, base=b)
    assert cc.check_publishable("blogger", base=b)  # 미리보기 전: 문제 있음
    cc.mark_previewed("blogger", base=b)
    assert cc.check_publishable("blogger", base=b) == []
    src.write_text("<p>changed</p>", encoding="utf-8")  # 미리보기 뒤 파일 변조
    assert any("불일치" in p for p in cc.check_publishable("blogger", base=b))


def test_refresh_overwrites_same_file_no_new_files(tmp_path, src):
    b = tmp_path / "c"
    cc.set_draft("blogger", source_file=src, base=b)
    before = sorted(p.name for p in src.parent.iterdir())
    sent = []
    cur = cc.refresh_draft("blogger", "<p>v2</p>", send=lambda p: sent.append(str(p)) or True, base=b)
    assert src.read_text(encoding="utf-8") == "<p>v2</p>"
    assert sorted(p.name for p in src.parent.iterdir()) == before
    assert sent == [str(src)] and cur["source_file"] == str(src)
    assert cc.check_publishable("blogger", base=b) == []


def test_refresh_without_slot(tmp_path):
    with pytest.raises(LookupError):
        cc.refresh_draft("youtube", "x", base=tmp_path / "c")


def test_record_live_and_delete_target(tmp_path, src):
    b = tmp_path / "c"
    cc.set_draft("naver_blog", source_file=src, base=b)
    with pytest.raises(LookupError):
        cc.delete_target("naver_blog", base=b)  # 아직 draft
    with pytest.raises(ValueError):
        cc.record_live("naver_blog", "", "", base=b)
    cc.record_live("naver_blog", "123", "https://blog/123", base=b)
    t = cc.delete_target("naver_blog", base=b)
    assert t["post_id"] == "123" and t["url"] == "https://blog/123"
    assert cc.clear_after_delete("naver_blog", "999", base=b) is False
    assert cc.clear_after_delete("naver_blog", "123", base=b) is True
    with pytest.raises(LookupError):
        cc.delete_target("naver_blog", base=b)
