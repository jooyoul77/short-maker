# -*- coding: utf-8 -*-
"""고유어 수사(열여덟·아홉 명)를 STT 아라비아 표기와 같은 값으로 인정하는지 (#159 후속)."""
from ai_gateway.quality_gate import audit_cuts


def _audit(script: str, heard: str) -> list[dict]:
    return audit_cuts(script, [{"word": w} for w in heard.split()], subtitles=None)


def _types(errors: list[dict]) -> list[str]:
    return [r["type"] for e in errors for r in e["reasons"]]


def test_native_count_matches_arabic():
    assert _audit("위원 열여덟 명 중 열일곱 명이 인상을 봤습니다.", "위원 18명 중 17명이 인상을 봤습니다.") == []


def test_wrong_value_still_fails():
    errors = _audit("참가자는 열아홉 명입니다.", "참가자는 16명입니다.")
    assert _types(errors).count("number_misread") == 1


def test_single_digit_natives():
    assert _audit("아홉 명은 두 차례, 여덟 명은 세 차례 인상을 봤습니다.",
                  "9명은 2차례, 8명은 3차례 인상을 봤습니다.") == []


def test_twelve():
    assert _audit("표결은 열두 명 전원 찬성이었습니다.", "표결은 12명 전원 찬성이었습니다.") == []


# ---------------------------------------------------------------- 시각 읽기 (#195)
def test_clock_hour_matches_arabic():
    assert _audit("그리고 내일 오후 두 시, 미국 셧다운 예산 시한입니다.",
                  "그리고 내일 오후 2시 미국 셧다운 예산 시한입니다") == []
    assert _audit("오전 열한 시에 발표합니다.", "오전 11시에 발표합니다.") == []
    assert _audit("열두 시 정각입니다.", "12시 정각입니다.") == []


def test_clock_hour_wrong_value_still_fails():
    errors = _audit("내일 오후 두 시 시한입니다.", "내일 오후 3시 시한입니다")
    assert _types(errors).count("number_misread") == 1


def test_non_clock_si_is_not_an_hour():
    assert _audit("작업에 2시간 걸립니다.", "작업에 2시간 걸립니다") == []
    assert _audit("작업에 두 시간 걸립니다.", "작업에 2 시간 걸립니다") == []
