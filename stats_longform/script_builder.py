"""대본 생성기 — 챕터별 스토리텔링 대본 + 장면(차트/숫자 카드/배경) 배치 → episodes/<ep>/script.json

LLM 순서 (--llm 으로 바꿀 수 있음):
  ollama:qwen2.5:14b  →  gemini:gemini-3.5-flash  →  gemini:gemini-3.5-flash-lite  →  ollama:(설치된 다른 모델)
설치 안 된 Ollama 모델·키 없는 Gemini 는 건너뛴다.

사실 조작 방지:
  - LLM 은 '문장'과 '장면 id' 만 쓴다. 화면의 숫자·차트 값은 전부 episode.json 의 고정 시드에서 나온다.
  - 대본 속 숫자는 episode.json "allowed_numbers"(사실·파생값·연도)에 없으면 불합격 → 오류를 알려 주고 다시 쓰게 한다.
  - 영어 혼입·'링크'·번역투(studio/guards.py)·분량·차트 누락도 검사한다.

  python stats_longform/script_builder.py --ep stats_01_wealth_gap              # 생성
  python stats_longform/script_builder.py --ep stats_01_wealth_gap --check      # 손으로 고친 script.json 재검사
  python stats_longform/script_builder.py --ep stats_01_wealth_gap --only c3    # 한 챕터만 다시
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (bad_numbers, has_english, load_episode, nchars, script_path)  # noqa: E402

OLLAMA = "http://127.0.0.1:11434"
DEFAULT_CHAIN = ["ollama:qwen2.5:14b", "gemini:gemini-3.5-flash", "gemini:gemini-3.5-flash-lite", "ollama:*"]
TRIES_PER_BACKEND = 3
LEN_TOL = (0.75, 1.4)          # 챕터 목표 분량(공백 제외) 대비 허용 범위
BEAT_MAX = 150                 # 한 장면 문장 최대 글자(공백 제외)


# --------------------------------------------------------------------- 검증
def _guards():
    try:
        from studio import guards
        return guards
    except Exception:
        return None


HANGUL_NUM = re.compile(r"[일이삼사오육칠팔구십백천]+억|[일이삼사오육칠팔구십백천]+만\s?원|퍼센트"
                        r"|[영일이삼사오육칠팔구]\s?점\s?[영일이삼사오육칠팔구]+\s?(?:배|%)")
# 사실과 반대 방향의 말 (1호기 기준: 소득·근로소득은 '늘었지만 아주 조금'이다)
WRONG_DIRECTION = re.compile(r"(월급|임금|소득|지갑)[^.?!]{0,12}(줄어|줄었|감소|얇아|깎)")


def _overlap(a: str, b: str, n: int = 15) -> bool:
    a, b = re.sub(r"\s", "", a), re.sub(r"\s", "", b)
    return any(a[i:i + n] in b for i in range(0, max(0, len(a) - n + 1)))


def validate_chapter(ch: dict, outline: dict, ep: dict, prev_tail: str = "") -> list[str]:
    errs: list[str] = []
    beats = ch.get("beats")
    if not isinstance(beats, list) or len(beats) < 4:
        return ["beats 는 4개 이상의 목록이어야 합니다."]
    allowed_vis = set(outline["visuals"])
    used = set()
    g = _guards()
    for i, b in enumerate(beats, 1):
        t = str(b.get("text", "")).strip()
        v = str(b.get("visual", "")).strip()
        if not t:
            errs.append(f"{i}번 장면: text 가 비었습니다.")
            continue
        if v not in allowed_vis:
            errs.append(f"{i}번 장면: visual '{v}' 은 허용 목록에 없습니다. 허용: {sorted(allowed_vis)}")
        used.add(v)
        bad = bad_numbers(t, ep["allowed_numbers"])
        if bad:
            errs.append(f"{i}번 장면: 사실 목록에 없는 숫자 {bad} — 주어진 사실의 숫자만 쓰세요: \"{t[:40]}…\"")
        if has_english(t):
            errs.append(f"{i}번 장면: 영어를 쓰지 마세요: \"{t[:40]}…\"")
        if "링크" in t:
            errs.append(f"{i}번 장면: '링크' 대신 '설명란과 고정댓글'이라고 쓰세요.")
        if g:
            tr = g.translationese(t)
            if tr:
                errs.append(f"{i}번 장면: 번역투 표현 {tr} 를 자연스러운 말로 바꾸세요.")
        if nchars(t) > BEAT_MAX:
            errs.append(f"{i}번 장면: 너무 깁니다({nchars(t)}자). {BEAT_MAX}자 이하로 나누세요.")
        if HANGUL_NUM.search(t):
            errs.append(f"{i}번 장면: 숫자를 한글로 풀어 쓰지 마세요('{HANGUL_NUM.search(t).group(0)}' → 5억, 5.6% 처럼 "
                        f"아라비아 숫자와 %): \"{t[:40]}…\"")
        if WRONG_DIRECTION.search(t):
            errs.append(f"{i}번 장면: 소득·월급은 줄지 않았습니다(가구 소득 2.1%, 근로소득 0.7% 증가). "
                        f"'거의 제자리', '조금밖에 안 늘었다'로 바꾸세요: \"{t[:40]}…\"")
        if prev_tail and _overlap(t, prev_tail):
            errs.append(f"{i}번 장면: 앞 챕터 마지막 문장을 그대로 반복했습니다. 새 문장으로 쓰세요.")
    for w in outline.get("must_include", []):
        if not any(w in str(b.get("text", "")) for b in beats):
            errs.append(f"'{w}' 라는 말을 반드시 넣으세요 (마무리 안내).")
    for v in allowed_vis:
        if v.startswith("chart:") and v not in used:
            errs.append(f"차트 '{v}' 를 이 챕터에서 최소 한 번 visual 로 쓰세요.")
    total = sum(nchars(str(b.get("text", ""))) for b in beats)
    lo, hi = int(outline["target_chars"] * LEN_TOL[0]), int(outline["target_chars"] * LEN_TOL[1])
    if not lo <= total <= hi:
        errs.append(f"분량이 {total}자(공백 제외)입니다. {lo}~{hi}자로 맞추세요 (목표 {outline['target_chars']}자).")
    return errs


def validate_script(sc: dict, ep: dict) -> list[str]:
    outl = {o["id"]: o for o in ep["outline"]}
    errs, prev_tail = [], ""
    for ch in sc["chapters"]:
        errs += [f"[{ch['id']}] {e}" for e in validate_chapter(ch, outl[ch["id"]], ep, prev_tail)]
        prev_tail = " ".join(b["text"] for b in ch["beats"][-2:])
    return errs


# --------------------------------------------------------------------- 프롬프트
SYSTEM = """당신은 유튜브 경제 교양 채널 '숫자로 읽는 세상'의 대본 작가입니다.
16:9 롱폼(12~15분) 영상의 내레이션을 씁니다. 시청자는 경제 지식이 많지 않은 20~50대 한국인입니다.

