"""224531676289 사고 재발 방지: 사진·쿠팡 파트너스 링크·태그·카테고리 하나라도 0이면 막는다."""
from pathlib import Path

import naver_blog_poster as p

DRAFT = Path(__file__).resolve().parent.parent / "docs" / "blog_drafts" / "20261225_naver_footwarmer_v2_draft.md"
OK_BODY = ("이 포스팅은 쿠팡 파트너스 활동의 일환으로 수수료를 제공받습니다.\n\n{{img:0}}\n\n"
           "{{link:https://link.coupang.com/a/abc123}}\n\n#발난로 #히터")


def _post(tmp_path, body=OK_BODY, extra=""):
    (tmp_path / "a.png").write_bytes(b"x")
    f = tmp_path / "p.md"
    f.write_text(f"---\ntitle: t\ncategory: 리빙픽\nimages: [a.png]\n{extra}---\n{body}\n", encoding="utf-8")
    return p.load_post(f)


def test_hashtag_line_becomes_tags(tmp_path):
    assert _post(tmp_path)["tags"] == ["발난로", "히터"]


def test_complete_post_passes(tmp_path):
    assert p.validate_post(_post(tmp_path)) == []


def test_missing_assets_block(tmp_path):
    post = _post(tmp_path, body="본문만")
    errs = " ".join(p.validate_post(post))
    assert "쿠팡 파트너스 단축링크" in errs and "태그 0개" in errs


def test_placeholder_link_rejected(tmp_path):
    post = _post(tmp_path, body=OK_BODY.replace("abc123", "REPLACE_ME"))
    assert any("단축링크" in e for e in p.validate_post(post))


def test_disclosure_required(tmp_path):
    post = _post(tmp_path, body=OK_BODY.replace("쿠팡 파트너스", "제휴"))
    assert any("대가성" in e for e in p.validate_post(post))


def test_gate_safe_mode_allows_zero_link_but_normal_blocks():
    rep = {"images_inserted": 1, "links": {"cards": 0, "text_only": 0}}
    assert p.content_gate(rep, {"mode": "safe", "tags": ["a"]}) == []
    assert any("링크" in e for e in p.content_gate(rep, {"mode": "normal", "tags": ["a"]}))
    assert any("이미지" in e for e in p.content_gate({"links": {}}, {"mode": "safe", "tags": ["a"]}))


def test_footwarmer_draft_has_real_short_link():
    # 12-25 초안에 실제 단축링크가 들어간 뒤로는 링크·사진·태그·카테고리 오류가 없어야 한다
    errs = p.validate_post(p.load_post(DRAFT))
    assert not [e for e in errs if "QA FAIL" in e]
