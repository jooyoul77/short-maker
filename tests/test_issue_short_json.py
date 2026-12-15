"""issue_short JSON 렌더러 — dry-run·숫자 잠금 시험 (#149). 렌더·TTS 0회."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def order(tmp_path, **kw):
    p = {"name": "issue_t", "title": "FOMC 점검", "hook": ["오늘 밤", "금리 결정"],
         "beats": [["오늘 밤 금리가 결정됩니다.", ["시각", "새벽 4:00", "한국 시간"]],
                   ["확률이 95퍼센트입니다.", ["확률", "95%", "CME"]]],
         "facts": [{"text": "인상 확률 95%", "source": "CME", "as_of": "2026-12-09"}]}
    p.update(kw)
    f = tmp_path / "order.json"
    f.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    return f


def run(f, tmp_path):
    return subprocess.run([sys.executable, "-m", "stats_longform.shorts_issue_json", "--order", str(f),
                           "--out-root", str(tmp_path / "out"), "--dry-run"], cwd=str(ROOT), capture_output=True,
                          text=True, encoding="utf-8", errors="replace", shell=False)


def test_dry_run_ok_no_render(tmp_path):
    r = run(order(tmp_path), tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "@@OUTPUT" not in r.stdout and "예상 길이" in r.stdout and "issue_t_final.mp4" in r.stdout
    assert not list((tmp_path / "out").rglob("*.mp4"))


def test_number_not_in_facts_exits_4(tmp_path):
    f = order(tmp_path, beats=[["오늘 밤 금리가 결정됩니다.", ["시각", "새벽 4:00", "한국 시간"]],
                               ["확률이 77퍼센트입니다.", ["확률", "77%", "CME"]]])
    r = run(f, tmp_path)
    assert r.returncode == 4 and "숫자 잠금" in r.stdout and "77" in r.stdout


def test_fact_missing_source_or_asof_exits_4(tmp_path):
    f = order(tmp_path, facts=[{"text": "인상 확률 95%", "source": "CME", "as_of": ""}])
    r = run(f, tmp_path)
    assert r.returncode == 4, r.stdout + r.stderr
    f = order(tmp_path, facts=[{"text": "인상 확률 95%", "as_of": "2026-12-09"}])
    assert run(f, tmp_path).returncode == 4
    assert run(order(tmp_path, facts=[]), tmp_path).returncode == 4


def test_meta_always_has_source_and_asof():
    from stats_longform.shorts_issue_json import build_meta
    o = {"title": "t", "hook": ["a", "b"], "facts": [{"text": "x 95%", "source": "CME", "as_of": "2026-12-09"}]}
    m = build_meta(o)
    assert "출처: CME" in m and "기준: 2026-12-09" in m and "투자 권유가 아닌" in m and "[고정댓글]" in m


# ── #243 graph_cut 삽입 지정 ─────────────────────────────────────────────
def test_load_order_graph_cut_optional(tmp_path):
    from stats_longform.shorts_issue_json import load_order
    assert "graph_cut" not in load_order(order(tmp_path))                     # 지정 없으면 기존 그대로
    o = load_order(order(tmp_path, graph_cut={"beat": 2, "title": "금리", "prev": 3.75, "close": 4.0}))
    assert o["graph_cut"]["beat"] == 2 and o["graph_cut"]["close"] == 4.0


def test_graph_cut_dry_run_line(tmp_path):
    f = order(tmp_path, graph_cut={"beat": 1, "title": "금리", "prev": 3.75, "close": 4.0})
    r = run(f, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "그래프 컷: 1번 컷 배경" in r.stdout and "Manim" in r.stdout


def test_graph_cut_bad_numbers_exit_2(tmp_path):
    f = order(tmp_path, graph_cut={"beat": 1, "title": "금리", "prev": 3.75, "close": 4.0, "pct": 1.0})
    r = run(f, tmp_path)
    assert r.returncode == 2 and "graph_cut" in r.stdout


# ── #359 설명란 블로그 정리글 슬롯 ─────────────────────────────────────
def test_meta_blog_line_only_when_matched(tmp_path, monkeypatch):
    import json
    from stats_longform.shorts_issue_json import build_meta
    st = tmp_path / "blog_auto" / "state"
    st.mkdir(parents=True)
    (st / "blogger_indexed.json").write_text(json.dumps({"schema": "blogger_indexed_v1", "items": [
        {"url": "https://x.blogspot.com/2026/12/yen.html", "title": "엔화 816원 일본 금리 분석", "published": "2026-12-15"}]}), encoding="utf-8")
    monkeypatch.setenv("BLOGGER_INDEX_ROOT", str(tmp_path))
    o = {"title": "일본 금리 31년 만에 최고", "hook": ["a", "b"], "facts": [{"text": "x", "source": "CME", "as_of": "2026-12-09"}]}
    lines = build_meta(o).split("\n")
    i = next(k for k, ln in enumerate(lines) if ln.startswith("투자 권유가 아닌") or "투자 권유가 아닌" in ln)
    assert lines[i + 1] == "블로그 정리글: https://x.blogspot.com/2026/12/yen.html"
    assert "블로그 정리글" not in build_meta({**o, "title": "가습기 필터 교체 시기"})
