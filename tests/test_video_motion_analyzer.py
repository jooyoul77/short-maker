import math
import subprocess
import sys

from studio.tools import video_motion_analyzer as v


def _pts(open_gap):
    # idx [33,160,158,133,153,144] → p0,p1,p2,p3,p4,p5 ; 너비 10 고정
    pts = {33: (0, 0), 133: (10, 0), 160: (3, 0), 144: (3, open_gap), 158: (7, 0), 153: (7, open_gap)}
    return pts


def test_eye_ratio():
    assert abs(v.eye_ratio(_pts(3.0), v.R_EYE) - 0.3) < 1e-6
    assert abs(v.eye_ratio(_pts(0.5), v.R_EYE) - 0.05) < 1e-6


def test_detect_blinks():
    ear = [0.30] * 10 + [0.05] * 4 + [0.30] * 10 + [0.05] + [0.30] * 10 + [0.05] * 24 + [0.30] * 5
    t = [i * 0.05 for i in range(len(ear))]
    r = v.detect_blinks(ear, t, 0.15)
    assert len(r["blinks"]) == 1  # 4프레임 딥 1개(1프레임 딥 무시)
    assert len(r["long_closures"]) == 1
    assert abs(r["blinks"][0]["dur_ms"] - 200.0) <= 1
    ear2 = [0.30] * 10 + [0.05] * 4 + [0.30] * 6 + [0.05] * 4 + [0.30] * 6
    t2 = [i * 0.05 for i in range(len(ear2))]
    assert len(v.detect_blinks(ear2, t2, 0.15)["blinks"]) == 2


def test_detect_blinks_blend():
    b = [0.1] * 5 + [0.8, 0.9, 0.7] + [0.1] * 5 + [0.5, 0.5, 0.5] + [0.1] * 3
    t = [i * 0.05 for i in range(len(b))]
    r = v.detect_blinks_blend(b, t, 0.55)
    assert len(r["blinks"]) == 1 and r["blinks"][0]["depth"] == 0.9


def test_combine_blinks():
    e = lambda tr: {"start_s": tr - 0.05, "trough_s": tr, "end_s": tr + 0.1, "dur_ms": 150.0, "depth": 0.5}  # noqa: E731
    out, info = v.combine_blinks([e(10.0), e(20.0), e(30.0), e(30.08)], [e(20.05), e(40.0)])
    srcs = [o["src"] for o in out]
    assert srcs == ["ear", "both", "ear", "blend"]
    assert len(out) == 4 and info["n_both"] == 1 and info["agree_ratio"] == 0.25


def test_classify():
    cuts = [{"start": 0, "end": 5}, {"start": 5, "end": 10}, {"start": 10, "end": 15}]
    sil = [(4.0, 4.8)]
    tg = v.classify(4.5, cuts, sil)
    assert "pre_cut" in tg and "rest" in tg and v.label_of(tg) == "pre_cut"
    assert v.label_of(v.classify(5.2, cuts, sil)) == "post_cut"
    assert v.classify(7.0, cuts, sil) == ["speech"]
    assert v.label_of(v.classify(3.0, cuts, [(2.5, 3.5)])) == "rest"


def test_euler():
    ident = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    assert all(abs(x) < 1e-6 for x in v.euler_from_matrix(ident))
    rz = [0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    assert abs(v.euler_from_matrix(rz)[0] - 90) < 0.5


def test_cuts_from_boundaries():
    c = v.cuts_from_boundaries([5, 12.5], 20)
    assert len(c) == 3 and abs(sum(x["dur"] for x in c) - 20) < 1e-9
    assert len(v.cuts_from_boundaries([5, 5.1, 19.9], 20, min_len=0.3)) == 2


def test_motion_events():
    n = 400
    t = [i * 0.05 for i in range(n)]
    pitch = [0.0] * n
    for s in (50, 150, 250):
        for k, d in enumerate((0, -2.5, -5, -5, -2.5, 0)):
            pitch[s + k] = d
    jaw = [0.05] * n
    for s in (20, 100, 180, 300):
        jaw[s] = jaw[s + 1] = 0.4
    m = v.motion_events([0.0] * n, pitch, [0.0] * n, jaw, [None] * n, t)
    assert len(m["nods"]) == 3 and m["mouth_cycles"] == 4 and m["mouth_opens"] == 4


def test_summarize():
    cuts = [{"start": 0, "end": 2, "dur": 2}, {"start": 2, "end": 4, "dur": 2},
            {"start": 4, "end": 8, "dur": 4}, {"start": 8, "end": 12, "dur": 4}]
    s = v.summarize(cuts, [{"trough_s": 1.0, "dur_ms": 150, "tags": ["speech"]}], [], [1, 1, 1, 1], [], {}, {"duration": 12})
    assert s["zero_blink_cut_ratio"] == 0.75
    assert s["zero_blink_cut_ratio_under3s"] == 0.5 and s["zero_blink_cut_ratio_3s_plus"] == 1.0


def test_lazy_import_and_thr():
    out = subprocess.run([sys.executable, "-c", "import sys; import studio.tools.video_motion_analyzer; "
                          "print([m for m in ('mediapipe','scenedetect','yt_dlp','cv2') if m in sys.modules])"],
                         capture_output=True, text=True).stdout
    assert out.strip() == "[]"
    assert abs(v.thr_from(0.2, 0.10) - 0.055) < 1e-9
    assert v.thr_from(0.5, 0.40) == 0.14 and v.thr_from(0.1, 0.02) == 0.05
