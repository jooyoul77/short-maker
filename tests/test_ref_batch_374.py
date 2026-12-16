"""#374 ref_batch 테스트 계약 - 네트워크/LLM/키/실제 DB 없이 동작."""
import sqlite3

import pytest

from studio import ref_batch as rb


def _rec(vid, title, views=12345):
    return {
        "source": {"video_id": vid, "title": title, "views": views,
                   "duration_sec": 40, "channel_title": "채널A"},
        "hook": {"sec": 3, "type": "number", "on_screen_text": "816원", "why": "x"},
        "video_and_effects": {
            "cuts": [{"idx": 0}, {"idx": 1}, {"idx": 2}],
            "transitions": [{"at": 1}], "zooms": [{}], "sfx": [{"kind": "pop"}], "bgm": []},
        "voice_delivery": {
            "voice": {"gender": "F", "register": "news_anchor", "wpm": 320, "tone": "단호"},
            "rules_extracted": [{"rule": "숫자는 한 번만 강조", "when": "", "apply": ""}]},
        "borrowed_sources": [{"kind": "stats_chart"}, {"kind": "article_capture"}],
    }


def test_parse_urls_string():
    assert rb.parse_urls("a,b, a\n c") == ["a", "b", "c"]


def test_parse_urls_file(tmp_path):
    f = tmp_path / "u.txt"
    f.write_text("# 주석\n  one  \n\ntwo\n", encoding="utf-8")
    assert rb.parse_urls(str(f)) == ["one", "two"]


def test_candidates_normalizes():
    seen = {}

    def top(**kw):
        seen.update(kw)
        return [{"video_id": "v1", "views": "1500", "title": None, "viral_score": 2},
                {"video_id": "", "views": 5, "title": "x", "viral_score": 1}]

    out = rb.candidates(limit=3, top=top)
    assert "limit" in seen and "days" in seen
    assert len(out) == 1
    assert set(out[0]) == {"video_id", "views", "title", "viral_score", "duration"}
    assert out[0]["views"] == 1500 and isinstance(out[0]["views"], int)


def test_candidates_db_error(capsys):
    def top(**kw):
        raise sqlite3.OperationalError("unable to open database file")

    assert rb.candidates(top=top) == []
    assert capsys.readouterr().err.strip() != ""


def test_pick_min_views():
    items = [{"video_id": "a", "views": 9999}, {"video_id": "b", "views": 10000},
             {"video_id": "c", "views": None}]
    out = rb.pick(items, min_views=10000, limit=5, exists=lambda v: False)
    assert [x["video_id"] for x in out] == ["b"]


def test_pick_dedupe_and_blank():
    items = [{"video_id": "a", "views": 20000}, {"video_id": "a", "views": 20000},
             {"video_id": "", "views": 20000}, {"video_id": None, "views": 20000}]
    out = rb.pick(items, min_views=1, limit=5, exists=lambda v: False)
    assert [x["video_id"] for x in out] == ["a"]


def test_pick_exists():
    calls = []

    def ex(v):
        calls.append(v)
        return v == "a"

    items = [{"video_id": "a", "views": 20000}, {"video_id": "b", "views": 20000}]
    out = rb.pick(items, min_views=1, limit=5, exists=ex)
    assert [x["video_id"] for x in out] == ["b"]
    assert "a" in calls


def test_pick_limit_stops():
    calls = []
    items = [{"video_id": f"v{i}", "views": 20000} for i in range(5)]
    out = rb.pick(items, min_views=1, limit=2, exists=lambda v: calls.append(v) or False)
    assert len(out) == 2 and len(calls) == 2


def test_run_batch_isolates_failure():
    order = []

    def an(t, **kw):
        order.append(t)
        if t == "b":
            raise RuntimeError("yt-dlp 메타 실패")
        return {"ok": True, "record": {"source": {"video_id": t}}}

    r = rb.run_batch(["a", "b", "c"], analyze=an)
    assert order == ["a", "b", "c"]
    assert len(r["done"]) == 2 and len(r["failed"]) == 1
    err = r["failed"][0]["error"]
    assert "RuntimeError" in err and "yt-dlp 메타 실패" in err
    assert r["ok"] is False


def test_run_batch_duplicate_skipped():
    r = rb.run_batch(["abc"], analyze=lambda t, **kw: {"ok": True, "duplicate": True, "video_id": "abc"})
    assert len(r["skipped"]) == 1 and r["done"] == [] and r["ok"] is True


def test_run_batch_dry_run():
    calls = []
    r = rb.run_batch(["a", "b"], analyze=lambda t, **kw: calls.append(t), dry_run=True)
    assert calls == [] and r["planned"] == ["a", "b"] and r["dry_run"] is True


def test_render_summary():
    md = rb.render_summary([_rec("vid111", "제목하나"), _rec("vid222", "제목둘", 1234567)],
                           generated_at="2026-12-16 04:30")
    for s in ["제목하나", "제목둘", "vid111", "vid222", "12,345", "1,234,567", "816원",
              "컷/전환", "성우", "규칙", "stats_chart", "article_capture", "2026-12-16 04:30"]:
        assert s in md, s
    empty = rb.render_summary([], generated_at="2026-12-16 04:30")
    assert "아직 분석된" in empty and "## 1." not in empty


def test_write_summary_local(tmp_path):
    out = tmp_path / "s.md"
    r = rb.write_summary("hello", out=out)
    assert out.read_text(encoding="utf-8") == "hello" and r["drive"] is None


def test_write_summary_drive(tmp_path):
    drive = tmp_path / "d"
    drive.mkdir()
    out = tmp_path / "s.md"
    r = rb.write_summary("hi", out=out, drive_dir=drive)
    assert (drive / "ref_reports" / "ref_summary_latest.md").read_text(encoding="utf-8") == "hi"
    assert r["drive"] and r["error"] is None
    # 드라이브 쪽 쓰기 불가: 같은 이름의 디렉터리
    bad = tmp_path / "bad"
    (bad / "ref_reports" / "ref_summary_latest.md").mkdir(parents=True)
    out2 = tmp_path / "s2.md"
    r2 = rb.write_summary("yo", out=out2, drive_dir=bad)
    assert out2.read_text(encoding="utf-8") == "yo"
    assert r2["drive"] is None and r2["error"]


def test_main_rc(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("analyze 호출 금지")

    monkeypatch.setattr(rb, "run_batch", boom)
    assert rb.main(["--dry-run", "--urls", "a,b"]) == 0
    assert rb.main(["--dry-run", "--limit", "0"]) == 2
    assert rb.main(["--dry-run", "--urls", ""]) == 2
