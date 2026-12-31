"""개선안 B: ddgs 웹 검색으로 근거 보강(기본 꺼짐 BLOG_FACTS_DDGS=1). 네트워크 0 — searcher 주입."""
from blog_auto import config, facts

ROWS = [{"title": "Bareos 25 릴리스 노트", "href": "https://docs.bareos.org/a", "body": "새 기능과 변경점  요약"},
        {"title": "Bareos 설정 가이드", "href": "https://docs.bareos.org/b", "body": ""},
        {"title": "", "href": "https://x", "body": "제목 없음"}]


def _g_empty(q):
    return {"ok": False, "text": "", "urls": [], "error": "429"}


def _rss_empty(k):
    return {"ok": False, "text": "", "urls": [], "error": "x"}


def test_web_search_formats_lines_and_skips_untitled():
    r = facts.web_search("Bareos", searcher=lambda q, n: ROWS)
    assert r["ok"] and r["urls"] == ["https://docs.bareos.org/a", "https://docs.bareos.org/b"]
    assert r["text"].splitlines()[0] == "Bareos 25 릴리스 노트 — 새 기능과 변경점 요약" and r["text"].splitlines()[1] == "Bareos 설정 가이드"


def test_web_search_failure_is_not_ok():
    def boom(q, n):
        raise RuntimeError("no network")
    r = facts.web_search("x", searcher=boom)
    assert not r["ok"] and "RuntimeError" in r["error"]


def test_collect_off_by_default_keeps_facts_empty(monkeypatch):
    monkeypatch.setattr(config, "get_env", lambda k, d="": d)
    f = facts.collect("naver_1930", "info", "Bareos", "2026-12-31", grounder=_g_empty, rss=_rss_empty,
                      web=lambda k: {"ok": True, "text": "t", "urls": ["u"]})
    assert f["source"] == "none" and "facts_empty" in f["warnings"]


def test_collect_on_fills_empty_facts_from_web(monkeypatch):
    monkeypatch.setattr(config, "get_env", lambda k, d="": "1" if k == "BLOG_FACTS_DDGS" else ("0" if k == "BLOG_FACTS_PERSPECTIVES" else d))
    f = facts.collect("blogger_0800", "info", "Bareos", "2026-12-31", grounder=_g_empty, rss=_rss_empty,
                      web=lambda k: {"ok": True, "text": "제목 — 요약", "urls": ["https://docs.bareos.org/a"]})
    assert f["source"] == "web" and "facts_empty" not in f["warnings"] and "web_facts_added" in f["warnings"]
    assert f["sources"] == ["https://docs.bareos.org/a"] and "제목 — 요약" in f["summary"]


def test_collect_on_thin_rss_is_augmented_and_web_failure_is_warned(monkeypatch):
    monkeypatch.setattr(config, "get_env", lambda k, d="": "1" if k == "BLOG_FACTS_DDGS" else ("0" if k == "BLOG_FACTS_PERSPECTIVES" else d))
    rss = lambda k: {"ok": True, "text": "기사 제목", "urls": ["https://n/1"], "dates": []}  # noqa: E731
    f = facts.collect("blogger_0800", "info", "k", "2026-12-31", grounder=_g_empty, rss=rss,
                      web=lambda k: {"ok": True, "text": "웹 요약", "urls": ["https://w/1"]})
    assert f["source"] == "rss" and f["sources"] == ["https://n/1", "https://w/1"] and "기사 제목" in f["summary"] and "웹 요약" in f["summary"]
    f2 = facts.collect("blogger_0800", "info", "k", "2026-12-31", grounder=_g_empty, rss=rss, web=lambda k: {"ok": False, "text": "", "urls": []})
    assert "web_facts_failed" in f2["warnings"] and f2["source"] == "rss"


def test_collect_it_slot_default_on(monkeypatch):
    monkeypatch.setattr(config, "get_env", lambda k, d="": d)       # 환경변수 없음 → IT 슬롯은 기본 켜짐
    f = facts.collect("blogger_0800", "info", "Bareos", "2026-12-31", grounder=_g_empty, rss=_rss_empty,
                      web=lambda k: {"ok": True, "text": "제목 — 요약", "urls": ["https://d/1"]})
    assert f["source"] == "web" and "web_facts_added" in f["warnings"]


