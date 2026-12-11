"""#198 A: 이슈·통계 쇼츠 렌더 뒤 영상 선검증 연결. ffmpeg·TTS 없이 가짜 함수만."""
import json
from pathlib import Path

from stats_longform import shorts_issue_json as ij
from studio.tools import video_precheck as v

GOOD = {"ok": True, "duration": 10.0, "width": 1080, "height": 1920, "fps": 30.0, "has_audio": True,
        "audio_codec": "aac", "audio_channels": 2, "error": None}
CLEAN = {"ok": True, "skipped": False, "black": [], "freeze": []}
CUES = [{"text": "하나", "start": 0.2, "end": 1.2, "card": ("a", "b", "c")},
        {"text": "둘", "start": 1.5, "end": 3.0, "card": ("d", "e", "f")}]


def hashes(cues):
    return [v.cut_spec_hash(s) for s in v.shots_from_cues(cues)]


def test_shots_from_cues_hash_is_stable():
    assert hashes(CUES) == hashes([dict(c) for c in CUES])
    shot = v.shots_from_cues([("하나", 0.0, 1.0)])[0]
    assert shot["visual"] == "card1" and shot["dur"] == 1.0 and shot["kb"] == {"card": "", "text": "하나"}


def test_shots_from_cues_changes_with_text_or_dur():
    base = hashes(CUES)
    assert hashes([{**CUES[0], "text": "셋"}, CUES[1]])[0] != base[0]
    assert hashes([CUES[0], {**CUES[1], "end": 3.4}])[1] != base[1]


def test_shots_from_segs_maps_visuals():
    shots = v.shots_from_segs([{"visual": "chart:a", "start": 0.0, "end": 2.0}, {"visual": "bg:b", "start": 2.0, "end": 5.0}])
    assert [(s["visual"], s["start"], s["dur"]) for s in shots] == [("chart:a", 0.0, 2.0), ("bg:b", 2.0, 3.0)]


def manifest(work):
    return json.loads((work / v.MANIFEST_NAME).read_text(encoding="utf-8"))


def test_lock_spec_only_writes_mode_and_locked(tmp_path):
    v.lock_and_save(tmp_path, {"status": "pass", "failed_cuts": []}, v.shots_from_cues(CUES), spec_only=True)
    m = manifest(tmp_path)
    assert m["mode"] == "spec" and [c["status"] for c in m["cuts"]] == ["locked", "locked"]
    assert all(c["file_hash"] is None and c["spec_hash"] for c in m["cuts"])


def test_lock_spec_only_marks_failed_cut(tmp_path):
    shots = v.shots_from_cues(CUES)
    v.lock_and_save(tmp_path, {"status": "fail", "failed_cuts": [2]}, shots, spec_only=True)
    assert [c["status"] for c in manifest(tmp_path)["cuts"]] == ["dirty", "fail"]
    v.lock_and_save(tmp_path, {"status": "skipped", "failed_cuts": []}, shots, spec_only=True)
    assert [c["status"] for c in manifest(tmp_path)["cuts"]] == ["dirty", "dirty"]


def test_lock_default_still_marks_missing(tmp_path):
    v.lock_and_save(tmp_path, {"status": "pass", "failed_cuts": []}, v.shots_from_cues(CUES))
    m = manifest(tmp_path)
    assert "mode" not in m and [c["status"] for c in m["cuts"]] == ["missing", "missing"]


def test_precheck_final_is_fail_open(tmp_path, monkeypatch):
    def boom(_):
        raise RuntimeError("x")

    rep = ij.precheck_final(tmp_path / "v.mp4", [], [], tmp_path, probe_fn=boom,
                            frame_fn=lambda _: {"ok": True, "skipped": True})
    assert rep["status"] == "skipped" and rep["locked"] == [] and rep["dirty"] == []
    monkeypatch.setattr(v, "precheck_video", lambda *a, **k: boom(None))
    assert ij.precheck_final(tmp_path / "v.mp4", [], [], tmp_path)["status"] == "skipped"


def test_precheck_final_reports_locked_against_manifest(tmp_path):
    kw = {"probe_fn": lambda _: GOOD, "frame_fn": lambda _: CLEAN}
    shots = v.shots_from_cues(CUES)
    v.lock_and_save(tmp_path, {"status": "pass", "failed_cuts": []}, shots, spec_only=True)
    changed = v.shots_from_cues([CUES[0], {**CUES[1], "text": "바뀜"}])
    rep = ij.precheck_final(tmp_path / "v.mp4", changed, [], tmp_path, **kw)
    assert rep["locked"] == [1] and rep["dirty"] == [2]


def test_issue_subtitle_78px_twelve_chars_passes():
    assert v.check_subtitle_fit(["가" * 12], style=ij.SUB_STYLE)["ok"]
    assert not v.check_subtitle_fit(["가" * 14], style=ij.SUB_STYLE)["ok"]


def test_issue_render_calls_precheck(tmp_path, monkeypatch):
    from stats_longform import longform_render as lr
    from stats_longform import shorts_02 as s2
    from studio.pipeline import script_sidecar as sc
    for name in ("WORK", "LONG_BG", "EP_MODE", "HOOK", "TITLE", "CTA", "SRC_BADGE", "BEATS", "TEASER"):
        monkeypatch.setattr(s2, name, getattr(s2, name))
    monkeypatch.setattr(s2, "make_voice", lambda reuse: {"total": 30.5, "narration": tmp_path / "n.wav", "cues": CUES})
    monkeypatch.setattr(s2, "render", lambda *a: None)
    monkeypatch.setattr(s2, "vbg", lambda p: None)
    monkeypatch.setattr(lr, "ff", lambda args: Path(args[-1]).write_bytes(b"x"))
    monkeypatch.setattr(sc, "write", lambda *a, **k: None)
    calls = []
    monkeypatch.setattr(ij, "precheck_final", lambda final, shots, srt, work, **kw: calls.append((final, shots, srt))
                        or {"status": "pass", "reason": "", "failed_cuts": [], "locked": [], "dirty": []})
    bg = tmp_path / "bg.png"
    bg.write_bytes(b"x")
    o = {"name": "t", "title": "t", "hook": ["a", "b"], "cta": "c", "source_badge": "s", "bg": str(bg),
         "beats": [["하나", ["a", "b", "c"]]], "facts": [{"text": "x", "source": "y", "as_of": "z"}]}
    ij.render_all(o, tmp_path / "out", False, vtuber=False)
    assert len(calls) == 1 and len(calls[0][1]) == 2 and calls[0][2].name == "t.srt"
    assert o["_video_precheck"]["status"] == "pass" and manifest(tmp_path / "out" / "shorts")["mode"] == "spec"
    calls.clear()
    ij.render_all({**o, "video_precheck": False}, tmp_path / "out", False, vtuber=False)
    assert not calls
