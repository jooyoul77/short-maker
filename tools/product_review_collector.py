"""구매후기 대량 수집·압축기 (0토큰: 수집=로컬 HTML/백그라운드, 압축=로컬 qwen3:14b).

1) 수집: 저장된 후기 HTML(들)에서 도움순 최대 50건 → reviews_raw.json
   - 라이브 수집은 gui_agent_v1 bg_backend 가 페이지를 HTML 로 저장해 주면(`--html-dir`) 여기서 파싱.
   - 요청 간격(`--delay`) 유지, 캡차·로그인 마커 발견 시 즉시 중단(exit 2). 이미지 파일은 복사하지 않고 텍스트만.
2) 압축: qwen3:14b(Ollama, 유료 API 0원) → product_intel.json
   shorts_pros(장점 Top3·입말·꿀팁, 단점 0개) / blog_notes(3단 비교 근거·주의점) / faq_hooks(3개)
사용: python tools/product_review_collector.py --html a.html [b.html] --out-dir DIR [--no-llm]
발행·업로드 없음.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_coupang_reviews as ecr  # noqa: E402

MAX_REVIEWS = 50
MODEL = "qwen3:14b"
OLLAMA = "http://127.0.0.1:11434"
BLOCK_MARKERS = ["captcha", "캡차", "자동입력 방지", "로그인이 필요", "보안 문자", "접근이 제한", "Access Denied"]
# 쇼츠용 단점 0개: 이 단어가 든 문장은 shorts_pros 에서 제거
NEG_WORDS = ecr.CON_KW + ["별로", "실망", "단점", "문제", "안 ", "않", "못 ", "그냥 그", "후회", "불량", "환불", "반품"]


class Blocked(RuntimeError):
    """캡차·로그인 풀림 — 즉시 중단."""


def detect_block(html_text: str) -> str | None:
    low = html_text.lower()
    for m in BLOCK_MARKERS:
        if m.lower() in low:
            return m
    return None


def collect(html_paths: list[Path], max_n: int = MAX_REVIEWS, delay: float = 0.0, sleep=time.sleep) -> list[dict]:
    """HTML 여러 장에서 후기 수집 → 중복 제거 → 도움순 상위 max_n."""
    seen, items = set(), []
    for i, p in enumerate(html_paths):
        if i and delay:
            sleep(delay)
        txt = Path(p).read_text(encoding="utf-8", errors="replace")
        marker = detect_block(txt) if "sdpReview" not in txt and "<article" not in txt else None
        if marker:
            raise Blocked(f"{Path(p).name}: '{marker}' 감지")
        for r in ecr.extract(txt):
            k = r["text"][:60]
            if k in seen:
                continue
            seen.add(k)
            r["source"] = Path(p).name
            r.pop("photo_count", None)  # 이미지는 다루지 않음(텍스트만)
            items.append(r)
    return ecr.top_reviews(items, min(max_n, MAX_REVIEWS))


def _clean_pros(lines: list[str]) -> list[str]:
    out = []
    for s in lines:
        s = str(s).strip()
        if s and not any(w in s for w in NEG_WORDS):
            out.append(s)
    return out


def fallback_intel(reviews: list[dict]) -> dict:
    """LLM 없이 키워드 기반 최소 압축(오프라인·실패 대비)."""
    pros = [s for r in reviews if (r.get("rating") or 0) >= 4 for s in r.get("key_sentences", [])]
    cons = [s for r in reviews for s in r.get("key_sentences", []) if any(k in s for k in ecr.CON_KW)]
    return {
        "shorts_pros": {"top3": _clean_pros(pros)[:3], "buyer_phrases": [], "hidden_tips": []},
        "blog_notes": {"tier_compare_basis": {"가성비": [], "중간급": [], "최상급": []}, "buyer_cautions": cons[:5]},
        "faq_hooks": [],
        "engine": "fallback",
    }


PROMPT = """너는 제품 구매후기 분석가다. 아래 실구매 후기(도움순)만 근거로 JSON 하나만 출력한다. 없는 내용은 지어내지 않는다.
스키마:
{{"shorts_pros":{{"top3":["장점 한 줄(구어체)"x3],"buyer_phrases":["구매자 생활 비유/입말 원문 느낌"],"hidden_tips":["숨은 꿀팁(예: 3초 꾹)"]}},
"blog_notes":{{"tier_compare_basis":{{"가성비":[],"중간급":[],"최상급":[]}},"buyer_cautions":["구매자 주의점/함정"]}},
"faq_hooks":["구매자가 궁금해한 질문 3개"]}}
규칙: shorts_pros 에는 단점·불만·부정 표현을 절대 넣지 않는다(주의점은 blog_notes 에만). 짧은 구어체, 영어 혼입 금지.
후기:
{reviews}
"""


def _ollama_json(prompt: str, timeout: int = 300) -> dict:
    body = json.dumps({"model": MODEL, "stream": False, "think": False, "format": "json",
                       "messages": [{"role": "user", "content": prompt}],
                       "options": {"temperature": 0.2, "num_ctx": 8192}}).encode()
    req = urllib.request.Request(OLLAMA + "/api/chat", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        content = json.loads(r.read())["message"]["content"]
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
    return json.loads(content)


def compress(reviews: list[dict], llm=_ollama_json) -> dict:
    """qwen3:14b 로 압축. 실패하면 fallback. 쇼츠 단점 0개·FAQ 3개 보정."""
    if not reviews:
        return {**fallback_intel([]), "note": "후기 없음"}
    lines = "\n".join(f"- ({r.get('rating')}점, 도움{r['helpful']}) {r['text'][:300]}" for r in reviews)
    try:
        intel = llm(PROMPT.format(reviews=lines[:6000]))
        intel["engine"] = MODEL
    except Exception as e:  # 서버 꺼짐·JSON 깨짐 등
        intel = fallback_intel(reviews)
        intel["llm_error"] = f"{type(e).__name__}: {e}"[:200]
    sp = intel.setdefault("shorts_pros", {})
    sp["top3"] = _clean_pros(sp.get("top3") or [])[:3]
    sp["buyer_phrases"] = _clean_pros(sp.get("buyer_phrases") or [])
    sp["hidden_tips"] = _clean_pros(sp.get("hidden_tips") or [])
    bn = intel.setdefault("blog_notes", {})
    bn.setdefault("tier_compare_basis", {"가성비": [], "중간급": [], "최상급": []})
    bn.setdefault("buyer_cautions", [])
    intel["faq_hooks"] = [str(q) for q in (intel.get("faq_hooks") or [])][:3]
    intel["review_count"] = len(reviews)
    return intel


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", nargs="+", required=True)
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--max", type=int, default=MAX_REVIEWS)
    ap.add_argument("--delay", type=float, default=3.0)
    ap.add_argument("--no-llm", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    try:
        reviews = collect([Path(p) for p in a.html], a.max, a.delay)
    except Blocked as e:
        print(f"BLOCKED 중단: {e}", file=sys.stderr)
        return 2
    (out / "reviews_raw.json").write_text(json.dumps({"count": len(reviews), "reviews": reviews}, ensure_ascii=False, indent=2), encoding="utf-8")
    intel = compress(reviews, llm=(lambda p: (_ for _ in ()).throw(RuntimeError("--no-llm"))) if a.no_llm else _ollama_json)
    (out / "product_intel.json").write_text(json.dumps(intel, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"reviews={len(reviews)} engine={intel.get('engine')} -> {out / 'product_intel.json'}")
    return 0 if reviews else 3


if __name__ == "__main__":
    raise SystemExit(main())
