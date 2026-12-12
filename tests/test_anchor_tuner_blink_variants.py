import numpy as np
from studio.anchor_tuner import eyelid_curve as EC, motion as M, voice_timeline as VT, variants

SIL = [(1.73, 2.20), (4.108, 4.799), (7.36, 8.05)]


def test_blink_a3_shape():
    fps = 25
    a = [EC.blink_a3(i / fps, 0.0) for i in range(0, 12)]
    assert a[0] == 0 and max(a) == 1.0 and EC.blink_a3(0.36, 0.0) == 0.0
    k = int(np.argmax(a)); assert k <= 3                       # 닫힘은 2~3프레임 안에
    assert sum(1 for v in a if v > 0) <= 9                    # 전체 0.36초 안
    assert EC.blink_a3(0.08, 0) == 1.0 and EC.blink_a3(0.24, 0) > 0.3   # 0.08초에 다 감기고, 열림은 0.24초에도 아직 열리는 중 = 비대칭


def test_depth_and_multi():
    assert abs(max(EC.blink_a3(i / 100, 0, depth=0.8) for i in range(40)) - 0.8) < 1e-9
    assert EC.multi_a3(0.1, [0.0, 0.05], depth=0.8) >= EC.blink_a3(0.1, 0.0, depth=0.8)
    assert EC.multi_a3(0.1, []) == 0.0
    assert EC.blink_a(0.3, 0.0) > 0 and EC.multi_a(0.3, [0.0]) > 0   # 역호환


def test_plan3_pause_only():
    p = EC.pick_blink_plan3(SIL)
    assert [round(t, 2) for t, _ in p] == [4.21, 7.46]
    assert p[0][1] == "쉼 4.108~4.799 시작+0.10"
    for t, _ in p:
        assert any(s - 0.05 <= t and t + 0.36 <= e + 0.05 for s, e in SIL)
    assert EC.pick_blink_plan3([(2.0, 2.4)]) == []                     # 0.46 미만 제외
    assert [t for t, _ in EC.pick_blink_plan3([(2.0, 2.46), (9.0, 9.7)])] == [2.1]   # 간격 5초 초과 → 쉼 아닌 곳 보충 없음, 1회만


def test_plan3_irregular_gaps():
    sil = [(1.0, 1.8), (4.0, 4.8), (7.4, 8.2), (11.0, 11.8)]
    p = EC.pick_blink_plan3(sil, dur=13.0, hi=12.5)
    ts = [t for t, _ in p]; g = [b - a for a, b in zip(ts, ts[1:])]
    assert all(3.0 - 1e-6 <= x <= 5.0 for x in g)
    assert all(abs(x - y) >= 0.3 for x, y in zip(g, g[1:]))


def test_build_stage3():
    an = {"duration": 11.05, "silences": [(1.73, 2.20), (4.108, 4.799), (7.36, 8.05)], "win_t": [i * 0.1 for i in range(110)], "win_rms": [0.0] * 110}
    r = VT.build_stage3(an, {})
    assert len(r["blinks"]) == 2 and [w["target"] for w in r["gaze_windows"]] == ["graph"]
    w = r["gaze_windows"][0]; b0 = r["blinks"][0]["t"]
    assert w["end"] + VT.RAMP <= b0 + 1e-6                                # 시선 해제가 깜빡임과 겹치지 않음
    assert any("2회" in x for x in r["warnings"]) and all(v["below_-35dB"] and v["inside_silence_pm0.1"] for v in r["verify"])
    assert set(r["variants"]) == {"A", "B", "C"}


class _Eye:
    def __init__(s):
        s.iris = np.array([60.0, 40.0]); s.irs = 10.0; s.x0 = 20
        s.top = np.full(80, 28.0, np.float32); s.bot = np.full(80, 54.0, np.float32)


def test_iris_shift_moves_full_amount():
    Y, X = np.mgrid[0:80, 0:120]
    img = np.full((80, 120, 3), 235, np.uint8)
    img[((X - 60) ** 2 + (Y - 40) ** 2) <= 100] = 40
    out = img.copy(); M.iris_shift(_Eye(), out, img, -2.0)
    def cx(a):
        m = a[..., 0] < 120; return X[m].mean()
    assert abs((cx(out) - cx(img)) - (-2.0)) < 0.3
    assert (out[..., 0] < 120).sum() >= (img[..., 0] < 120).sum() * 0.95     # 홍채 크기 유지(눈 크기 변경 없음)


def test_apply_variant():
    cfg = {"motion": {"nod_strength": 0.3, "tilt_strength": 0.15}, "mouth": {"variants": VT.VARIANTS}, "timeline": {"blinks": [{"t": 4.2}], "gaze_windows": [{"start": 1, "end": 2, "target": "graph"}]}}
    a, b, c = (variants.apply_variant(cfg, v) for v in "ABC")
    assert a["timeline"]["blinks"] == [] and a["mouth"]["blink_curve"] is False and a["timeline"]["gaze_windows"] == []
    assert b["mouth"]["blink_depth"] == 0.8 and b["timeline"]["gaze_windows"] == [] and c["timeline"]["gaze_windows"]
    assert all(x["motion"]["nod_strength"] == 0 and x["motion"]["tilt_strength"] == 0 for x in (a, b, c))
    assert EC.eye_frame_ids(4.208, 0.8)["peak"] - EC.eye_frame_ids(4.208, 0.8)["open"] >= 1
