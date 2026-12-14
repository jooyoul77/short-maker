"""#296 preflight_audio_timing — 네트워크·GPU·ffmpeg 0회 (synthesize/probe 주입)."""
import json
import re
import wave
from pathlib import Path

import pytest

from studio import preflight_audio_timing as pf

SENT = "지난달 소비자 물가는 삼 점 이 퍼센트 올랐어요."          # 합성 문장
NC = len(re.sub(r"\s", "", SENT))


def script(n_ch=2, per=6, text=SENT):
    return {"name": "t", "chapters": [{"id": f"ch{i + 1}", "narration": " ".join([text] * per)} for i in range(n_ch)]}


def synth_cps(cps):
    return lambda text, out: len(re.sub(r"\s", "", text)) / cps


ident = lambda s: s  # noqa: E731
LAY = pf.layout_constants()


def run(**kw):
    kw.setdefault("spoken", ident)
    kw.setdefault("root", kw.pop("root", None))
    return pf.check(kw.pop("src", script()), **kw)


def test_targets_match_code_constants():
    t = pf.load_targets()
    assert t["longform"]["min"] == 600.0
    lay = pf.layout_constants()
    try:
        from stats_longform import longform_render as lr
        assert (lr.GAP_S, lr.CH_GAP_S, lr.LEAD_S) == (lay["GAP_S"], lay["CH_GAP_S"], lay["LEAD_S"])
        assert lr.LONGFORM_MIN_SEC == t["longform"]["min"]
    except ImportError:
        src = Path("stats_longform/longform_render.py").read_text(encoding="utf-8")
        assert re.search(rf"LONGFORM_MIN_SEC = {int(t['longform']['min'])}", src)
    src = Path("stats_longform/shorts_issue_json.py").read_text(encoding="utf-8")
    assert f"TRAILER_TARGET = ({t['shorts_issue']['min']}, {t['shorts_issue']['max']})" in src
    assert f"MAX_TOTAL_SEC, OPENING_SEC = {t['shorts_issue']['hard_max']}" in src


def test_measured_pass(tmp_path):
    r = run(profile="shorts_issue", mode="measured", total=33.0, root=tmp_path)
    assert r["verdict"] == "pass" and r["ok"] and r["band"] == [33.0, 33.0] and r["schema"] == "preflight_v1"


def test_measured_min_miss(tmp_path):
    r = run(profile="shorts_issue", mode="measured", total=20.0, root=tmp_path)
    assert r["verdict"] == "fail" and not r["ok"] and "8.0초 이상 늘리세요" in r["reason"]


def test_measured_max_over(tmp_path):
    r = run(profile="shorts_issue", mode="measured", total=45.0, root=tmp_path)
    assert r["verdict"] == "fail" and "3.0초 이상 줄이세요" in r["reason"]


def test_hard_max_always_blocks(tmp_path):
    r = run(profile="shorts_issue", mode="measured", total=60.0, root=tmp_path)
    assert r["verdict"] == "fail" and "절대 상한" in r["reason"]


def test_measured_requires_total(tmp_path):
    r = run(profile="longform", mode="measured", root=tmp_path)
    assert r["verdict"] == "unknown" and r["ok"]


def test_sample_pass_band(tmp_path):
    big = script(n_ch=5, per=40)          # 200문장
    r = run(src=big, profile="longform", mode="sample", synthesize=synth_cps(6.5), root=tmp_path)
    chars, over = 200 * NC, pf._overhead(pf.parse_input(big), LAY)
    assert r["mode"] == "sample" and r["cps"] == 6.5
    assert r["total_sec"] == pytest.approx(chars / 6.5 + over, abs=0.05)
    assert r["band"][0] < r["total_sec"] < r["band"][1]
    assert (r["band"][1] - r["band"][0]) / 2 >= (chars / 6.5) * pf.BAND_MIN * 0.99


def test_sample_fail_whole_band_below_min(tmp_path):
    r = run(profile="longform", mode="sample", synthesize=synth_cps(6.5), root=tmp_path)    # 12문장 ≈ 40초
    assert r["verdict"] == "fail" and r["total_sec"] < 600 and "늘리세요" in r["reason"]


