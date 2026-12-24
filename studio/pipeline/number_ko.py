"""TTS 대본의 가격·수량 숫자 → 한글 읽기 + 단위 띄어쓰기 (작업 지시서 #87).

Qwen3-TTS 는 `23,800원` 을 `이만삼천팔백원` 으로 붙여 읽으면서 `이만` 이 `음만` 처럼 뭉개진다.
  normalize_tts_text("정가 36,900원이 지금 23,800원이에요.") -> "정가 삼만 육천구백 원이 지금 이만 삼천팔백 원이에요."
  normalize_tts_text("3.5리터")  -> "삼 점 오 리터"      (1000 미만 정수·"1개" 는 그대로)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ai_gateway.tts_numbers import _D, int_to_ko

PRON_PATH = Path(__file__).with_name("pronunciation_dict.json")      # 작업 지시서 #110: 전 채널 공통 발음 사전
_SINO_UNITS = r"%|퍼센트|원|달러|유로|엔|년|월|일|배|인치|리터|위|만|억|조"

UNITS = ("밀리리터", "리터", "ml", "mL", "kg", "cm", "mm", "개월", "원", "개", "병", "명", "초", "분", "시간", "번", "장", "대", "도", "월")   # '월': 정규화가 '10월' 을 보게 (개월 은 더 긴 대안이 먼저 걸린다)
MONTH_SPECIAL = {6: "유월", 10: "시월"}                                          # 표준 발음 (선례: script_pronounce_guard)


def month_reading(n: int) -> str | None:
    return MONTH_SPECIAL.get(n)


_UNIT = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
_NUM = re.compile(rf"(?<![\d.,])(\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.(\d+))?(?:\s*({_UNIT}))?")
_BIG = "만억조경"


def _spaced_int(n: int) -> str:
    s = int_to_ko(n)
    return re.sub(rf"([{_BIG}])(?=[^{_BIG}\s])", r"\1 ", s)    # 만·억·조 뒤에 이어지는 수는 띄운다


_KO_NUM = "영일이삼사오육칠팔구십백천만억조"
_KO_RUN = re.compile(rf"[{_KO_NUM}]{{2,}}(?:\s*(?:{_UNIT}))?")


_UNIT_WORD = "달러|유로|엔당|엔|원|퍼센트|개월|대|명|배|인치|위"
_UNIT_NUM = "십백천만억조영일이삼사오육칠팔구"
_UNIT_SPACE_RE = re.compile(rf"([{_UNIT_NUM}])({_UNIT_WORD})")
_WORD_KEEP = re.compile(r"영 원(?=하|한|할|해|했|히)")   # #316: '영원' 낱말 복원


def space_units(text: str) -> str:
    """읽기(한글 수사)와 단위를 띄운다 — '백엔이'→'백 엔이', '팔백십육원'→'팔백십육 원'. (#301)
    자막·숫자는 건드리지 않고 TTS 입력만 바꾼다(Qwen 복제가 붙여 읽어 숫자 100 이 사라졌다).
    #316: '영원하지' 오분리·'원대입니다' 미분리 수정"""
    return _WORD_KEEP.sub("영원", _UNIT_SPACE_RE.sub(r"\1 \2", text))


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


_NUM_GEON = re.compile(r"(?<![A-Za-z\d.,])(\d[\d,]*(?:\.\d+)?\s*[천만억조]{0,2})\s*건")


def geon_to_kkeon(text: str) -> str:
    """아라비아 숫자(+만·억 등) 뒤 '건'은 뉴스 발음 '껀'으로(3건→3 껀, 18.1만 건→18.1만 껀). TTS 입력 전용 —
    화면 자막·메타 표기는 '건' 유지. '사건·조건·이 건' 처럼 숫자 뒤가 아닌 낱말은 건드리지 않는다."""
    return _NUM_GEON.sub(lambda m: f"{m.group(1).rstrip()} 껀", text)


def load_pronunciation() -> dict:
    """{"replace": {...}, "stt_equiv": {...}}. 파일이 없거나 깨지면 빈 사전."""
    try:
        d = json.loads(PRON_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        d = {}
    return {k: dict(d.get(k) or {}) for k in ("replace", "stt_equiv")}


_LATIN_KEY = re.compile(r"^[A-Za-z0-9&.\- ]+$")


def apply_pronunciation(text: str, section: str = "replace") -> str:
    """발음 사전의 표기를 읽기로 바꾼다 (긴 표기부터). 영문 약어 키는 단어 경계에서만 바꾼다(AI ⊂ AIR 방지)."""
    table = load_pronunciation()[section]
    for key in sorted(table, key=len, reverse=True):
        if _LATIN_KEY.match(key):
            text = re.sub(rf"(?<![A-Za-z]){re.escape(key)}(?![A-Za-z])", table[key].replace("\\", "\\\\"), text)
        else:
            text = text.replace(key, table[key])
    return text


def spell_numbers(text: str) -> str:
    """재합성 2차용: 1000 미만이라도 한자어 단위가 붙은 아라비아 수는 한글로 읽고 단위를 띄운다.
    "1개"·"2번" 같은 고유어 수사 자리는 건드리지 않는다."""
    def rep(m: re.Match) -> str:
        if not m.group(2) and m.group(3) == "월" and month_reading(int(m.group(1).replace(",", ""))):
            return month_reading(int(m.group(1).replace(",", "")))
        s = _spaced_int(int(m.group(1).replace(",", "")))
        if m.group(2):
            s += " 점 " + " ".join(_D[int(c)] for c in m.group(2))
        return s + " " + ("퍼센트" if m.group(3) == "%" else m.group(3))
    return re.sub(rf"(?<![\d.,])(\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.(\d+))?\s*({_SINO_UNITS})", rep, text)


def normalize_tts_text(text: str) -> str:
    def rep(m: re.Match) -> str:
        ip, frac, unit = m.group(1), m.group(2), m.group(3)
        n = int(ip.replace(",", ""))
        if not frac and unit == "월" and month_reading(n):
            return month_reading(n)
        if not frac and n < 1000:
            return m.group(0)                     # 짧은 수("1개", "2번")는 건드리지 않음
        s = _spaced_int(n)
        if frac:
            s += " 점 " + " ".join(_D[int(c)] for c in frac)
        return s + (f" {unit}" if unit else "")
    return _NUM.sub(rep, text)
