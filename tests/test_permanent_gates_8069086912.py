"""영구 코드 게이트 3종 단위 테스트 (정상 PASS / 누락·영문 슬레이트·클리핑 FAIL)."""
import shutil, subprocess, sys
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import locked_assets_gate as la
import broll_clean_gate as bg
import layout_safe_gate as lg


# ---- locked_assets
def _proj(tmp_path):
    (tmp_path / "cut03.mp4").write_bytes(b"cut3")
    (tmp_path / "script.txt").write_text("다카이치 총리가 국방비를 올린다", encoding="utf-8")
    la.lock(tmp_path, {"cut03": "cut03.mp4"})
    j = tmp_path / "locked_assets.json"
    import json
    d = json.loads(j.read_text(encoding="utf-8"))
    d["must_contain"] = [{"file": "script.txt", "text": "다카이치"}]
    j.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def test_locked_pass(tmp_path):
    assert la.check(_proj(tmp_path))["verdict"] == "PASS"


def test_locked_missing_fail(tmp_path):
    p = _proj(tmp_path); (p / "cut03.mp4").unlink()
    r = la.check(p)
    assert r["verdict"] == "FAIL" and r["missing"] == ["cut03"]


def test_locked_changed_fail(tmp_path):
    p = _proj(tmp_path); (p / "cut03.mp4").write_bytes(b"other")
    r = la.check(p)
    assert r["verdict"] == "FAIL" and r["changed"] == ["cut03"]


def test_locked_required_text_missing_fail(tmp_path):
    p = _proj(tmp_path); (p / "script.txt").write_text("총리가 국방비를 올린다", encoding="utf-8")
    r = la.check(p)
    assert r["verdict"] == "FAIL" and r["text_missing"]


def test_locked_no_json_fail(tmp_path):
    assert la.check(tmp_path)["verdict"] == "FAIL"


# ---- broll
def _frame(kind):
    f = np.full((bg.H, bg.W), 120, np.uint8)       # 평범한 밝은 장면
    if kind == "black":
        f[:] = 0
    elif kind == "title":
        f[:] = 5
        f[80:110, 15:95] = 235                      # 중앙 영문 타이틀 글자
    return f


def test_broll_frames():
    assert bg.classify_frame(_frame("ok")) == "ok"
    assert bg.classify_frame(_frame("black")) == "black"
    assert bg.classify_frame(_frame("title")) == "title_card"


def test_broll_clean_pass():
    r = bg.evaluate(["ok"] * 12, ["ok"] * 12)
    assert r["verdict"] == "PASS" and r["trim_head_s"] == 0


def test_broll_slate_fail_with_trim():
    r = bg.evaluate(["black"] * 4 + ["ok"] * 8, ["ok"] * 8 + ["title_card"] * 6)
    assert r["verdict"] == "FAIL"
    assert r["trim_head_s"] == 1.0 and r["trim_tail_s"] == 1.5


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg 없음")
def test_broll_real_clip(tmp_path):
    def mk(name, vf):
        out = tmp_path / name
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x78a0c8:s=270x480:d=5:r=10",
                        "-vf", vf, str(out)], check=True)
        return out
    good = mk("good.mp4", "null")
    bad = mk("bad.mp4", "drawbox=x=0:y=0:w=270:h=480:color=black:t=fill:enable='lt(t,1.5)'")
    assert bg.scan(good)["verdict"] == "PASS"
    r = bg.scan(bad)
    assert r["verdict"] == "FAIL" and r["trim_head_s"] >= 1.0


# ---- layout
def _el(**k):
    d = dict(id="sub", kind="subtitle", x=120, y=1380, w=840, h=90)
    d.update(k); return d


def test_layout_pass():
    assert lg.check([_el(text="다카이치 국방비 증액", font_px=60)])["verdict"] == "PASS"


def test_layout_bottom_unsafe_fail():
    r = lg.check([_el(y=1700)])
    assert r["verdict"] == "FAIL" and any(i["rule"] == "unsafe_bottom" for i in r["issues"])


def test_layout_top_unsafe_fail():
    r = lg.check([_el(y=40)])
    assert any(i["rule"] == "unsafe_top" for i in r["issues"])


def test_layout_canvas_clip_fail():
    r = lg.check([_el(x=500, w=700)])
    assert any(i["rule"] == "clip_canvas" for i in r["issues"])


def test_layout_text_clip_fail():
    r = lg.check([_el(text="일본 국방비 사상 최대 증액 다카이치 정부 발표", font_px=60)])
    assert any(i["rule"] == "clip_text" for i in r["issues"])
