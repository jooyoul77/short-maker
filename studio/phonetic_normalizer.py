"""#296 표기(display) / 소리(spoken) 분리 정규화기 — 렌더·합성 전에 발음을 확정한다.

  display : 화면 자막 그대로(숫자·영문·날짜 유지)
  spoken  : TTS 입력(소리 나는 한글)
  gate    : 숫자 보존 비교용(= 화면 표기)

파이프라인 순서(고정, `PIPELINE` 상수·테스트로 못박음):
  registry → replace → [date] → read_dates → number_ko → guard.normalize_for_tts      ← mode="off" 은 여기까지(= voice_plan.rule_spoken)
  → [unit_space(숫자 앞에서)] → 가운뎃점 제거 → spoken_fix → G2P(safe: g2p_allow 단어만 / full: 전부)
괄호 [] 단계는 safe/full 에서만 돈다. date·unit_space 는 숫자가 한글로 바뀌기 전에 해야 하므로 숫자 단계 앞에 둔다.

이 모듈은 studio.tools.script_pronounce_guard 와 studio.pipeline.number_ko 만 import 한다(반대 방향 금지).
"""
from __future__ import annotations

import difflib
import json
import os
import re
from contextlib import contextmanager
from pathlib import Path

from studio.pipeline import number_ko
from studio.tools import script_pronounce_guard as guard

SCHEMA = "phonetic_v1"
MODES = ("off", "safe", "full")
DEFAULT_MODE = "safe"
PIPELINE = ("registry", "replace", "date", "read_dates", "number_ko", "guard", "unit_space", "middle_dot",
            "spoken_fix", "g2p")

DATE_MONTH = {1: "일월", 2: "이월", 3: "삼월", 4: "사월", 5: "오월", 6: "유월", 7: "칠월", 8: "팔월", 9: "구월",
              10: "시월", 11: "시비월", 12: "시비월"}
DATE_DAY = {11: "시바일"}          # 표기와 소리가 크게 다른 날짜만 표로 덮는다. 나머지는 guard._read_number. 미확정: 10·16·20일 등
MONTH_ALIASES = {"시비월": {11, 12}, "유월": {6}, "시월": {10}}      # verify 용 역표

EXTRA_UNITS = ("엔화", "엔", "위안", "달러", "유로", "파운드", "루블", "루피", "센트", "페소", "바트")
_UNIT_SPACE = re.compile(r"(?<=\d)(?=(?:" + "|".join(EXTRA_UNITS) + r"))")
_MD = re.compile(r"(?<![\d./])(?<!개)(\d{1,2})\s*월(?:\s*(\d{1,2})\s*일)?")


def default_mode() -> str:
    m = (os.environ.get("SHORTS_PHONETIC_MODE") or DEFAULT_MODE).strip().lower()
    return m if m in MODES else DEFAULT_MODE


# ---------------------------------------------------------------- 사전
def _load_dict(dict_path: Path | None) -> dict:
    p = Path(dict_path) if dict_path else number_ko.PRON_PATH
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        d = {}
    return {"spoken_fix": dict(d.get("spoken_fix") or {}), "g2p_allow": list(d.get("g2p_allow") or [])}


@contextmanager
def _pron_path(dict_path: Path | None):
    old = number_ko.PRON_PATH
    if dict_path:
        number_ko.PRON_PATH = Path(dict_path)
    try:
        yield
    finally:
        number_ko.PRON_PATH = old


