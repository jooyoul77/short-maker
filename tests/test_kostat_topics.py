"""#288 kostat_topics 단위 테스트 — 네트워크·Ollama·Gemini 호출 없음(픽스처·가짜 클라이언트만)."""
import argparse
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import kostat_topics as kt  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "kostat"
DAY = "2026-12-14"
CAND_KEYS = {"id", "source", "title", "hook", "numbers", "why_crisis", "facts", "direction", "quality", "llm"}


def rd(name):
    return kt.decode((FIX / name).read_bytes())


@pytest.fixture
def env(tmp_path, monkeypatch):
    d = tmp_path / "data"
    monkeypatch.setattr(kt, "SEEN", d / "kostat_seen.json")
    monkeypatch.setattr(kt, "CACHE", d / "kostat_cache" / "last_good.json")
    monkeypatch.setattr(kt, "BRIEF_MD", d / "brief" / "kostat_candidates.md")
    monkeypatch.setattr(kt, "BRIEF_JSON", d / "brief" / "kostat_candidates.json")
    monkeypatch.setattr(kt, "ARCHIVE", d / "brief" / "kostat")
    monkeypatch.setattr(kt, "FACTS_DIR", d / "brief" / "kostat_facts")
    monkeypatch.setattr(kt, "ORDER_DIR", tmp_path / "work" / "orders")
    monkeypatch.setattr(kt, "LOG_DIR", tmp_path / "output")
    return tmp_path


def args(**kw):
    base = dict(date=DAY, days=40, limit=5, fetch_detail=10, dry_run=False, rescan=False, no_llm=True,
                no_gemini=True, offline=None, emit_facts=True)
    base.update(kw)
    return argparse.Namespace(**base)


class FakeLLM:
    name = "fake:1"

    def __init__(self, fn):
        self.fn = fn

    def ask(self, system, user):
        return json.dumps(self.fn(user), ensure_ascii=False), "fake:1"


class DeadFetcher(kt.Fetcher):
    def rss(self):
        raise kt.FetchError("down")

    def board(self, b):
        raise kt.FetchError("down")

    def detail(self, it):
        raise kt.FetchError("down")


def good_llm(user):
    return {"title": "10월 소매판매 4.2% 줄었어요", "hook": ["가계 소비가 꺾였어요", "소매판매 4.2퍼센트 감소"],
            "numbers": [{"label": "소매판매(전월비)", "value": "-4.2", "unit": "%"},
                        {"label": "전산업 생산(전월비)", "value": "-2.1", "unit": "%"}],
            "why_crisis": "소비와 생산이 같이 줄었어요", "direction": "negative"}


def test_parse_rss():
    r = kt.parse_rss((FIX / "rss.xml").read_bytes())
    assert len(r) == 10
    assert r[0]["key"] == "11113:448246" and r[0]["title"] == "2025년 일자리행정통계 결과"
    assert r[0]["published"] == "2026-12-09 13:56"
    assert "일자리" in r[0]["summary"]


def test_parse_board_list_industry():
    rows = kt.parse_board_list(rd("list_industry.html"), "a10301050100", "216")
    row = next(x for x in rows if x["title"] == "2026년 10월 산업활동동향")
    assert row["list_no"] == "448159" and row["published"] == "2026-11-30" and row["key"] == "216:448159"
    assert all("-->" not in x["title"] and "\r" not in x["title"] for x in rows)
    assert "act=view&list_no=448159" in row["url"]


def test_parse_detail_industry():
    d = kt.parse_detail(rd("view_industry.html"))
    assert any("소매판매" in b and "4.2%" in b for b in d["bullets"])
    assert d["dept"] == "산업동향과" and d["published"] == "2026-11-30"
    assert not any("042-" in l for l in d["lines"])  # 전화번호는 본문 줄에 없다


def test_dedup_and_seen_cap(env):
    r1 = kt.run(args(), fetcher=kt.OfflineFetcher(FIX))
    first = json.loads(kt.BRIEF_JSON.read_text(encoding="utf-8"))
    assert r1 == 0 and first["collected"]["new"] > 0
    kt.run(args(), fetcher=kt.OfflineFetcher(FIX))
    second = json.loads(kt.BRIEF_JSON.read_text(encoding="utf-8"))
    assert second["collected"]["new"] == 0
    assert not {c["source"]["key"] for c in first["candidates"]} & {c["source"]["key"] for c in second["candidates"]}
    seen = {"schema": kt.SEEN_SCHEMA, "updated_at": "", "items": {
        f"1:{i}": {"title": str(i), "published": "2026-01-01", "first_seen": f"2026-{1 + i // 100:02d}-{1 + i % 28:02d}", "candidate": False}
        for i in range(520)}}
    kt.save_seen(seen)
    saved = json.loads(kt.SEEN.read_text(encoding="utf-8"))
    assert saved["schema"] == kt.SEEN_SCHEMA and len(saved["items"]) == kt.SEEN_MAX
    assert "1:0" not in saved["items"] and "1:519" in saved["items"]


def test_seen_corrupt_restarts(env):
    kt.SEEN.parent.mkdir(parents=True)
    kt.SEEN.write_text("{not json", encoding="utf-8")
    assert kt.load_seen()["items"] == {}


