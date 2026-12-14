import re
from typing import Any

DICT_WORDS = {
    "5G": "파이브쥐",
    "USB": "유에스비",
    "FOMC": "에프오엠씨",
}

EN_ABBR = {
    **DICT_WORDS,
    "AI": "에이아이",
    "ETF": "이티에프",
    "IRP": "아이알피",
    "GDP": "지디피",
    "CPI": "씨피아이",
}

ECON_ABBR = {
    "미연준": "미국 연방준비제도",
    "국민연금": "국민연금공단",
    "금융위": "금융위원회",
    "금감원": "금융감독원",
    "기재부": "기획재정부",
    "공정위": "공정거래위원회",
    "연준": "연방준비제도",
    "한은": "한국은행",
    "산은": "산업은행",
    "한전": "한국전력공사",
}
# 같은 글자가 다른 말인 자리 (금융위기 → 금융위원회기 방지, 국민연금 수령액은 '공단'이 아니다)
_ECON_GUARD = {
    "금융위": r"(?![기원험축상])",
    "국민연금": r"(?=(?:은|는|이|가)?\s*(?:발표|밝혔|밝힌|기금운용|이사))",
}

UNIT_MAP = {
    "%": "퍼센트",
    "bp": "비피",
    "mAh": "밀리암페어",
    "℃": "도",
    "°C": "도",
    "kg": "킬로그램",
    "km": "킬로미터",
    "GB": "기가바이트",
    "MB": "메가바이트",
    "TB": "테라바이트",
    "%p": "퍼센트포인트",
    "퍼센트": "퍼센트",
    "개월": "개월",
    "개국": "개국",
    "개사": "개사",
    "개년": "개년",
    "시": "시",
    "번째": "번째",
    "가지": "가지",
    "곳": "곳",
    "건": "건",
    "원": "원",
    "회": "회",
    "번": "번",
    "년": "년",
    "월": "월",
    "일": "일",
    "분": "분",
    "초": "초",
    "명": "명",
    "개": "개",
    "시간": "시간",
    "살": "살",
    "마리": "마리",
    "권": "권",
    "병": "병",
    "잔": "잔",
    "대": "대",
}

NATIVE_UNITS = {"명", "개", "시간", "살", "마리", "권", "병", "잔", "대"}

SINO_DIGITS = ["", "일", "이", "삼", "사", "오", "육", "칠", "팔", "구"]
SINO_SMALL = ["", "십", "백", "천"]
SINO_BIG = ["", "만", "억", "조"]

NATIVE_1_9 = ["", "하나", "둘", "셋", "넷", "다섯", "여섯", "일곱", "여덟", "아홉"]
NATIVE_1_9_ATTR = ["", "한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉"]
NATIVE_TENS = ["", "열", "스물", "서른", "마흔", "쉰", "예순", "일흔", "여든", "아흔"]