def test_sample_fail_over_max(tmp_path):
    big = script(n_ch=5, per=80)          # 400문장 ≈ 1300초
    r = run(src=big, profile="longform", mode="sample", synthesize=synth_cps(6.5), root=tmp_path)
    assert r["verdict"] == "fail" and "줄이세요" in r["reason"]


def test_straddle_is_not_unknown_and_asks_full(tmp_path):
    big = script(n_ch=5, per=35)           # 약 600초 경계
    cps = 6.5
    n = pf.parse_input(big)
    probe_total = 175 * NC / cps + pf._overhead(n, LAY)
    r = run(src=big, profile="longform", mode="sample", synthesize=synth_cps(cps), root=tmp_path)
    assert abs(r["total_sec"] - probe_total) < 0.1
    assert r["verdict"] == "pass" and r["recheck"] == "full" and "full 재확인" in r["reason"] and r["band"][0] < 600 < r["band"][1]


def test_auto_rechecks_full_near_edge(tmp_path):
    big = script(n_ch=5, per=35)
    calls = []

    def syn(text, out):
        calls.append(text)
        return len(re.sub(r"\s", "", text)) / 6.5
    r = run(src=big, profile="longform", mode="auto", synthesize=syn, root=tmp_path)
    assert r["mode"] == "full" and len(calls) > 175 and r["band"][0] == r["band"][1]


def test_synth_exception_is_unknown_nonfatal(tmp_path):
    def boom(text, out):
        raise RuntimeError("network down")
    r = run(profile="longform", mode="sample", synthesize=boom, root=tmp_path)
    assert r["verdict"] == "unknown" and r["ok"] and "network down" in r["reason"] and pf.exit_code(r) == 5


def test_dry_run_never_blocks(tmp_path):
    r = run(profile="shorts_issue", mode="measured", total=5.0, root=tmp_path, dry_run=True)
    assert r["verdict"] == "fail" and r["ok"] is True and pf.exit_code(r) == 0


def test_exit_codes(tmp_path):
    assert pf.exit_code(run(profile="shorts_issue", mode="measured", total=30, root=tmp_path)) == 0
    assert pf.exit_code(run(profile="shorts_issue", mode="measured", total=10, root=tmp_path)) == 6
    bad = pf.check({"x": 1}, profile="longform", root=tmp_path)
    assert bad["verdict"] == "error" and pf.exit_code(bad) == 4


def test_product_profile_warns_not_blocks(tmp_path):
    r = run(profile="shorts_product", mode="measured", total=70.0, root=tmp_path)
    assert r["verdict"] == "pass" and r["ok"] and "줄이세요" in r["warning"]


def _wav(path, sec, rate=8000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * sec))


def test_cached_mode_sums_wav_lengths(tmp_path):
    vd = tmp_path / "work" / "t" / "voice" / "sunhi"
    vd.mkdir(parents=True)
    for cid in ("ch1", "ch2"):
        for i in range(3):
            _wav(vd / f"{cid}_{i:03d}.wav", 9.9)                 # 원본(무시되어야 함)
            _wav(vd / f"{cid}_{i:03d}_48k_x1.00.wav", 0.1)      # 최종 파일 우선
    s = script(per=3)
    r = pf.check(s, profile="longform", mode="cached", spoken=ident, root=tmp_path)
    over = pf._overhead(pf.parse_input(s), LAY)
    assert r["mode"] == "cached" and r["engine"] == "edge_sunhi"
    assert r["total_sec"] == pytest.approx(0.6 + over, abs=0.02)


def test_cached_prefers_48k_and_fills_missing(tmp_path):
    vd = tmp_path / "work" / "t" / "voice" / "sunhi"
    vd.mkdir(parents=True)
    for cid in ("ch1", "ch2"):
        for i in range(5):
            if (cid, i) != ("ch2", 4):
                _wav(vd / f"{cid}_{i:03d}.wav", 3.0)
    r = pf.check(script(per=5), profile="longform", mode="auto", spoken=ident, root=tmp_path,
                 synthesize=lambda t, o: 3.0)
    assert r["mode"] == "cached" and "9/10" in r["note"] and r["cps"] == pytest.approx(NC / 3.0, abs=0.01)


