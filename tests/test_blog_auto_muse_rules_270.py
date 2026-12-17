"""#270 뮤즈 3대 검수 규칙(M-001~M-006) + Llama 우선 검수 모델 선택. 네트워크·LLM·발행 0건 (전부 주입)."""
import json
from datetime import datetime

from blog_auto import checks, config, feedback, local_review, run

FB = feedback.load()
LINK = "https://link.coupang.com/a/AAAA"
INV = {"themes": {"주방": [{"name": "에어프라이어", "shortlink": LINK, "price": 39900}]}}
YT = "https://www.youtube.com/@channel"


def draft(title="공기청정기 필터 교체 주기", body="공기청정기 필터를 안 갈면 냄새가 나요.", **kw):
    d = {"title": title, "body_markdown": body, "table_rows": [["항목", "A"], ["가격", "1"]], "tags": list("abcde")}
    d.update(kw)
    return d


def viol(res, rid):
    return [v for v in res["violations"] if v["rule_id"] == rid]


def run_one(slot, body, title="공기청정기 필터 교체 주기", facts=None, inventory=None, asg=None):
    return checks.run_checks(draft(title=title, body_markdown=body), slot, FB, facts, asg=asg, inventory=inventory)


# ---------- 룰 로딩 ----------
def test_rules_loaded_version2():
    assert FB["version"] == 2 and FB["warnings"] == []
    ids = {r["id"] for r in FB["rules"]}
    assert {f"M-00{i}" for i in range(1, 7)} <= ids and {"M-101", "M-102"} <= ids
    assert "결론적으로" in FB["banned_phrases"] and "놀라운" in FB["exaggeration_phrases"]
    assert FB["muse_params"]["title_topic_match"]["first_paragraph_chars"] == 300
    assert FB["check_params"]["naver_revenue"]["cta_max"] == 1 and FB["check_params"]["naver_info"]["chars"] == [1000, 1500]


def test_shorts_rules_not_in_blog_prompt():
    for slot in ("naver_1030", "naver_1930", "blogger_0800"):
        txt = feedback.prompt_text(FB, slot)
        assert "M-001" in txt and "M-101" not in txt


def test_render_md_keeps_user_lines():
    existing = "x\n\n## 추가 피드백 (옛 머리말)\n- 사람 줄 하나\n- 사람 줄 둘\n- 사람 줄 셋\n"
    out = feedback.render_md(FB, existing=existing)
    assert "## 뮤즈 3대 검수 규칙(자동 감수자)" in out and out.startswith(feedback.MD_HEADER)
    tail = out.split("## 추가 피드백", 1)[1]
    assert all(f"- 사람 줄 {n}" in tail for n in ("하나", "둘", "셋"))
    assert all(f"**M-00{i}**" in out for i in range(1, 7))


def test_unknown_check_is_warn_not_crash():
    fb = dict(FB, rules=FB["rules"] + [{"id": "X-1", "scope": "all", "rule": "x", "severity": "warn", "check": "typo_check"}])
    res = checks.run_checks(draft(), "naver_1030", fb)
    assert any(v["msg"] == "unknown_check:typo_check" and v["severity"] == "warn" for v in res["violations"])


# ---------- M-003 ----------
def test_m003_block_when_other_product_leads():
    facts = {"products": [{"name": "공기청정기"}, {"name": "가습기"}]}
    r = run_one("naver_1030", "가습기 물때는 일주일만 지나도 생겨요. 그래서 닦아야 해요.", facts=facts)
    v = viol(r, "M-003")
    assert len(v) == 1 and v[0]["severity"] == "block"


def test_m003_pass_and_warn():
    ok = run_one("naver_1030", "공기청정기 필터를 안 갈면 냄새가 나요.")
    assert not viol(ok, "M-003")
    ok2 = run_one("naver_1030", "![img](a.png)\n\n---\n\n공기청정기를 오래 쓰면 냄새가 나요.")      # 이미지·구분선은 건너뜀
    assert not viol(ok2, "M-003")
    w = run_one("naver_1030", "겨울 아침에 방이 건조하면 목이 따가워요.", facts={"products": [{"name": "공기청정기"}]})
    v = viol(w, "M-003")
    assert len(v) == 1 and v[0]["severity"] == "warn" and not [b for b in w["block"] if b["rule_id"] == "M-003"]


