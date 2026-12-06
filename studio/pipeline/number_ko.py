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


_KO_NUM = "영일이삼사오육칠팔구십백천만억조"
_KO_RUN = re.compile(rf"[{_KO_NUM}]{{2,}}(?:\s*(?:{_UNIT}))?")


def respace_tts_text(text: str) -> str:
    """이미 한글로 읽은 숫자를 더 잘게 띄운다 (Whisper 가 숫자를 뭉개 들었을 때 1회 재렌더용, 작업 지시서 #103).
      "이만 삼천팔백 원" -> "이만 삼천 팔백 원"   ·  "삼만육천구백원" -> "삼만 육천 구백 원"
    천·백·만·억·조 뒤에 수가 이어지면 띄우고, 단위 앞도 띄운다. 숫자 아라비아 표기는 먼저 normalize 한다."""
    text = normalize_tts_text(text)

    def rep(m: re.Match) -> str:
        s = m.group(0)
        s = re.sub(rf"([천백만억조])(?=[{_KO_NUM}])", r"\1 ", s)
        s = re.sub(rf"([{_KO_NUM}])\s*({_UNIT})$", r"\1 \2", s)
        return re.sub(r"\s+", " ", s)
    return _KO_RUN.sub(rep, text)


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
