"""쇼츠 대본 'AI 티' 감지기 (Phase 42) — 정규식·문장 길이만 쓰는 경량 검수기 (네트워크·GPU 불필요).

규칙 원문: docs/SCRIPT_HUMANIZER_RULES.md (5원칙)
  ① 첫 3초 훅   ② 7~12자 입말   ③ 생활 비유 1개   ④ 단점·예외 1개   ⑤ 시그니처 한 줄 마무리

  python -m ai_gateway.anti_ai_check "요즘 물가 많이 오르셨죠? ..."     # 한 편 검사
  python -m ai_gateway.anti_ai_check --file script.txt
  python -m ai_gateway.anti_ai_check --selftest [--publish]             # 샘플 판별 → anti_ai_check_report.json
  서버: POST /v1/script/check {"text": "...", "full_script"?: true}
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output" / "anti_ai"

# (정규식, 이름, 원칙 번호, 고쳐 쓰는 법)
BANNED: list[tuple[str, str, int, str]] = [
    # ① 첫 3초 훅 — 인사·안부형 시작 (첫 문장에서만 검사)
    # ② 번역투·설명서 문체
    (r"\s수\s?있습니다", "할 수 있습니다", 2, "'~돼요' / '~하면 끝'"),
    (r"결론적으로", "결론적으로", 2, "빼거나 '그래서'"),
    (r"다양한", "다양한", 2, "구체적인 개수나 예 하나"),
    (r"[을를]\s?통해", "~을 통해", 2, "'~로' / '~하면'"),
    (r"측면에서", "~측면에서", 2, "빼고 바로 말하기"),
    (r"제공(합니다|해\s?드립니다)", "제공합니다", 2, "'~줘요' / '~있어요'"),
    (r"에\s?있어서", "~에 있어서", 2, "'~할 때'"),
    (r"혁신적인", "혁신적인", 2, "무엇이 달라졌는지 숫자로"),
    (r"놀라운", "놀라운", 2, "놀라운 '숫자'를 그대로"),
    (r"(살펴|알아)보(겠습니다|도록 하겠습니다|아요)", "알아보겠습니다", 2, "예고 없이 바로 본론"),
    (r"중요(합니다|한 것은)", "중요합니다", 2, "왜 중요한지 장면으로"),
    (r"뿐만\s?아니라", "뿐만 아니라", 2, "'게다가' / 문장 나누기"),
    # ③ 추상 비유
    (r"거대한\s?파도|파도처럼|쓰나미", "거대한 파도", 3, "집·지갑·고무줄 같은 생활 비유"),
    (r"톱니바퀴", "톱니바퀴", 3, "집·지갑·고무줄 같은 생활 비유"),
    (r"롤러코스터|나비\s?효과|빙산의\s?일각|양날의\s?검|폭풍", "추상 비유", 3, "눈에 그려지는 생활 비유 1개"),
    # ④ 나열형
    (r"첫\s?째|둘\s?째|셋\s?째|마지막으로", "첫째·둘째·셋째", 4, "나열 대신 아쉬운 점 1개"),
    # ⑤ 상투적 마무리
    (r"구독(과|하고)?\s?좋아요|좋아요(와|랑)?\s?구독|구독\s?부탁", "구독과 좋아요", 5, "채널 시그니처 한 줄"),
    (r"현명한\s?소비", "현명한 소비", 5, "채널 시그니처 한 줄"),
    (r"지금\s?바로\s?확인", "지금 바로 확인", 5, "'설명란·고정댓글에 있어요'"),
    (r"놓치지\s?마세요", "놓치지 마세요", 5, "채널 시그니처 한 줄"),
    # #233 im-not-ai(v2.5.4) 정합 — 스크립트에서 실제로 나오는 패턴
    (r"로\s?읽(힌다|혀요|힙니다)", "~로 읽힌다", 2, "그 뜻을 바로 말하기"),
    (r"본질적으로", "본질적으로", 2, "빼고 명제로"),
    (r"방어\s?가능(하다|합니다|해요)?", "방어 가능하다", 2, "'지킬 수 있어요' 같은 입말"),
    (r"짚(고|어)\s?(넘어가|보면|보자|볼게요)", "짚고 넘어가", 2, "예고 없이 본론"),
    (r"(핵심|관건|문제)은\s.{0,20}(이다|입니다|예요)", "핵심은 ~이다", 2, "주어-서술 직결"),
    (r"(할|할\s?수\s?있는)\s?(때|시점|순간)입니다", "~할 때입니다", 5, "구체 동사로 단언"),
    (r"다음\s?걸음", "다음 걸음", 2, "'다음에 할 일' 식 입말"),
    (r"(이기|되기)\s?이전에", "~이기 이전에", 3, "평서문으로 (C-8 대구 변종)"),
]
GREETING_HOOK = re.compile(r"^(안녕하세요|여러분|오늘은)|요즘\s?.{0,20}(시죠|셨죠|신가요|죠\?)")
LIFE_SCENE = ("마트", "장바구니", "편의점", "월급", "통장", "지갑", "카드값", "커피", "점심", "출근", "퇴근", "주방",
              "냉장고", "아침", "저녁", "집값", "전세", "월세", "대출", "마늘", "설거지", "라면", "배달", "주유")
CAVEAT = re.compile(r"아쉬운|아쉽|단점|다만|근데|하지만|그런데|주의|조심|가짜|함정|예외|안 맞|별로|흠이")
SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+|\n+")

AVG_LIMIT = 16      # 평균 글자 수(공백 제외) 이 값 초과 → 경고 (목표 7~12)
LONG_LIMIT = 22     # 한 문장 이 값 초과 → 경고

# #238 채널별 예외 — 새 설정으로만 얹는다(BANNED·인사형 훅은 모든 채널 공통). None/"default" = 기존 동작.
CHANNEL_PROFILES: dict[str, dict] = {
    "default": {},
    "shorts_hook": {"skip_first_sentence": True, "avg_limit": 20, "long_limit": 26},
    "product_review": {"memo": True, "avg_limit": 24, "long_limit": 32, "full_script": False},
    "econ_short": {"strict_preserve": True},
    "blog": {"avg_limit": 28, "long_limit": 40},
}


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENT_SPLIT.split(text or "") if s and s.strip()]


def _len(s: str) -> int:
    return len(re.sub(r"[\s.,!?…~\"'·]", "", s))


def check(text: str, full_script: bool | None = None, reference: str | None = None,
          channel: str | None = None) -> dict:
    """대본 1편 검사. full_script=None 이면 4문장 이상일 때 전체 대본으로 보고 ④ 단점 유무까지 본다.
    reference(원문)가 오면 humanize_preserve 로 숫자·인용·서법·대구 보존도 함께 본다."""
    prof = CHANNEL_PROFILES.get(channel or "default", {})
    avg_limit = prof.get("avg_limit", AVG_LIMIT)
    long_limit = prof.get("long_limit", LONG_LIMIT)
    sents = sentences(text)
    if full_script is None and "full_script" in prof:
        full_script = prof["full_script"]
    full = len(sents) >= 4 if full_script is None else bool(full_script)
    issues: list[dict] = []

    def add(level, principle, rule, detail, fix=""):
        issues.append({"level": level, "principle": principle, "rule": rule, "detail": detail, "fix": fix})

    first = sents[0] if sents else ""
    if GREETING_HOOK.search(first):
        add("error", 1, "인사형 훅", first, "숫자나 생활 장면으로 바로 시작")
    elif full and first and not (re.search(r"\d", first) or any(w in first for w in LIFE_SCENE)):
        add("warn", 1, "훅에 숫자·장면 없음", first, "첫 문장에 숫자 또는 생활 장면")
    for pat, name, pr, fix in BANNED:
        for s in sents:
            m = re.search(pat, s)
            if m:
                add("error", pr, name, s, fix)
    if len(re.findall(r"결국", text or "")) >= 2:
        add("warn", 2, "결국 반복", "", "한 번만")
    if len(re.findall(r"(?:가|이)\s?아니라", text or "")) >= 3:
        add("warn", 3, "대구 반복", "", "C-8 대구 반복 — 1회만 남기고 나머지는 평서문(전멸 금지)")
    preserve = None
    if reference is not None:
        from ai_gateway.humanize_preserve import check_preserve
        preserve = check_preserve(reference, text or "", strict=bool(prof.get("strict_preserve")))
        seen = {(i["rule"], i["detail"]) for i in issues}
        issues.extend(i for i in preserve["issues"] if (i["rule"], i["detail"]) not in seen)
    if full and not CAVEAT.search(text or ""):
        add("error", 4, "단점·예외 없음", "", "아쉬운 점이나 가짜 신호 1개를 솔직하게")
    if len(re.findall(r"마치|처럼", text or "")) > 2:
        add("warn", 3, "비유가 여러 개", "", "생활 비유 1개만 끝까지")

    if prof.get("skip_first_sentence"):
        sents = sents[1:]          # 훅 첫 문장은 길이 계산에서만 제외
    lens = [_len(s) for s in sents]
    avg = round(sum(lens) / len(lens), 1) if lens else 0.0
    longest = max(sents, key=_len) if sents else ""
    if avg > avg_limit:
        add("warn", 2, "평균 문장이 김", f"평균 {avg}자", "7~12자 단문으로 쪼개기")
    for s, n in zip(sents, lens):
        if n > long_limit:
            add("warn", 2, "긴 문장", f"{n}자: {s}", "한 호흡에 읽히게 나누기")

    errors = sum(1 for i in issues if i["level"] == "error")
    warns = len(issues) - errors
    score = max(0, 100 - 20 * errors - 7 * warns)
    res = {"verdict": "human" if errors == 0 and score >= 70 else "ai_tone", "score": score,
           "errors": errors, "warnings": warns, "full_script": full,
           "stats": {"sentences": len(sents), "avg_chars": avg, "max_chars": _len(longest) if longest else 0,
                     "longest": longest},
           "issues": issues}
    if preserve is not None:
        res["preserve"] = preserve
    return res


# ── 대본 생성 시스템 지시문 (gemma4:12b / qwen3.5:9b 공통) ──────────────────────────
SIGNATURES = {
    "econ_cartoon": "숫자는 거짓말 안 해요. 읽는 법만 알면 돼요",
    "product_short": "써 보고 괜찮은 것만 가져와요",
}
HUMANIZER_RULES = """[AI 티 빼기 5원칙 — 반드시 지킨다]
1. 첫 문장은 구체적 숫자나 생활 장면으로 바로 시작한다. '요즘 ~하시죠?', '안녕하세요', '여러분' 같은 인사로 시작하지 않는다.
2. 한 문장은 7~12자 안팎의 입말 단문. '~할 수 있습니다', '결론적으로', '다양한', '~을 통해', '~측면에서', '놀라운' 같은 번역투·설명서 말투 금지.
3. 비유는 집·지갑·은행·고무줄·주방처럼 눈에 그려지는 생활 비유 딱 1개만 끝까지 쓴다. '거대한 파도', '톱니바퀴' 같은 추상 비유 금지.
4. '첫째, 둘째, 셋째' 나열 금지. 대신 실제로 아쉬운 점이나 헷갈리기 쉬운 가짜 신호 1개를 솔직하게 말한다.
5. '구독과 좋아요 부탁드립니다', '현명한 소비 하세요', '지금 바로 확인' 으로 끝내지 않는다. 마지막은 채널 시그니처 한 줄로 담백하게 끝낸다.
영어 단어 금지. '링크' 대신 '설명란·고정댓글'."""

PRESERVE_RULES = """[보존 규칙 — im-not-ai v2.5.4 정합]
- 숫자·날짜·단위·고유명사·직접 인용은 글자 그대로 옮긴다. 새 수치·출처·인용을 만들지 않는다.
- 당위('~해야 한다')와 추측('~할 수 있다')의 강도를 바꾸지 않는다.
- 'A가 아니라 B' 대구는 1회까지만 쓴다.
- '~로 읽힌다', '본질적으로', '방어 가능', '짚고 넘어가' 는 쓰지 않는다."""

# #238 로컬 LLM 용 요약(전문 복사 아님) — build_system 이 PRESERVE_RULES 뒤에 붙인다.
PROMPT_SUMMARY = """[AI 말투 8종 — 쓰지 않는다] 로 읽힌다 / 본질적으로 / 방어 가능 / 짚고 넘어가 / 핵심은 ~이다 / ~할 때입니다 / 다음 걸음 / ~이기 이전에
[그 밖] 'A가 아니라 B' 대구는 1회까지 · '~고 ~고' 기계적 병렬 금지 · 번역투(~에 대해·~을 통해·~에 있어서·~측면에서) 금지"""


def build_system(kind: str | None = None, base: str = "", signature: str | None = None) -> str:
    """kind=econ_cartoon|product_short — 5원칙 + 채널 시그니처를 붙인 시스템 지시문."""
    sig = signature or SIGNATURES.get(kind or "", "")
    head = "너는 한국 유튜브 쇼츠 대본 작가다. 실제 사람이 옆에서 말하듯 쓴다."
    parts = [base.strip() or head, HUMANIZER_RULES, PRESERVE_RULES, PROMPT_SUMMARY]
    if sig:
        parts.append(f"마지막 문장(시그니처): \"{sig}\"")
    return "\n".join(parts)


# ── #238 쇼츠 대본 자동 게이트 (경고 로그만 — 차단·예외 없음) ─────────────────────────
def gate_script(text: str, *, job: str = "", channel: str = "default",
                rewritten: str | None = None, log_dir: Path | None = None) -> dict:
    res = {"checked": False, "channel": channel, "verdict": "", "score": 0, "errors": 0, "warnings": 0,
           "rules": [], "used": None, "text": None, "log": None, "note": ""}
    try:
        use, used = text, "original"
        if rewritten:
            from ai_gateway.humanize_preserve import safe_rewrite
            sr = safe_rewrite(text or "", rewritten, kind="econ_cartoon" if channel == "econ_short" else None,
                              channel=channel)
            use, used = sr["text"], sr["used"]
        if not isinstance(use, str) or not use.strip():
            res["note"] = "텍스트 없음"
            return res
        r = check(use, channel=channel, reference=text if (rewritten and used == "rewritten") else None)
        res.update(checked=True, verdict=r["verdict"], score=r["score"], errors=r["errors"],
                   warnings=r["warnings"], rules=sorted({i["rule"] for i in r["issues"]}),
                   used=used, text=use)
        from datetime import datetime
        d = Path(log_dir) if log_dir else OUT
        d.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        f = d / f"script_gate_{now:%Y%m%d}.jsonl"
        row = {"ts": now.isoformat(timespec="seconds"), "job": job, "channel": channel, "verdict": r["verdict"],
               "score": r["score"], "errors": r["errors"], "warnings": r["warnings"], "rules": res["rules"],
               "used": used, "chars": len(use)}
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        res["log"] = str(f)
    except Exception as e:  # 게이트는 어떤 경우에도 호출자를 막지 않는다
        res["note"] = f"gate 오류: {e}"
    return res


# ── 판별 샘플 (selftest / 단위 테스트 공용) ──────────────────────────────────────
SAMPLES: list[dict] = [
    {"id": "ai_econ", "expect": "ai_tone", "text": (
        "요즘 물가가 많이 오르셨죠? 오늘은 금리에 대해 알아보겠습니다. 금리는 경제라는 거대한 톱니바퀴를 움직이는 "
        "중요한 요소입니다. 첫째, 대출 이자가 늘어납니다. 둘째, 소비가 줄어듭니다. 셋째, 다양한 자산 가격이 흔들립니다. "
        "결론적으로 금리를 통해 경제 흐름을 읽을 수 있습니다. 구독과 좋아요 부탁드립니다.")},
    {"id": "ai_product", "expect": "ai_tone", "text": (
        "여러분, 주방에서 마늘 다지기 힘드셨죠? 이 제품은 혁신적인 설계를 통해 놀라운 편리함을 제공합니다. "
        "다양한 채소를 손쉽게 다질 수 있습니다. 지금 바로 확인하시고 현명한 소비 하세요.")},
    {"id": "ai_line_wave", "expect": "ai_tone", "text": "금리 인상은 시장에 거대한 파도처럼 밀려옵니다."},
    {"id": "human_econ", "expect": "human", "text": (
        "대출 3억에 금리 1%p. 한 달 25만 원이 더 나가요. 금리는 고무줄이에요. 당기면 내 지갑이 조여요. "
        "근데 금리 내렸다고 바로 풀리진 않아요. 은행은 천천히 따라와요. 숫자는 거짓말 안 해요. 읽는 법만 알면 돼요.")},
    {"id": "human_product", "expect": "human", "text": (
        "마늘 30알, 3초면 끝나요. 줄 한 번 당기면 다져져요. 칼질 안 해도 돼요. "
        "다만 생강은 섬유질이 걸려요. 써 보고 괜찮은 것만 가져와요.")},
    {"id": "human_line", "expect": "human", "text": "월급날 통장, 사흘 만에 반 토막."},
]


def run_selftest() -> dict:
    rows, ok = [], 0
    for s in SAMPLES:
        r = check(s["text"])
        hit = r["verdict"] == s["expect"]
        ok += hit
        rows.append({"id": s["id"], "expect": s["expect"], "verdict": r["verdict"], "pass": hit, "score": r["score"],
                     "avg_chars": r["stats"]["avg_chars"], "max_chars": r["stats"]["max_chars"],
                     "rules": sorted({i["rule"] for i in r["issues"]}), "text": s["text"]})
    return {"phase": 42, "tool": "ai_gateway.anti_ai_check", "rules_doc": "docs/SCRIPT_HUMANIZER_RULES.md",
            "accuracy": f"{ok}/{len(SAMPLES)}", "all_pass": ok == len(SAMPLES), "samples": rows}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="쇼츠 대본 AI 티 감지기")
    ap.add_argument("text", nargs="?")
    ap.add_argument("--file")
    ap.add_argument("--reference", help="원문(윤문 전) 파일 — --file 과 함께 주면 보존 검사")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--publish", action="store_true", help="드라이브 shorts-queue/rendered/ 에 리포트 복사")
    a = ap.parse_args(argv)
    if a.selftest or a.publish:
        rep = run_selftest()
        OUT.mkdir(parents=True, exist_ok=True)
        out = OUT / "anti_ai_check_report.json"
        out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[anti_ai] 판별 {rep['accuracy']} → {out}")
        if a.publish:
            from ai_gateway.bench import publish
            print("[anti_ai] 드라이브:", publish([out]) or "업로드 생략")
        return 0 if rep["all_pass"] else 1
    text = Path(a.file).read_text(encoding="utf-8") if a.file else (a.text or sys.stdin.read())
    ref = Path(a.reference).read_text(encoding="utf-8") if (a.reference and a.file) else None
    print(json.dumps(check(text, reference=ref), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
