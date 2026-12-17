"""로컬 LLM(Ollama) 교차 검수. 죽어 있으면 None → 결정론 검사만(경고 local_review_unavailable)."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request

from . import config

BASE = "http://127.0.0.1:11434"
MODELS = ("qwen3:14b", "gemma4:12b")


# Meta Llama 등급(높을수록 우선). 3.2 는 1b/3b 뿐이라 3.1 보다 뒤, 그 밖의 llama* 는 5.
LLAMA_TIER = {"llama4": 50, "llama3.3": 40, "llama3.1": 30, "llama3.2": 20, "llama3": 10}
LLAMA_EXCLUDE = ("guard", "vision")        # 'llama' 로 시작해도 검수용이 아닌 변종
_TAGS_CACHE: dict = {}
_LAST_PICK: tuple[str, str] = ("", "none")


def cached_tags() -> list[str] | None:
    """Ollama 태그 목록(프로세스당 1회). 서버가 꺼져 있으면 None."""
    if "tags" not in _TAGS_CACHE:
        try:
            from ai_gateway import registry
            _TAGS_CACHE["tags"] = registry.ollama_tags()
        except Exception:
            _TAGS_CACHE["tags"] = None
    return _TAGS_CACHE["tags"]


def _size_b(tag: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)\s*([bm])", tag.split(":", 1)[1].lower()) if ":" in tag else None
    return 0.0 if not m else float(m.group(1)) * (1 if m.group(2) == "b" else 0.001)


def _llama_rank(name: str):
    base = name.split(":")[0].lower()
    if not base.startswith("llama") or any(x in base for x in LLAMA_EXCLUDE):
        return None            # tinyllama·codellama·llava 는 startswith 로 자동 제외
    return (LLAMA_TIER.get(base, 5), _size_b(name))


def pick_review_model(tags=None, override=None, env=None) -> tuple[str | None, str]:
    """-> (모델명, 사유). override: CLI > BLOG_REVIEW_MODEL > schedule.json review_model. Llama 우선 → qwen3:14b → gemma4:12b."""
    env = os.environ if env is None else env
    ov = override or env.get("BLOG_REVIEW_MODEL")
    if not ov:
        try:
            ov = config.load_schedule().get("review_model")
        except Exception:
            ov = None
    if ov:
        return str(ov), "override"
    tags = cached_tags() if tags is None else tags
    if tags is None:
        return None, "ollama_down"
    ranked = sorted(((r, n) for n in tags if (r := _llama_rank(n))), reverse=True)
    if ranked:
        return ranked[0][1], f"llama:{ranked[0][1]}"
    for want, why in (("qwen3:14b", "fallback:qwen3"), ("gemma4:12b", "fallback:gemma4")):
        hit = next((n for n in tags if n == want or n.startswith(want + "-")), None)
        if hit:
            return hit, why
    return None, "none"


def last_pick() -> tuple[str, str]:
    """가장 최근 review() 가 고른 (모델, source). source: llama|fallback:qwen3|fallback:gemma4|override|none|ollama_down"""
    return _LAST_PICK


def source_key(reason: str) -> str:
    return "llama" if reason.startswith("llama:") else reason


def health(base: str = BASE, opener=urllib.request.urlopen) -> list[str] | None:
    try:
        with opener(base + "/api/tags", timeout=3) as r:
            return [m.get("name", "") for m in json.loads(r.read().decode("utf-8")).get("models", [])]
    except Exception:
        return None


def pick_model(names: list[str]) -> str | None:
    for m in MODELS:
        if any(n == m or n.startswith(m) for n in names):
            return m
    return None


NO_THINK_PREFIX = "/no_think\n"


def wants_no_think(model: str) -> bool:
    """#407: qwen3 계열은 `think: false` 로도 생각 토큰을 먼저 쓴다(#387b 실측). 프롬프트 앞 `/no_think` 가 답을 냈다.
    `BLOG_NO_THINK=0` 으로 끌 수 있다."""
    if os.environ.get("BLOG_NO_THINK", "1").strip().lower() in ("0", "false", "off", "no"):
        return False
    return str(model or "").split(":", 1)[0].lower().startswith("qwen3")


def chat(model: str, system: str, user: str, base: str = BASE, opener=urllib.request.urlopen, timeout: int = 300) -> str:
    body = {"model": model, "stream": False, "think": False, "format": "json",
            "options": {"temperature": 0.1, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if wants_no_think(model) and not str(user).lstrip().startswith(NO_THINK_PREFIX.strip()):
        body["messages"][-1]["content"] = NO_THINK_PREFIX + str(user)
    req = urllib.request.Request(base + "/api/chat", data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    with opener(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))["message"]["content"]


def parse_verdict(text: str) -> dict | None:
    try:
        d = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(d, dict) or d.get("verdict") not in ("pass", "revise"):
        return None
    d["violations"] = [v for v in d.get("violations", []) if isinstance(v, dict)]
    return d


def review(draft: dict, rules_text: str, slot: str, *, health_fn=None, chat_fn=chat, override=None) -> dict | None:
    global _LAST_PICK
    names = health_fn() if health_fn else cached_tags()
    model, why = pick_review_model(tags=names, override=override or OVERRIDE)
    _LAST_PICK = (model or "", source_key(why))
    if not model:
        return None
    system = (config.PROMPT_DIR / "check_local.md").read_text(encoding="utf-8") + "\n\n# 룰\n" + rules_text
    user = json.dumps({"slot": slot, "title": draft.get("title"), "tags": draft.get("tags"),
                       "body_markdown": draft.get("body_markdown"), "table_rows": draft.get("table_rows")}, ensure_ascii=False)
    try:
        v = parse_verdict(chat_fn(model, system, user))
    except Exception:
        return None
    if v:
        v["model"], v["source"] = model, source_key(why)
    return v


OVERRIDE: str | None = None        # run.py --review-model 이 채운다


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="로컬 검수 모델 확인(읽기 전용)")
    ap.add_argument("--models", action="store_true")
    ap.add_argument("--review-model")
    a = ap.parse_args(argv)
    tags = cached_tags()
    print("설치 모델:", tags if tags is not None else "ollama_down (서버 꺼짐)")
    model, why = pick_review_model(tags=tags, override=a.review_model)
    print(f"선택: {model} ({why})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
