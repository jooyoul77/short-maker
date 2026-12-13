"""#291 issue_kostat_mapper 단위 테스트 — 네트워크·LLM·실DB 없음(픽스처·가짜 LLM·임시 DB 만)."""
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import issue_kostat_mapper as m  # noqa: E402
from studio import radar_db  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "issue_hub"
DAY = "2026-12-14"
TODAY = date(2026, 12, 14)
MAP_KEYS = {"schema", "generated_at", "run", "keywords", "topics", "offtopic", "unmatched", "unmatched_candidates", "dropped"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "MAP_JSON", tmp_path / "brief" / "mapped_topics.json")
    monkeypatch.setattr(m, "MAP_MD", tmp_path / "brief" / "mapped_topics.md")
    monkeypatch.setattr(m, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(m, "LOG_DIR", tmp_path / "log")
    monkeypatch.setenv("RADAR_DB", str(tmp_path / "t.db"))
    return tmp_path


def run_cli(*extra, offline=FIX):
    return m.main(["--offline", str(offline), "--date", DAY, *extra])


def cand(i, title, tier="crisis", pub=DAY):
    return {"id": i, "title": title, "hook": [], "why_crisis": "", "numbers": [{"label": "x", "value": "1", "unit": "%", "as_of": ""}],
            "source": {"title": title, "label": "", "url": "u", "published": pub}, "quality": {"tier": tier}}


def kw(k, w):
    return {"keyword": k, "weight": w, "sources": ["naver_blog"]}


def test_parse_naver_rss():
    posts = m.parse_naver_rss((FIX / "naver_ranto28.xml").read_bytes())
    assert len(posts) >= 3
    assert len(posts[0]["tag"].split(",")) >= 4
    assert posts[0]["published"].strftime("%Y-%m-%d") == "2026-12-14"


def test_norm():
    assert m.norm('  "ＡＩ"   반도체  수출 ') == "ai 반도체 수출"
    assert m.norm("Micron, ") == "micron"


def test_parse_trends_and_traffic():
    tr = m.parse_trends((FIX / "trends_KR.xml").read_bytes(), "KR")
    assert len(tr) == 10 and tr[0]["news_title"]
    assert [m.traffic_weight(x) for x in ("500+", "1000+", "2000+", "5000+", "1만+", "")] == [0.5, 1.0, 1.5, 1.5, 3.0, 0.5]


def test_noise_filter():
    assert m.classify_trend("arsenal f.c. vs afc bournemouth") == (False, "sport")
    assert m.classify_trend("포르투 대 이스트렐라 아마도라") == (False, "sport")
    assert m.classify_trend("약")[0] and m.classify_trend("부동산")[0]
    assert m.classify_trend("교황") == (False, "no_lexicon")


def test_read_radar(tmp_path):
    db = tmp_path / "r.db"
    shutil.copyfile(FIX / "radar_sample.db", db)
    rows, st = m.read_radar(db, TODAY)
    assert st == "ok"
    by = {(r["source_key"], r["keyword"]): r["weight"] for r in rows}
    assert by[("searches", "소비자물가")] == 2.0          # 2회 등장 -> 1.0 + 0.5*2
    assert by[("fx1", "소비자물가")] == 2.5               # viral 150 -> 1.0 + 1.5
    assert m.read_radar(tmp_path / "none.db", TODAY) == ([], "no_db")
    assert m.read_radar(None, TODAY) == ([], "no_db")


def test_read_blog_keywords(tmp_path):
    (tmp_path / "2026-12-13_a_keywords.json").write_text(json.dumps({"keyword": "구형", "candidates": []}), encoding="utf-8")
    (tmp_path / "2026-12-14_a_keywords.json").write_text(json.dumps(
        {"keyword": "신형 키워드", "candidates": [{"keyword": "월간 오천", "monthly": 5000}, {"keyword": "월간 없음", "monthly": 0}]}), encoding="utf-8")
    rows, n = m.read_blog_keywords(max_files=1, facts_dir=tmp_path)
    assert n == 1
    assert {r["keyword"]: r["weight"] for r in rows} == {"신형 키워드": 1.5, "월간 오천": 1.5, "월간 없음": 1.0}
    assert m.read_blog_keywords(facts_dir=tmp_path / "none") == ([], 0)


def test_score_multi_match_flips_order():
    a, b = cand("A", "소비자물가 반도체"), cand("B", "소비자물가")
    kws = [kw("소비자물가", 2.0), kw("반도체", 1.0)]
    # A: 2*1.5 + 1*1.5 + 최근 1.0 + crisis 0.5 + 복수매칭 0.5 = 6.5 / B: 3.0 + 1.0 + 0.5 = 4.5
    sa, _ = m.score_candidate(a, kws, TODAY)
    sb, _ = m.score_candidate(b, kws, TODAY)
    assert (sa, sb) == (6.5, 4.5)
    c = cand("C", "소비자물가")
    topics, unmatched = m.map_topics([c, a, cand("Z", "무관한 제목")], [kw("소비자물가", 3.2), kw("반도체", 1.0)], TODAY)
    assert [t["kostat_id"] for t in topics] == ["A", "C"] and unmatched[0]["kostat_id"] == "Z"   # A=8.3(복수매칭 포함) > C=6.3


def test_no_llm_uses_why_crisis(env):
    assert run_cli("--no-llm") == 0
    out = json.loads(m.MAP_JSON.read_text(encoding="utf-8"))
    cands = {c["id"]: c for c in json.loads((FIX / "kostat_candidates.json").read_text(encoding="utf-8"))["candidates"]}
    assert out["topics"]
    for t in out["topics"]:
        assert t["llm"] == "fallback:none" and t["why_now"] == cands[t["kostat_id"]]["why_crisis"]


class FakeLLM:
    def __init__(self, payload):
        self.payload = payload

    def ask(self, system, user):
        return json.dumps(self.payload, ensure_ascii=False), "fake:1"


def test_llm_number_not_in_source_dropped():
    topics, _ = m.map_topics([cand("A", "소비자물가")], [kw("소비자물가", 2.0)], TODAY)
    before = topics[0]["why_now"]
    dropped = []
    m.llm_assist(topics, {}, FakeLLM({"keywords": ["소비자물가"], "why_now": "물가가 9.9% 올랐다"}), dropped)
    assert dropped[0]["reason"] == "llm_number_not_in_source"
    assert topics[0]["why_now"] == before and topics[0]["llm"] == "fallback:none"
    ok = []
    m.llm_assist(topics, {}, FakeLLM({"keywords": ["소비자물가", "없는키워드"], "why_now": "지금 물가를 볼 때"}), ok)
    assert not ok and topics[0]["llm"] == "fake:1" and topics[0]["keywords"] == ["소비자물가"]


def test_dry_run_writes_nothing(env):
    assert run_cli("--dry-run") == 0
    assert not m.MAP_JSON.exists() and not m.MAP_MD.exists()
    assert radar_db.hub_stats()["hub_keywords"] == 0


def test_offline_run_files_db_idempotent(env):
    assert run_cli("--no-llm") == 0
    out = json.loads(m.MAP_JSON.read_text(encoding="utf-8"))
    assert set(out) == MAP_KEYS and out["schema"] == m.MAP_SCHEMA
    assert m.MAP_MD.read_text(encoding="utf-8").startswith("# 이슈 × 통계청 매핑")
    s1 = radar_db.hub_stats()
    assert s1["hub_topics"] >= 1 and out["run"]["db"]["ok"] is True
    assert run_cli("--no-llm") == 0
    s2 = radar_db.hub_stats()
    assert (s1["hub_topics"], s1["hub_keywords"]) == (s2["hub_topics"], s2["hub_keywords"])


def test_missing_candidates_rc3(env, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert run_cli(offline=empty) == 3
    assert not m.MAP_JSON.exists()
    only_feeds = tmp_path / "feeds"
    shutil.copytree(FIX, only_feeds)
    (only_feeds / "kostat_candidates.json").unlink()
    assert run_cli(offline=only_feeds) == 3 and not m.MAP_JSON.exists()


def test_bad_args():
    assert m.main(["--limit", "0"]) == 2
    assert m.main(["--bogus"]) == 2


def test_selftest_rc0(env):
    assert m.main(["--selftest"]) == 0
