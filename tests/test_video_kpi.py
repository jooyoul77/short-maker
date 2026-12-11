"""#199: 컷 리듬·첫 3초 훅·소리 룰 + 5대 KPI 성적표. 가짜 run·shots 만 (실제 ffmpeg·TTS 없음)."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from stats_longform import shorts_issue_json as ij
from studio import direct_run as dr
from studio.tools import video_precheck as v

GOOD = {"ok": True, "duration": 10.0, "width": 1080, "height": 1920, "fps": 30.0, "has_audio": True,
        "audio_codec": "aac", "audio_channels": 2, "error": None}
CLEAN = {"ok": True, "skipped": False, "black": [], "freeze": []}
SHOTS = [{"i": 0, "start": 0.0, "dur": 3.0}, {"i": 1, "start": 3.0, "dur": 3.0}]
VOICE_OK = {"status": "pass", "ok": True, "cuts": [{"cut": 1}], "failed": [], "worst_cer": 0.043}
VOICE_BAD = {"status": "fail", "ok": False, "cuts": [{"cut": 3}], "failed": [3, 7], "worst_cer": 0.4}


def ffmpeg(silences=(), means=(), mean=-16.0, calls=None):
    """첫 호출 = 전체(무음·음량), -ss 호출 = 컷별 음량."""
    per = iter(means)

    def run(args):
        if calls is not None:
            calls.append(args)
        if "-ss" in args:
            err = f"mean_volume: {next(per)} dB\n"
        else:
            err = "Duration: 00:00:10.00, start: 0\n" + "".join(
                f"silence_start: {a}\nsilence_end: {b}\n" for a, b in silences)
            err += f"mean_volume: {mean} dB\nmax_volume: -2.0 dB\n"
        return SimpleNamespace(returncode=0, stdout="", stderr=err)

    return run


def rules(**kw):
    base = {n: {"ok": True, "skipped": False, "detail": "정상"}
            for n in ("subtitle", "sync", "rhythm", "hook", "sound")}
    return {"rules": {**base, **kw}, "failed_cuts": []}


def check(tmp_path, **kw):
    kw.setdefault("sound_kw", {"run": ffmpeg()})
    return v.precheck_video(tmp_path / "v.mp4", shots=SHOTS, srt=[], probe_fn=lambda _: GOOD,
                            frame_fn=lambda _: CLEAN, **kw)


def mark(kpi, n):
    return kpi["items"][n - 1]["mark"]


def test_kpi_report_has_five_items_and_line():
    k = v.kpi_report(rules(), voice=VOICE_OK)
    assert [x["name"] for x in k["items"]] == list(v.KPI_NAMES) and k["schema"] == "video_kpi_v1"
    assert k["line"].startswith("품질 KPI: ①O ②O ③O ④O ⑤O (5/5)") and len(k["line"]) <= 200
    assert mark(v.kpi_report({}), 2) == "-" and mark(v.kpi_report({"rules": {"nope": 1}}), 5) == "-"


def test_kpi_all_pass_is_ok():
    k = v.kpi_report(rules(), voice=VOICE_OK)
    assert k["ok"] and k["counts"] == {"O": 5, "X": 0, "-": 0}
    assert "0.043" in k["items"][0]["detail"]


def test_kpi_voice_fail_marks_x():
    k = v.kpi_report(rules(), voice=VOICE_BAD)
    assert not k["ok"] and mark(k, 1) == "X" and k["items"][0]["cuts"] == [3, 7]


def test_kpi_voice_missing_is_dash():
    for voice in (None, {"status": "skipped", "cuts": []}):
        k = v.kpi_report(rules(), voice=voice)
        assert mark(k, 1) == "-" and k["ok"] and "음성 선검증 없음" in k["line"]


def test_kpi_subtitle_or_sync_fail_marks_fourth_x():
    for name in ("subtitle", "sync"):
        bad = {"ok": False, "skipped": False, "cut_nos": [2], "bad": [{"detail": "자막 0.00s ↔ 말 0.35s"}]}
        k = v.kpi_report(rules(**{name: bad}))
        assert mark(k, 4) == "X" and k["items"][3]["cuts"] == [2]


def test_rhythm_long_cut_flags_x_issue():
    r = v.check_cut_rhythm([{"i": 0, "start": 0, "dur": 3.0}, {"i": 1, "start": 3, "dur": 6.2}], profile="issue")
    assert not r["ok"] and r["long"][0]["cut"] == 2 and "6.2s(컷 2)" in r["detail"]


def test_rhythm_short_cut_is_warning_only():
    r = v.check_cut_rhythm(subs=[{"text": "a", "start": 0, "end": 1.0}], profile="issue")
    assert r["ok"] and len(r["short"]) == 1 and "짧은 컷 1개(<2.0s)" in r["detail"]


def test_rhythm_product_profile_allows_1_6s():
    r = v.check_cut_rhythm([{"i": 0, "start": 0, "dur": 1.6}, {"i": 1, "start": 1.6, "dur": 0.9}], profile="product")
    assert r["ok"] and not r["short"] and not r["long"]


def test_rhythm_skipped_without_shots_or_subs():
    assert v.check_cut_rhythm()["skipped"] and v.check_cut_rhythm([], [])["skipped"]


def test_hook_detects_question():
    r = v.check_hook([{"text": "왜 안 될까요?", "start": 0.2, "end": 2.0}])
    assert r["ok"] and r["hits"][0]["type"] == "question"


def test_hook_detects_number_with_unit():
    r = v.check_hook(hook_texts=["환율 1,330원"])
    assert r["ok"] and r["hits"] == [{"type": "number", "text": "1,330원"}]


def test_hook_flags_plain_text():
    r = v.check_hook([{"text": "이거 하나면 끝", "start": 0.0}, {"text": "왜?", "start": 3.5}])
    assert not r["ok"] and not r["skipped"] and "질문·숫자 없음" in r["detail"]
    assert v.check_hook()["skipped"]


def test_hook_ignores_bare_won_word():
    assert not v.check_hook(hook_texts=["원래 배송은 이렇게", "배우는 시간"])["ok"]


def test_sound_flags_long_silence(tmp_path):
    calls = []
    r = v.check_sound("x.mp4", run=ffmpeg(silences=[(3.0, 3.7)], calls=calls))
    assert not r["ok"] and r["silences"][0]["dur"] == 0.7 and "무음 0.7s" in r["detail"]
    assert len(calls) == 1 and "-vn" in calls[0] and "-c:v" not in calls[0]


def test_sound_allows_head_and_tail_silence():
    r = v.check_sound("x.mp4", run=ffmpeg(silences=[(0.0, 0.5), (8.9, 10.0)]))
    assert r["ok"] and not r["silences"] and "무음 없음" in r["detail"]


def test_sound_flags_volume_spread():
    r = v.check_sound("x.mp4", run=ffmpeg(means=[-14.0, -26.0]), cuts=SHOTS)
    assert not r["ok"] and r["spread_db"] == 12.0 and [c["cut"] for c in r["cuts"]] == [1, 2]
    warn = v.check_sound("x.mp4", run=ffmpeg(means=[-14.0, -22.0]), cuts=SHOTS)
    assert warn["ok"] and warn["warnings"]


def test_sound_skips_without_ffmpeg(monkeypatch):
    monkeypatch.setattr(v.shutil, "which", lambda _: None)
    r = v.check_sound("x.mp4")
    assert r["ok"] and r["skipped"]


def test_advisory_kpi_does_not_fail_default(tmp_path):
    rep = check(tmp_path, hook_texts=["이거 하나면 끝"])
    assert not rep["rules"]["hook"]["ok"] and rep["status"] == "pass" and rep["ok"] and rep["failed_cuts"] == []
    assert mark(rep["kpi"], 3) == "X" and rep["kpi_failed_cuts"] == [1] and rep["kpi_line"] == rep["kpi"]["line"]


def test_strict_kpi_fails_and_lists_cuts(tmp_path):
    rep = check(tmp_path, hook_texts=["이거 하나면 끝"], strict_kpi=True)
    assert not rep["ok"] and rep["status"] == "fail" and rep["failed_cuts"] == [1]
    assert rep["reason"].startswith("KPI 불합격")
    voice = check(tmp_path, hook_texts=["왜?"], strict_kpi=True, voice_report=VOICE_BAD)
    assert voice["status"] == "fail" and voice["failed_cuts"] == [3, 7]


def test_kpi_saved_atomically(tmp_path):
    out = v.kpi_save(tmp_path, v.kpi_report(rules()))
    data = json.loads(out.read_text(encoding="utf-8"))
    assert out.name == "video_kpi_report.json" and len(data["items"]) == 5 and data["saved_at"]
    assert not list(tmp_path.glob("*.tmp")) and v.kpi_save(None, {"ok": True}) is None


def test_issue_precheck_passes_hook_texts_and_voice(tmp_path, monkeypatch):
    seen, logs = {}, []

    def fake(final, **kw):
        seen.update(kw)
        return {"status": "pass", "reason": "", "failed_cuts": [], "kpi": v.kpi_report(rules(), voice=VOICE_OK),
                "kpi_failed_cuts": []}

    monkeypatch.setattr(v, "precheck_video", fake)
    out = ij.precheck_and_lock(tmp_path / "v.mp4", lambda _: SHOTS, [], tmp_path, logs.append,
                               hook_texts=["a", "b"], voice=VOICE_OK, strict=True)
    assert seen["hook_texts"] == ["a", "b"] and seen["voice_report"] is VOICE_OK and seen["strict_kpi"] is True
    assert seen["kpi_profile"] == "issue" and seen["sound_kw"] == {"cuts": SHOTS}
    assert set(out["kpi"]) == {"ok", "line", "counts"} and logs[-1].startswith("품질 KPI:")
    assert len(json.loads((tmp_path / v.KPI_REPORT_NAME).read_text(encoding="utf-8"))["items"]) == 5


def issue_payload(**kw):
    return {"title": "t", "hook": ["a", "b"], "beats": [["하나", ["a", "b", "c"]], ["둘", ["a", "b", "c"]]],
            "facts": [{"text": "x", "source": "y", "as_of": "z"}], **kw}


def test_direct_run_accepts_video_precheck_and_strict_kpi(tmp_path):
    out = dr.check_issue(issue_payload(video_precheck=False, strict_kpi=True), tmp_path)
    assert out["video_precheck"] is False and out["strict_kpi"] is True
    plain = dr.check_issue(issue_payload(), tmp_path)
    assert "video_precheck" not in plain and "strict_kpi" not in plain


def test_direct_run_rejects_non_bool_kpi_keys(tmp_path):
    for key in ("video_precheck", "strict_kpi"):
        for bad in ("false", 0, None):
            with pytest.raises(ValueError, match=key):
                dr.check_issue(issue_payload(**{key: bad}), tmp_path)
