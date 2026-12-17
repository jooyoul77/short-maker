"""#399 계약 테스트 — 본문 주석/마크다운 제거 · 글 삭제 · 컨펌 후 발행 · 이슈 키워드/심화.

네트워크·브라우저·LLM 0회. playwright 는 import 되면 안 되므로 브라우저 경로는
`post_alive()`(urllib, opener 주입)와 `delete_posts()` 의 순수 판정 함수만 검사한다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import naver_blog_poster as poster
from blog_auto import checks, config, draft as draft_mod, facts as facts_mod, feedback, keywords, run, slots


# ---------------------------------------------------------------- 1. 본문 정제
def test_manuscript_has_no_html_comment(tmp_path):
    d = {"title": "테스트 제목", "body_markdown": "## 소제목\n본문 문장이에요.\n\n- 항목 하나", "tags": ["a", "b", "c", "d", "e"]}
    asg = {"category": "◆ 살림·주방·해외꿀템", "category_no": "11"}
    ms = poster and None  # poster 를 쓰지 않는다는 표시(아래에서 publish_naver 사용)
    from blog_auto import publish_naver
    p = publish_naver.write_manuscript(tmp_path, d, asg, [], "deadbeefcafe")
    text = p.read_text(encoding="utf-8")
    head, _, body = text.partition("\n---\n")
    assert "<!--" not in text, "본문에 HTML 주석이 남으면 스마트에디터에 글자로 찍힌다"
    assert "rules_hash: deadbeefcafe" in head, "rules_hash 는 front matter(메타)에만 남긴다"
    assert body.lstrip().startswith("본문") or "소제목" in body


def test_build_blocks_strips_comment_and_markdown(tmp_path):
    img = tmp_path / "a.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    body = "<!-- rules_hash:400779430310 -->\n## 오늘의 결론\n**굵게** 쓴 문장이에요.\n\n![alt](a.png)\n\n### 마지막\n`홈택스`에서 확인해요."
    post = {"body": body, "images": [], "base_dir": str(tmp_path), "title": "t", "tags": [], "mode": "", "category": ""}
    blocks = poster.build_blocks(post)
    texts = "\n".join(v for k, v in blocks if k == "text")
    assert "<!--" not in texts and "rules_hash" not in texts
    assert "## " not in texts and "### " not in texts
    assert "**" not in texts and "`" not in texts
    assert "오늘의 결론" in texts and "홈택스" in texts and "굵게" in texts
    assert [k for k, _ in blocks] == ["text", "image", "text"]


def test_clean_text_keeps_numbers_and_units():
    s = "12월 18일까지 1,000만 원, 16.5%가 돌아와요."
    assert poster.clean_text(s) == s


def test_clean_text_drops_rule_and_quote_markers():
    assert poster.clean_text("---\n> 인용문\n***") == "인용문"


# ---------------------------------------------------------------- 2. 삭제
def test_parse_log_no():
    assert poster.parse_log_no("https://blog.naver.com/ohjooyoul/224516883419") == "224516883419"
    assert poster.parse_log_no("logNo=224514742702&x=1") == "224514742702"
    assert poster.parse_log_no("224516883419") == "224516883419"
    assert poster.parse_log_no("없음") == ""


class _Resp:
    def __init__(self, status):
        self.status = status

    def read(self):
        return b""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_post_alive_fake_opener():
    def ok(req, timeout=None):
        return _Resp(200)

    def gone(req, timeout=None):
        raise poster.urllib.error.HTTPError(getattr(req, "full_url", "u"), 404, "gone", {}, None)

    def boom(req, timeout=None):
        raise TimeoutError("x")

    assert poster.post_alive("224516883419", opener=ok) is True
    assert poster.post_alive("224516883419", opener=gone) is False
    assert poster.post_alive("224516883419", opener=boom) is None


def test_delete_and_post_are_mutually_exclusive(tmp_path, capsys):
    with pytest.raises(SystemExit):
        poster.build_parser().parse_args(["--post", str(tmp_path / "a.md"), "--delete", "224516883419"])


def test_delete_parser_accepts_list_and_expect_title():
    a = poster.build_parser().parse_args(["--delete", "224516883419,224514742702", "--expect-title", "위생마스크"])
    assert poster.parse_log_no(a.delete.split(",")[0]) == "224516883419"
    assert a.expect_title == "위생마스크"


# ---------------------------------------------------------------- 3. 컨펌 후 발행
def _ms(tmp_path, slot="naver_1030", day="2026-12-17", title="연말정산 미리보기 마감"):
    d = tmp_path / f"{day.replace('-', '')}_{slot}"
    d.mkdir(parents=True)
    p = d / "manuscript.md"
    p.write_text(f"---\ntitle: {title}\ncategory: ◆ 살림·주방·해외꿀템\ntags: [a, b, c, d, e]\nmode: draft\n---\n본문\n", encoding="utf-8")
    return p


def test_approve_publishes_existing_manuscript(tmp_path, monkeypatch):
    ms = _ms(tmp_path)
    monkeypatch.setattr(config, "DRAFTS", tmp_path)
    monkeypatch.setattr(config, "REPORTS", tmp_path / "rep")
    called = {}

    def fake_publish(manuscript, title, keyword, **kw):
        called.update(manuscript=str(manuscript), title=title, keyword=keyword)
        return {"state": "published", "attempts": 1, "error_code": "", "url": "https://blog.naver.com/ohjooyoul/1", "report": {}}

    monkeypatch.setattr(run.publish_naver, "publish", fake_publish)
    monkeypatch.setattr(run, "finish", lambda *a, **k: None)
    out = run.approve_slot("naver_1030", "2026-12-17", config.now_kst(), deps={})
    assert out["state"] == "published" and out.get("approved") is True
    assert called["manuscript"] == str(ms) and called["title"].startswith("연말정산")


def test_approve_missing_manuscript(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DRAFTS", tmp_path)
    hit = {"n": 0}

    def fake_publish(*a, **k):
        hit["n"] += 1
        return {"state": "published", "url": "x"}

    monkeypatch.setattr(run.publish_naver, "publish", fake_publish)
    monkeypatch.setattr(run, "finish", lambda *a, **k: None)
    out = run.approve_slot("naver_1030", "2026-12-17", config.now_kst(), deps={})
    assert out["state"] == "approve_failed" and hit["n"] == 0


def test_run_bat_has_no_publish():
    bat = (config.ROOT / "run_blog_auto.bat").read_text(encoding="utf-8", errors="replace")
    line = [ln for ln in bat.splitlines() if "blog_auto.run" in ln][0]
    assert "--publish" not in line, "#399: 자동 실행은 초안까지만 만든다"


# ---------------------------------------------------------------- 4. 글자수 1,000~1,500
def test_info_chars_1000_1500():
    assert feedback.load()["check_params"]["naver_info"]["chars"] == [1000, 1500]
    assert slots.SLOTS["naver_1030"]["chars"] == (1000, 1500)
    assert slots.INFO_CHARS == (1000, 1500)


def test_safe_line_prompt_uses_new_span():
    t = (config.PROMPT_DIR / "slot_info.md").read_text(encoding="utf-8")
    assert "1,000~1,500" in t and "400~600" not in t


# ---------------------------------------------------------------- 5. 키워드
def test_keyword_rules_load():
    r = keywords.rules()
    assert "마스크" in r["banned_terms"] and r["recent_topic_days"] == 7


def test_banned_and_recent_topic_excluded_from_rank():
    rows = [
        {"relKeyword": "위생마스크 추천", "monthlyPcQcCnt": 900, "monthlyMobileQcCnt": 2100, "compIdx": "낮음"},
        {"relKeyword": "식당마스크", "monthlyPcQcCnt": 500, "monthlyMobileQcCnt": 900, "compIdx": "낮음"},
        {"relKeyword": "연말정산 미리보기", "monthlyPcQcCnt": 3000, "monthlyMobileQcCnt": 9000, "compIdx": "중간"},
        {"relKeyword": "겨울 가습기 물때", "monthlyPcQcCnt": 400, "monthlyMobileQcCnt": 800, "compIdx": "낮음"},
    ]
    ledger_rows = [{"date": "2026-12-15", "keyword": "위생마스크"}]
    out = keywords.rank(rows, 8, set(), "2026-12-17", min_vol=50, rows_ledger=ledger_rows)
    kws = [c["keyword"] for c in out]
    assert all("마스크" not in k for k in kws), "마스크·업소용 잡템은 후보에서 뺀다"
    assert "겨울 가습기 물때" in kws and "연말정산 미리보기" in kws


def test_info_slot_uses_issue_seeds_only():
    seeds = slots.seeds_for("naver_1030", "2026-12-17")
    joined = " ".join(seeds)
    assert "생활용품" not in joined and "주방용품" not in joined
    assert any("연말정산" in s or "환율" in s or "물가" in s for s in seeds)
    assert any("로봇청소기" in s for s in slots.seeds_for("naver_1930", "2026-12-17")), "상품 슬롯 씨앗은 그대로"


def test_seeds_rotate_by_day():
    a = slots.seeds_for("naver_1930", "2026-12-17")
    b = slots.seeds_for("naver_1930", "2026-12-18")
    assert a != b


def test_select_uses_issue_seed_for_info_slot(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FACTS", tmp_path)
    calls = []

    def fetch(seed):
        calls.append(seed)
        return [{"relKeyword": f"{seed}", "monthlyPcQcCnt": 1000, "monthlyMobileQcCnt": 3000, "compIdx": "낮음"}]

    out = keywords.select("naver_1030", "2026-12-17", fetch=fetch, rows=[])
    assert calls and all("용품" not in c for c in calls), "정보 슬롯은 상품 씨앗으로 검색하지 않는다"
    assert out["keyword"]


# ---------------------------------------------------------------- 6. 상위 블로그 참고
SEARCH_HTML = """
<li><a href="https://blog.naver.com/off_2/224519522219">2026 연말정산 미리보기 12월 18일까지<span>새 창 열림</span></a></li>
<li><a href="https://blog.naver.com/loyal90/224516097913">연말정산 미리보기, 12월 18일 전에 봐야 할 것</a></li>
<li><a href="https://blog.naver.com/off_2/224519522219">중복 링크</a></li>
"""
POST_HTML = """
<div>🧾 2026 연말정산 미리보기</div>
<div>Chapter 1. 입력할 것</div>
<div>이번 문단은 조금 길게 설명하는 본문이라 소제목이 아니에요. 그래서 outline 에서 빠져야 합니다.</div>
<div>📌 기간</div>
<div>✅ 12월 31일까지 점검</div>
"""


def test_ref_brief_parses_top_blogs():
    def searcher(url, timeout=None):
        return _Resp(200)

    ref = facts_mod.ref_brief("연말정산 미리보기", searcher=lambda kw, limit=5: [
        {"title": "2026 연말정산 미리보기 12월 18일까지", "url": "https://blog.naver.com/off_2/224519522219", "blog": "off_2"},
        {"title": "연말정산 미리보기, 12월 18일 전에 봐야 할 것", "url": "https://blog.naver.com/loyal90/224516097913", "blog": "loyal90"},
    ], line_fetcher=lambda url: ["Chapter 1. 입력할 것", "📌 기간"])
    assert ref["ok"] and len(ref["posts"]) == 2
    assert ref["posts"][0]["outline"] == ["Chapter 1. 입력할 것", "📌 기간"]
    assert ref["titles"] and ref["top_chars"] >= 0


def test_blog_search_parses_html_once_per_link():
    html = SEARCH_HTML
    got = facts_mod.parse_blog_search(html, limit=5)
    urls = [g["url"] for g in got]
    assert urls == ["https://blog.naver.com/off_2/224519522219", "https://blog.naver.com/loyal90/224516097913"]
    assert got[0]["title"].startswith("2026 연말정산") and "새 창" not in got[0]["title"]


def test_post_lines_keeps_short_lines_only():
    lines = facts_mod.parse_post_lines(POST_HTML)
    assert "Chapter 1. 입력할 것" in lines and "📌 기간" in lines
    assert not any(len(x) > 60 for x in lines)


def test_crowded_detects_official_dominated():
    posts = [{"blog": "kbcard", "title": "[공식] 연말정산 안내"}, {"blog": "nts", "title": "보도자료"},
             {"blog": "naver", "title": "연말정산"}, {"blog": "somebody", "title": "내 후기"}]
    assert facts_mod.crowded(posts)["official_ratio"] >= 0.75
    assert facts_mod.crowded([{"blog": "a1", "title": "내가 써본"}, {"blog": "b2", "title": "정리"}])["crowded"] is False


def test_facts_text_includes_ref():
    f = {"keyword": "연말정산 미리보기", "ref": {"ok": True, "posts": [{"title": "t", "blog": "b", "outline": ["o1"]}], "titles": ["t"]}}
    t = draft_mod.facts_text(f)
    assert "ref" in t and "o1" in t


# ---------------------------------------------------------------- 7. 검수(제목 중복·키워드 반복)
def _draft(body, title="연말정산 미리보기 12월 18일 마감 주의점", tags=None):
    return {"title": title, "body_markdown": body, "tags": tags or ["a", "b", "c", "d", "e"],
            "table_rows": [["항목", "값"], ["연금", "900만 원"]]}


def _facts(ref_titles=None, ref=True):
    return {"keyword": "연말정산 미리보기", "day": "2026-12-17",
            "summary": "12월 18일까지, 연금저축 600만 원, IRP 900만 원, 1,000만 원 한도",
            "ref": {"ok": ref, "posts": [], "titles": ref_titles or []}}


def test_title_duplicate_top_warns_or_blocks():
    body = "연말정산 미리보기를 안 하면 손해예요.\n\n## 이유\n연말정산 미리보기 때문이에요."
    dup = _draft(body, title="2026 연말정산 미리보기 12월 18일까지")
    ck = checks.run_checks(dup, "naver_1030", feedback.load(), _facts(ref_titles=["2026 연말정산 미리보기 12월 18일까지"]),
                           asg={"safe_mode": True, "chars": (1000, 1500)}, safe=True, keyword="연말정산 미리보기")
    ids = {v["rule_id"] for v in ck["block"] + ck["warn"]}
    assert "CHK-TDUP" in ids
    assert any(v["rule_id"] == "CHK-TDUP" and v["severity"] == "block" for v in ck["block"])


def test_title_unique_passes():
    body = "연말정산 미리보기를 안 하면 손해예요." * 5
    ck = checks.run_checks(_draft(body, title="연말정산 미리보기 놓치기 쉬운 공제 정리"),
                           "naver_1030", feedback.load(), _facts(ref_titles=["전혀 다른 제목"]),
                           asg={"safe_mode": True, "chars": (1000, 1500)}, safe=True, keyword="연말정산 미리보기")
    assert not [v for v in ck["block"] if v["rule_id"] == "CHK-TDUP"]


def test_keyword_repeat_upper_bound_blocks():
    body = ("연말정산 " * 20)
    ck = checks.run_checks(_draft(body), "naver_1030", feedback.load(), None,
                           asg={"safe_mode": True, "chars": (1000, 1500)}, safe=True, keyword="연말정산")
    assert any(v["rule_id"] == "CHK-KWREP" and v["severity"] == "block" for v in ck["block"])


def test_keyword_repeat_low_warns():
    body = "다른 이야기만 하는 본문이에요. " * 8
    ck = checks.run_checks(_draft(body), "naver_1030", feedback.load(), None,
                           asg={"safe_mode": True, "chars": (1000, 1500)}, safe=True, keyword="연말정산")
    assert any(v["rule_id"] == "CHK-KWREP" and v["severity"] == "warn" for v in ck["warn"])


# ---------------------------------------------------------------- 8. 직행 레인(집 PC) 삭제 주문
def test_direct_lane_allows_delete_but_not_publish():
    from studio import direct_lane

    order = direct_lane.parse_order(
        "# 주석\nDIRECT_SCRIPT: naver_blog_poster.py\n"
        'DIRECT_ARGS: ["--delete", "224516883419", "--expect-title", "위생마스크"]\n')
    assert order["args"] == ["--delete", "224516883419", "--expect-title", "위생마스크"]
    with pytest.raises(ValueError):
        direct_lane.parse_order('DIRECT_SCRIPT: naver_blog_poster.py\nDIRECT_ARGS: ["--post", "x.md", "--publish"]')


def test_delete_orders_are_valid_direct_orders():
    from studio import direct_lane

    found = [p for d in ("orders", "done") for p in (config.ROOT / "queue" / d).glob("claude_task_399c_delete_*.txt")]
    assert len(found) == 2, [p.name for p in found]
    for p in found:
        text = p.read_text(encoding="utf-8")
        assert direct_lane.is_direct_order(text), p.name
        order = direct_lane.parse_order(text)
        assert "--delete" in order["args"] and "--expect-title" in order["args"]


def test_row_title_prefers_post_title_over_buttons():
    class El:
        def __init__(self, txt):
            self.txt = txt

        def inner_text(self):
            return self.txt

    class Scope:
        def __init__(self, els):
            self.els = els

        def locator(self, sel):
            return SimpleNamespace(all=lambda: self.els)

    row = Scope([El("수정"), El("삭제"), El("위생마스크 vs 보건용 마스크 차이와 올바른 착용법")])
    assert poster.row_title(row) == "위생마스크 vs 보건용 마스크 차이와 올바른 착용법"
    assert poster.row_title(Scope([El("수정"), El("삭제")])) == ""
