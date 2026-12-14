"""script_builder — 챕터별 한국어 스토리텔링 대본 + 차트 데이터 JSON.

LLM 우선순위: Ollama qwen2.5:14b → (미설치 시) qwen3:14b → gemma4:12b → Gemini API(GEMINI_API_KEY).
차트 데이터는 고정 시드(episodes_01.FACTS)에서만 만든다 — LLM 은 숫자를 새로 만들 수 없고, 대본의 숫자는 ALLOWED_NUMBERS 로 검수한다.

  python -m stats_longform.script_builder [--out work/stats_01/script.json] [--chapters ch1,ch2]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLLAMA = "http://127.0.0.1:11434"
OLLAMA_CHAIN = ["qwen2.5:14b", "qwen3:14b", "gemma4:12b"]
CHAPTER_CHARS = (560, 760)      # 챕터당 글자 수 목표 → 5챕터 합계 약 3,000~3,500자
BANNED = ["을 통해", "측면에서", "제공합니다", "에 대해 알아보", "살펴보겠습니다", "결론적으로", "링크", "다음 파트", "다음 챕터", "다음 영상", "다음엔", "다음으로는",
          "고령층", "청년층", "노년층", "MZ", "집값", "부동산", "세금", "정부", "정책"]   # 뒤쪽 = 팩트에 없는 주장 방지

# #319 — '경제 알려주는 달동이'식 사건·인물 스토리텔링 4단계(2026-12-15 주열님 확정)
STORY_RULES = (
    "① 훅: 첫 두 문장 안에 숫자 하나와 대비 한 마디를 넣는다. 예) 직원 두 명이 회사를 떠났어요. 그런데 350조가 같이 사라졌죠.",
    "② 인물·사건: 팩트에 이름이 있는 공인 1~2명과 그들이 한 선택을 장면처럼 말한다. 대사·따옴표·추측·팩트에 없는 행동은 쓰지 않는다.",
    "③ 과거 비유: 잘 알려진 과거 사례 1개(노키아·야후처럼)를 같은 구조로 견준다. 이 단계에서는 새 숫자를 말하지 않는다.",
    "④ 마무리 질문: 시청자에게 질문 1개와 스스로 점검할 행동 1개. 겁주기·전망·해결책 단정은 쓰지 않는다.",
)


def story_stage(ch_id: str) -> str:
    """챕터별 스토리 단계 안내(기존 호출부는 쓰지 않아도 된다)."""
    return {"ch1": "①훅·②인물", "ch5": "④질문"}.get(ch_id, "③비유" if ch_id in ("ch2", "ch3", "ch4") else "")


SYSTEM = ("너는 한국 경제 유튜브 채널 '숫자로 읽는 세상'의 대본 작가다. 쉬운 구어체(~예요/~죠/~입니다 섞기), "
          "문장은 짧게(한 문장 7~30자 위주), 생활 비유를 쓰고, 번역투(~을 통해, ~측면에서, ~제공합니다)·영어 단어·이모지·목록 기호·괄호 설명은 쓰지 않는다. "
          "숫자는 '제공된 팩트'에 있는 것만 정확히 그대로 말하고, 새 숫자·새 통계·추정·전망은 절대 만들지 않는다. "
          "문장 끝은 ~요, ~죠, ~입니다 로 통일하고 ~다 체(한다·이다)는 쓰지 않는다. 팩트에 없는 집단(고령층·청년 등)·원인·전망은 쓰지 않는다. 따옴표는 쓰지 않는다. "
          "같은 어미(~입니다·~요·~죠)를 두 문장 연속 쓰지 말고, 10문장마다 질문 한 번과 '그런데' 반전 한 번을 넣는다. "
          "숫자는 한글로 읽기 좋게 쓴다(예: 4억 9,700만 원, 8.8퍼센트, 0.633, 5.8배). 출력은 낭독할 대본 본문만, 제목·머리말 없이.")
SYSTEM = SYSTEM + " " + " ".join(STORY_RULES)


def _post(url: str, payload: dict, timeout: int = 900) -> dict:
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _installed() -> list[str]:
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=5) as r:
            return [m["name"] for m in json.load(r)["models"]]
    except Exception:
        return []


def llm(prompt: str, log=print) -> tuple[str, str]:
    have = _installed()
    for m in OLLAMA_CHAIN:
        if m not in have:
            continue
        try:
            r = _post(OLLAMA + "/api/chat", {"model": m, "stream": False, "think": False,
                     "options": {"temperature": 0.7, "num_ctx": 8192},
                     "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]})
            t = re.sub(r"<think>.*?</think>", "", r["message"]["content"], flags=re.S).strip()
            if t:
                return t, m
        except Exception as e:
            log(f"  Ollama {m} 실패: {e}")
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        envf = ROOT / "studio" / ".env"
        if envf.exists():
            mm = re.search(r"^GEMINI_API_KEY=(.+)$", envf.read_text(encoding="utf-8"), re.M)
            key = mm.group(1).strip() if mm else None
    if key:
        r = _post(f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}",
                  {"systemInstruction": {"parts": [{"text": SYSTEM}]}, "contents": [{"parts": [{"text": prompt}]}]})
        return r["candidates"][0]["content"]["parts"][0]["text"].strip(), "gemini-2.5-flash"
    raise RuntimeError("사용 가능한 LLM 이 없습니다 (Ollama·Gemini 모두 실패)")


def _norm_num(s: str) -> str:
    return s.replace(",", "").replace(" ", "")


def check_numbers(text: str, allowed: set[str]) -> list[str]:
    """대본 속 숫자 중 허용 목록에 없는 것. '4억 9,700만' 같은 결합 표기는 통째로 검사한다."""
    t = re.sub(r"(\d[\d,]*)\s*억\s*(\d[\d,]*)\s*만", lambda m: f"{m.group(1)}억{m.group(2)}만".replace(",", ""), text)
    bad = []
    for m in re.finditer(r"\d+억\d+만|\d[\d,]*(?:\.\d+)?만?", t):
        n = _norm_num(m.group(0))
        if n not in allowed and n.lstrip("0") not in allowed:
            bad.append(n)
    return sorted(set(bad))


def clean(text: str) -> str:
    text = re.sub(r"[#*`>\-•·]+\s*", "", text)
    text = re.sub(r"\([^)]*\)", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{2,}", "\n", text).strip()


PARTS = [("팩트와 의미를 차근차근 풀어 설명(숫자 위주)", 330, 480),
         ("앞 내용을 이어서, 생활 비유 1개와 '이 숫자의 한계·예외 1개'를 넣어 시청자 입장에서 풀이", 330, 480)]


def dedupe(text: str, prev: list[str]) -> str:
    splitter = r"(?<=[.?!])\s+|\n"
    seen = {re.sub(r"\W", "", x) for t in prev for x in re.split(splitter, t)}
    out = []
    for x in re.split(splitter, text):
        k = re.sub(r"\W", "", x)
        if k and k not in seen:
            seen.add(k)
            out.append(x.strip().strip('"').strip())
    return "\n".join(out)


def build_chapter(ch: dict, idx: int, total: int, facts: dict, log=print) -> dict:
    """로컬 14B 모델은 한 번에 ~340자만 써서 챕터를 2파트로 나눠 이어 쓴다 (총 챕터당 약 600~900자)."""
    from ai_gateway.anti_ai_check import check as ai_check
    from .episodes_01 import ALLOWED_NUMBERS
    from .part_briefs import PART_BRIEFS
    last = idx == total - 1
    pos = "첫 문장은 시청자를 붙잡는 질문이나 놀라운 숫자로 시작" if idx == 0 else "앞 챕터에서 자연스럽게 이어서 시작(인사 금지)"
    end = ("마지막 문장은 '숫자로 읽는 세상'을 넣은 한 줄 마무리와 '자세한 내용은 설명란과 고정댓글'에서 보라는 안내로 끝낸다"
           if last else "마지막 문장은 다음 챕터가 궁금해지게 질문으로 끝낸다")
    texts, models, bad_all = [], [], []
    for pi, (what, lo, hi) in enumerate(PARTS):
        start = pos if pi == 0 else "인사·재소개 없이 앞 파트에 바로 이어서 시작"
        stop = end if pi == len(PARTS) - 1 else "마지막 문장은 다음 파트로 자연스럽게 이어지게"
        base = (f"[채널] 숫자로 읽는 세상 (통계 스토리텔링 15분 롱폼)\n[영상 주제] 순자산 5억 시대, 왜 상위 10%가 47%를 쥐었을까?\n"
                f"[출처] {facts['source']}\n[챕터 {idx + 1}/{total}] {ch['title']} — 파트 {pi + 1}/{len(PARTS)}\n[이 챕터 팩트] {ch['brief']}\n"
                + (f"[앞 파트에서 이미 한 말(반복 금지)] {texts[0][-140:]}\n" if texts else "")
                + f"[이번 파트에서 쓸 내용] {PART_BRIEFS[ch['id']][pi]}\n[규칙] 공백 포함 {lo}~{hi}자. {start}. {stop}. 위 팩트의 숫자만 쓰고 다른 숫자는 만들지 않는다. "
                f"'링크'라는 말은 쓰지 않는다. 문장마다 줄바꿈으로 이어 쓴다.")
        note, text, model, bad = "", "", "", []
        for attempt in range(4):
            p = base + (f"\n[수정 요청] 직전 원고에서 {note} 고쳐서 다시 써라." if note else "")
            text, model = llm(p, log)
            text = dedupe(clean(text), texts)
            bad = check_numbers(text, ALLOWED_NUMBERS)
            banned = [b for b in BANNED if b in text]
            plain = [x for x in re.split(r"(?<=[.?!])\s+", text) if x.endswith("다.") and not re.search(r"(입니다|습니다|했다|있다)\.$", x)]
            if len(plain) > max(2, 0.3 * len(re.split(r"(?<=[.?!])\s+", text))):
                banned.append("~다 체")
            n = len(text.replace("\n", ""))
            note = ""
            if bad:
                note += f"허용되지 않은 숫자 {bad} 를 빼고 "
            if banned:
                note += f"금지 표현/문체 {banned} 을 없애고 "
            if n < lo - 80:
                note += f"분량이 {n}자로 짧으니 {lo}자 이상으로 늘려 "
            if n > hi + 200:
                note += f"분량이 {n}자로 길으니 {hi}자 안팎으로 줄여 "
            log(f"  {ch['id']} 파트{pi + 1} 시도{attempt + 1}: {n}자 · {model}" + (f" · 지적: {note}" if note else " · OK"))
            if not note:
                break
        texts.append(text)
        models.append(model)
        bad_all += bad
    text = "\n".join(texts)
    rep = ai_check(text, full_script=False)
    return {"id": ch["id"], "title": ch["title"], "narration": text, "chars": len(text.replace("\n", "")),
            "scenes": ch["scenes"], "model": models[0], "unverified_numbers": sorted(set(bad_all)),
            "anti_ai": {k: rep.get(k) for k in ("score", "ok", "verdict") if k in rep}}


def build(only: list[str] | None = None, log=print) -> dict:
    from .episodes_01 import CHAPTERS, FACTS
    chs = [c for c in CHAPTERS if not only or c["id"] in only]
    out = [build_chapter(c, i, len(chs), FACTS, log) for i, c in enumerate(chs)]
    return {"episode": "stats_01_wealth_gap", "title": "순자산 5억 시대, 왜 상위 10%가 47%를 쥐었을까?",
            "facts": FACTS, "chapters": out, "total_chars": sum(c["chars"] for c in out)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "work" / "stats_01" / "script.json"))
    ap.add_argument("--chapters")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    s = build(a.chapters.split(",") if a.chapters else None)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장 {a.out} · 총 {s['total_chars']}자")
    return 0


if __name__ == "__main__":
    sys.exit(main())