def test_perspective_search_groups_dedups_and_skips_empty(monkeypatch):
    monkeypatch.setattr(config, "get_env", lambda k, d="": "0" if k == "BLOG_FACTS_CMDS" else d)
    calls = []

    def web(q, limit=5):
        calls.append(q)
        if "비용" in q:
            return {"ok": False, "text": "", "urls": []}
        return {"ok": True, "text": "A — a\nB — b\nC — c", "urls": ["u1", "u2", "u3"] if "설치" in q else ["u1", f"v{len(calls)}a", f"v{len(calls)}b"]}
    r = facts.perspective_search("Bareos", web=web, per=2, sleep=lambda s: None)
    assert r["names"] == ["설치·설정", "비교·대안", "장애·주의"] and len(calls) == 5      # 빈 결과였던 비용·도입은 1번 더 시도
    assert r["text"].count("[관점:") == 3 and r["urls"].count("u1") == 1       # 중복 URL 제거


def test_collect_adds_perspectives_when_web_on(monkeypatch):
    monkeypatch.setattr(config, "get_env", lambda k, d="": "1" if k == "BLOG_FACTS_DDGS" else d)
    monkeypatch.setattr(facts, "web_search", lambda k, limit=5, searcher=None: {"ok": True, "text": f"{k} — x", "urls": [f"https://x/{k}"]})
    f = facts.collect("blogger_0800", "info", "Bareos", "2026-12-31", grounder=_g_empty, rss=_rss_empty, web=facts.web_search)
    assert "[관점: 설치·설정]" in f["summary"] and any(w.startswith("perspectives:") for w in f["warnings"])


def test_perspectives_command_perspective_default_on_and_switchable(monkeypatch):
    monkeypatch.setattr(config, "get_env", lambda k, d="": d)
    assert [n for n, _ in facts.perspectives()][-1] == "명령어·예제"
    monkeypatch.setattr(config, "get_env", lambda k, d="": "0" if k == "BLOG_FACTS_CMDS" else d)
    assert [n for n, _ in facts.perspectives()] == ["설치·설정", "비교·대안", "장애·주의", "비용·도입"]


def test_perspective_search_retries_empty_result_once(monkeypatch):
    monkeypatch.setattr(config, "get_env", lambda k, d="": "0" if k == "BLOG_FACTS_CMDS" else d)
    seen, naps = {}, []

    def web(q, limit=5):
        seen[q] = seen.get(q, 0) + 1
        if "설치" in q and seen[q] == 1:
            return {"ok": False, "text": "", "urls": []}        # 첫 호출만 빈 결과
        return {"ok": True, "text": f"{q} — x", "urls": [f"https://x/{q}"]}
    r = facts.perspective_search("k", web=web, sleep=naps.append)
    assert "설치·설정" in r["names"] and naps == [1.5]


def test_collect_retries_web_once_with_other_query(monkeypatch):
    from blog_auto import facts
    monkeypatch.setenv("BLOG_FACTS_DDGS", "1")
    monkeypatch.setenv("BLOG_FACTS_PERSPECTIVES", "0")
    monkeypatch.setenv("BLOG_FACTS_RETRY_SLEEP", "0")
    calls = []

    def web(q, limit=5):
        calls.append(q)
        return {"ok": True, "text": "본문", "urls": ["https://a.example/x"]} if q.endswith("방법") else {"ok": False}
    f = facts.collect("blogger_0800", "it", "rsync 오류 해결", "2026-12-31",
                      grounder=lambda q: {"ok": False}, rss=lambda k: {"ok": False}, web=web)
    assert calls == ["rsync 오류 해결", "rsync 오류", "rsync", "rsync 오류 해결 방법"]      # 끝 단어를 줄여 가며 재시도
    assert f["source"] == "web" and "web_retry_ok" in f["warnings"]


def test_alt_queries_shorten_without_duplicates():
    from blog_auto import facts
    assert facts.alt_queries("rsync 오류 해결") == ["rsync 오류", "rsync", "rsync 오류 해결 방법"]
    assert facts.alt_queries("환율") == ["환율 방법"]
    assert facts.alt_queries("a b c d e", limit=2) == ["a b c d", "a b c"]
