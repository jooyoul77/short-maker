"""W2-1: 무료 LLM 우선 체인 어댑터 (gemini → nim → groq → openrouter → ollama → claude).

키 값은 절대 출력·로깅하지 않는다(유무 SET/EMPTY 만). 호출기(callers)는 주입식이라 네트워크 없이 테스트 가능.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Mapping

ENV_PATH = Path(__file__).resolve().parents[2] / "studio" / ".env"
CHAIN = ("gemini", "nim", "groq", "openrouter", "ollama", "claude")
KEY_NAMES = {
    "gemini": ("GEMINI_API_KEY",),
    "nim": ("NVIDIA_API_KEY", "NIM_API_KEY"),
    "groq": ("GROQ_API_KEY",),
    "openrouter": ("OPENROUTER_API_KEY",),
}
MAX_TRIES = 2  # 단계당 연속 실패 2회면 다음 단계


def load_env(path: Path = ENV_PATH) -> dict[str, str]:
    env: dict[str, str] = {}
    try:
        for ln in path.read_text(encoding="utf-8-sig").splitlines():
            ln = ln.strip()
            if not ln or ln.startswith("#") or "=" not in ln:
                continue
            k, v = ln.split("=", 1)
            env[k.strip()] = v.strip().strip("'\"")
    except OSError:
        pass
    for k in (n for names in KEY_NAMES.values() for n in names):
        if os.environ.get(k):
            env.setdefault(k, os.environ[k])
    return env


def key_status(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """{키이름: 'SET'|'EMPTY'} — 값은 담지 않는다."""
    env = load_env() if env is None else env
    return {n: ("SET" if str(env.get(n, "")).strip() else "EMPTY") for names in KEY_NAMES.values() for n in names}


def build_chain(env: Mapping[str, str] | None = None, ollama_up: bool = True) -> list[str]:
    """채워진 키의 단계만 순서대로. ollama 는 로컬(키 불필요), claude 는 항상 마지막."""
    env = load_env() if env is None else env
    chain = [s for s in CHAIN[:4] if any(str(env.get(n, "")).strip() for n in KEY_NAMES[s])]
    if ollama_up:
        chain.append("ollama")
    chain.append("claude")
    return chain


class FreeChain:
    """callers: {단계: fn(prompt)->str}. 예외 또는 빈 응답이면 실패로 센다."""

    def __init__(self, callers: Mapping[str, Callable[[str], str]], env: Mapping[str, str] | None = None,
                 ollama_up: bool = True, max_tries: int = MAX_TRIES):
        self.callers = dict(callers)
        self.chain = build_chain(env, ollama_up)
        self.max_tries = max_tries
        self.trace: list[tuple[str, bool]] = []

    def run(self, prompt: str) -> tuple[str, str]:
        """(단계, 응답). 'claude' 에 도달하면 승격 — 거기서도 실패하면 예외."""
        for stage in self.chain:
            fn = self.callers.get(stage)
            if fn is None:
                continue
            tries = 1 if stage == "claude" else self.max_tries
            for _ in range(tries):
                try:
                    out = fn(prompt)
                except Exception:
                    out = ""
                ok = bool(str(out or "").strip())
                self.trace.append((stage, ok))
                if ok:
                    return stage, out
        raise RuntimeError("체인 전체 실패")


if __name__ == "__main__":  # 점검: 값 없이 SET/EMPTY 만
    for k, v in key_status().items():
        print(f"{k}: {v}")
    print("chain:", " -> ".join(build_chain()))
