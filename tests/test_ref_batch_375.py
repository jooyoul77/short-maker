"""#375 ref_batch 테스트 계약 - 길이 필터·후보 확장·타임라인표. 네트워크/LLM/키/DB 0."""
import sqlite3

from studio import ref_batch as rb

HEADER = "| 시간(초) | 화면·대비 구성 | 실제 자막·강조 | 차용 이미지/자료 + 왜 썼는지(이유) | 사운드·호흡 |"
SEP = "|---|---|---|---|---|"


def _it(vid, dur, views=50000):
    return {"video_id": vid, "views": views, "title": "t", "viral_score": 1, "duration": dur}


def _ids(out):
    return [x["video_id"] for x in out]


def test_pick_duration_bounds():
    items = [_it("a", 8), _it("b", 45), _it("c", 130), _it("d", 15.0), _it("e", 120.0)]
    out = rb.pick(items, min_views=0, limit=10, exists=lambda v: False)
    assert _ids(out) == ["b", "d", "e"]


def test_pick_duration_disabled():
    items = [_it("a", 300), _it("b", 2)]
    assert _ids(rb.pick(items, min_views=0, limit=10, exists=lambda v: False, max_duration=0)) == ["a"]
    out = rb.pick(items, min_views=0, limit=10, exists=lambda v: False, min_duration=0, max_duration=0)
    assert _ids(out) == ["a", "b"]


def test_pick_unknown_duration_passes():
    items = [_it("a", None), {"video_id": "b", "views": 50000}, _it("c", "abc")]
    out = rb.pick(items, min_views=0, limit=10, exists=lambda v: False)
    assert _ids(out) == ["a", "b", "c"]


def test_candidates_fetch_limit_and_duration():
    seen = []

    def fake(limit, days=None):
        seen.append(limit)
        return [{"video_id": "x", "views": 1, "title": "t", "viral_score": 1, "duration": "45"},
                {"video_id": "y", "views": 1, "title": "t", "viral_score": 1}]
    out = rb.candidates(limit=3, top=fake)
    assert seen == [50]
    assert out[0]["duration"] == 45.0 and isinstance(out[0]["duration"], float)
    assert out[1]["duration"] is None
    assert set(out[0]) == {"video_id", "views", "title", "viral_score", "duration"}
    rb.candidates(limit=10, top=fake)
    assert seen == [50, 100]


def test_candidates_operational_error():
    def boom(limit, days=None):
        raise sqlite3.OperationalError("no table")
    assert rb.candidates(limit=3, top=boom) == []


def _fake_expand(calls, small, big):
    def fake(limit, days=None):
        calls.append(limit)
        return small if limit <= 50 else big
    return fake


def test_select_targets_expands_once():
    calls = []
    small = [_it("old", 45)]
    big = [_it("old", 45)] + [_it("n%d" % i, 45) for i in range(4)]
    fake = _fake_expand(calls, small, big)
    out = rb.select_targets(limit=3, top=fake, exists=lambda v: v == "old")
    assert _ids(out) == ["n0", "n1", "n2"]
    assert calls == [50, 200]


def test_select_targets_expand_only_once():
    calls = []
    fake = _fake_expand(calls, [_it("old", 45)], [_it("old", 45), _it("n0", 45)])
    out = rb.select_targets(limit=3, top=fake, exists=lambda v: v == "old")
    assert _ids(out) == ["n0"]
    assert calls == [50, 200]


def test_select_targets_no_expand_when_enough():
    calls = []
    many = [_it("n%d" % i, 45) for i in range(5)]
    out = rb.select_targets(limit=3, top=_fake_expand(calls, many, many), exists=lambda v: False)
    assert len(out) == 3 and calls == [50]


def test_select_targets_duration_filter():
    def fake(limit, days=None):
        return [_it("short", 8), _it("ok", 45)]
    out = rb.select_targets(limit=1, top=fake, exists=lambda v: False)
    assert _ids(out) == ["ok"]


def test_main_urls_skip_duration_filter(monkeypatch, capsys):
    def no(*a, **k):
        raise AssertionError("run_batch 금지")
    monkeypatch.setattr(rb, "run_batch", no)
    rc = rb.main(["--dry-run", "--urls", "a,b", "--min-duration", "999", "--max-duration", "1"])
    assert rc == 0
    assert "a, b" in capsys.readouterr().out


