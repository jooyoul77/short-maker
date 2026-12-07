"""작업 지시서 #111: 컷 최저점 게이트 · 롱폼 전수 컷 스캔 · UI 겹침 · 출처 숫자 잠금 (네트워크·GPU 불필요)."""
import json
import shutil
import subprocess

import pytest

from ai_gateway import quality_gate as qg
from ai_gateway.fact_check import (extract_numbers, fact_whitelist_check, facts_path, script_texts, short_texts)

ROOT = qg.ROOT


# ---------------------------------------------------------------- 1) 컷 최저점
def _words(sentences, t=0.0):
    out = []
    for s in sentences:
        for w in s.split():
            out.append({"word": w, "start": t, "end": t + 0.4})
            t += 0.5
        t += 0.3
    return out


def test_one_bad_cut_fails_even_when_average_is_high():
    good = [f"오늘 시장은 조용하게 마감했고 거래도 평소와 비슷했습니다 {c}." for c in "가나다라마바사아자차카타파하"]
    bad = "판매는 이십이 점 삼 퍼센트 늘었습니다."
    script = " ".join(good[:7] + [bad] + good[7:])
    heard = good[:7] + ["판매는 늘었습니다."] + good[7:]
    r = qg.audio_stt_audit("x.wav", script, transcribe=lambda _: _words(heard))
    assert r["ratio"] >= qg.STT_MIN_RATIO and not r["ok"]
    assert [c["cut"] for c in r["failed_cuts"]] == [8]
    f = r["failed_cuts"][0]
    assert f["number_match"] == 0 and f["timestamp"] and f["start"] > 0
    assert r["min_cut_number_match"] == 0 and r["min_cut_similarity"] <= f["similarity"]


def test_all_cuts_ok():
    s = ["오늘 시장은 조용했습니다.", "거래도 평소와 비슷했습니다."]
    r = qg.audio_stt_audit("x.wav", " ".join(s), transcribe=lambda _: _words(s))
    assert r["ok"] and r["failed_cuts"] == [] and r["min_cut_similarity"] >= qg.CUT_SIM_MIN


def test_unheard_cut_gets_timestamp_from_neighbors():
    s = ["첫 번째 문장은 잘 들립니다.", "가운데 문장은 통째로 사라졌어요.", "마지막 문장도 잘 들립니다."]
    r = qg.audio_stt_audit("x.wav", " ".join(s), transcribe=lambda _: _words([s[0], s[2]]))
    f = next(c for c in r["failed_cuts"] if c["cut"] == 2)
    assert f["start"] is not None and f["end"] is not None and f["start"] <= f["end"]


# ---------------------------------------------------------------- 2) 전수 컷 스캔 · UI 겹침
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg 없음")


def _video(path, parts):
    """parts: [(lavfi 소스, 초)] 를 이어 붙인 1280x720 영상. 우하단에는 계속 움직이는 상자(앵커 흉내)."""
    args, labels = [], ""
    for i, (src, sec) in enumerate(parts):
        args += ["-f", "lavfi", "-t", str(sec), "-i", f"{src}{':' if '=' in src else '='}s=1280x720:r=10"]
        labels += f"[{i}:v]"
    args += ["-f", "lavfi", "-i", "testsrc2=s=200x200:r=10"]
    graph = f"{labels}concat=n={len(parts)}:v=1[c];[c][{len(parts)}:v]overlay=1040:500:shortest=1,format=yuv420p"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args, "-filter_complex", graph, "-c:v", "libx264",
                    "-preset", "ultrafast", str(path)], check=True)
    return path


@needs_ffmpeg
def test_scan_passes_moving_video(tmp_path):
    v = _video(tmp_path / "ok.mp4", [("testsrc2", 3), ("testsrc2", 3)])
    cuts = {"cuts": [{"t": 0, "dur": 3}, {"t": 3, "dur": 3}]}
    r = qg.scan_longform_frames(v, cuts=cuts, out_dir=tmp_path)
    assert r["ok"], r["problems"]
    assert r["cuts_checked"] == 2


@needs_ffmpeg
def test_scan_catches_black_solid_and_still_cut(tmp_path):
    v = _video(tmp_path / "bad.mp4", [("testsrc2", 3), ("color=c=black", 2), ("color=c=gray", 2), ("smptebars", 6)])
    cuts = {"cuts": [{"t": 0, "dur": 3}, {"t": 3, "dur": 2, "chapter": "ch2"}, {"t": 5, "dur": 2}, {"t": 7, "dur": 6}]}
    (tmp_path / "bad_cuts.json").write_text(json.dumps(cuts), encoding="utf-8")
    r = qg.frame_gate(v, tmp_path, "landscape")           # 컷 목록이 있으면 전수 검사
    assert r["mode"] == "longform_scan" and not r["ok"]
    probs = {f["cut"]: f["problems"] for f in r["frames"]}
    assert probs[2] == ["검은 화면"] and probs[3] == ["단색/빈 화면"] and probs[1] == []
    assert len(r["stills"]) == 1 and 6.5 <= r["stills"][0]["start"] <= 7.5 and r["stills"][0]["sec"] > 4