# ---------- M-004 ----------
def test_m004_revenue():
    notice = config.AFFILIATE_NOTICE
    two = f"에어프라이어예요.\n\n{LINK}\n\nhttps://link.coupang.com/a/BBBB\n\n{notice}"
    assert viol(run_one("naver_1930", two, inventory=INV), "M-004")
    one = f"에어프라이어예요.\n\n{LINK}\n\n{notice}"
    assert not viol(run_one("naver_1930", one, inventory=INV), "M-004")
    assert not viol(run_one("naver_1930", f"에어프라이어예요.\n\n{notice}", inventory=INV), "M-004")  # 0건은 CHK-AFF 가 잡음(중복 없음)
    assert viol(run_one("naver_1930", f"에어프라이어예요.\n\n{notice}", inventory=INV), "CHK-AFF")


def test_m004_info_and_blogger():
    assert viol(run_one("naver_1030", "공기청정기 이야기예요.\n\n아래 링크에서 확인하세요."), "M-004")
    assert not viol(run_one("naver_1030", "공기청정기 이야기예요.\n\n이 필터는 확인해 보세요."), "M-004")
    yt = f"공기청정기 이야기예요.\n\n채널: {YT}"
    assert not viol(run_one("blogger_0800", yt), "M-004")
    assert viol(run_one("blogger_0800", yt + "\n\n지금 확인 해 보세요"), "M-004")
    only_notice = "공기청정기 이야기예요.\n\n" + config.AFFILIATE_NOTICE
    assert checks.cta_count(only_notice, "naver_info")["total"] == 0


# ---------- M-005 / M-006 ----------
def test_m006_exaggeration():
    for phrase in ("놀라운 성능", "완벽한 마감", "무조건 최고"):
        v = viol(run_one("naver_1030", f"공기청정기 {phrase}이에요."), "M-006")
        assert v and v[0]["quote"] and v[0]["severity"] == "block", phrase
    assert not viol(run_one("naver_1030", "공기청정기 필터는 90일마다 갈아요."), "M-006")
    assert not viol(run_one("blogger_0800", "코스피가 사상 최고치를 썼어요."), "M-006")      # 시세 표현 오탐 방지


def test_m005_ai_tone():
    for phrase in ("결론적으로 좋아요", "필터를 확인할 수 있습니다", "다양한 필터가 있어요"):
        v = viol(run_one("naver_1030", f"공기청정기 {phrase}"), "M-005")
        assert v and v[0]["quote"] and v[0]["severity"] == "block", phrase
    assert not viol(run_one("naver_1030", "공기청정기 필터는 확인해 보세요."), "M-005")     # 오탐 방지 회귀


# ---------- M-001 ----------
def test_m001_numbers():
    facts = {"summary": "가격 39900"}
    assert not viol(run_one("naver_1030", "공기청정기는 39,900원이에요.", facts=facts), "M-001")
    r = run_one("naver_1030", "공기청정기는 29,900원이에요.", facts=facts)
    assert viol(r, "M-001") and r["unverified_numbers"] == ["29,900원"]
    f2 = {"products": [{"price": p} for p in (12900, 9900, 10900, 12920)]}
    assert not viol(run_one("naver_1930", "4종 합계 46,620원", facts=f2, inventory=INV), "M-001")
    assert viol(run_one("naver_1930", "4종 합계 46,600원", facts=f2, inventory=INV), "M-001")


def test_m001_saving_and_noise():
    f = {"products": [{"price": 8000, "list_price": 10000}, {"price": 9000, "list_price": 12000}]}
    assert checks.unverified_numbers("합계 17,000원, 절약 5,000원", f) == []       # 합계·차액 합계 재계산
    assert checks.unverified_numbers("2026년 12/14 10:30 에 샀어요 https://a.b/c/12345", {"summary": "x"}) == []
    assert checks.unverified_numbers("전력 1500W", {"summary": "전력 1500W"}) == []
    assert checks.unverified_numbers("전력 1700W", {"summary": "전력 1500W"}) == ["1700W"]


# ---------- M-002 ----------
def test_m002_links():
    notice = config.AFFILIATE_NOTICE
    bad = run_one("naver_1930", f"에어프라이어예요.\n\nhttps://link.coupang.com/a/ZZZZ\n\n{notice}", inventory=INV)
    assert viol(bad, "M-002") and bad["block"]
    ok = run_one("naver_1930", f"에어프라이어예요.\n\n{LINK}?subId=lp08\n\n{notice}", inventory=INV)
    assert not viol(ok, "M-002") and not viol(ok, "M-004")
    info = run_one("naver_1030", f"공기청정기예요.\n\n{LINK}", inventory=INV)
    assert len(viol(info, "CHK-NOAFF")) == 1 and not viol(info, "M-002")      # 중복 위반은 1건만
    assert not viol(run_one("blogger_0800", f"공기청정기예요.\n\n{YT}"), "M-002")   # 비제휴 링크는 검사하지 않음


