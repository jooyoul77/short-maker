"""섹션 조립·워치독·회수. 네트워크·LLM 0."""
import json
from datetime import datetime
from blog_auto import sectioned, watchdog, retract, ledger, typed_gen, config

P = "금리가 왜 오르는지 몰라 불편했어요. 그래서 3개월 흐름을 차근차근 비교해 정리했어요. 확인해 보면 차이가 보여요. "


def fake_gen(prompt, config=None):
    if "글 전체 메타만" in prompt:
        return {"text": json.dumps({"title": "금리 왜 올랐나", "hook": "불편했어요", "tags": list("abcde"),
                                    "faq": [{"q": "q", "a": "a"}, {"q": "q", "a": "a"}], "fact_used": []}, ensure_ascii=False)}
    if "table_rows" in prompt and "비교표만" in prompt:
        return {"text": json.dumps({"table_rows": [["항목", "A"], ["x", "1"], ["y", "2"]]}, ensure_ascii=False)}
    return {"text": json.dumps({"paragraphs": [P + P[:35]] * 3}, ensure_ascii=False)}


def test_sectioned_assembles_structure():
    d = sectioned.build(fake_gen, "sys", "{}", "금리", chars=(1300, 2000))
    t = json.dumps({"body_markdown": d["body_markdown"], "table_rows": d["table_rows"], "title": "t"}, ensure_ascii=False)
    assert [v(t) for v in typed_gen.VALIDATORS] == [None, None, None]
    assert len(d["body_markdown"]) >= 1300 and d["body_markdown"].count("## ") == 6


def test_section_retry_then_ok():
    calls = {"n": 0}

    def g(prompt, config=None):
        if "지금 쓸 칸: `## 자료 수집`" in prompt and calls["n"] < 1:
            calls["n"] += 1
            return {"text": json.dumps({"paragraphs": ["짧다"] * 3})}
        return fake_gen(prompt, config)
    assert sectioned.build(g, "s", "{}", "k", chars=(1300, 2000)) and calls["n"] == 1


def test_sectioned_fallback_none_on_garbage():
    assert sectioned.build(lambda p, config=None: {"text": "no json"}, "s", "{}", "k") is None


def test_watchdog_missed_and_ok():
    cfg = {"enabled": True, "slots": {"blogger_0800": {"at": "08:00", "window_min": 10}}}
    now = datetime(2026, 12, 23, 9, 0)
    assert watchdog.missed(now, cfg, []) == ["blogger_0800"]
    assert watchdog.missed(now, cfg, [{"date": "2026-12-23", "slot": "blogger_0800", "state": "dry_run"}]) == []
    assert watchdog.missed(datetime(2026, 12, 23, 8, 20), cfg, []) == []                        # grace 안
    three = [{"date": "2026-12-23", "slot": "blogger_0800", "state": "failed"}] * 3
    assert watchdog.missed(now, cfg, three) == []                                              # 재시도 한도


def test_retract_classify_and_apply(tmp_path):
    pub = retract.classify(200, "<title>글 : 네이버 블로그</title>", "x 224526309794 y", "224526309794")
    assert pub["state"] == "public"
    assert retract.classify(404, "", "", "1234567890")["state"] == "deleted"
    lp, sp, mp = tmp_path / "l.jsonl", tmp_path / "s.json", tmp_path / "p.md"
    ledger.append({"date": "2026-12-22", "slot": "naver_1030", "state": "published", "title": "T", "url": "https://blog.naver.com/ohjooyoul/224526309794"}, lp)
    config.write_json(sp, {"slots": {"naver_1030": {"url": "https://blog.naver.com/ohjooyoul/224526309794"}}, "open_errors": []})
    mp.write_text("| a | https://blog.naver.com/ohjooyoul/224526309794 |\n", encoding="utf-8")
    kw = dict(ledger_path=lp, status_path=sp, md_path=mp)
    r = retract.apply("224526309794", "가짜 이미지", "999", switcher=lambda n: {"ok": True}, checker=lambda n: pub, **kw)
    assert r["state"] == "refused"
    priv = {**pub, "state": "private"}
    seq = iter([pub, priv])
    r = retract.apply("224526309794", "가짜 이미지", "224526309794", switcher=lambda n: {"ok": True}, checker=lambda n: next(seq), **kw)
    assert r["state"] == "retracted" and ledger.read(lp)[-1]["state"] == "retracted"
    assert config.read_json(sp)["slots"]["naver_1030"]["retracted"] and "(회수)" in mp.read_text(encoding="utf-8")
    # 전환이 확인 안 되면 동기화 금지
    lp2 = tmp_path / "l2.jsonl"
    r = retract.apply("224526309794", "x", "224526309794", switcher=lambda n: {"ok": True}, checker=lambda n: pub, **{**kw, "ledger_path": lp2})
    assert r["state"] == "unverified" and not lp2.exists()