def test_fallback_stale_keeps_brief(env):
    assert kt.run(args(), fetcher=kt.OfflineFetcher(FIX)) == 0  # 캐시 채우기
    before = kt.BRIEF_JSON.read_bytes()
    kt.SEEN.unlink()
    assert kt.run(args(), fetcher=DeadFetcher()) == 0
    assert kt.BRIEF_JSON.read_bytes() == before  # 덮어쓰지 않음
    assert not kt.SEEN.exists()


def test_stale_builds_candidates_dry(env, capsys):
    kt.run(args(), fetcher=kt.OfflineFetcher(FIX))
    kt.SEEN.unlink()
    kt.run(args(dry_run=True), fetcher=DeadFetcher())
    out = json.loads(capsys.readouterr().out)
    assert out["run"]["stale"] is True and out["candidates"]


def test_no_cache_exit3(env):
    assert kt.run(args(), fetcher=DeadFetcher()) == 3
    assert not kt.BRIEF_JSON.exists() and not kt.SEEN.exists()


def test_no_llm_schema(env):
    assert kt.run(args(), fetcher=kt.OfflineFetcher(FIX)) == 0
    d = json.loads(kt.BRIEF_JSON.read_text(encoding="utf-8"))
    assert set(d) == {"schema", "generated_at", "run", "collected", "candidates", "dropped"}
    assert d["candidates"]
    for c in d["candidates"]:
        assert set(c) == CAND_KEYS
        assert c["llm"] == "fallback:none" and c["quality"]["tier"] == "low"
    assert kt.BRIEF_MD.read_text(encoding="utf-8").startswith("# 통계청 보도자료 주제 후보 — 2026-12-14")
    assert (kt.ARCHIVE / f"{DAY}.json").exists()


def test_number_not_in_source_dropped(env):
    def bad(user):
        d = good_llm(user)
        d["numbers"][0]["value"] = "-7.7"
        return d
    kt.run(args(), fetcher=kt.OfflineFetcher(FIX), llm=FakeLLM(bad))
    d = json.loads(kt.BRIEF_JSON.read_text(encoding="utf-8"))
    assert any(x["reason"] == "number_not_in_source" and "7.7" in x["detail"] for x in d["dropped"])


def test_sign_insensitive_and_comma():
    assert kt.verify_numbers(["소매판매 -4.2%"], "소매판매 4.2% 감소") == []
    assert kt.verify_numbers(["29179", "29,179천명"], "취업자 29,179천명") == []
    assert kt.verify_numbers(["7.7%"], "4.2%") == ["7.7"]


def test_direction_positive_calm_and_crisis_word(env):
    def pos(user):
        d = good_llm(user)
        d["direction"] = "positive"
        d["why_crisis"] = "소비가 안정적이에요"
        return d
    kt.run(args(), fetcher=kt.OfflineFetcher(FIX), llm=FakeLLM(pos))
    d = json.loads(kt.BRIEF_JSON.read_text(encoding="utf-8"))
    # 산업활동동향은 코드 방향이 negative → LLM positive 는 그대로 calm(숫자는 원문에 있음)
    assert any(c["quality"]["tier"] == "calm" for c in d["candidates"])

    def pos_crisis(user):
        d = pos(user)
        d["why_crisis"] = "지금이 위기예요"
        return d
    kt.run(args(rescan=True), fetcher=kt.OfflineFetcher(FIX), llm=FakeLLM(pos_crisis))
    d = json.loads(kt.BRIEF_JSON.read_text(encoding="utf-8"))
    assert any(x["reason"] == "crisis_word_on_positive" for x in d["dropped"])
    assert not any(c["quality"]["tier"] == "calm" for c in d["candidates"])


def test_employment_direction_is_not_crisis():
    d = kt.parse_detail(rd("view_employment.html"))
    assert kt.direction_of(d["bullets"]) == "positive"
    assert kt.direction_of(kt.parse_detail(rd("view_industry.html"))["bullets"]) == "negative"


def test_facts_contract_with_generate_issue_script(env):
    from scripts.generate_issue_script import load_facts_file
    kt.run(args(), fetcher=kt.OfflineFetcher(FIX), llm=FakeLLM(good_llm))
    files = sorted(kt.FACTS_DIR.glob("*.json"))
    assert files
    for f in files:
        facts = load_facts_file(f)
        assert all(len(x["text"]) <= 300 for x in facts)


def test_emit_order_validates(env, capsys):
    kt.run(args(), fetcher=kt.OfflineFetcher(FIX), llm=FakeLLM(good_llm))
    cid = json.loads(kt.BRIEF_JSON.read_text(encoding="utf-8"))["candidates"][0]["id"]
    assert kt.emit_order(cid) == 0
    order = json.loads(next(kt.ORDER_DIR.glob("*.json")).read_text(encoding="utf-8"))
    assert order["schema"] == "direct_run_v1" and order["options"] == {"dry_run": True, "no_upload": True}


def test_selftest_rc0():
    assert kt.main(["--selftest"]) == 0


def test_bad_args_rc2():
    assert kt.main(["--date", "nope"]) == 2
