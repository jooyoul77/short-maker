"""#197 C: 영상 5대 경량 룰·컷 잠금. 실제 영상·ffmpeg 없이 가짜 함수만."""
import json
from types import SimpleNamespace

from PIL import ImageFont

from studio.pipeline import cover
from studio.tools import video_precheck as v

GOOD = {"ok": True, "duration": 10.0, "width": 1080, "height": 1920, "fps": 30.0, "has_audio": True,
        "audio_codec": "aac", "audio_channels": 2, "error": None}
CLEAN = {"ok": True, "skipped": False, "black": [], "freeze": []}
BLACK2 = {"ok": False, "skipped": False, "black": [{"start": 1.2, "end": 1.8}], "freeze": []}


def shot(i, **kw):
    return {"i": i, "start": i * 1.0, "dur": 1.0, "visual": "a", "move": "zoom_in", "kb": {"z0": 1.0}, **kw}


def project(tmp_path, n=3):
    (tmp_path / "seg").mkdir()
    for i in range(1, n + 1):
        (tmp_path / "seg" / f"seg_{i:03d}.mp4").write_bytes(b"s%d" % i)
    return [shot(i) for i in range(n)]


def fake(stdout="", stderr="", code=0):
    return lambda args: SimpleNamespace(returncode=code, stdout=stdout, stderr=stderr)


def test_probe_reports_duration_size_audio():
    out = json.dumps({"format": {"duration": "12.5"}, "streams": [
        {"codec_type": "video", "width": 1080, "height": 1920, "r_frame_rate": "30/1"},
        {"codec_type": "audio", "codec_name": "aac", "channels": 2}]})
    p = v.probe("x.mp4", run=fake(out))
    assert (p["ok"], p["duration"], p["width"], p["fps"], p["has_audio"], p["audio_channels"]) == (
        True, 12.5, 1080, 30.0, True, 2)
    assert v.probe("x.mp4", run=fake(code=1, stderr="bad"))["ok"] is False


def test_duration_over_59_seconds_fails():
    assert not v.check_container({**GOOD, "duration": 60.0})["ok"]
    assert v.check_container(GOOD)["ok"]


def test_missing_audio_stream_fails():
    assert not v.check_container({**GOOD, "has_audio": False})["ok"]


def test_wrong_resolution_fails():
    assert not v.check_container({**GOOD, "width": 720, "height": 1280})["ok"]
    assert v.check_container({**GOOD, "width": 1920, "height": 1080}, "landscape")["ok"]


def test_subtitle_line_too_wide_fails():
    font = ImageFont.load_default(size=96)
    assert not v.check_subtitle_fit(["W" * 30], font=font)["ok"]
    assert not v.check_subtitle_fit(["a\nb\nc"], font=font)["ok"]
    assert not v.check_subtitle_fit([""], font=font)["ok"]
    assert v.check_subtitle_fit(["ok"], font=font)["ok"]


def test_subtitle_font_fallback_still_works(monkeypatch):
    def boom():
        raise RuntimeError("no font")
    monkeypatch.setattr(cover, "find_font", boom)
    r = v.check_subtitle_fit(["ok"])
    assert r["ok"] and r["font_fallback"] and not r["skipped"]


def test_cut_spec_hash_changes_with_spec():
    base = v.cut_spec_hash(shot(0))
    assert base == v.cut_spec_hash(shot(0, start=9.0))
    for change in ({"dur": 1.5}, {"visual": "b"}, {"move": "pan_left"}, {"kb": {"z0": 1.1}}, {"src_sha": "x"}):
        assert v.cut_spec_hash(shot(0, **change)) != base, change


def test_cut_lock_marks_dirty_and_locked(tmp_path):
    shots = project(tmp_path)
    assert v.check_cut_lock(shots, tmp_path / "seg")["dirty"] == [1, 2, 3]
    v.lock_and_save(tmp_path, {"status": "pass", "rules": {}, "failed_cuts": []}, shots)
    (tmp_path / "seg" / "seg_002.mp4").write_bytes(b"new")
    (tmp_path / "seg" / "seg_003.mp4").unlink()
    r = v.check_cut_lock(shots, tmp_path / "seg", v.locked_cuts(tmp_path))
    assert r["locked"] == [1] and [c["status"] for c in r["cuts"]] == ["locked", "dirty", "missing"]


def run_check(tmp_path, shots, frames, **kw):
    return v.precheck_video(tmp_path / "v.mp4", shots=shots, work=tmp_path, srt=[],
                            probe_fn=lambda _: GOOD, frame_fn=frames, **kw)