문체 규칙
- 실제 사람이 말하듯 짧은 구어체 존댓말(~요, ~죠, ~습니다를 자연스럽게 섞기). 한 문장은 되도록 30자 안팎.
- 질문을 던지고, 일상 비유(월급날, 장바구니, 아파트 관리비 같은)로 숫자를 풀어 주는 스토리텔링.
- AI 번역투 금지: '~을 통해', '~측면에서', '~제공합니다', '~할 수 있습니다', '~에 있어서', '혁신적인'.
- 영어 단어·알파벳 금지. '링크'라는 말 금지.
- 숫자는 아라비아 숫자 + 단위로, 주어진 사실에 나온 표기 그대로 쓴다(예: 4억 9,700만 원, 5.6%, 0.633, 5.8배).
- 주어진 사실·파생값에 없는 숫자, 연도, 퍼센트, 금액을 절대 지어내지 않는다. 다른 나라 통계나 과거 연도 수치도 쓰지 않는다.
  숫자가 필요 없으면 '절반 가까이', '열 집 중 한 집'처럼 말로 표현한다. 가상의 예시 금액(천만 원, 백만 원 같은)도 만들지 않는다.
- 숫자를 한글로 풀어 쓰지 않는다(오억 구천사백만 원 X → 5억 9,400만 원 O, 오 점 육 퍼센트 X → 5.6% O).
- 사실의 방향을 바꾸지 않는다: 소득·월급은 '줄어든' 것이 아니라 '아주 조금 늘었다'(가구 소득 2.1%, 근로소득 0.7%).
- 투자 권유·특정 정당/정책 지지 금지. 원인 설명은 주어진 사실에서 자연스럽게 이어지는 일반적인 설명만.

