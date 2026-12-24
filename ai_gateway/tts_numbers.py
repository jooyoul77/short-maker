"""TTS 숫자 오독 방지 (작업 지시서 #80): 음성(tts_text)은 한글 읽기, 자막(subtitle_text)은 아라비아 숫자.

    to_spoken("15만 원, 3.5%, 2026년")  -> "십오만 원, 삼쩜오 퍼센트, 이천이십육년"
    split_tts_subtitle("금리 3.5%")      -> {"subtitle_text": "금리 3.5%", "tts_text": "금리 삼쩜오 퍼센트"}

한자어(사이노) 수로만 읽는다. 단위(개·명·시·살 등 고유어 수사)는 오독 가능성이 있어 주문서에서 직접 한글로 쓴다.
"""
from __future__ import annotations

import re

_D = "영일이삼사오육칠팔구"
_SMALL = ["", "십", "백", "천"]
_BIG = ["", "만", "억", "조", "경"]


def _four(n: int, lead_one: bool) -> str:
    out = ""
    for i in range(3, -1, -1):
        d = (n // 10 ** i) % 10
        if not d:
            continue
        out += ("" if d == 1 and i > 0 and not (lead_one and i == 0) else _D[d]) + _SMALL[i]
    return out


def int_to_ko(n: int) -> str:
    if n == 0:
        return "영"
    parts, g = [], 0
    while n:
        n, r = divmod(n, 10000)
        if r:
            s = _four(r, True)
            parts.append(s + _BIG[g])
        g += 1
    s = "".join(reversed(parts))
    return "만" if s == "일만" else s


def _digits(s: str) -> str:
    return "".join(_D[int(c)] for c in s)


_NUM = r"\d{1,3}(?:,\d{3})+|\d+"
_RE = re.compile(rf"(?<![\d.])({_NUM})(?:\.(\d+))?(\s*%)?")


# #316: 소수는 붙여 읽고(십구점사) 단위만 띄운다(#299 의 '점' 분리는 Qwen 이 뭉갰다).
# #318: 소수점은 구어 발음 '쩜'(십구쩜사). '점' 은 TTS 가 '점' 으로 또박게 읽어 어색했다
_UNIT_AFTER_DEC = re.compile(r"(쩜[영일이삼사오육칠팔구]+)(?=[원억조])")


def to_spoken(text: str, *, natural: bool = False, frac_sep: bool = False) -> str:
    """텍스트 속 아라비아 숫자를 읽는 대로 한글로 바꾼다. '+' 기호는 지우고 '%' 는 '퍼센트'.

    frac_sep=True: 소수부 두 자리 이상은 자릿수를 띄워 읽는다(1.46 → 일쩜 사 육 — '사육'·'이이' 처럼 낱말·장음으로 뭉개지는 것 방지,
    2026-12-20 nasdaq). 세 자리 이상 정수가 글자에 붙으면(나스닥100) 띄운다. 기본 False 는 기존 출력 그대로.
    natural=True(#222): 소수 '삼 점 오', 앞 '-' 는 '마이너스', 억/조 뒤 '원' 띄움. 기본 False 는 기존 출력 그대로.
    """
    t = re.sub(r"\+(?=\s*\d)", "", text)
    if natural:
        t = re.sub(r"(?<![\d\w])-(?=\s*\d)", "마이너스 ", t)

    def rep(m: re.Match) -> str:
        ip = int(m.group(1).replace(",", ""))
        s = int_to_ko(ip)
        if frac_sep and m.start() > 0 and re.match(r"[가-힣A-Za-z&]", m.string[m.start() - 1]) and ip >= 100 and not m.group(2):
            s = " " + s       # 나스닥100 → '나스닥 백': 붙여 쓰면 STT 가 '나스닥백' 으로 적어 숫자 검증이 오탐한다(2026-12-20)
        frac = (m.group(2) or "").rstrip("0")     # #299: 소수 끝 0 은 읽지 않는다 (1.50 → 일점오, 4.00 → 사)
        if frac:
            s += ("쩜 " + " ".join(_digits(frac))) if frac_sep and len(frac) >= 2 else "쩜" + _digits(frac)
        if m.group(3):
            s += " 퍼센트"
        elif s.endswith("일") and m.string[m.end():m.end() + 1] == "일" and not frac:
            s += " "        # 21일 → '이십일 일'(날짜). '이십일일' 은 붙여 읽으면 수·단위 경계가 뭉개진다(2026-12-20 nasdaq)
        return s
    t = _RE.sub(rep, t)
    t = re.sub(r"(?<![가-힣])(십월|육월)", lambda m: "시월" if m.group(1) == "십월" else "유월", t)   # 월 표준 발음
    if natural:
        t = t.replace("억원", "억 원").replace("조원", "조 원")
        t = _UNIT_AFTER_DEC.sub(r"\1 ", t)
        t = re.sub(r"(쩜[영일이삼사오육칠팔구]+)(?![영일이삼사오육칠팔구])(?=[가-힣])", r"\1 ", t)   # #316·#318
    if frac_sep:
        t = re.sub(r"(쩜(?: [영일이삼사오육칠팔구])+)(?=퍼센트)", r"\1 ", t)
    t = t.replace("·", ", ").replace("…", ", ")
    return re.sub(r"\s{2,}", " ", t).strip()


def to_spoken_tts(text: str) -> str:
    """TTS 에 실제로 넣을 읽기 문장: 발음 사전(S&P→에스 앤 피 등 영문 약어) → 숫자 한글 읽기(소수 자릿수 띄움).
    원인(2026-12-20 nasdaq): to_spoken 만 거쳐 'S&P 오백은' 이 영문 그대로 TTS 에 들어가 'S' 가 흐리게 읽혔다."""
    from studio.pipeline.number_ko import apply_pronunciation, geon_to_kkeon
    return to_spoken(geon_to_kkeon(apply_pronunciation(text)), frac_sep=True)


_LATIN_LEFT = re.compile(r"[A-Za-z&]")


def latin_left_in_tts(tts_text: str) -> list[str]:
    """tts_text 에 영문자·& 가 남은 낱말(오독 위험). 발음 사전에 없는 영문 약어를 렌더 전에 잡는다."""
    return [w for w in (tts_text or "").split() if _LATIN_LEFT.search(w)]


def split_tts_subtitle(text: str, *, natural: bool = False) -> dict:
    """한 문장을 자막용(숫자 그대로)과 음성용(한글 숫자)으로 나눈다."""
    return {"subtitle_text": text, "tts_text": to_spoken(text, natural=natural)}


_ARABIC = re.compile(r"\d")


def digits_left_in_tts(tts_text: str) -> bool:
    """tts_text 에 아라비아 숫자가 남아 있으면 True (오독 위험)."""
    return bool(_ARABIC.search(tts_text))
