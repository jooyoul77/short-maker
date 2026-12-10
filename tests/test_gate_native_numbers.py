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