# ---------- 모델 선택 ----------
def pick(tags, **kw):
    return local_review.pick_review_model(tags=tags, env=kw.pop("env", {}), **kw)


def test_pick_review_model(monkeypatch):
    monkeypatch.setattr(config, "load_schedule", lambda: {})
    assert pick(["qwen3:14b", "gemma4:12b", "llama3.1:8b"]) == ("llama3.1:8b", "llama:llama3.1:8b")
    assert pick(["llama3.1:8b", "llama3.3:70b"])[0] == "llama3.3:70b"
    assert pick(["llama3.1:8b", "llama3.2:3b"])[0] == "llama3.1:8b"
    assert pick(["llama3.1:latest", "llama3.1:70b"])[0] == "llama3.1:70b"
    assert pick(["tinyllama:latest", "codellama:7b", "llava:7b", "qwen3:14b"]) == ("qwen3:14b", "fallback:qwen3")
    assert pick(["gemma4:12b"]) == ("gemma4:12b", "fallback:gemma4")
    assert pick([]) == (None, "none")


def test_pick_ollama_down_and_override(monkeypatch):
    monkeypatch.setattr(config, "load_schedule", lambda: {"review_model": "from-config"})
    monkeypatch.setattr(local_review, "cached_tags", lambda: None)
    assert local_review.pick_review_model(tags=None, env={}) == ("from-config", "override")
    monkeypatch.setattr(config, "load_schedule", lambda: {})
    assert local_review.pick_review_model(tags=None, env={}) == (None, "ollama_down")
    assert local_review.pick_review_model(tags=["llama3.1:8b"], env={"BLOG_REVIEW_MODEL": "gemma4:12b"}) == ("gemma4:12b", "override")
    assert local_review.pick_review_model(tags=["llama3.1:8b"], override="qwen3:14b", env={"BLOG_REVIEW_MODEL": "x"}) == ("qwen3:14b", "override")


# ---------- status / report ----------
def test_status_and_report_record_review_model(tmp_path, monkeypatch):
    for n in ("REPORTS", "DRAFTS", "FACTS"):
        monkeypatch.setattr(config, n, tmp_path / n)
    monkeypatch.setattr("blog_auto.ledger.LEDGER", tmp_path / "ledger.jsonl")
    monkeypatch.setattr("blog_auto.ledger.PUBLISHED_MD", tmp_path / "p.md")
    monkeypatch.setattr("blog_auto.alert.OPEN", tmp_path / "open.json")
    monkeypatch.setattr("blog_auto.alert.SENT", tmp_path / "sent.json")
    body = ("방에 로봇청소기가 없으면 매일 바닥을 쓸어야 해서 번거로워요. 가격은 10,000원이에요. " * 26).strip()   # #399: 1,000~1,500자
    dr = {"title": "로봇청소기 단점 비교", "keyword": "로봇청소기", "body_markdown": body, "table_rows": [["항목", "A"], ["가격", "10,000원"], ["소음", "보통"]],
          "tags": list("abcde"), "fact_used": []}
    fake_review = lambda *a, **k: {"verdict": "pass", "violations": [], "muse": {"title_topic": "ok", "cta_count": 0, "number_link_original": "ok"},
                                    "model": "llama3.1:8b", "source": "llama"}
    d = dict(fb=FB, cfg=config.load_schedule(), rows=[], lock_path=tmp_path / "lock", status_path=tmp_path / "status.json",
             gen=lambda p, config=None: {"text": json.dumps(dr), "error": None}, review=fake_review,
             kw_fetch=lambda s: [], grounder=lambda q: {"ok": True, "text": "로봇청소기 10,000원", "urls": ["https://x"]},
             comfy=None, commit=lambda m: True, sender=lambda k, t: None, log=lambda m: None, inv_path=tmp_path / "inv.json", seo_gate=lambda *a, **k: {"score": 100, "pass": True, "block": [], "warn": []},
             poster=lambda ms: {"code": 0, "report": {"ok": True, "url": "https://blog.naver.com/ohjooyoul/9"}}, rss_titles=lambda: [])
    e = run.run_slot("naver_1030", datetime(2026, 12, 14, 10, 31), publish=True, deps=d)
    assert e["state"] == "published", e
    st = json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))["slots"]["naver_1030"]
    assert st["review_model"] == "llama3.1:8b" and st["review_model_source"] == "llama" and "_local_review" not in st
    rep = json.loads(next((tmp_path / "REPORTS").glob("*_naver_1030_report.json")).read_text(encoding="utf-8"))
    assert rep["local_review"]["model"] == "llama3.1:8b" and rep["local_review"]["verdict"] == "pass"