def _clean_num_str(raw: str) -> str:
    s = raw.replace(",", "")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def _int_to_sino(n: int) -> str:
    if n == 0:
        return "영"
    chunks = []
    temp = n
    idx = 0
    while temp > 0:
        rem = temp % 10000
        if rem > 0:
            c_str = ""
            for i, p in enumerate([1000, 100, 10, 1]):
                d = (rem // p) % 10
                if d > 0:
                    unit = SINO_SMALL[3 - i]
                    if d == 1 and unit != "":
                        c_str += unit
                    else:
                        c_str += SINO_DIGITS[d] + unit
            big_u = SINO_BIG[idx]
            if big_u:
                if rem == 1:
                    chunks.append(big_u)
                else:
                    chunks.append(c_str + big_u)
            else:
                chunks.append(c_str)
        temp //= 10000
        idx += 1
    return " ".join(reversed(chunks))


def _int_to_native(n: int, attr: bool = True) -> str:
    tens = n // 10
    ones = n % 10
    res = NATIVE_TENS[tens]
    if ones > 0:
        res += NATIVE_1_9_ATTR[ones] if attr else NATIVE_1_9[ones]
    elif tens == 2 and attr:
        res = "스무"
    return res


def _read_decimal(int_part: int, frac_str: str) -> str:
    int_read = _int_to_sino(int_part)
    frac_read = "".join(SINO_DIGITS[int(d)] if d != "0" else "영" for d in frac_str)
    return f"{int_read}점 {frac_read}"


def _read_number(num_str: str, unit: str | None = None) -> str:
    cleaned = _clean_num_str(num_str)
    if "." in cleaned:
        parts = cleaned.split(".")
        return _read_decimal(int(parts[0]), parts[1])
    val = int(cleaned)
    if unit in NATIVE_UNITS and 1 <= val <= 99:
        return _int_to_native(val, attr=True)
    return _int_to_sino(val)


_UNIT_ALT = "|".join(
    re.escape(u) + (r"(?![A-Za-z])" if re.search(r"[A-Za-z]$", u) else "")
    + (r"(?=$|[^가-힣]|[에부까반로쯤경는의를]|정각)" if u == "시" else "")
    for u in sorted([*UNIT_MAP, "°C"], key=len, reverse=True)
)
_NUM_RE = re.compile(rf"(?<![A-Za-z\d])(\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|\d+(?:\.\d+)?)(?:\s*({_UNIT_ALT}))?")
_ATTR_UNITS = {"번째", "가지", "곳"}
_RANK_DAE = re.compile(r"\s*(?:은행|지수|기업|그룹|증권|보험|금융|과제|주요|도시|품목|강국)")
_ISO_DATE = re.compile(r"(?<![\d.])(\d{4})([-.])(\d{1,2})\2(\d{1,2})(?![\d.]*\d)")


# ---------------------------------------------------------------- 시각 읽기 (작업 지시서 #195)
# '2시' 를 TTS 가 한자어로 읽으면 '이시' 로 들린다 → 고유어 수사 '두 시'. 화면 자막은 '2시' 그대로 둔다.
# 뒤에 시간·시리즈·시장·시작·시점·설명·대기·기회·험 등이 오면 시각이 아니므로 건드리지 않는다.
CLOCK_HOURS = ["", "한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열", "열한", "열두"]
_CLOCK_HOUR_RE = re.compile(r"(?<!\d)(1[0-2]|[1-9])시(?!간|리즈|장|작|점|설|대|기|험)")


def read_clock_hours(text: str) -> str:
    """'1시'~'12시' 를 고유어 시각 읽기('한 시'~'열두 시')로. '24시간'·'2시리즈' 는 그대로 둔다."""
    return _CLOCK_HOUR_RE.sub(lambda m: f"{CLOCK_HOURS[int(m.group(1))]} 시", text)


def clock_hours(text: str) -> list[int]:
    """시각으로 읽힌 숫자(1~12) 목록. 게이트가 '두 시'와 '2시' 를 같은 값으로 세는 데 쓴다."""
    return [int(m.group(1)) for m in _CLOCK_HOUR_RE.finditer(text or "")]


def expand_econ_abbr(text: str) -> str:
    """경제 약어를 정식 명칭으로 (긴 표기부터, 앞에 한글·영숫자가 붙은 자리는 건드리지 않음)."""
    for key in sorted(ECON_ABBR, key=len, reverse=True):
        full = ECON_ABBR[key]
        pat = rf"(?<![가-힣0-9A-Za-z]){key}{_ECON_GUARD.get(key, '')}"
        text = re.sub(pat, lambda m: key if m.string.startswith(full, m.start()) else full, text)
    return text


def read_dates_and_decimals(text: str) -> str:
    """number_ko 보다 먼저 돌릴 몫: 날짜와 소수. number_ko 는 4.00 을 '사 점 영 영' 으로 읽는다."""
    text = _ISO_DATE.sub(lambda m: f"{m[1]}년 {int(m[3])}월 {int(m[4])}일", text)

    def rep(m: re.Match) -> str:
        if "." not in m.group(1):
            return m.group(0)
        unit = m.group(2)
        spoken = _read_number(m.group(1), unit)
        return f"{spoken} {UNIT_MAP.get(unit, unit)}" if unit else spoken

    return _NUM_RE.sub(rep, text)


def normalize_for_tts(text: str) -> str:
    text = _ISO_DATE.sub(lambda m: f"{m[1]}년 {int(m[3])}월 {int(m[4])}일", text)
    text = expand_econ_abbr(text)
    for k, v in EN_ABBR.items():
        text = re.sub(rf"(?<![0-9A-Za-z]){k}(?![0-9A-Za-z])", v, text)
    text = read_clock_hours(text)      # 시각은 고유어 수사로 먼저 바꾼다(이시 → 두 시)

    def repl(m: re.Match) -> str:
        num_str, unit = m.group(1), m.group(2)
        rest = m.string[m.end():]
        if not unit:
            if re.match(r"[A-Za-z]", rest):     # 사전에 없는 영숫자(3D 등)는 건드리지 않는다
                return m.group(0)
            return _read_number(num_str)
        cleaned = _clean_num_str(num_str)
        val = int(cleaned) if "." not in cleaned else None
        if unit == "월" and val in (6, 10):
            return "유월" if val == 6 else "시월"
        if val == 1 and unit == "번째":
            return "첫 번째"
        spoken_unit = UNIT_MAP.get(unit, unit)
        if val is not None and 1 <= val <= 99 and (unit in _ATTR_UNITS or (unit == "시" and val <= 12)):
            return f"{_int_to_native(val)} {spoken_unit}"
        # '20대'(연령)·'3대 은행'(순위)은 한자어
        if unit == "대" and val is not None and (val % 10 == 0 and val >= 10 or _RANK_DAE.match(rest)):
            return f"{_int_to_sino(val)} {spoken_unit}"
        return f"{_read_number(num_str, unit)} {spoken_unit}"

    return _NUM_RE.sub(repl, text)


_NUMERAL_TAIL = "0-9A-Za-z.일이삼사오육칠팔구십백천만억조영점쩜열물른흔쉰순"


def _spaced(word: str) -> str:
    return r"\s*".join(re.escape(c) for c in word.replace(" ", ""))


def _get_number_candidates(cleaned: str) -> list[str]:
    cands = [cleaned]
    if "." in cleaned:
        parts = cleaned.split(".")
        ip = int(parts[0])
        frac = parts[1]
        sino_i = _int_to_sino(ip).replace(" ", "")
        frac_sino = "".join(SINO_DIGITS[int(d)] if d != "0" else "영" for d in frac)
        cands.append(f"{sino_i}점{frac_sino}")
        cands.append(f"{sino_i}쩜{frac_sino}")   # #318: 구어 발음
    else:
        v = int(cleaned)
        sino = _int_to_sino(v).replace(" ", "")
        cands.append(sino)
        if 1 <= v <= 99:
            cands.append(_int_to_native(v, attr=True).replace(" ", ""))
            cands.append(_int_to_native(v, attr=False).replace(" ", ""))
    return list(dict.fromkeys(cands))


def _readings(cleaned: str, unit: str | None) -> list[str]:
    """한 숫자를 읽거나 적을 수 있는 모든 꼴의 정규식 조각."""
    out = [_spaced(c) for c in _get_number_candidates(cleaned)]
    out.append(re.escape(cleaned) + (r"0*" if "." in cleaned else r"(?:\.0+)?"))
    if "." not in cleaned:
        v = int(cleaned)
        if unit == "월" and v in (6, 10):
            out.append("유" if v == 6 else "시")
        if unit == "번째" and v == 1:
            out.append("첫")
    return out


def _number_found(m: re.Match, display: str, spoken: str) -> bool:
    cleaned = _clean_num_str(m.group(1))
    unit = m.group(2)
    prev = display[m.start() - 1] if m.start() else ""
    nxt = display[m.end():m.end() + 1]
    reading = "(?:" + "|".join(_readings(cleaned, unit)) + ")"
    glued_prev = bool(re.match(r"[가-힣A-Za-z]", prev))
    left = rf"(?:(?<![{_NUMERAL_TAIL}])" + (rf"|(?<={re.escape(prev)})" if glued_prev else "") + ")"
    if unit:
        forms = "|".join(_spaced(u) for u in dict.fromkeys([unit, UNIT_MAP.get(unit, unit)]))
        return bool(re.search(rf"{left}{reading}\s*(?:{forms})", spoken))
    right = "" if re.match(r"[가-힣A-Za-z]", nxt) else r"(?![0-9A-Za-z가-힣]|\.\d)"
    if not glued_prev:
        left = r"(?<![0-9A-Za-z가-힣.])"
    return bool(re.search(rf"{left}{reading}{right}", spoken))


_YMD = re.compile(r"(?<!\d)(\d{4})\s*(?:년\s*|[-.])(\d{1,2})\s*(?:월\s*|[-.])(\d{1,2})(?:\s*일)?(?!\d)")
_MD = re.compile(r"(?<![\d./])(?:(\d{1,2})\s*월\s*(\d{1,2})\s*일|(\d{1,2})/(\d{1,2})(?![\d/]))")


def _date_matches(display: str) -> list[tuple[re.Match, int | None, int, int]]:
    out = [(m, int(m[1]), int(m[2]), int(m[3])) for m in _YMD.finditer(display)]
    taken = [m.span() for m, *_ in out]
    for m in _MD.finditer(display):
        mon, day = int(m[1] or m[3]), int(m[2] or m[4])
        if 1 <= mon <= 12 and 1 <= day <= 31 and not any(a <= m.start() < b for a, b in taken):
            out.append((m, None, mon, day))
    return out


def _date_found(year: int | None, mon: int, day: int, spoken: str) -> bool:
    def alt(items):
        return "(?:" + "|".join(_spaced(x) for x in items) + ")"

    months = [_int_to_sino(mon), str(mon), f"{mon:02d}"] + ([{6: "유", 10: "시"}[mon]] if mon in (6, 10) else [])
    days = [_int_to_sino(day), str(day), f"{day:02d}"]
    head = rf"(?<![{_NUMERAL_TAIL}])"
    words = rf"{alt(months)}\s*월\s*{alt(days)}\s*일"
    seps = rf"{alt(months)}\s*[-./]\s*{alt(days)}(?![\d일이삼사오육칠팔구십])"
    if year is None:
        return bool(re.search(rf"{head}(?:{words}|{seps})", spoken))
    digits = ["".join(z if d == "0" else SINO_DIGITS[int(d)] for d in str(year)) for z in ("영", "공")]
    years = alt([_int_to_sino(year), str(year), *digits])
    return bool(re.search(rf"{head}{years}\s*(?:년\s*(?:{words})|[-./]\s*(?:{seps}))", spoken))


def verify_dates_preserved(display_text: str, spoken: str) -> dict[str, Any]:
    missing = [m.group(0).strip() for m, y, mo, d in _date_matches(display_text)
               if not _date_found(y, mo, d, spoken)]
    return {"ok": not missing, "missing": missing}


def verify_numbers_preserved(
    display_text: str, spoken_or_stt_text: str
) -> dict[str, Any]:
    spoken = re.sub(r"(?<=\d),(?=\d{3})", "", spoken_or_stt_text)
    expected = [_clean_num_str(n) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", display_text)]

    missing: list[str] = []
    rest = display_text
    for m, y, mo, d in _date_matches(display_text):      # 날짜는 통째로 본다
        if not _date_found(y, mo, d, spoken):
            missing += [_clean_num_str(n) for n in re.findall(r"\d+", m.group(0))]
        rest = rest[:m.start()] + " " * (m.end() - m.start()) + rest[m.end():]
    for m in _NUM_RE.finditer(rest):
        if not _number_found(m, rest, spoken):
            missing.append(_clean_num_str(m.group(1)))
    # 영문에 붙은 숫자(B2B 등)는 같은 토큰이 그대로 남았으면 보존으로 본다
    for tok in re.findall(r"[A-Za-z]+\d[A-Za-z0-9]*", rest):
        if tok not in spoken:
            missing += re.findall(r"\d+", tok)

    return {
        "ok": len(missing) == 0,
        "expected_numbers": expected,
        "missing": missing,
    }


def guard_cut(display: str, spoken: str) -> dict[str, Any]:
    numbers = verify_numbers_preserved(display, spoken)
    dates = verify_dates_preserved(display, spoken)
    return {"ok": numbers["ok"] and dates["ok"], "numbers": numbers, "dates": dates,
            "latin_left": bool(re.search(r"[A-Za-z]", spoken))}


def guard_script_lines(lines: list[str]) -> list[dict[str, Any]]:
    result = []
    for line in lines:
        spoken = normalize_for_tts(line)
        v = verify_numbers_preserved(line, spoken)
        result.append({"display": line, "spoken": spoken, "ok": v["ok"]})
    return result
