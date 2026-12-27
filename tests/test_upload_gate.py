"""Phase 95 (#103): 업로드 전 4프레임 + Whisper STT 게이트. 네트워크·GPU 불필요(STT 는 주입)."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ai_gateway import quality_gate as qg  # noqa: E402
from studio.pipeline.number_ko import normalize_tts_text, respace_tts_text  # noqa: E402

SCRIPT = "정가 36,900원이 지금 23,800원이에요."


def test_respace():
    assert respace_tts_text("이만 삼천팔백 원") == "이만 삼천 팔백 원"
    assert respace_tts_text("지금 23,800원이에요") == "지금 이만 삼천 팔백 원이에요"


def test_number_spans():
    sp = qg.number_spans(normalize_tts_text(SCRIPT))
    assert len(sp) == 2


def test_stt_pass_and_fail():
    exp = normalize_tts_text(SCRIPT)
    assert qg.audio_stt_audit("x", SCRIPT, transcribe=lambda v: exp)["ok"]
    r = qg.audio_stt_audit("x", SCRIPT, transcribe=lambda v: exp.replace("이만", "음만").replace("삼만", "상만"),
                          cohere_rescue=False)
    assert not r["ok"] and r["missing_numbers"]


def _mk(tmp, vf, size="1080x1920"):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg 없음")
    p = tmp / "t.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"{vf}{':' if '=' in vf else '='}s={size}:d=3:r=10",
                    "-pix_fmt", "yuv420p", str(p)], check=True)
    return p


def test_frame_audit_black_fails(tmp_path):
    p = _mk(tmp_path, "color=c=black")
    r = qg.frame_audit(p, tmp_path / "f")
    assert not r["ok"] and any("검은" in x for x in r["problems"])


def test_frame_audit_pass_and_resolution(tmp_path):
    p = _mk(tmp_path, "testsrc2")
    assert qg.frame_audit(p, tmp_path / "f")["ok"]
    q = _mk(tmp_path / ".", "testsrc2", "640x360")
    assert not qg.frame_audit(q, tmp_path / "f2")["ok"]


def test_gate_rerenders_once(tmp_path, monkeypatch):
    # 이 테스트는 STT 재합성 로직만 본다. 무음 testsrc2 는 오디오·떨림 게이트(후속 추가)에 걸리므로 격리.
    monkeypatch.setattr(qg, "audio_defect_gate", lambda v: {"ok": True, "issues": []})
    monkeypatch.setattr("ai_gateway.jitter_check.check_jitter", lambda v: ([], {}))
    p = _mk(tmp_path, "testsrc2")
    exp = normalize_tts_text(SCRIPT)
    calls = []
    state = {"bad": True}

    def rerender(t, fixes):
        calls.append(t)
        state["bad"] = False

    def tr(v):
        return exp.replace("이만", "음만") if state["bad"] else exp

    g = qg.run_upload_gate(p, SCRIPT, rerender, tr, out_dir=tmp_path / "f")
    assert g["ok"] and g["rerendered"] and len(calls) == 1
    # 재렌더 후에도 틀리면 qc_failed
    g2 = qg.run_upload_gate(p, SCRIPT, lambda t, f: None, lambda v: "전혀 다른 말", out_dir=tmp_path / "f",
                             cohere_rescue=False)
    assert g2["status"] == "qc_failed"


def test_number_values_korean_vs_arabic():
    """#109: 한글 수읽기와 STT 아라비아 표기는 같은 값이면 일치."""
    assert qg.number_values("사천이백삼십사만 원") == qg.number_values("4,234만 원") == [42340000.0]
    assert qg.number_values("육십사만 구천 대") == qg.number_values("64만 9천 대") == [649000.0]
    assert qg.number_values("이십일 점 육 퍼센트") == qg.number_values("-21.6%") == [21.6]
    assert qg.number_values("이 사업은 일본 삼성") == []


def test_stt_value_gate_accepts_arabic_and_catches_wrong_value():
    script = "하이브리드 풀옵션은 4,234만 원, 시작가는 336만 원 올랐습니다."
    ok = qg.audio_stt_audit("x", script, transcribe=lambda v: "하이브리드 풀옵션은 4,234만 원, 시작가는 336만 원 올랐습니다.")
    assert ok["ok"] and ok["number_miss_rate"] == 0
    bad = qg.audio_stt_audit("x", script, transcribe=lambda v: "하이브리드 풀옵션은 423만 원, 시작가는 33만 원 올랐습니다.")
    assert bad["number_miss_rate"] > qg.NUM_MISS_MAX and not bad["ok"]


# ---- 2026-12-18 short_22: 흰 배경 상품 프레임을 '자막 잘림'으로 오탐하던 문제 ----
def _bg_frame(w=1080, h=1920):
    """흰 배경 + 어두운 제품(상품 사진 프레임). 자막은 가장자리에 없다."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((int(w * .17), int(h * .2), int(w * .57), int(h * .61)), radius=80, fill=(45, 45, 48))
    d.line((int(w * .65), int(h * .22), int(w * .65), int(h * .6)), fill=(40, 40, 40), width=14)
    return im


def _caption_bars(im, x0, x1, ys, outline=6):
    """자막 글자 대신 '검은 외곽선을 두른 흰 막대'를 그린다(폰트 없이 같은 픽셀 구조)."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    for y in ys:
        d.rectangle((x0 - outline, y - outline, x1 + outline, y + 26 + outline), fill=(0, 0, 0))
        d.rectangle((x0, y, x1, y + 26), fill=(255, 255, 255))
    return im


def test_frame_check_white_background_is_not_clipped_subtitle():
    im = _bg_frame()
    assert qg._frame_checks(im, "portrait") == []
    # 가운데 자막도 그대로 통과
    assert qg._frame_checks(_caption_bars(_bg_frame(), 300, 700, range(1150, 1500, 50)), "portrait") == []


def test_frame_check_clipped_subtitle_still_detected():
    right = _caption_bars(_bg_frame(), 960, 1120, range(1150, 1500, 50))      # 오른쪽 밖으로 넘침
    left = _caption_bars(_bg_frame(), -40, 140, range(1150, 1500, 50))       # 왼쪽 밖으로 넘침
    for im in (right, left):
        assert any("자막" in p for p in qg._frame_checks(im, "portrait"))


def test_frame_check_edge_photo_badge_without_stroke_is_not_clipped_subtitle():
    """short_27: 가장자리에 걸린 흰 배경+회색 제품+은색 배지(검은 외곽선 없음)는 자막 잘림이 아니다."""
    from PIL import ImageDraw
    im = _bg_frame()
    d = ImageDraw.Draw(im)
    d.rectangle((0, 1100, 14, 1250), fill=(110, 110, 115))    # 회색 담요가 왼쪽 가장자리에 걸림
    d.rectangle((1066, 1300, 1080, 1500), fill=(200, 200, 205))
    assert qg._frame_checks(im, "portrait") == []
