from types import SimpleNamespace

from stats_longform import shorts_issue_json as sij
from studio.tools import video_precheck as vpc

LOG = "  Duration: 00:00:30.50\n{gaps}[x] mean_volume: -14.0 dB\n[x] max_volume: -1.5 dB\n"
BASE_KEYS = {"ok", "skipped", "silences", "cuts", "spread_db", "mean_dbfs", "max_dbfs", "warnings", "detail"}


def _run(narration_gaps):
    def run(args):
        src = args[args.index("-i") + 1]
        gaps = narration_gaps if src.endswith(".wav") else []
        text = "".join(f"silence_start: {a}\nsilence_end: {b}\n" for a, b in gaps)
        return SimpleNamespace(returncode=0, stderr=LOG.format(gaps=text), stdout="")
    return run


def _wav(tmp_path):
    p = tmp_path / "narration.wav"
    p.write_bytes(b"x")
    return p


def test_sound_narration_flags_tts_gap_masked_by_bgm(tmp_path):
    res = vpc.check_sound("v.mp4", _run([(12.0, 12.9)]), narration=_wav(tmp_path), narration_end=27.0)
    assert res["ok"] is False and res["silences"] == [] and len(res["narration"]["silences"]) == 1
    assert "내레이션 무음 0.9s(12.0~12.9s)" in res["detail"]
    kpi = vpc.kpi_report({"rules": {"sound": res}})
    assert kpi["items"][4]["mark"] == "X"


def test_sound_narration_ignores_cta_tail(tmp_path):
    res = vpc.check_sound("v.mp4", _run([(27.0, 30.5), (0.0, 0.2)]), narration=_wav(tmp_path), narration_end=27.0)
    assert res["ok"] is True and res["narration"]["silences"] == []


def test_sound_narration_missing_file_is_skipped(tmp_path):
    res = vpc.check_sound("v.mp4", _run([]), narration=tmp_path / "none.wav")
    assert res["narration"]["skipped"] is True and res["ok"] is True and BASE_KEYS <= set(res)


def test_sound_without_narration_unchanged():
    res = vpc.check_sound("v.mp4", _run([(12.0, 12.9)]))
    assert set(res) == BASE_KEYS and res["ok"] is True


def test_issue_precheck_passes_narration_kw(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(vpc, "precheck_video", lambda *a, **kw: seen.append(kw["sound_kw"]) or {"status": "pass"})
    sij.precheck_final(tmp_path / "v.mp4", [], None, tmp_path)
    narr = _wav(tmp_path)
    sij.precheck_final(tmp_path / "v.mp4", [], None, tmp_path, narration_end=27.0)
    assert "narration" not in seen[0]
    assert seen[1]["narration"] == str(narr) and seen[1]["narration_end"] == 27.0
