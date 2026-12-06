"""TTS 대본의 가격·수량 숫자 → 한글 읽기 + 단위 띄어쓰기 (작업 지시서 #87).

Qwen3-TTS 는 `23,800원` 을 `이만삼천팔백원` 으로 붙여 읽으면서 `이만` 이 `음만` 처럼 뭉개진다.
  normalize_tts_text("정가 36,900원이 지금 23,800원이에요.") -> "정가 삼만 육천구백 원이 지금 이만 삼천팔백 원이에요."
  normalize_tts_text("3.5리터")  -> "삼 점 오 리터"      (1000 미만 정수·"1개" 는 그대로)
"""
from __future__ import annotations

import re

from ai_gateway.tts_numbers import _D, int_to_ko

UNITS = ("밀리리터", "리터", "ml", "mL", "kg", "cm", "mm", "개월", "원", "개", "병", "명", "초", "분", "시간", "번", "장", "대", "도")
_UNIT = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
_NUM = re.compile(rf"(?<![\d.,])(\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.(\d+))?(?:\s*({_UNIT}))?")
_BIG = "만억조경"


def _spaced_int(n: int) -> str:
    s = int_to_ko(n)
    return re.sub(rf"([{_BIG}])(?=[^{_BIG}\s])", r"\1 ", s)    # 만·억·조 뒤에 이어지는 수는 띄운다


def normalize_tts_text(text: str) -> str:
    def rep(m: re.Match) -> str:
        ip, frac, unit = m.group(1), m.group(2), m.group(3)
        n = int(ip.replace(",", ""))
        if not frac and n < 1000:
            return m.group(0)                     # 짧은 수("1개", "2번")는 건드리지 않음
        s = _spaced_int(n)
        if frac:
            s += " 점 " + " ".join(_D[int(c)] for c in frac)
        return s + (f" {unit}" if unit else "")
    return _NUM.sub(rep, text)
