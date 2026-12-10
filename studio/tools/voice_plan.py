"""화면 표기(display)와 음성 대본(spoken)을 컷 단위로 나눠 매핑을 남긴다 (작업 지시서 #184, 1·2단).

규칙(발음 사전 → number_ko → script_pronounce_guard)을 먼저 적용하고, 애매한 컷만 LLM 에 컷 1개씩 맡긴다.
LLM 결과는 숫자·날짜·영문 검사를 모두 통과할 때만 채택한다.

컷마다 gate = 업로드 게이트·사이드카용 대본(숫자 표기는 예전 그대로, 경제 약어만 정식 명칭).
게이트는 '열여덟 명'·'시월' 같은 읽기를 자막 숫자('18명'·'10월')와 같은 값으로 세지 못해 불합격시키므로
TTS 용 spoken 과 분리한다.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Callable

from studio.core.paths import ROOT
from studio.tools import script_pronounce_guard as guard

SCHEMA = "voice_plan_v1"
RULE_VERSION = "r2"
CUT_SPLIT = r"(?<=[.!?？])\s+|\n+"          # ai_gateway.quality_gate.split_cuts 와 같은 경계 (테스트로 고정)
LONG_CUT = 60
CACHE_DIR = ROOT / "output" / ".cache" / "pronounce"
DEFAULT_SPEAKER = "Sohee"
DEFAULT_INSTRUCT = "밝고 또렷한 홈쇼핑 아나운서 톤, 조금 빠르게"
OLLAMA_MODEL = "qwen3:14b"
PROMPT = ("너는 한국어 뉴스 아나운서 대본 교정기다. 숫자·날짜·단위·고유명사·사실은 절대 바꾸지 말고, "
          "소리 내어 읽을 때 뭉개질 표기만 고쳐라. 출력은 고친 문장 한 줄만, 설명 금지.\n문장: ")


def split_display(narration: str) -> list[str]:
    return [x.strip() for x in re.split(CUT_SPLIT, narration or "") if x.strip()]


def rule_spoken(display: str) -> str:
    from studio.pipeline.number_ko import apply_pronunciation, normalize_tts_text
    from studio.tools.pronunciation_probe import apply_registry    # #189: 프로브가 고른 표기(토큰 전체만)
    text = guard.read_dates_and_decimals(apply_pronunciation(apply_registry(display)))
    return guard.normalize_for_tts(normalize_tts_text(text))


def gate_form(display: str) -> str:
    from studio.pipeline.number_ko import apply_pronunciation, normalize_tts_text
    return guard.expand_econ_abbr(normalize_tts_text(apply_pronunciation(display)))


def join_cuts(parts: list[str]) -> str:
    """공백으로 이어도 컷 수가 유지되면 공백, 아니면(문장부호 없는 줄) 개행."""
    joined = " ".join(parts)
    return joined if len(split_display(joined)) == len(parts) else "\n".join(parts)


def is_ambiguous(display: str, spoken: str) -> bool:
    from studio.pipeline.number_ko import apply_pronunciation
    known = {*guard.EN_ABBR, *guard.UNIT_MAP}
    unknown = any(w not in known for w in re.findall(r"[A-Za-z]{3,}", apply_pronunciation(display)))
    mixed = any((re.search(r"[A-Za-z]", t) and re.search(r"\d", t)) or re.search(r"[가-힣]\d", t)
                for t in display.split())
    return bool(unknown or mixed or re.search(r"[A-Za-z]", spoken) or len(display) > LONG_CUT
                or re.search(r"[()（）/]", display))


def _accept(display: str, rule: str, answer: str) -> bool:
    from ai_gateway.quality_gate import _heard_numbers
    if not answer or len(split_display(answer)) != 1 or not 0.5 <= len(answer) / max(1, len(rule)) <= 1.8:
        return False
    check = guard.guard_cut(display, answer)
    # 아라비아 숫자가 없는 한글 수('삼만')가 바뀐 것도 값으로 잡는다
    return check["ok"] and not check["latin_left"] and _heard_numbers(rule)[0] == _heard_numbers(answer)[0]


def default_llm(prompt: str) -> tuple[str, str] | None:
    """무료 Gemini → 로컬 ollama 1회. 둘 다 실패하면 None (규칙 결과 사용)."""
    try:
        from studio import gemini_text
        r = gemini_text.generate(prompt, max_calls=2)
        if r.get("text"):
            return r["text"], str(r.get("model"))
    except Exception:  # noqa: BLE001
        pass
    try:
        import os

        from ai_gateway.adapters.ollama_text import OllamaTextAdapter
        from ai_gateway.schema import TextRequest
        ad = OllamaTextAdapter(os.environ.get("AI_GATEWAY_OLLAMA", "http://127.0.0.1:11434"))
        res = ad.generate({"id": "local", "ollama_name": OLLAMA_MODEL},
                          TextRequest(model=OLLAMA_MODEL, prompt=prompt, temperature=0.1, max_tokens=512,
                                      timeout_sec=60))
        if res.ok and res.text:
            return res.text, OLLAMA_MODEL
    except Exception:  # noqa: BLE001
        pass
    return None


def build_plan(narration: str, order: dict | None = None, llm: Callable[[str], str] | None = None,
               cache_dir: Path | str | None = None) -> dict:
    """llm=None 이면 기본(Gemini→ollama), llm=False 면 규칙만."""
    order = order or {}
    cache = Path(cache_dir or CACHE_DIR)
    speaker = order.get("speaker") or DEFAULT_SPEAKER
    instruct = order.get("tts_instruct") or DEFAULT_INSTRUCT
    cuts, calls = [], 0
    for n, display in enumerate(split_display(narration), 1):
        key = hashlib.sha256("\x00".join((display, RULE_VERSION, speaker, instruct)).encode("utf-8")).hexdigest()[:16]
        rule = rule_spoken(display)
        spoken, source = rule, "rule"
        if llm is not False and is_ambiguous(display, rule):
            path = cache / f"{key}.json"
            try:
                hit = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                hit = None
            if hit and hit.get("rule") == rule:         # 발음 사전·규칙이 바뀌면 다시 묻는다
                spoken, source = hit["spoken"], hit["source"]
            else:
                calls += 1
                try:
                    got = (llm or default_llm)(PROMPT + rule)
                except Exception:  # noqa: BLE001
                    got = None
                text, model = got if isinstance(got, tuple) else (got, "injected")
                if text:
                    answer = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip().strip('"“”`').strip()
                    if _accept(display, rule, answer):
                        spoken, source = answer, "llm"
                    else:
                        source = "fallback"
                    try:
                        cache.mkdir(parents=True, exist_ok=True)
                        path.write_text(json.dumps({"display": display, "rule": rule, "spoken": spoken,
                                                    "source": source, "model": model}, ensure_ascii=False),
                                        encoding="utf-8")
                    except OSError:
                        pass
                else:                                   # 호출 실패는 캐시하지 않는다
                    source = "fallback"
        cuts.append({"cut": n, "display": display, "spoken": spoken, "gate": gate_form(display),
                     "source": source, "hash": key})
    return {"schema": SCHEMA, "cuts": cuts, "tts_text": " ".join(c["spoken"] for c in cuts), "llm_calls": calls}