# ---------------------------------------------------------------- 한글 음절 분해
_L = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_T = ["", "ㄱ", "ㄲ", "ㄳ", "ㄴ", "ㄵ", "ㄶ", "ㄷ", "ㄹ", "ㄺ", "ㄻ", "ㄼ", "ㄽ", "ㄾ", "ㄿ", "ㅀ", "ㅁ", "ㅂ", "ㅄ",
      "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]
_DOUBLE = {"ㄳ": ("ㄱ", "ㅅ"), "ㄵ": ("ㄴ", "ㅈ"), "ㄶ": ("ㄴ", "ㅎ"), "ㄺ": ("ㄹ", "ㄱ"), "ㄻ": ("ㄹ", "ㅁ"),
           "ㄼ": ("ㄹ", "ㅂ"), "ㄽ": ("ㄹ", "ㅅ"), "ㄾ": ("ㄹ", "ㅌ"), "ㄿ": ("ㄹ", "ㅍ"), "ㅀ": ("ㄹ", "ㅎ"),
           "ㅄ": ("ㅂ", "ㅅ")}
_HANGUL_RUN = re.compile(r"[가-힣]+")
_NUMERAL_ONLY = re.compile(r"(?:[영일이삼사오육칠팔구십백천만억조점]{2,}|시비월|시바일).*")
_Y_VOWELS = {2, 6, 12, 17, 20}        # ㅑ ㅕ ㅛ ㅠ ㅣ → 인덱스(ㅏ0 ㅐ1 ㅑ2 ㅒ3 ㅓ4 ㅔ5 ㅕ6 ㅖ7 ㅗ8 ㅛ12 ㅜ13 ㅠ17 ㅣ20)
_NIN_WORDS = ("색연필", "한여름", "식용유", "솜이불", "꽃잎", "영업용", "담요", "늑막염", "맨입", "막일", "눈요기")
_NN_SYL = set("량란력례료론령")       # ㄴ+ㄹ → ㄴㄴ (생산량→생산냥), 그 밖엔 ㄹㄹ (신라→실라)
_NO_LIAISON_NEXT = set("있없")          # 맛있다·멋없다: 연음 금지
_NASAL = {"ㄱ": "ㅇ", "ㄲ": "ㅇ", "ㅋ": "ㅇ", "ㄷ": "ㄴ", "ㅅ": "ㄴ", "ㅆ": "ㄴ", "ㅈ": "ㄴ", "ㅊ": "ㄴ", "ㅌ": "ㄴ",
          "ㅎ": "ㄴ", "ㅂ": "ㅁ", "ㅍ": "ㅁ"}


def _split(ch: str) -> list:
    i = ord(ch) - 0xAC00
    return [i // 588, (i % 588) // 28, i % 28]            # [초성idx, 중성idx, 종성idx]


def _join(syl: list) -> str:
    return chr(0xAC00 + (syl[0] * 21 + syl[1]) * 28 + syl[2])


def _fin(syl: list) -> str:
    return _T[syl[2]]


def _set_fin(syl: list, f: str) -> None:
    syl[2] = _T.index(f)


def _init(syl: list) -> str:
    return _L[syl[0]]


def _set_init(syl: list, c: str) -> None:
    syl[0] = _L.index(c)


def _syls(word: str) -> list:
    return [_split(c) for c in word]


def _word(syls: list) -> str:
    return "".join(_join(s) for s in syls)


# ---------------------------------------------------------------- 규칙 (각 1함수, 한글 낱말 → 낱말)
def rule_n_insertion(word: str) -> str:
    """ㄴ첨가(합성어 목록만): 색연필→생년필. 일반 낱말에는 쓰지 않는다(먹여→머겨 와 구분 불가)."""
    for w in _NIN_WORDS:
        i = word.find(w)
        if i < 0:
            continue
        s = _syls(word)
        for k in range(i + 1, i + len(w)):
            if s[k][0] == 11 and s[k][1] in _Y_VOWELS and _fin(s[k - 1]) and not _fin(s[k - 1]) == "ㅇ":
                _set_init(s[k], "ㄴ")
                f = _fin(s[k - 1])
                f = _DOUBLE[f][0] if f in _DOUBLE else f
                _set_fin(s[k - 1], _NASAL.get(f, f))
                break
        return _word(s)
    return word


def rule_palatalize(word: str) -> str:
    """구개음화: 굳이→구지, 같이→가치."""
    s = _syls(word)
    for k in range(len(s) - 1):
        nxt = s[k + 1]
        if _fin(s[k]) in ("ㄷ", "ㅌ") and nxt[0] == 11 and nxt[1] == 20 and nxt[2] == 0:
            _set_init(nxt, "ㅈ" if _fin(s[k]) == "ㄷ" else "ㅊ")
            _set_fin(s[k], "")
    return _word(s)


def rule_h(word: str) -> str:
    """ㅎ 축약: 좋다→조타, 놓고→노코, 축하→추카, 입학→이팍."""
    s = _syls(word)
    for k in range(len(s) - 1):
        f, ini = _fin(s[k]), _init(s[k + 1])
        if f in ("ㅎ", "ㄶ", "ㅀ") and ini in ("ㄱ", "ㄷ", "ㅈ"):
            _set_fin(s[k], {"ㄶ": "ㄴ", "ㅀ": "ㄹ"}.get(f, ""))
            _set_init(s[k + 1], {"ㄱ": "ㅋ", "ㄷ": "ㅌ", "ㅈ": "ㅊ"}[ini])
        elif f in ("ㄱ", "ㄷ", "ㅂ", "ㅈ") and ini == "ㅎ":
            _set_fin(s[k], "")
            _set_init(s[k + 1], {"ㄱ": "ㅋ", "ㄷ": "ㅌ", "ㅂ": "ㅍ", "ㅈ": "ㅊ"}[f])
    return _word(s)


def rule_lateral(word: str) -> str:
    """유음화: 신라→실라, 칼날→칼랄. 생산량·의견란 같은 한자어 접미(량란력례료론령)는 ㄴㄴ: 생산량→생산냥."""
    s = _syls(word)
    for k in range(len(s) - 1):
        f, ini = _fin(s[k]), _init(s[k + 1])
        if f == "ㄴ" and ini == "ㄹ":
            if word[k + 1] in _NN_SYL:
                _set_init(s[k + 1], "ㄴ")
            else:
                _set_fin(s[k], "ㄹ")
        elif f == "ㄹ" and ini == "ㄴ":
            _set_init(s[k + 1], "ㄹ")
    return _word(s)


def rule_liaison(word: str) -> str:
    """연음(받침+ㅇ초성)·ㅎ 탈락: 먹어→머거, 좋아→조아, 앉아→안자, 읽어→일거, 않아→아나."""
    s = _syls(word)
    for k in range(len(s) - 1):
        f, nxt = _fin(s[k]), s[k + 1]
        if not f or f == "ㅇ" or nxt[0] != 11 or word[k + 1] in _NO_LIAISON_NEXT:
            continue
        if f == "ㅎ":
            _set_fin(s[k], "")
        elif f in ("ㄶ", "ㅀ"):                      # 않아→아나, 싫어→시러: ㅎ 은 소리 나지 않는다
            _set_fin(s[k], "")
            _set_init(nxt, _DOUBLE[f][0])
        elif f in _DOUBLE:
            keep, move = _DOUBLE[f]
            _set_fin(s[k], keep)
            if move != "ㅎ":
                _set_init(nxt, move)
        else:
            _set_fin(s[k], "")
            _set_init(nxt, f)
    return _word(s)


def rule_double_final(word: str) -> str:
    """겹받침 단순화(자음 앞·낱말 끝): 닭→닥, 앉다→안다, 읽고→일고, 값→갑. 밟-은 [ㅂ] 예외."""
    s = _syls(word)
    for k in range(len(s)):
        f = _fin(s[k])
        if f not in _DOUBLE:
            continue
        nxt_ini = _init(s[k + 1]) if k + 1 < len(s) else ""
        if nxt_ini == "ㅇ":
            continue
        a, b = _DOUBLE[f]
        if f == "ㄺ":
            keep = "ㄹ" if nxt_ini == "ㄱ" else "ㄱ"
        elif f == "ㄼ":
            keep = "ㅂ" if word[k] == "밟" else "ㄹ"
        elif f in ("ㄻ", "ㄿ"):
            keep = b if f == "ㄻ" else "ㅂ"
        else:
            keep = a
        _set_fin(s[k], keep)
    return _word(s)


RULES = (rule_n_insertion, rule_palatalize, rule_h, rule_lateral, rule_liaison, rule_double_final)


def _g2p_word(w: str) -> str:
    for r in RULES:
        w = r(w)
    return w


def apply_standard_pronunciation(text: str, *, level: str = "full", allow: list[str] | None = None) -> str:
    """한글 낱말(공백·숫자·라틴·문장부호로 끊긴 연속 한글)에 표준 발음 규칙. 한 글자 낱말은 건드리지 않는다.
    level="safe" 는 allow 목록 낱말로 시작하는 낱말만."""
    allow = allow or []

    def rep(m: re.Match) -> str:
        w = m.group(0)
        s, e = m.span()
        if len(w) < 2 or _NUMERAL_ONLY.fullmatch(w):       # 숫자 읽기(백육십일)는 재발음하지 않는다 → 멱등
            return w
        if level == "off":
            return w
        if level == "safe" and not any(w.startswith(a) for a in allow):
            return w
        return _g2p_word(w)
    return _HANGUL_RUN.sub(rep, text)


# ---------------------------------------------------------------- 날짜·단위
def _date_rep(m: re.Match) -> str:
    mon = int(m.group(1))
    if not 1 <= mon <= 12:
        return m.group(0)
    out = DATE_MONTH[mon]
    if m.group(2):
        d = int(m.group(2))
        if not 1 <= d <= 31:
            return m.group(0)
        out += " " + DATE_DAY.get(d, guard._read_number(str(d)) + "일")
    return out


def _run_pipeline(display: str, mode: str, dict_path: Path | None) -> tuple[str, list[dict] | None]:
    from studio.tools.pronunciation_probe import apply_registry     # #189: 파일 없으면 무시
    d = _load_dict(dict_path)
    text = apply_registry(display)
    text = number_ko.apply_pronunciation(text)
    text = number_ko.geon_to_kkeon(text)                                # 숫자+건 → 껀 (숫자 읽기 변환 전에)
    if mode != "off":
        text = _MD.sub(_date_rep, text)
        text = _UNIT_SPACE.sub(" ", text)
    text = guard.read_dates_and_decimals(text)
    text = number_ko.normalize_tts_text(text)
    text = guard.normalize_for_tts(text)
    if mode == "off":
        return text, None
    return _finish(display, text, mode, d)


def _finish(display: str, text: str, mode: str, d: dict) -> tuple[str, list[dict]]:
    """가운뎃점 제거 → spoken_fix → G2P. 숫자 단계가 다른 곳(stats tts_text)에서 끝난 문장도 여기서 마무리한다."""
    text = text.replace("·", " ")
    for key in sorted(d["spoken_fix"], key=len, reverse=True):
        text = text.replace(key, d["spoken_fix"][key])
    text = re.sub(r"[ 	]{2,}", " ", text)
    text = number_ko.space_units(text)                      # #301: 숫자 읽기·단위 띄우기(백엔이→백 엔이)
    # G2P 는 '화면 표기 그대로' 남은 한글 낱말에만: 숫자·약어·사전이 만든 읽기(백육십일·비즈로)는 바뀐 토큰이라 건너뛴다.
    # 한글 낱말은 글자 수가 변하지 않으므로 오프셋 대응이 정확하다(토큰 = 낱말 단위 1:1).
    out, toks, pos = [], [], 0
    for tk in _tokens(display, text):
        s0, s1 = tk["src"]
        o0, o1 = tk["out"]
        seg = text[o0:o1]
        if display[s0:s1] != seg:
            out.append(seg)
            toks.append({"src": [s0, s1], "out": [pos, pos + len(seg)], "kind": tk["kind"]})
            pos += len(seg)
            continue
        last = 0
        for m in list(_HANGUL_RUN.finditer(seg)) + [None]:
            e = m.start() if m else len(seg)
            if e > last:
                gap = seg[last:e]
                out.append(gap)
                toks.append({"src": [s0 + last, s0 + e], "out": [pos, pos + len(gap)], "kind": _kind(gap, gap)})
                pos += len(gap)
            if m:
                w = apply_standard_pronunciation(m.group(0), level=mode, allow=d["g2p_allow"])
                out.append(w)
                toks.append({"src": [s0 + m.start(), s0 + m.end()], "out": [pos, pos + len(w)],
                             "kind": "word"})
                pos += len(w)
                last = m.end()
    return "".join(out), toks


def finish_spoken(display: str, base: str, *, mode: str | None = None, dict_path: Path | None = None) -> str:
    """이미 숫자가 읽기로 바뀐 base(예: stats_longform.common.tts_text 결과)에 사전·G2P 단계만 얹는다. mode=off 면 base 그대로."""
    mode = mode if mode in MODES else default_mode()
    if mode == "off":
        return base
    return _finish(display, base, mode, _load_dict(dict_path))[0]


# ---------------------------------------------------------------- 공개 API
def to_spoken(display: str, *, mode: str | None = None, profile: str | None = None,
              dict_path: Path | None = None) -> str:
    mode = mode if mode in MODES else default_mode()
    with _pron_path(dict_path):
        return _run_pipeline(display, mode, dict_path)[0]


def _kind(src: str, out: str) -> str:
    if re.search(r"\d", src) and "월" in src:
        return "date"
    if re.search(r"\d", src):
        return "num"
    if re.search(r"[A-Za-z]", src):
        return "abbr"
    if not re.search(r"[가-힣A-Za-z0-9]", src):
        return "punct"
    return "word"


def _tokens(display: str, spoken: str) -> list[dict]:
    """display↔spoken 코드포인트 오프셋 대응. 바뀐 구간은 낱말(공백) 경계까지 넓혀 한 토큰으로 묶는다."""
    sm = difflib.SequenceMatcher(None, display, spoken, autojunk=False)
    regions: list[list[int]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if regions and i1 <= regions[-1][1] and j1 <= regions[-1][3]:
            regions[-1][1], regions[-1][3] = i2, j2
        else:
            regions.append([i1, i2, j1, j2])
    prev_i = prev_j = 0
    for r in regions:                                   # 공통 글자만큼 앞뒤로 넓혀 낱말 단위로 맞춘다
        while r[0] > prev_i and r[2] > prev_j and display[r[0] - 1] == spoken[r[2] - 1] and not display[r[0] - 1].isspace():
            r[0] -= 1
            r[2] -= 1
        prev_i, prev_j = r[1], r[3]
    for n, r in enumerate(regions):
        lim_i = regions[n + 1][0] if n + 1 < len(regions) else len(display)
        lim_j = regions[n + 1][2] if n + 1 < len(regions) else len(spoken)
        while r[1] < lim_i and r[3] < lim_j and display[r[1]] == spoken[r[3]] and not display[r[1]].isspace():
            r[1] += 1
            r[3] += 1
    toks, ci, cj = [], 0, 0
    for i1, i2, j1, j2 in regions:
        if i1 > ci or j1 > cj:
            toks.append({"src": [ci, i1], "out": [cj, j1], "kind": _kind(display[ci:i1], spoken[cj:j1])})
        toks.append({"src": [i1, i2], "out": [j1, j2], "kind": _kind(display[i1:i2], spoken[j1:j2])})
        ci, cj = i2, j2
    if ci < len(display) or cj < len(spoken):
        toks.append({"src": [ci, len(display)], "out": [cj, len(spoken)], "kind": _kind(display[ci:], spoken[cj:])})
    return [t for t in toks if t["src"][1] > t["src"][0] or t["out"][1] > t["out"][0]]


def to_spoken_with_map(display: str, *, mode: str | None = None, profile: str | None = None,
                       dict_path: Path | None = None) -> dict:
    mode = mode if mode in MODES else default_mode()
    with _pron_path(dict_path):
        spoken, toks = _run_pipeline(display, mode, dict_path)
    warnings = []
    v = verify(display, spoken)
    if not v["ok"]:
        warnings.append({"code": "verify_failed", "detail": json.dumps({k: v[k] for k in ("numbers", "dates", "latin")},
                                                                       ensure_ascii=False)})
    return {"schema": SCHEMA, "display": display, "spoken": spoken, "mode": mode,
            "tokens": toks if toks is not None else _tokens(display, spoken), "warnings": warnings}


def to_gate(display: str, **kw) -> str:
    """게이트·자막용: 화면 표기 그대로(숫자는 아라비아 유지). 발음 교정은 spoken 에만 있다."""
    return display


def spoken_offset(tokens: list[dict], pos: int) -> int:
    """display 오프셋 → spoken 오프셋(토큰 안은 비례). edge_words 자막 매핑용."""
    for t in tokens:
        a, b = t["src"]
        if a <= pos <= b:
            c, d = t["out"]
            if b == a:
                return c
            return int(round(c + (d - c) * (pos - a) / (b - a)))
    return tokens[-1]["out"][1] if tokens else pos


def verify(display: str, spoken: str) -> dict:
    nums = guard.verify_numbers_preserved(display, spoken)
    missing = list(nums["missing"])
    date_missing = []
    for m, _y, mon, day in guard._date_matches(display):
        if guard._date_found(_y, mon, day, spoken):
            continue
        alias = [k for k, v in MONTH_ALIASES.items() if mon in v]
        dd = DATE_DAY.get(day) or guard._read_number(str(day)) + "일"
        if not any(re.search(rf"{a}\s*{re.escape(dd)}", spoken) for a in alias):
            date_missing.append(m.group(0).strip())
    # 시비월(11·12월)·표 날짜는 별칭 검사로 이미 통과했으니, 숫자 누락 중 그 날짜의 숫자는 뺀다
    ok_dates = {m.group(0) for m, _y, mon, day in guard._date_matches(display)} - set(date_missing)
    for t in ok_dates:
        for n in re.findall(r"\d+", t):
            if n in missing:
                missing.remove(n)
    for m in _MD.finditer(display):                    # '12월'만 있는 경우도 별칭 인정
        mon = int(m.group(1))
        for a in (k for k, v in MONTH_ALIASES.items() if mon in v):
            if a in spoken and m.group(1) in missing and not m.group(2):
                missing.remove(m.group(1))
    latin = re.findall(r"[A-Za-z]{2,}", spoken)
    return {"ok": not missing and not date_missing and not latin,
            "numbers": missing, "dates": date_missing, "latin": latin}