출력 형식: JSON 하나만. {"beats": [{"text": "내레이션 1~3문장", "visual": "허용된 장면 id"}, ...]}
- 한 beat 는 화면 한 장면입니다. text 는 공백 제외 60~110자(2~3문장).
- visual 은 반드시 허용 목록 안에서 고르고, 같은 visual 을 연달아 쓰지 마세요.
- 'chart:...' 장면은 그 차트가 보여 주는 숫자를 설명하는 문장과 짝지으세요. 허용 목록의 모든 chart 를 최소 한 번 씁니다.
"""


def chapter_prompt(ep: dict, outline: dict, prev_tail: str, errors: list[str] | None, draft: dict | None = None) -> str:
    facts = {f["id"]: f["text"] for f in ep["facts"] + ep["derived"]}
    use = "\n".join(f"- {facts[k]}" for k in outline["facts"])
    allf = "\n".join(f"- {f['text']}" for f in ep["facts"] + ep["derived"])
    charts = ep["charts"]
    vis_desc = []
    for v in outline["visuals"]:
        kind, vid = v.split(":", 1)
        if kind == "chart":
            vis_desc.append(f"- {v}: 차트 '{charts[vid]['title']}'")
        elif kind == "stat":
            s = ep["stats"][vid]
            vis_desc.append(f"- {v}: 큰 숫자 카드 '{s['label']} {s['value']}'")
        else:
            vis_desc.append(f"- {v}: 분위기 배경 사진(숫자 없음)")
    p = f"""영상 주제: {ep['topic']}
출처: {ep['source']}

[이번 챕터] {outline['title']} (id: {outline['id']})
쓸 내용: {outline['brief']}
목표 분량: 공백 제외 약 {outline['target_chars']}자 — beats 10~13개, beat 마다 공백 제외 60~100자. 짧게 쓰면 불합격입니다.

[이 챕터에서 주로 쓸 사실]
{use}

[전체 사실·파생값 — 이 밖의 숫자는 금지]
{allf}