@needs_ffmpeg
def test_scan_detects_cuts_without_plan(tmp_path):
    v = _video(tmp_path / "d.mp4", [("testsrc2", 3), ("color=c=black", 2), ("testsrc2", 3)])
    r = qg.scan_longform_frames(v, out_dir=tmp_path)
    assert r["cuts_source"] == "detected" and r["cuts_checked"] >= 3
    assert any("검은 화면" in p for p in r["problems"])


def test_ui_overlap_rect_and_circle():
    pip = {"kind": "pip", "box": [1580, 682, 1880, 982], "shape": "circle"}
    corner = {"kind": "chart_number", "name": "모서리", "box": [1500, 665, 1600, 715]}
    inside = {"kind": "chart_number", "name": "47%", "box": [1600, 800, 1700, 850]}
    bar = {"kind": "news_bar", "box": [0, 1002, 1920, 1080]}
    assert [o["name"] for o in qg.check_ui_overlap([pip, corner, inside, bar])] == ["47%"]
    assert qg.check_ui_overlap([{**pip, "shape": "rect"}, corner])
    assert qg.check_ui_overlap([{**pip, "box": [1580, 740, 1880, 1040]}, bar])


# ---------------------------------------------------------------- 3) 출처 숫자 잠금
def _facts(tmp_path, *rows):
    p = tmp_path / "research_facts.json"
    p.write_text(json.dumps({"facts": [{"text": t, "source": "출처", "as_of": "2026-12-01"} for t in rows]},
                            ensure_ascii=False), encoding="utf-8")
    return p


def _key(text):
    return [(x["value"], x["unit"]) for x in extract_numbers(text) if x["key"]]


def test_extract_numbers():
    assert _key("64만 9,000대") == [(649000, "")]
    assert _key("4억 9,700만 원, 415.8만") == [(497000000, "원"), (4158000, "")]
    assert _key("목표 5.5~6.5%") == [(5.5, "%"), (6.5, "%")]
    assert _key("사십칠 퍼센트") == [(47, "%")]
    assert _key("2026년 12월 3일, 2026.12.03, 12/4, 1막, S&P500, 42dot, 70 위에서, 거품론을 이유로") == []


def test_fact_check_blocks_invented_numbers(tmp_path):
    p = _facts(tmp_path, "판매 64만 9,000대, +22.3%", "가격 2,062만 원")
    assert fact_whitelist_check([("a", "64.9만 대가 22.3% 늘었고 2,062만 원")], p)["ok"]
    r = fact_whitelist_check([("a", "23.4% 늘었고 22.3달러, 649,000%")], p)
    assert not r["ok"] and len(r["violations"]) == 3


def test_fact_check_requires_source_and_date(tmp_path):
    p = tmp_path / "research_facts.json"
    p.write_text(json.dumps({"facts": [{"text": "47%", "source": "x"}]}), encoding="utf-8")
    r = fact_whitelist_check([("a", "47%")], p)
    assert not r["ok"] and r["errors"] and r["violations"]
    assert not fact_whitelist_check([("a", "47%")], tmp_path / "none.json")["ok"]
    assert fact_whitelist_check([("a", "숫자 없는 문장")], tmp_path / "none.json")["ok"]


def test_chart_values_are_checked(tmp_path):
    p = _facts(tmp_path, "BYD 303만 1,000대")
    chart = {"kind": "bars", "title": "판매 (만 대)", "items": [{"label": "BYD", "value": 303.1}], "fmt": "{:.1f}"}
    script = {"chapters": [{"id": "ch1", "scenes": [{"chart": chart}]}]}
    assert fact_whitelist_check(script_texts(script), p)["ok"]
    chart["items"][0]["value"] = 313.1
    assert not fact_whitelist_check(script_texts(script), p)["ok"]


@pytest.mark.parametrize("module", ["episodes_02", "episodes_03", "episodes_auto_ev"])
def test_committed_stats_episodes_pass(module):
    script = __import__(f"stats_longform.{module}", fromlist=["build"]).build()
    r = fact_whitelist_check(script_texts(script), facts_path(ROOT / "stats_longform", script["episode"]))
    assert r["ok"], r["violations"][:5]


def test_committed_econ_episodes_pass():
    from ai_gateway.fact_check import episode_texts
    for f in sorted((ROOT / "econ_cartoon" / "episodes").glob("*.json")):
        ep = json.loads(f.read_text(encoding="utf-8"))
        r = fact_whitelist_check(episode_texts(ep), facts_path(ROOT / "econ_cartoon", ep["id"]))
        assert r["ok"], (f.name, r["violations"])


def test_short_texts_checked(tmp_path):
    p = _facts(tmp_path, "336만 원")
    beats = [("가격이 336만 원 올랐어요.", ("가격", "+999만 원", "부제"))]
    r = fact_whitelist_check(short_texts(beats, [], "제목"), p)
    assert [v["value"] for v in r["violations"]] == [9990000]
