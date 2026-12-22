"""ref_pipeline 노이즈 필터(2026-12-23 실수집 근거): 광고(`15초`·`広告`), 동일 제목 복붙 중복(`P-1026` 3건), 비한국·비영어·비일본 스팸.
순수 함수만. 네트워크·DB 없음. ref_trends.collect(키워드)·ref_batch.pick(영상 제목)이 호출한다."""
from __future__ import annotations
import re
import unicodedata

AD_WORDS = re.compile(r"(광고|유료\s*광고|협찬|제작\s*지원|sponsored|#ad\b|#pr\b|\[ad\]|広告|提供|スポンサー|タイアップ|プロモーション)", re.I)
AD_SPOT = re.compile(r"((編|편|CM|광고|스팟|スポット)\s*\d{1,3}\s*(秒|초|sec)|\d{1,3}\s*(秒|초)\s*(CM|광고|스팟|スポット|편|編))", re.I)
ALLOWED_SCRIPTS = ("HANGUL", "CJK", "HIRAGANA", "KATAKANA", "LATIN")
SPAM_RATIO = 0.3


def _script(ch: str) -> str:
    try:
        return unicodedata.name(ch).split(" ")[0]
    except ValueError:
        return ""


def foreign_ratio(text) -> float:
    """글자(문자 범주 L*) 중 한글·한자·가나·라틴 밖 문자 비율(키릴·아랍·태국·데바나가리 등)."""
    letters = [c for c in str(text or "") if unicodedata.category(c).startswith("L")]
    if not letters:
        return 0.0
    bad = sum(1 for c in letters if _script(c) not in ALLOWED_SCRIPTS)
    return bad / len(letters)


def norm_title(text) -> str:
    """중복 비교용: 소문자·공백/기호/이모지 제거. 끝의 `P-1026` 식 일련번호도 같은 글로 본다."""
    t = re.sub(r"[\s_\-]*\b[a-z]{1,2}[\s\-_]?\d{2,6}\s*$", "", str(text or "").lower().strip(), flags=re.I) or str(text or "").lower()
    return "".join(c for c in t if unicodedata.category(c)[0] in "LN")


def noise_reason(text) -> str | None:
    """노이즈면 사유 문자열, 아니면 None."""
    t = str(text or "").strip()
    if not t:
        return "빈 값"
    if AD_WORDS.search(t) or AD_SPOT.search(t):
        return "광고"
    if foreign_ratio(t) >= SPAM_RATIO:
        return "비한국·비영어 스팸"
    return None


def drop_duplicate_titles(items, key="title") -> list:
    """같은 정규화 제목은 첫 건만 남긴다(dict 목록)."""
    seen, out = set(), []
    for it in items or []:
        n = norm_title(it.get(key) if isinstance(it, dict) else it)
        if n and n in seen:
            continue
        seen.add(n)
        out.append(it)
    return out