def test_cached_without_wavs_raises_unknown(tmp_path):
    r = pf.check(script(), profile="longform", mode="cached", spoken=ident, root=tmp_path)
    assert r["verdict"] == "unknown"


def test_spoken_hook_changes_char_count(tmp_path):
    a = run(profile="shorts_issue", mode="sample", synthesize=synth_cps(6.5), root=tmp_path)
    b = run(profile="shorts_issue", mode="sample", synthesize=synth_cps(6.5), root=tmp_path, spoken=lambda s: s + "가나다라")
    assert b["chars"] == a["chars"] + 12 * 4


def test_report_written_atomically(tmp_path):
    r = run(profile="shorts_issue", mode="measured", total=33.0, root=tmp_path)
    p = tmp_path / "work" / "t" / "preflight.json"
    assert r["report_path"] == "work/t/preflight.json" and json.loads(p.read_text(encoding="utf-8"))["verdict"] == "pass"
    assert not list(p.parent.glob("*.tmp"))


def test_enforce_off_by_flag_and_env(tmp_path, monkeypatch):
    assert pf.enforce(script(), profile="longform", no_preflight=True) == (0, None)
    monkeypatch.setenv("SHORTS_PREFLIGHT", "0")
    assert pf.enforce(script(), profile="longform") == (0, None)


def test_enforce_fail_returns_6_and_alerts(tmp_path, monkeypatch):
    monkeypatch.setattr("studio.queue.model.ROOT", tmp_path, raising=False)
    code, res = pf.enforce(script(), profile="shorts_issue", mode="measured", total=61.0, root=tmp_path, spoken=ident)
    assert code == 6 and res["verdict"] == "fail"
    latest = json.loads((tmp_path / "queue" / "alerts" / "latest.json").read_text(encoding="utf-8"))
    assert latest["kind"] == "preflight_failed" and latest["source"] == "preflight"


def test_path_input_and_cli(tmp_path, capsys):
    p = tmp_path / "work" / "t"
    p.mkdir(parents=True)
    (p / "script.json").write_text(json.dumps(script(), ensure_ascii=False), encoding="utf-8")
    code = pf.main(["--script", str(p / "script.json"), "--profile", "shorts_issue", "--mode", "measured", "--total", "10", "--dry-run", "--json"])
    out = capsys.readouterr().out
    assert code == 0 and '"schema": "preflight_v1"' in out and (p / "preflight.json").exists()


def test_longest_cues_listed_on_fail(tmp_path):
    cues = [{"text": "a", "start": 0, "end": 3}, {"text": "b", "start": 3, "end": 12}]
    r = run(profile="shorts_issue", mode="measured", total=61.0, root=tmp_path, cues=cues)
    assert r["longest_cues"][0] == {"beat": 2, "sec": 9.0, "text": "b"}


def test_focus_short_preflight_warns_never_blocks(tmp_path):
    from studio.pipeline import focus_short as fs
    raw = tmp_path / "voice_raw.wav"
    _wav(raw, 70.0, rate=1000)                       # 70초 > 55초 → 경고만
    out = fs._preflight(raw, {"name": "p1", "voice_tempo": 1.0}, tmp_path)
    assert out["verdict"] == "pass" and "줄이세요" in out["warning"] and (tmp_path / "preflight.json").exists()


def test_focus_short_preflight_swallows_errors(tmp_path):
    from studio.pipeline import focus_short as fs
    assert fs._preflight(tmp_path / "missing.wav", {"name": "p1"}, tmp_path) is None


def test_issue_json_main_returns_6_on_preflight_fail(tmp_path, monkeypatch):
    from stats_longform import shorts_issue_json as sij
    o = {"name": "x", "beats": [["가"]]}
    monkeypatch.setattr(sij, "load_order", lambda p: o)
    monkeypatch.setattr(sij, "check_facts", lambda *a, **k: {"ok": True, "checked": 0})
    def boom(*a, **k):
        raise sij.PreflightFailed(6)
    monkeypatch.setattr(sij, "render_all", boom)
    assert sij.main(["--order", "o.json", "--out-root", str(tmp_path)]) == 6
