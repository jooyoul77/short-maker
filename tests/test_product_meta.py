"""작업 지시서 #193 B — 고정댓글·설명란 자동 생성. 네트워크 없음."""
import youtube_uploader as yu
from studio.pipeline import product_meta as pm

LEGACY = ("👉 구매 링크는 채널 프로필(litt.ly/livingpick26) → [12번]에서 바로 보실 수 있어요!\n"
          "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.")


def _order(**kw):
    o = {"title": "식칼 내려놓는 3단 채칼 #주방꿀템", "littly_no": "12", "product_name": "대한명도 3단 채칼",
         "price": 13900, "benefits": ["3단 두께 조절", "안전 홀더", "세척 간편", "넷째"],
         "caution": "칼날이 날카로워요", "script": ["첫 문장?", "둘째 문장.", "셋째 문장."],
         "coupang_link": "https://link.coupang.com/a/abc", "hashtags": "#채칼 #주방꿀템 그냥",
         "tags": ["채칼", "주방"]}
    o.update(kw)
    return o


def test_concrete_pinned_comment_has_number_name_price_disclosure():
    c = pm.build_meta(_order())["pinned_comment"]
    for part in ("[12번]", "대한명도 3단 채칼", "13,900원", "3단 두께 조절", "litt.ly/livingpick26", pm.DISCLOSURE):
        assert part in c


def test_description_never_contains_coupang_direct_link():
    m = pm.build_meta(_order(description_intro="좋아요 https://link.coupang.com/a/x 여기 coupang.com/vp/1"))
    assert "coupang.com" not in m["description"] + m["pinned_comment"]
    assert m["coupang_link"] == "https://link.coupang.com/a/abc"


def test_meta_roundtrip_through_uploader_parse_meta_no_duplicate_note():
    meta = pm.build_meta(_order())
    got = yu.parse_meta(pm.sections(meta))
    assert got["description"] == meta["description"] and got["pinned_comment"] == meta["pinned_comment"]
    assert got["description"].count("litt.ly/livingpick26") == 1
    assert got["pinned_comment"].count("litt.ly/livingpick26") == 1
    assert yu.validate_meta(got) == []


def test_missing_littly_no_matches_legacy_note():
    assert yu.livingpick_note("12") == LEGACY
    assert pm.note_block("12") == LEGACY.split("\n")[0]
    assert pm.note_block("") == ""
    m = pm.build_meta(_order(littly_no=None))
    assert m["fallback"] and m["pinned_comment"] == "" and "litt.ly" not in m["description"]
    assert pm.build_meta(_order(littly_no=None, pinned_comment="직접 쓴 댓글"))["pinned_comment"] == "직접 쓴 댓글"
    assert pm.apply_order_defaults({"product_number": "08"})["littly_no"] == "08"


def test_price_format_variants():
    assert {pm.format_price(v) for v in (13900, "13900", "13,900원")} == {"13,900원"}
    assert pm.format_price(0) is None and pm.format_price(None) is None and pm.format_price("미정") is None


def test_benefits_limited_to_three_and_caution_line():
    d = pm.build_meta(_order())["description"]
    assert "✔ 핵심: 3단 두께 조절 · 안전 홀더 · 세척 간편" in d and "넷째" not in d
    assert "※ 주의: 칼날이 날카로워요" in d and d.startswith("첫 문장? 둘째 문장.") and "셋째" not in d
    assert d.endswith("#채칼 #주방꿀템")


def test_write_meta_sections_and_tags(tmp_path):
    p = pm.write_meta(_order(), tmp_path / "sub", "x")
    assert p.name == "x_meta.txt" and not p.read_bytes().startswith(b"\xef\xbb\xbf")
    secs = yu.parse_sections(p.read_text(encoding="utf-8"))
    assert set(secs) >= {"제목", "설명", "고정댓글", "상품번호", "쿠팡링크", "태그", "해시태그"}
    assert yu.parse_meta(p.read_text(encoding="utf-8"))["tags"] == ["채칼", "주방"]


def test_pinned_comment_within_youtube_limit():
    c = pm.build_meta(_order(benefits=["가" * 6000] * 3))["pinned_comment"]
    assert len(c) <= yu.COMMENT_MAX
    assert "대한명도 3단 채칼" in c.split("\n")[0]


def test_auto_meta_from_order_file(tmp_path):
    import json
    (tmp_path / "ep_order.json").write_text(json.dumps(_order()), encoding="utf-8")
    meta_p = tmp_path / "ep_meta.txt"
    assert yu.auto_meta(tmp_path / "ep_final.mp4", meta_p, None) == tmp_path / "ep_order.json" and meta_p.is_file()
    (tmp_path / "no_order.json").write_text(json.dumps(_order(littly_no=None)), encoding="utf-8")
    assert yu.auto_meta(tmp_path / "no_final.mp4", tmp_path / "no_meta.txt", None) is None