def test_precheck_rerender_only_failed_cuts(tmp_path):
    shots, calls = project(tmp_path), []
    rep = run_check(tmp_path, shots, lambda _: CLEAN if calls else BLACK2,
                    rerender=lambda cuts, r: calls.append((cuts, r)))
    assert calls == [([2], 1)] and rep["status"] == "pass" and rep["rounds"] == 1


def test_rerender_stops_after_two_rounds(tmp_path):
    shots, calls = project(tmp_path), []
    rep = run_check(tmp_path, shots, lambda _: BLACK2, max_rounds=5, rerender=lambda c, r: calls.append(r))
    assert calls == [1, 2] and rep["rounds"] == 2 and rep["status"] == "fail" and rep["failed_cuts"] == [2]
    v.lock_and_save(tmp_path, rep, shots)
    assert sorted(v.locked_cuts(tmp_path)) == ["1", "3"]


def test_sync_offset_over_point_two_fails():
    words = [{"word": "가", "start": 1.0, "end": 1.4}, {"word": "나", "start": 1.5, "end": 2.0}]
    sub = {"start": 1.0, "end": 2.4, "text": "가 나"}
    assert v.check_sync(words, [sub])["ok"]
    assert not v.check_sync(words, [{**sub, "start": 0.7}])["ok"]
    assert not v.check_sync(words, [{**sub, "end": 2.8}])["ok"]
    assert not v.check_sync(words, [{**sub, "end": 1.8}])["ok"]
    assert v.check_sync([], [sub])["skipped"]


def test_sync_subtitle_tail_with_real_voice_passes(tmp_path):
    """#305: 말은 2.00s 에 끝났다고 봤는데 2.60s 까지 같은 크기 소리가 이어지면 STT 절단 오탐."""
    import numpy as np

    from studio.pipeline.audio_kit import SR, write_wav
    words = [{"word": "가", "start": 1.0, "end": 2.0}]
    sub = {"start": 1.0, "end": 2.6, "text": "가"}
    tone = (0.3 * np.sin(2 * np.pi * 440 * np.arange(round(2.7 * SR)) / SR)).astype(np.float32)
    voice = write_wav(tmp_path / "voice.wav", tone)
    quiet = np.concatenate([tone[:round(2.0 * SR)],
                            (0.03 * np.sin(2 * np.pi * 220 * np.arange(round(0.7 * SR)) / SR)).astype(np.float32)])
    bgm = write_wav(tmp_path / "bgm.wav", quiet)
    assert v.check_sync(words, [sub], media=str(voice))["ok"]
    assert not v.check_sync(words, [sub], media=str(bgm))["ok"]      # BGM 만 남은 꼬리는 통과 금지
    assert not v.check_sync(words, [sub])["ok"]                       # media 없으면 기존 그대로


def test_black_frames_fail_but_still_photo_ok():
    black = "[blackdetect @ 0] black_start:0 black_end:1.966667 black_duration:1.966667\n"
    assert not v.check_frames("x", run=fake(stderr=black))["ok"]
    still = "lavfi.freezedetect.freeze_start: 0\nlavfi.freezedetect.freeze_end:1.5\n"
    r = v.check_frames("x", run=fake(stderr=still))
    assert r["ok"] and r["warnings"]
    many = still + "lavfi.freezedetect.freeze_start: 2\nlavfi.freezedetect.freeze_end: 5\n"
    assert not v.check_frames("x", run=fake(stderr=many))["ok"]
    open_end = "Duration: 00:00:06.00, start: 0\nlavfi.freezedetect.freeze_start: 0\n"
    assert not v.check_frames("x", run=fake(stderr=open_end))["ok"]


def test_manifest_written_atomically_and_read_back(tmp_path):
    shots = project(tmp_path)
    out = v.lock_and_save(tmp_path, {"status": "pass", "rules": {}, "failed_cuts": [], "rounds": 0}, shots)
    raw = out.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf") and json.loads(raw)["schema"] == "video_manifest_v1"
    assert not list(tmp_path.glob("*.tmp")) and sorted(v.locked_cuts(tmp_path)) == ["1", "2", "3"]
    out.write_text("{broken", encoding="utf-8")
    assert v.locked_cuts(tmp_path) == {}


def test_precheck_is_fail_open(tmp_path):
    def boom(*a):
        raise OSError("x")
    rep = v.precheck_video(tmp_path / "none.mp4", shots=[{}], work=tmp_path, probe_fn=boom, frame_fn=boom)
    assert rep["ok"] and rep["status"] == "skipped"


def test_selftest_passes(capsys):
    assert v.selftest() and "SELFTEST 통과" in capsys.readouterr().out
