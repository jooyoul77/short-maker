"""#254 눈·시선·음성 타임라인 순수 함수 검사(GPU·네트워크·MuseTalk·ffmpeg 불필요)."""
import numpy as np
import pytest

from studio.anchor_tuner import eyelid_curve as EC, motion as M, schema, voice_timeline as VT

SIL = [(1.725, 2.198), (4.108, 4.799), (7.362, 8.05), (10.604, 11.05)]


def test_blink_a_unchanged_and_multi_a_takes_max():
    assert EC.blink_a(0.5, 1.0) == 0.0
    assert EC.blink_a(1.3, 1.0) == 1.0
    assert EC.multi_a(2.3, []) == 0.0
    assert EC.multi_a(1.3, [1.0, 3.0]) == 1.0
    assert EC.multi_a(3.3, [1.0, 3.0]) == 1.0
    assert EC.multi_a(2.0, [1.0, 3.0]) == EC.blink_a(2.0, 1.0)
    assert EC.multi_a(1.4, [1.0, 1.2]) == max(EC.blink_a(1.4, 1.0), EC.blink_a(1.4, 1.2))


def test_pick_blink_start_legacy_kept():
    assert EC.pick_blink_start([]) == 5.0
    assert 1.0 <= EC.pick_blink_start([(2.0, 3.0)]) <= 10.4


def test_pick_blink_starts_gaps_and_end():
    st = EC.pick_blink_starts(SIL)
    assert 2 <= len(st) <= 3
    assert all(b - a >= 3.0 - 1e-6 and b - a <= 5.0 + 1e-6 for a, b in zip(st, st[1:]))
    assert st[0] >= 0.9 and st[-1] + EC.BLINK_LEN <= 10.3 + 1e-6
    assert st[0] == pytest.approx((1.725 + 2.198) / 2, abs=1e-3)   # 첫 쉼의 가운데


def test_pick_blink_starts_no_silence_falls_back():
    st = EC.pick_blink_starts([])
    assert len(st) >= 1 and st[0] == 4.0


def test_plan_avoids_windows_and_sentence_start():
    plan = EC.pick_blink_plan(SIL, avoid=[(5.77, 7.07)], sentence_starts=[4.799, 8.05])
    for t, _ in plan:
        assert not (t < 7.07 and t + EC.BLINK_LEN > 5.77)
        assert abs(t - 4.799) >= 0.1 and abs(t - 8.05) >= 0.1
    assert all(why for _, why in plan)


def test_gaze_pose_ramp_hold_return():
    w = [{"start": 2.0, "end": 3.0, "target": "graph"}]
    assert M.gaze_pose(1.9, w)["dx"] == 0.0
    mid = M.gaze_pose(2.8, w)
    assert (mid["dx"], mid["dy"], mid["rot"], mid["iris"]) == (-5.0, -3.0, -0.5, -2.0)
    assert 0 < M.gaze_pose(2.2, w)["dx"] + 5.0 < 5.0 or M.gaze_pose(2.2, w)["dx"] < 0
    assert M.gaze_pose(3.5, w)["dx"] == 0.0
    s = M.gaze_pose(5.0, [{"start": 4.0, "end": 4.8, "target": "script"}])
    assert s["dx"] > 0 and s["dy"] > 0 and s["iris"] > 0     # 원고 = 오른쪽·아래


def test_gaze_amp_override():
    amp = M.gaze_amp({"gaze": {"graph": {"dx": -4.0, "rot": -0.45}}})
    assert amp["graph"]["dx"] == -4.0 and amp["graph"]["dy"] == -3.0 and amp["graph"]["rot"] == -0.45
    assert M.GAZE_AMP["graph"]["dx"] == -5.0                 # 기본값은 안 바뀜


def test_warp_head_outside_mask_identical():
    rng = np.random.default_rng(0)
    img = rng.integers(0, 255, (1920, 1080, 3), dtype=np.uint8)
    mask = np.zeros((1920, 1080), np.float32)
    mask[600:1000, 300:800] = 1.0
    mask[590:600, 300:800] = 0.3
    out = M.warp_head(img, img, (540.0, 700.0), -0.5, -5.0, -3.0, mask)
    assert np.array_equal(out[mask == 0], img[mask == 0])
    assert not np.array_equal(out[700:900, 400:700], img[700:900, 400:700])
    assert M.warp_head(img, img, (540.0, 700.0), 0.0, 0.0, 0.0, mask) is img


def _an(rms_peaks=((0.5, 0.2), (2.7, 0.19), (5.4, 0.21), (9.0, 0.22))):
    t = [round(i * 0.1, 1) for i in range(110)]
    r = [0.02] * 110
    for tt, v in rms_peaks:
        r[int(round(tt * 10))] = v
    return {"silences": SIL, "win_t": t, "win_rms": r, "duration": 11.05}


MOTION = {"nod_strength": 0.3, "eyelid_speed": "slow", "blink_interval_s": None, "gaze_target": "front", "gesture": {"enabled": False}}


def test_build_stage2_layout():
    r = VT.build_stage2(_an(), MOTION)
    g = {w["target"]: w for w in r["gaze_windows"]}
    assert g["graph"]["start"] == pytest.approx(2.198 + 0.15, abs=1e-3)       # 2번째 문장 시작+0.15
    assert g["graph"]["end"] == pytest.approx(4.108 - 0.25, abs=1e-3)         # 문장 끝-0.25(쉼 0.69초면 램프가 쉼 안에 들어옴)
    assert g["script"]["end"] - g["script"]["start"] == pytest.approx(0.8, abs=1e-3)
    assert 4.799 < g["script"]["start"] < 7.362                               # 그래프 문장을 뺀 가장 긴 문장 안
    assert 2 <= len(r["blinks"]) <= 3 and all(b["reason"] for b in r["blinks"])
    nods = [e for e in r["auto"] if e["kind"] == "nod"]
    assert len(nods) <= 2 and all(max(b["t"] - (n["t"] + 0.5), n["t"] - (b["t"] + EC.BLINK_LEN)) >= 0.4 for n in nods for b in r["blinks"])
    if len(nods) == 2:
        assert nods[1]["t"] - nods[0]["t"] >= 2.0
    assert r["auto"][-1]["kind"] == "gaze" and r["auto"][-1]["value"] == "front"


def test_build_stage2_short_pause_returns_early_and_short_sentence_warns():
    an = _an(); an["silences"] = [(1.0, 1.2), (3.0, 3.1), (3.3, 3.5)]
    r = VT.build_stage2(an, MOTION)
    g = [w for w in r["gaze_windows"] if w["target"] == "graph"]
    assert g and g[0]["end"] == pytest.approx(3.0 - 0.30, abs=1e-3)           # 쉼 0.1초 → 0.30초 전 복귀
    an2 = _an(); an2["silences"] = [(1.0, 1.5)]; an2["duration"] = 3.0
    r2 = VT.build_stage2(an2, MOTION)
    assert not [w for w in r2["gaze_windows"] if w["target"] == "script"] and any("원고" in w for w in r2["warnings"])


def test_schema_optional_keys(tmp_path):
    cfg = schema.default_config("t254_x")
    cfg["timeline"]["gaze_windows"] = [{"start": 1.0, "end": 2.0, "target": "graph", "reason": "x"}]
    cfg["timeline"]["blinks"] = [{"t": 2.0, "reason": "x"}]
    cfg["motion"]["gaze"] = {"graph": {"dx": -5.0}}
    schema.validate(cfg)
    cfg["timeline"]["gaze_windows"][0]["end"] = 0.5
    with pytest.raises(schema.ConfigError):
        schema.validate(cfg)
