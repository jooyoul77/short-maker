"""#256 위꺼풀 전용 워프 — GPU·MuseTalk·네트워크 없이."""
import numpy as np
from studio.anchor_tuner import eyelid_curve as EC, schema

W, H = 200, 260


def make_P():
    P = np.zeros((478, 2), np.float64)
    for k, x0 in (("R", 60.0), ("L", 140.0)):
        up, lo = EC.E[k]
        for i, ix in enumerate(up):
            P[ix] = (x0 + 5 * i, 120 - 12 * np.sin(np.pi * i / 8))
        for i, ix in enumerate(lo):
            xx = x0 + 40 - 5 * i if k == "R" else x0 + 5 * i
            yy = 120 + 8 * np.sin(np.pi * i / 8)
            P[ix] = (xx, yy)
    return P


def make_img(P, rng=np.random.default_rng(3)):
    g = np.tile(np.linspace(80, 200, H)[:, None, None], (1, W, 3)) + rng.normal(0, 6, (H, W, 3))
    return np.clip(g, 0, 255).astype(np.uint8)


def lower_band_diff(a, b, P, k, a_val):
    G = EC.upper_geom(P, k, a_val); worst = 0
    for j, x in enumerate(G["xs"]):
        y0 = int(np.ceil(G["YL"][j] + 2)); y1 = min(y0 + 30, H)
        worst = max(worst, int(np.abs(a[y0:y1, x].astype(int) - b[y0:y1, x].astype(int)).max()))
    return worst


def test_lower_lid_bit_identical():
    P = make_P(); img = make_img(P)
    for a in (0.5, 0.8, 1.0):
        for f in (EC.blink_upper(img, P, a), EC.frame_for_upper(img, P, a)):
            assert not np.array_equal(f, img)
            for k in "RL":
                assert lower_band_diff(f, img, P, k, a) == 0


def test_boundary_displacement_and_touch():
    P = make_P()
    for a in (0.5, 0.8, 1.0):
        for k in "RL":
            G = EC.upper_geom(P, k, a)
            assert np.all(G["d"] <= G["H0"] + 1e-9) and np.allclose(G["d"], np.minimum(a * G["HS"], G["H0"]))
    for k in "RL":
        G = EC.upper_geom(P, k, 1.0); m = G["H0"] > 0
        assert np.abs(G["YU"] + G["d"] - G["YL"])[m].max() <= 0.5


def test_image_boundary_matches_theory():
    # 눈 속은 어둡게(40), 나머지는 피부(200): 새 경계 아래 남은 어두운 면적 = H0 - d
    P = make_P(); img = np.full((H, W, 3), 200, np.float32)
    Y = np.arange(H)[:, None]
    for k in "RL":
        G = EC.upper_geom(P, k, 0.5)
        for j, x in enumerate(G["xs"]):
            if G["H0"][j] > 0:
                cov = np.clip(G["YL"][j] - Y[:, 0] + 0.5, 0, 1) * np.clip(Y[:, 0] - G["YU"][j] + 0.5, 0, 1)   # 안티앨리어싱: 면적이 정확
                img[:, x, :] = (200 - 160 * cov)[:, None]
    img8 = np.clip(img + 0.5, 0, 255).astype(np.uint8)
    for a in (0.5, 1.0):
        out = EC.blink_upper(img8, P, a); G = EC.upper_geom(P, "R", a); err = []
        for j, x in enumerate(G["xs"]):
            if G["H0"][j] < 4:
                continue
            n0 = np.clip((200 - img8[:, x, 0].astype(float)) / 160, 0, 1).sum(); n1 = np.clip((200 - out[:, x, 0].astype(float)) / 160, 0, 1).sum()
            err.append(abs((n0 - n1) - G["d"][j]))
        # 위꺼풀 가장자리(안티앨리어싱 1줄)가 같이 내려오므로 면적 추정에 최대 ~0.5px 편향 → 평균 0.7·최대 1.0
        assert np.mean(err) <= 0.7 and max(err) <= 1.0


def test_legacy_unchanged():
    P = make_P(); img = make_img(P)
    assert EC.frame_for(img, P, 0) is img and EC.frame_for_upper(img, P, 0) is img
    assert EC.blink_a3(0.08, 0) == 1.0 and EC.blink_a3(0.24, 0) > 0.3 and EC.LOW_K == 0.5
    leg = EC.frame_for(img, P, 0.8)
    assert any(lower_band_diff(leg, img, P, k, 0.8) > 0 for k in "RL")   # 기존 경로는 아래꺼풀도 움직인다(그대로)
    assert EC.eye_frame_ids(4.208, 1.0) == {"i0": 105, "open": 104, "peak": 108, "reopen": 111}


def test_stage4_config():
    c = schema.load_config(schema.CONFIG_DIR / "anchor_tuning_stage4_v1.json")
    assert c["mouth"]["variants"]["A"]["depth"] == 0.8 and c["mouth"]["variants"]["B"]["depth"] == 1.0
    assert c["mouth"]["eyelid_mode"] == "upper" and c["timeline"]["gaze_windows"] == []
    assert [b["t"] for b in c["timeline"]["blinks"]] == [4.208, 7.462]
    assert c["motion"]["nod_strength"] == 0 and c["motion"]["tilt_strength"] == 0