def test_main_passes_duration_args(monkeypatch):
    got = []

    def fake_sel(**kw):
        got.append(kw)
        return []
    monkeypatch.setattr(rb, "select_targets", fake_sel)
    assert rb.main(["--dry-run", "--min-duration", "30", "--max-duration", "130"]) == 0
    assert got[-1]["min_duration"] == 30.0 and got[-1]["max_duration"] == 130.0
    assert rb.main(["--dry-run"]) == 0
    assert got[-1]["min_duration"] == 15.0 and got[-1]["max_duration"] == 120.0


def _full_rec():
    return {
        "source": {"video_id": "v1", "title": "제목", "views": 20000, "duration_sec": 40, "channel_title": "c"},
        "hook": {"sec": 3, "type": "number", "on_screen_text": "816원", "why": "숫자 훅"},
        "video_and_effects": {
            "cuts": [{"idx": 0, "start": 0.0, "dur": 1.4, "role": "hook", "shot": "close", "intent": "질문 던지기",
                      "caption": {"text": "c0", "emphasis_color": "#FFD400"}},
                     {"idx": 1, "start": 1.4, "dur": 1.8, "role": "evidence", "shot": "screen_capture"}],
            "transitions": [{"at": 1.4, "type": "hard_cut", "intent": "호기심 전환"}],
            "zooms": [], "sfx": [{"at": 0.1, "kind": "pop"}], "bgm": []},
        "voice_delivery": {
            "voice": {"gender": "F"},
            "utterances": [{"idx": 0, "start": 0.0, "end": 1.4, "text": "일본 금리 31년 만에 최고",
                            "stress": [{"word": "816원", "level": "strong", "pause_ms_after": 350}],
                            "breath": "in", "emotion": "단호"}],
            "rules_extracted": [{"rule": "숫자는 한 번만 강조"}]},
        "borrowed_sources": [{"kind": "stats_chart", "at": 0.0, "dur": 1.0, "note": "환율 급락을 보여 주려고"}],
        "remotion_mapping": {"slots": [{"label": "NumberSnap"}, "SplitCompare"],
                             "motion": ["숫자 확대 후 비교"]},
    }


def test_timeline_table_render():
    md = rb.render_summary([_full_rec()], generated_at="t")
    assert HEADER in md and SEP in md
    for s in ("0.0", "질문 던지기", "hook", "일본 금리", "816원", "stats_chart", "환율 급락",
              "pop", "350", "in", "👉 Remotion 적용 포인트", "number", "NumberSnap", "숫자 확대"):
        assert s in md, s


def _data_rows(md):
    lines = md.splitlines()
    i = lines.index(HEADER)
    rows = []
    for ln in lines[i + 2:]:
        if ln.startswith("|"):
            rows.append(ln)
        else:
            break
    return rows


def test_timeline_max_rows():
    rec = _full_rec()
    rec["video_and_effects"]["cuts"] = [{"idx": i, "start": float(i), "dur": 1.0} for i in range(12)]
    assert len(_data_rows(rb.render_summary([rec], generated_at="t"))) <= 8


def test_empty_and_missing_safe():
    for rec in ({}, {"source": {"video_id": "x"}, "video_and_effects": {"cuts": [{}]},
                     "voice_delivery": None, "borrowed_sources": None, "remotion_mapping": None}):
        md = rb.render_summary([rec], generated_at="t")
        assert HEADER in md and "-" in "".join(_data_rows(md))
        assert "👉 Remotion 적용 포인트" in md
    md = rb.render_summary([{}], generated_at="t")
    assert _data_rows(md) == ["| - | - | - | - | - |"]


def test_cell_safety_and_clip():
    rec = _full_rec()
    rec["voice_delivery"]["utterances"][0]["text"] = "a|b\nc " + "가" * 100
    rows = _data_rows(rb.render_summary([rec], generated_at="t"))
    assert all(r.count("|") == 6 for r in rows)
    assert "…" in rows[0] and len(rows[0]) < 400
    assert rb._clip("x|y\nz", 28) == "x/y z"
    assert rb._clip("가" * 100, 30).endswith("…") and len(rb._clip("가" * 100, 30)) <= 30
