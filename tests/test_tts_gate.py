"""TTS 대본·음성 검수 계약(주열님 id 44): 소수점 끝 0 읽기와 문장 끝 잘림을 테스트·QA 에서 잡는다. 구현 ai_gateway/tts_gate.py 는 free_chain."""
import numpy as np
import pytest

g = pytest.importorskip("ai_gateway.tts_gate")


def _codes(lines):
    return sorted({i["code"] for i in g.lint_tts_text(lines)})


def test_trailing_zero_in_decimal_is_flagged():
    assert _codes(["코스피가 오천 백칠십칠 점 팔공으로 마감했습니다"]) == ["trailing_zero"]
    assert _codes(["오천 백칠십칠 점 팔영으로 마감했습니다"]) == ["trailing_zero"]
    assert _codes(["일 점 일공 퍼센트"]) == ["trailing_zero"]


def test_zero_inside_decimal_and_dropped_zero_are_ok():
    assert _codes(["삼 점 영오 퍼센트 올랐습니다"]) == []              # 3.05, 끝이 0 이 아님
    assert _codes(["오천 백칠십칠 점 팔로 마감했습니다"]) == []          # 5177.80 → 끝 0 을 뺀 읽기


def test_decimal_point_must_be_spaced():
    assert _codes(["오천백칠십칠점팔로 마감했습니다"]) == ["unspaced_decimal"]
    assert _codes(["일점일육 퍼센트 내렸습니다"]) == ["unspaced_decimal"]
    assert _codes(["오천 백칠십칠 점 팔로 마감했습니다"]) == []


def test_issue_reports_line_number_and_snippet():
    out = g.lint_tts_text(["정상 문장입니다", "코스피 점 팔공 마감"])
    assert out and out[0]["line"] == 2 and "팔공" in out[0]["snippet"]


def test_ending_clipped_from_stt_tail():
    script = "코스피는 일 점 일육 퍼센트 내렸습니다."
    assert g.ending_clipped(script, "코스피는 1.16% 내렸습니") is True           # '니다' 가 잘림
    assert g.ending_clipped(script, "코스피는 1.16% 내렸") is True
    assert g.ending_clipped(script, "코스피는 1.16% 내렸습니다") is False
    assert g.ending_clipped(script, "") is True                                  # 인식 결과 없음도 실패로 본다


def _tone(n, amp=0.3):
    return amp * np.sin(2 * np.pi * 220 * np.arange(n) / 16000)


def test_tail_abrupt_detects_cut_off_audio():
    sr = 16000
    cut = _tone(sr * 2)                                         # 소리가 켜진 채로 끝남
    fade = _tone(sr * 2) * np.linspace(1, 0, sr * 2) ** 3        # 서서히 줄어 끝남
    tail_silence = np.concatenate([_tone(sr * 2), np.zeros(sr // 4)])
    assert g.tail_abrupt(cut, sr) is True
    assert g.tail_abrupt(fade, sr) is False
    assert g.tail_abrupt(tail_silence, sr) is False


def test_check_paragraph_combines_all_findings():
    r = g.check_paragraph("코스피는 오천 백칠십칠 점 팔공으로 마감했습니다.", stt="코스피는 5177.8로 마감했습", samples=_tone(16000), sr=16000)
    assert r["ok"] is False and set(r["problems"]) == {"trailing_zero", "ending_clipped", "tail_abrupt"}
    ok = g.check_paragraph("코스피는 오천 백칠십칠 점 팔로 마감했습니다.", stt="코스피는 5177.8로 마감했습니다",
                           samples=_tone(16000) * np.linspace(1, 0, 16000) ** 3, sr=16000)
    assert ok == {"ok": True, "problems": []}
