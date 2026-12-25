# -*- coding: utf-8 -*-
"""#285 한글 수사·월 게이트: 한글 수사·월·약단위를 아라비아 값으로 복원 (네트워크·GPU 불필요)."""
import pytest

from ai_gateway.quality_gate import audit_cuts, native_items, number_items, number_spans, number_values
from ai_gateway.tts_numbers import to_spoken
from studio.pipeline.number_ko import normalize_tts_text, spell_numbers


def _val(text: str) -> float:
    vals = number_values(text, 0) + [v for v, _ in native_items(text)]
    assert len(vals) == 1, (text, vals)
    return vals[0]


@pytest.mark.parametrize("text,want", [
    ("82표", 82), ("344표", 344), ("팔십이표", 82), ("삼백사십사표", 344), ("일천이백삼십사", 1234),
    ("육월", 6), ("시월", 10), ("유월", 6), ("정월", 1), ("6월", 6), ("10월", 10),
    ("여든다섯", 85), ("여든둘", 82), ("여든다섯표", 85), ("여든둘 건", 82), ("스물한 개", 21),
    ("사천이백삼십사만 원", 42340000), ("64만 9천 대", 649000), ("이십일 점 육 퍼센트", 21.6),
    ("-21.6%", 21.6), ("1234명", 1234),
])
def test_values(text, want):
    assert _val(text) == want


@pytest.mark.parametrize("text", ["사표", "사건", "사회", "삼성", "일본", "만세", "일반형은",
                                  "이 사업은 일본 삼성", "보고서에 따르면"])
def test_no_false_positive(text):
    assert number_items(text, 0) == [] and native_items(text) == []


def test_spans():
    assert number_spans("표는 82표 차이") == ["82표"]
    assert number_spans("찬성은 344표") == ["344표"]
    assert len(number_spans(normalize_tts_text("정가 36,900원이 지금 23,800원이에요."))) == 2


def _audit(script: str, heard: str, sub: str | None = None) -> list[str]:
    words = [{"word": w} for w in heard.split()]
    subs = [{"start": 0.0, "end": 3.0, "text": sub or heard}]
    return [r["type"] for e in audit_cuts(script, words, subs) for r in e["reasons"]]


@pytest.mark.parametrize("script,heard", [
    ("표는 팔십이표 차이로 갈렸습니다.", "표는 82표 차이로 갈렸습니다."),
    ("찬성은 삼백사십사표였습니다.", "찬성은 344표였습니다."),
    ("지난 십월 소비자물가는 육 점 사 퍼센트 올랐습니다.", "지난 시월 소비자물가는 육 점 사 퍼센트 올랐습니다."),
    ("여든다섯표 차이였습니다.", "85표 차이였습니다."),
    ("여든둘 개가 남았습니다.", "82개가 남았습니다."),
])
def test_gate_passes(script, heard):
    assert _audit(script, heard) == []


@pytest.mark.parametrize("script,heard", [
    ("찬성은 삼백사십사표였습니다.", "찬성은 3440표였습니다."),
    ("참가자는 열아홉 명입니다.", "참가자는 16명입니다."),
])
def test_gate_still_fails(script, heard):
    assert "number_misread" in _audit(script, heard)


@pytest.mark.parametrize("src,want", [("10월 물가", "시월 물가"), ("6월 수출", "유월 수출")])
def test_month_normalizers_agree(src, want):
    assert normalize_tts_text(src) == spell_numbers(src) == to_spoken(src) == want


def test_other_months_unchanged():
    assert normalize_tts_text("3월 물가") == "3월 물가"


def test_day_il_not_read_as_one_8053311195():
    """'이십삼일'(23일)이 21, '십이일'이 11, '이십칠일 삼쩜구칠'이 23.97 로 읽히던 오류."""
    from ai_gateway import quality_gate as q
    assert q.number_values("십이월 이십삼일 미 재무부 발표 기준입니다.") == [12.0, 23.0]
    assert q.number_values("이십칠일 삼쩜 구 칠 퍼센트로 바닥을 찍고") == [27.0, 3.97]
    assert q.number_values("십이월 십이일 마감") == [12.0, 12.0]
    assert q.number_values("이십일 개") == [21.0]            # 21(이십일)은 그대로
    assert q.number_values("삼쩜 이일 퍼센트") == [3.21]       # 소수 자릿수 '일'은 숫자
