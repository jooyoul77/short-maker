import subprocess
import sys

from studio.tools import video_cut_blink_analyzer as v


def _pts(open_gap):
    return [[0, 0], [3, -open_gap / 2], [7, -open_gap / 2], [10, 0], [7, open_gap / 2], [3, open_gap / 2]]


def test_eye_ratio_and_depth():
    idx = [0, 1, 2, 3, 4, 5]
    assert abs(v.eye_ratio(_pts(3.0), idx) - 0.3) < 1e-6
    assert abs(v.eye_ratio(_pts(0.0), idx)) < 1e-6
    r = v.detect_blinks([0.3, 0.05, 0.05, 0.3], [0, .05, .1, .15], 0.1)
    assert abs(r["blinks"][0]["depth"] - 0.5) < 1e-6


def test_detect_blinks_synthetic():
    fps = 20.0
    ear = [0.30] * 120
    for s in (10, 40):
        for k in range(4):
            ear[s + k] = 0.06
    ear[25] = 0.05
    for k in range(60, 84):
        ear[k] = 0.05
    r = v.detect_blinks(ear, [i / fps for i in range(120)], 0.1)
    assert len(r["blinks"]) == 2 and len(r["long_closures"]) == 1
    assert abs(r["blinks"][0]["dur_ms"] - 4 / fps * 1000) <= 1


def test_classify():
    cuts = [{"start": 0, "end": 5}, {"start": 5, "end": 10}]
    sil = [(7.0, 7.5)]
    assert v.label_of(v.classify(4.5, cuts, sil)) == "pre_cut"
    assert v.classify(7.2, cuts, sil) == ["rest"]
    assert v.classify(9.0, cuts, sil) == ["speech"]
    assert "post_cut" in v.classify(5.2, cuts, sil)


def test_cuts_from_boundaries():
    c = v.cuts_from_boundaries([5.0, 12.5], 20.0)
    assert [(x["start"], x["end"]) for x in c] == [(0.0, 5.0), (5.0, 12.5), (12.5, 20.0)]
    assert len(v.cuts_from_boundaries([5.0, 5.1], 20.0)) == 2


def test_summarize_zero_ratio():
    cuts = [{"start": 0, "end": 2, "dur": 2}, {"start": 2, "end": 4, "dur": 2},
            {"start": 4, "end": 9, "dur": 5}, {"start": 9, "end": 12, "dur": 3}]
    bl = [{"trough_s": 1.0, "dur_ms": 150, "tags": ["speech"]}]
    s = v.summarize(cuts, bl, [], [1, 1, 1, 1], [], {}, {"duration": 12})
    assert s["zero_blink_cut_ratio"] == 0.75
    assert abs(s["zero_blink_cut_ratio_under3s"] - 0.5) < 1e-6
    assert s["zero_blink_cut_ratio_3s_plus"] == 1.0


def test_lazy_import_and_help():
    out = subprocess.run([sys.executable, "-c",
                          "import sys; import studio.tools.video_cut_blink_analyzer; "
                          "print([m for m in ('mediapipe','scenedetect','yt_dlp') if m in sys.modules])"],
                         capture_output=True, text=True).stdout
    assert out.strip() == "[]"
    h = v.build_parser().format_help()
    for k in ("run", "cuts", "blink", "selftest"):
        assert k in h


def test_thr_clamp():
    assert abs(v.thr_from(0.2, 0.10) - 0.055) < 1e-9
    assert v.thr_from(0.5, 0.40) == 0.14
    assert v.thr_from(0.1, 0.02) == 0.05