[허용 장면 id]
{chr(10).join(vis_desc)}
"""
    if prev_tail:
        p += (f"\n[바로 앞 챕터의 마지막 말 — 흐름만 이어받고, 이 문장들을 반복하지 말고 새 문장으로 시작하세요]\n"
              f"{prev_tail}\n")
    if outline.get("must_include"):
        p += f"\n[반드시 들어갈 말] {', '.join(outline['must_include'])}\n"
    if errors:
        p += "\n[직전 원고의 문제 — 반드시 고쳐서 다시 쓰세요]\n" + "\n".join(f"- {e}" for e in errors[:12]) + "\n"
    if draft and errors and any("분량" in e for e in errors):
        n = sum(nchars(b["text"]) for b in draft["beats"])
        tgt = outline["target_chars"]
        how = ("늘리는 방법: beat 를 10~13개로 늘리고, 숫자마다 '그게 우리 생활에서 무슨 뜻인지' 비유와 질문을 한두 문장 더하세요. "
               if n < tgt else
               f"줄이는 방법: beat 를 {max(5, round(tgt / 60))}개 정도로 줄이고, 겹치는 설명·수식어를 빼고 한 beat 를 한두 문장으로. ")
        p += (f"\n[직전 원고 — 좋은 문장은 살리고 분량을 공백 제외 {tgt}자로 {'늘리' if n < tgt else '줄이'}세요. 지금 {n}자]\n"
              + how + "새 숫자는 넣지 마세요.\n" + json.dumps({"beats": draft["beats"]}, ensure_ascii=False) + "\n")
    return p


# --------------------------------------------------------------------- LLM 백엔드
def _post(url: str, body: dict, headers: dict | None = None, timeout: float = 300) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def ollama_models() -> list[str]:
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=5) as r:
            return [m["name"] for m in json.loads(r.read())["models"]]
    except Exception:
        return []


def call_ollama(model: str, system: str, user: str) -> str:
    j = _post(OLLAMA + "/api/chat", {"model": model, "stream": False, "format": "json", "think": False,
                                     "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                                     "options": {"temperature": 0.7, "num_ctx": 8192, "num_predict": 4096}}, timeout=900)
    return j["message"]["content"]


def gemini_key() -> str | None:
    try:
        from studio.env import get, load_env
        load_env()
        return get("GEMINI_API_KEY")
    except Exception:
        return None


def call_gemini(model: str, system: str, user: str) -> str:
    key = gemini_key()
    if not key:
        raise RuntimeError("GEMINI_API_KEY 없음 (studio/.env)")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.8, "responseMimeType": "application/json", "maxOutputTokens": 8192}}
    try:
        j = _post(url, body, {"x-goog-api-key": key}, timeout=300)
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")[:300].replace(key, "***")
        raise RuntimeError(f"Gemini HTTP {e.code}: {msg}") from None
    return "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"])


def resolve_chain(chain: list[str], log=print) -> list[tuple[str, str]]:
    installed = ollama_models()
    out: list[tuple[str, str]] = []
    for item in chain:
        kind, model = item.split(":", 1)
        if kind == "ollama":
            if model == "*":
                for m in installed:
                    if ("ollama", m) not in out:
                        out.append(("ollama", m))
            elif model in installed or f"{model}:latest" in installed:
                out.append(("ollama", model))
            else:
                log(f"[script] Ollama 모델 {model} 미설치 → 건너뜀")
        elif kind == "gemini":
            if gemini_key():
                out.append(("gemini", model))
            else:
                log("[script] GEMINI_API_KEY 없음 → Gemini 건너뜀")
    return out


def parse_json(raw: str) -> dict:
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
    m = re.search(r"\{.*\}", raw, re.S)
    j = json.loads(m.group(0) if m else raw)
    if isinstance(j, list):
        j = {"beats": j}
    return j


def clean_beats(beats: list) -> list[dict]:
    out = []
    for b in beats:
        if not isinstance(b, dict):
            continue
        t = re.sub(r"\s+", " ", str(b.get("text", ""))).strip()
        t = t.replace("+", "")            # '+5.6%' 같은 기호는 말로 읽지 않는다
        t = re.sub(r"(\d)\s+(억|만|원|%|배|년)", r"\1\2", t)   # '5 억 9,400 만' → '5억 9,400만'
        out.append({"text": t, "visual": str(b.get("visual", "")).strip()})
    return out


def write_chapter(ep: dict, outline: dict, prev_tail: str, backends: list[tuple[str, str]], log=print) -> tuple[dict, str]:
    last_errs: list[str] | None = None
    best: tuple[int, dict, str] | None = None
    for kind, model in backends:
        errs, draft = None, None
        for k in range(1, TRIES_PER_BACKEND + 1):
            t0 = time.time()
            try:
                user = chapter_prompt(ep, outline, prev_tail, errs, draft)
                raw = call_ollama(model, SYSTEM, user) if kind == "ollama" else call_gemini(model, SYSTEM, user)
                ch = {"id": outline["id"], "beats": clean_beats(parse_json(raw).get("beats", []))}
            except Exception as e:
                log(f"[script] {outline['id']} {kind}:{model} 시도 {k} 실패: {type(e).__name__}: {str(e)[:90]}")
                if "HTTP 4" in str(e):
                    break                                  # 모델 없음/한도 → 다음 백엔드
                if "HTTP 503" in str(e):
                    time.sleep(8 * k)                      # 일시 과부하 → 잠깐 쉬었다가
                continue
            errs = validate_chapter(ch, outline, ep, prev_tail)
            draft = ch
            n = sum(nchars(b["text"]) for b in ch["beats"])
            log(f"[script] {outline['id']} {kind}:{model} 시도 {k}: {len(ch['beats'])}장면 {n}자, 문제 {len(errs)}건 "
                f"({time.time() - t0:.0f}s)")
            if not errs:
                return ch, f"{kind}:{model}"
            for e in errs[:4]:
                log(f"         - {e}")
            rank = (any("분량" not in e for e in errs), len(errs))   # 분량만 어긋난 원고를 우선
            if best is None or rank < best[0]:
                best = (rank, ch, f"{kind}:{model}")
            last_errs = errs
    if best and not best[0][0]:
        n = sum(nchars(b["text"]) for b in best[1]["beats"])
        if outline["target_chars"] * 0.6 <= n <= outline["target_chars"] * 2.0:
            log(f"[script] 경고: {outline['id']} 분량만 어긋남({n}자, 목표 {outline['target_chars']}자) "
                f"— 가장 나은 원고({best[2]})를 씁니다.")
            return best[1], best[2]
    raise RuntimeError(f"챕터 {outline['id']} 를 규칙에 맞게 쓰지 못했습니다. 마지막 문제: {last_errs}")


def build(ep_id: str, chain: list[str], only: set[str] | None = None, log=print) -> dict:
    ep = load_episode(ep_id)
    backends = resolve_chain(chain, log)
    if not backends:
        raise RuntimeError("쓸 수 있는 LLM 이 없습니다 (Ollama 실행 또는 GEMINI_API_KEY 필요).")
    log(f"[script] LLM 순서: {', '.join(f'{k}:{m}' for k, m in backends)}")
    old = None
    if only and script_path(ep_id).exists():
        old = json.loads(script_path(ep_id).read_text(encoding="utf-8"))
    chapters, used = [], {}
    prev_tail = ""
    for o in ep["outline"]:
        if only and o["id"] not in only and old:
            ch = next(c for c in old["chapters"] if c["id"] == o["id"])
        else:
            ch, by = write_chapter(ep, o, prev_tail, backends, log)
            used[o["id"]] = by
            ch = {"id": o["id"], "title": o["title"], "card": o["card"], "bg": o["bg"], "beats": ch["beats"]}
        chapters.append(ch)
        prev_tail = " ".join(b["text"] for b in ch["beats"][-2:])
    title, scored = pick_title(ep["title_candidates"])
    sc = {"id": ep["id"], "series": ep["series"], "topic": ep["topic"], "source": ep["source"],
          "title": title, "title_scores": scored, "llm": {**(old or {}).get("llm", {}), **used},
          "chapters": chapters,
          "chars": sum(nchars(b["text"]) for c in chapters for b in c["beats"])}
    errs = validate_script(sc, ep)
    hard = [e for e in errs if "분량" not in e]       # 분량은 경고 (write_chapter 가 이미 허용 범위를 확인)
    for e in errs:
        if e not in hard:
            log(f"[script] 경고: {e}")
    if hard:
        raise RuntimeError("최종 검사 실패: " + "; ".join(hard))
    script_path(ep_id).write_text(json.dumps(sc, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[script] 저장 {script_path(ep_id)} — {len(chapters)}챕터, {sc['chars']}자(공백 제외), 제목: {title}")
    return sc


def pick_title(cands: list[str]) -> tuple[str, list]:
    g = _guards()
    if g:
        return g.pick_title(cands)
    return cands[0], [(0, c) for c in cands]


def main() -> None:
    ap = argparse.ArgumentParser(description="통계 롱폼 대본 생성")
    ap.add_argument("--ep", required=True)
    ap.add_argument("--llm", default=",".join(DEFAULT_CHAIN), help="쉼표로 구분한 백엔드 순서")
    ap.add_argument("--only", default=None, help="다시 쓸 챕터 id (쉼표)")
    ap.add_argument("--check", action="store_true", help="기존 script.json 검사만")
    a = ap.parse_args()
    if a.check:
        ep = load_episode(a.ep)
        sc = json.loads(script_path(a.ep).read_text(encoding="utf-8"))
        errs = validate_script(sc, ep)
        n = sum(nchars(b["text"]) for c in sc["chapters"] for b in c["beats"])
        print(f"[check] {len(sc['chapters'])}챕터 {n}자 — 문제 {len(errs)}건")
        for e in errs:
            print("  -", e)
        sys.exit(1 if errs else 0)
    build(a.ep, [x.strip() for x in a.llm.split(",") if x.strip()], set(a.only.split(",")) if a.only else None)


if __name__ == "__main__":
    main()
