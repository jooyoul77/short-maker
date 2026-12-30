"""#8053618984: blog_auto 4대 구멍(IT 시드 분리·14일 중복·팩트/시점/verdict 게이트·진화 로그). 네트워크·실발행 0."""
import json
from datetime import datetime

from blog_auto import config, dedup, feedback, gates, keywords, run, slots
from tools import log_event

DAY = "2026-12-25"


# ---- 1. 슬롯별 시드 분리 ----
def test_blogger_seeds_are_it_only():
    for d in ("2026-12-23", "2026-12-24", "2026-12-25", "2027-10-05"):
        seeds = slots.seeds_for("blogger_0800", d)
        assert seeds and all(slots.it_topic_ok(s) for s in seeds)
        assert not any(b in s for s in seeds for b in slots.IT_BANNED)
    assert "blogger_0800" not in slots.INFO_SLOTS
    assert any(k in " ".join(slots.IT_SEEDS) for k in ("UrBackup", "Bareos", "ReaR", "AWS"))


def test_naver_1030_keeps_life_issue_seeds():
    assert "김장" in " ".join(slots.seeds_for("naver_1030", "2026-12-25"))


def test_it_keyword_select_blocks_kimjang(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FACTS", tmp_path / "facts")
    pool = [{"relKeyword": "김장양념추천", "monthlyPcQcCnt": 500, "monthlyMobileQcCnt": 500, "compIdx": "낮음"},
            {"relKeyword": "UrBackup 백업 복구 방법", "monthlyPcQcCnt": 300, "monthlyMobileQcCnt": 300, "compIdx": "낮음"}]
    out = keywords.select("blogger_0800", DAY, fetch=lambda s: pool, rows=[], recent_rows=[])
    assert out["keyword"] == "UrBackup 백업 복구 방법"
    assert all("김장" not in c["keyword"] for c in out["candidates"])
    assert out["source"] == "it"


def test_it_fallback_has_no_life_words(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FACTS", tmp_path / "facts")
    out = keywords.select("blogger_0800", DAY, fetch=lambda s: [], rows=[{"keyword": "김장양념추천", "date": DAY}], recent_rows=[])
    assert out["keyword"] and slots.it_topic_ok(out["keyword"])


# ---- 2. 14일 미발행 초안 중복 ----
def _mk_draft(root, d8, slot, title, kw):
    p = root / f"{d8}_{slot}"
    p.mkdir(parents=True)
    (p / "draft.json").write_text(json.dumps({"draft": {"title": title}}), encoding="utf-8")
    (p / "facts.json").write_text(json.dumps({"keyword": kw}), encoding="utf-8")


def test_dedup_reads_unpublished_drafts_within_14_days(tmp_path):
    _mk_draft(tmp_path / "drafts", "20261224", "naver_1030", "김장양념추천 몇 kg", "김장양념추천")
    _mk_draft(tmp_path / "drafts", "20261201", "naver_1030", "옛날 글 연말정산", "연말정산")   # 24일 전: 범위 밖
    rows = dedup.draft_rows(DAY, 14, drafts_dir=tmp_path / "drafts", facts_dir=tmp_path / "none")
    assert [r["keyword"] for r in rows] == ["김장양념추천"]
    assert dedup.is_duplicate("김장양념추천", rows, keywords.topic_tokens)["dup"] is True
    assert dedup.is_duplicate("UrBackup 백업", rows, keywords.topic_tokens)["dup"] is False


def test_select_skips_keyword_from_unpublished_draft(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FACTS", tmp_path / "facts")
    recent = [{"date": "2026-12-24", "slot": "naver_1030", "keyword": "김장양념추천", "title": "김장양념추천 몇 kg", "src": "draft"}]
    pool = [{"relKeyword": "김장양념추천", "monthlyPcQcCnt": 900, "monthlyMobileQcCnt": 900, "compIdx": "낮음"},
            {"relKeyword": "난방비 절약 방법", "monthlyPcQcCnt": 400, "monthlyMobileQcCnt": 400, "compIdx": "낮음"}]
    out = keywords.select("naver_1030", DAY, fetch=lambda s: pool, rows=[], recent_rows=recent)
    assert out["keyword"] == "난방비 절약 방법"


def test_select_empty_keyword_when_all_duplicate(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FACTS", tmp_path / "facts")
    recent = [{"date": "2026-12-24", "slot": "x", "keyword": k, "title": "", "src": "draft"} for k in slots.IT_SEEDS]
    out = keywords.select("blogger_0800", DAY, fetch=lambda s: [], rows=[], recent_rows=recent)
    assert out["keyword"] == "" and "keyword_all_duplicate" in out["warnings"]


# ---- 3. 게이트 ----
def test_verdict_revise_blocks():
    assert gates.review_verdict_gate({"verdict": "revise", "violations": [{"rule_id": "F-002"}]})["block"]
    assert not gates.review_verdict_gate({"verdict": "pass"})["block"]
    assert not gates.review_verdict_gate(None)["block"]


def test_facts_zero_blocks():
    assert gates.facts_gate({"source": "none", "summary": "", "sources": [], "warnings": ["facts_empty"]})["block"]
    assert gates.facts_gate({"source": "rss", "summary": "a", "sources": []})["block"]
    assert not gates.facts_gate({"source": "rss", "summary": "a", "sources": ["https://x"]})["block"]


def test_stale_and_ended_event_blocks_present_tense():
    facts = {"summary": "로보락 8월까지 이벤트 진행", "source_dates": ["2026-08-30"]}
    st = gates.stale_check(facts, DAY)
    assert st["stale"] and st["age_days"] >= 30
    d = {"title": "로보락 이벤트", "body_markdown": "지금 이벤트를 진행하고 있어요."}
    assert gates.tense_gate(d, st)["block"]
    assert not gates.tense_gate({"title": "t", "body_markdown": "8월에 끝난 이벤트였어요."}, st)["block"]
    fresh = gates.stale_check({"summary": "x", "source_dates": ["2026-12-20"]}, DAY)
    assert not fresh["stale"] and not gates.tense_gate(d, fresh)["block"]
    assert gates.stale_check({"summary": "8월 31일 종료된 행사"}, DAY)["ended"]


def test_internal_phrase_leak_blocks():
    assert gates.leak_gate({"title": "t", "body_markdown": "## 자료 수집\n본문"})["block"]
    assert gates.leak_gate({"title": "t", "body_markdown": "## 키워드·주제 선정"})["block"]
    assert not gates.leak_gate({"title": "t", "body_markdown": "## 확인된 사실부터 볼게요\n본문"})["block"]


def test_sectioned_display_hides_internal_headings():
    from blog_auto import sectioned
    assert not any(p in " ".join(sectioned.DISPLAY.values()) for p in gates.LEAK_PHRASES)


# ---- run_slot 통합: dry-run 재현 ----
BODY = " ".join(f"{i}번째 서버는 매일 밤 {i}시에 사본을 만들어 두면 장애가 나도 하루 안에 되살릴 수 있어요." for i in range(1, 22)) + \
    " UrBackup 백업 복구 방법은 설치 후 클라이언트만 등록하면 끝나요. UrBackup 백업 복구 방법 설정은 어렵지 않아요. UrBackup 백업 복구 방법을 꼭 점검해 보세요." + " 보관 기간은 30일로 잡아요." * 10
IT_DRAFT = {"title": "UrBackup 백업 복구 방법 정리", "body_markdown": BODY, "table_rows": [["항목", "값"], ["주기", "1일"], ["보관", "30일"]],
            "tags": ["a", "b", "c", "d", "e"], "fact_used": []}
POOL = [{"relKeyword": "김장양념추천", "monthlyPcQcCnt": 900, "monthlyMobileQcCnt": 900, "compIdx": "낮음"},
        {"relKeyword": "UrBackup 백업 복구 방법", "monthlyPcQcCnt": 300, "monthlyMobileQcCnt": 300, "compIdx": "낮음"}] * 12


def _deps(tmp_path, draft, **kw):
    d = dict(fb=feedback.load(), cfg=config.load_schedule(), rows=[], lock_path=tmp_path / "lock", status_path=tmp_path / "status.json",
             gen=lambda p, config=None: {"text": json.dumps(draft), "error": None}, review=lambda *a, **k: None,
             kw_fetch=lambda s: POOL, grounder=lambda q: {"ok": True, "text": "UrBackup 설정", "urls": ["https://x"]},
             rss=lambda k: {"ok": False, "text": "", "urls": []}, ref_getter=lambda k: {"ok": False},
             comfy=None, commit=lambda m: True, sender=lambda k, t: None, log=lambda m: None, real_photos=[],
             inv_path=tmp_path / "inv.json", recent_posts=lambda: [], load_videos=lambda: [],
             seo_gate=lambda *a, **k: {"score": 100, "pass": True, "block": [], "warn": []},
             process_events_path=tmp_path / "events.jsonl", runs_path=tmp_path / "runs.jsonl")
    d.update(kw)
    return d


def _patch(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REPORTS", tmp_path / "rep")
    monkeypatch.setattr(config, "DRAFTS", tmp_path / "drafts")
    monkeypatch.setattr(config, "FACTS", tmp_path / "facts")


def test_run_blogger_dry_run_uses_it_keyword_and_logs_event(tmp_path, monkeypatch):
    _patch(tmp_path, monkeypatch)
    _mk_draft(tmp_path / "drafts", "20261224", "naver_1030", "김장양념추천", "김장양념추천")   # 어제 김장 초안이 있어도
    e = run.run_slot("blogger_0800", datetime(2026, 12, 25, 8, 0), deps=_deps(tmp_path, IT_DRAFT))
    assert e["keyword"] == "UrBackup 백업 복구 방법", e                                     # IT 키워드만 뽑는다
    ev = log_event.load_events(tmp_path / "events.jsonl")
    assert ev and ev[-1]["domain"] == "blog" and ev[-1]["track"] == "blog"
    runs = [json.loads(x) for x in (tmp_path / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert runs[-1]["keyword"] == e["keyword"]


def test_run_revise_verdict_with_only_deterministic_warnings_does_not_stop(tmp_path, monkeypatch):
    """verdict=revise 라도 지적이 전부 결정론 항목(경고로 낮춰짐)이면 막지 않는다(2026-12-30 모순 해소)."""
    _patch(tmp_path, monkeypatch)
    rv = {"verdict": "revise", "violations": [{"rule_id": "F-002", "quote": "zz", "fix": ""}], "model": "m", "source": "s"}
    e = run.run_slot("blogger_0800", datetime(2026, 12, 25, 8, 0), deps=_deps(tmp_path, IT_DRAFT, review=lambda *a, **k: rv))
    assert e["state"] != "review_failed", e


def test_run_revise_verdict_with_real_local_block_stops_review_failed(tmp_path, monkeypatch):
    _patch(tmp_path, monkeypatch)
    rv = {"verdict": "revise", "violations": [{"rule_id": "F-002", "quote": "zz", "fix": ""}], "model": "m", "source": "s"}
    monkeypatch.setattr(run.draft_mod, "local_violations", lambda *a, **k: ([{"rule_id": "X-1"}], []))
    e = run.run_slot("blogger_0800", datetime(2026, 12, 25, 8, 0), deps=_deps(tmp_path, IT_DRAFT, review=lambda *a, **k: rv))
    assert e["state"] == "review_failed" and e["error_code"] == "review_failed", e   # 차단 사유가 있으면 초안 단계에서 이미 막힌다
    ev = log_event.load_events(tmp_path / "events.jsonl")[-1]
    assert ev["result"] == "fail" and ev["reason_code"] == "review_failed" and ev["domain"] == "blog"


def test_run_facts_empty_stops(tmp_path, monkeypatch):
    _patch(tmp_path, monkeypatch)
    e = run.run_slot("blogger_0800", datetime(2026, 12, 25, 8, 0),
                     deps=_deps(tmp_path, IT_DRAFT, grounder=lambda q: {"ok": False, "text": "", "urls": []}))
    assert e["state"] == "review_failed" and "facts_empty" in e["error"], e


def test_run_stale_event_present_tense_blocked(tmp_path, monkeypatch):
    _patch(tmp_path, monkeypatch)
    bad = dict(IT_DRAFT, body_markdown=BODY + " 지금 이벤트를 진행하고 있어요.")
    e = run.run_slot("blogger_0800", datetime(2026, 12, 25, 8, 0), deps=_deps(
        tmp_path, bad, grounder=lambda q: {"ok": True, "text": "UrBackup 행사 8월까지", "urls": ["https://x"], "dates": ["2026-08-01"]}))
    assert e["state"] == "review_failed" and "stale_present_tense" in e["error"], e


def test_run_internal_phrase_leak_blocked(tmp_path, monkeypatch):
    _patch(tmp_path, monkeypatch)
    bad = dict(IT_DRAFT, body_markdown="## facts.json\n" + BODY)   # 자동 교체 대상이 아닌 누출은 그대로 차단
    e = run.run_slot("blogger_0800", datetime(2026, 12, 25, 8, 0), deps=_deps(tmp_path, bad))
    assert e["state"] == "review_failed" and "internal_phrase_leak" in e["error"], e


def test_run_internal_step_name_is_autofixed_not_blocked(tmp_path, monkeypatch):
    _patch(tmp_path, monkeypatch)
    bad = dict(IT_DRAFT, body_markdown="## 자료 수집\n" + BODY)
    e = run.run_slot("blogger_0800", datetime(2026, 12, 25, 8, 0), deps=_deps(tmp_path, bad))
    assert "internal_phrase_leak" not in str(e.get("error")), e
