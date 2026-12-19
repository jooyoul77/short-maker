import json
from datetime import datetime

from sm.cli import main as cli
from sm.collectors.web_fetch import Http
from sm.engines import price_range as pr
from sm.engines import youtube_audit as ya
from sm.engines import product_brief
from sm.artifacts import gates

NOW = datetime(2026, 12, 20, 10, 0)
U = "https://www.coupang.com/vp/products/"


def page(price, extra=""):
    return f'<meta property="product:price:amount" content="{price}">{extra}'


def mk_http(table):
    seen = {}

    def op(u, t):
        s, b = table[u]
        seen["status"] = s
        return s, b
    h = Http(opener=op, min_interval=0, sleep=lambda s: None)
    h._seen = seen
    return h


def vid(**k):
    d = {"id": "short_20", "number": 20, "title": "청소기 써보니", "description": "링크 (확인일 기준 59,900원)",
         "pinned_comment": "최저가 (확인일 기준 59,900원)", "url": U + "1", "listed_price": 59900, "alternatives": []}
    d.update(k)
    return d


def test_to_range():
    assert pr.to_range(59900) == "5만 원대" and pr.to_range(8900) == "8천 원대" and pr.to_range(201520) == "20만 원대"
    assert pr.to_range(500) == "1천 원 미만"


def test_exact_price_detection():
    assert pr.exact_prices("59,900원 딱 5만 원대 9800 원") == ["59,900원", "9800 원"]
    assert pr.exact_prices("5만 원대, 8천 원대") == []
    assert pr.scrub("지금 59,900원") == "지금 5만 원대"


def test_brief_rewrite_and_meta_txt(tmp_path):
    h = {"candidates": [{"type": "number", "score": 1, "count": 1, "examples": ["5만원 이하 매트"]}]}
    raw = {"id": "p1", "name": "매트", "specs": {"크기": "60cm"}, "price_min": 201520,
           "reviews": {"cons": ["무겁다"], "safety": []}, "competitor_videos": []}
    b = product_brief.build(raw, h)
    assert b["facts"]["price_range"] == "20만 원대"
    meta = product_brief.write_bundle(b, tmp_path)
    txt = (tmp_path / "meta.txt").read_text(encoding="utf-8")
    assert "201,520원" in txt and "201,520" not in json.dumps(meta, ensure_ascii=False)
    assert "201,520" not in "".join(s["line"] + s["note"] for s in b["slots"])


def test_gate_blocks_exact_price_in_slot_and_title():
    errs = gates._exact_price_errs({"title": "청소기 59,900원", "title_candidates": ["좋은 5만 원대"]}, ["지금 59,900원이에요"])
    assert len(errs) == 2 and any("제목" in e for e in errs) and any("대본" in e for e in errs)
    assert gates._exact_price_errs({"title": "5만 원대 청소기", "title_candidates": ["8천 원대"]}, ["5만 원대예요"]) == []


def test_soldout_patch_set():
    alt = U + "2"
    h = mk_http({U + "1": (200, page(59900, "일시품절 OutOfStock")), alt: (200, page(62000))})
    r = ya.audit_video(vid(alternatives=[{"name": "B청소기", "url": alt}], littly_number=20), h, NOW)
    assert r["finding"]["problems"] == ["soldout"]
    by = {p["field"]: p for p in r["patches"]}
    assert by["title"]["new"].startswith("[품절] ")
    assert "[품절]" in by["pinned_comment"]["new"] and "2026-12-20" in by["pinned_comment"]["new"]
    assert by["littly_link"]["new"] == alt and by["littly_link"]["label"].startswith("[20번]")


def test_deleted_without_alternative_has_no_littly_patch():
    h = mk_http({U + "1": (404, "")})
    r = ya.audit_video(vid(), h, NOW)
    assert r["finding"]["problems"] == ["deleted"] and "littly_link" not in {p["field"] for p in r["patches"]}


def test_price_change_updates_confirm_tag():
    h = mk_http({U + "1": (200, page(69900))})
    r = ya.audit_video(vid(), h, NOW)
    assert r["finding"]["problems"] == ["price_change"]
    assert {p["field"] for p in r["patches"]} == {"description", "pinned_comment"}
    assert all("(확인일 기준 69,900원)" in p["new"] and "59,900" not in p["new"] for p in r["patches"])


def test_no_change_no_patch():
    h = mk_http({U + "1": (200, page(59900))})
    r = ya.audit_video(vid(), h, NOW)
    assert r["finding"] is None and r["patches"] == []


def test_cli_blocks_apply_and_writes_artifacts(tmp_path, monkeypatch):
    assert cli.main(["youtube-audit", "--apply"]) == 2
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(tmp_path / "art"))
    res = {"checked": 1, "findings": [], "patches": []}
    paths = ya.save(res, tmp_path / "art", "t")
    assert (tmp_path / "art" / "youtube_audit_t.patches.json").is_file() and paths["diff"].endswith(".diff.txt")
