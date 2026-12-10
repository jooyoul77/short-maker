import re
from typing import Any

DICT_WORDS = {
    "5G": "파이브쥐",
    "USB": "유에스비",
    "FOMC": "에프오엠씨",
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


def normalize_for_tts(text: str) -> str:
    for k, v in DICT_WORDS.items():
        text = re.sub(rf"\b{k}\b|{k}", v, text)

    unit_pat = r"℃|°C|mAh|bp|GB|MB|kg|km|%|시간|마리|명|개|살|권|병|잔|대|건|원|회|번|년|월|일|분|초"
    num_pat = rf"(\d[\d,]*(?:\.\d+)?)\s*({unit_pat})?"

    def repl(m: re.Match) -> str:
        num_str = m.group(1)
        unit = m.group(2)
        spoken_num = _read_number(num_str, unit)
        if unit:
            spoken_unit = UNIT_MAP.get(unit, unit)
            return f"{spoken_num} {spoken_unit}"
        return spoken_num

    return re.sub(num_pat, repl, text)


def _get_number_candidates(cleaned: str) -> list[str]:
    cands = [cleaned]
    if "." in cleaned:
        parts = cleaned.split(".")
        ip = int(parts[0])
        frac = parts[1]
        sino_i = _int_to_sino(ip).replace(" ", "")
        frac_sino = "".join(SINO_DIGITS[int(d)] if d != "0" else "영" for d in frac)
        cands.append(f"{sino_i}점{frac_sino}")
    else:
        v = int(cleaned)
        sino = _int_to_sino(v).replace(" ", "")
        cands.append(sino)
        if 1 <= v <= 99:
            cands.append(_int_to_native(v, attr=True).replace(" ", ""))
            cands.append(_int_to_native(v, attr=False).replace(" ", ""))
    return list(dict.fromkeys(cands))


def verify_numbers_preserved(
    display_text: str, spoken_or_stt_text: str
) -> dict[str, Any]:
    raw_nums = re.findall(r"\d[\d,]*(?:\.\d+)?", display_text)
    expected = [_clean_num_str(n) for n in raw_nums]
    spoken_clean = re.sub(r"\s+", "", spoken_or_stt_text)

    missing = []
    for exp in expected:
        candidates = _get_number_candidates(exp)
        if not any(c in spoken_clean for c in candidates):
            missing.append(exp)

    return {
        "ok": len(missing) == 0,
        "expected_numbers": expected,
        "missing": missing,
    }


def guard_script_lines(lines: list[str]) -> list[dict[str, Any]]:
    result = []
    for line in lines:
        spoken = normalize_for_tts(line)
        v = verify_numbers_preserved(line, spoken)
        result.append({"display": line, "spoken": spoken, "ok": v["ok"]})
    return result
