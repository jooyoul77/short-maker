"""W2-1/W2-2: 무료 LLM 우선 체인 어댑터 (gemini → gemini_2 → nim → groq → openrouter → ollama → claude).

키 값은 절대 출력·로깅하지 않는다(유무 SET/EMPTY 만). 호출기(callers)는 주입식이라 네트워크 없이 테스트 가능.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Mapping

ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = ROOT / "studio" / ".env"
ENV_PATHS = (ROOT / ".env", ROOT / ".env.local", ENV_PATH)  # 앞이 우선, os.environ 은 항상 최우선
CHAIN = ("gemini", "gemini_2", "nim", "groq", "openrouter", "ollama", "claude")
KEYED = CHAIN[:5]
KEY_NAMES = {
    "gemini": ("GEMINI_API_KEY",),
    "gemini_2": ("GEMINI_API_KEY_2",),
    "nim": ("NVIDIA_API_KEY", "NIM_API_KEY"),
    "groq": ("GROQ_API_KEY",),
    "openrouter": ("OPENROUTER_API_KEY",),
}
MAX_TRIES = 2  # 단계당 연속 실패 2회면 다음 단계


def _read_env_file(path: Path) -> dict[str, str]:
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
    return env


def load_env(path: Path | None = None) -> dict[str, str]:
    """path 지정 시 그 파일만, 아니면 루트 .env → .env.local → studio/.env. os.environ 에 이미 있으면 그 값 유지."""
    env: dict[str, str] = {}
    for p in ([path] if path else ENV_PATHS):
        for k, v in _read_env_file(p).items():
            if v.strip():
                env.setdefault(k, v)
    for k in (n for names in KEY_NAMES.values() for n in names):
        if os.environ.get(k, "").strip():
            env[k] = os.environ[k]
    return env


def key_status(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """{키이름: 'SET'|'EMPTY'} — 값은 담지 않는다."""
    env = load_env() if env is None else env
    return {n: ("SET" if str(env.get(n, "")).strip() else "EMPTY") for names in KEY_NAMES.values() for n in names}


def build_chain(env: Mapping[str, str] | None = None, ollama_up: bool = True) -> list[str]:
    """채워진 키의 단계만 순서대로. ollama 는 로컬(키 불필요), claude 는 항상 마지막."""
    env = load_env() if env is None else env
    chain = [s for s in KEYED if any(str(env.get(n, "")).strip() for n in KEY_NAMES[s])]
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


# ---------- 실호출기 (키·URL 쿼리는 에러·반환에 싣지 않는다)
PING_PROMPT = "OK만 답해"
MODELS = {
    "gemini": "gemini-3.5-flash-lite", "gemini_2": "gemini-3.5-flash-lite",
    "nim": "qwen/qwen4-35b-a3b", "groq": "openai/gpt-oss-120b",
    "openrouter": "google/gemma-4-26b-a4b-it:free", "ollama": "qwen3:14b", "claude": "haiku",
}
_OPENAI = {
    "nim": "https://integrate.api.nvidia.com/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
}
DEFAULT_MAX_TOKENS = 4096  # 환경변수 FREE_CHAIN_MAX_TOKENS 또는 CLI --max-tokens 로 조절


def default_max_tokens() -> int:
    try:
        v = int(os.environ.get("FREE_CHAIN_MAX_TOKENS", ""))
        return v if v > 0 else DEFAULT_MAX_TOKENS
    except ValueError:
        return DEFAULT_MAX_TOKENS


class HttpFail(Exception):
    def __init__(self, code):
        super().__init__(str(code))
        self.code = code


def _post(url: str, body: dict, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise HttpFail(e.code) from None


def _key(env: Mapping[str, str], stage: str) -> str:
    for n in KEY_NAMES.get(stage, ()):
        if str(env.get(n, "")).strip():
            return env[n].strip()
    return ""


def make_callers(env: Mapping[str, str] | None = None, timeout: float = 45,
                  max_tokens: int | None = None) -> dict[str, Callable[[str], str]]:
    env = load_env() if env is None else env
    max_tokens = max_tokens or default_max_tokens()
    callers: dict[str, Callable[[str], str]] = {}

    def gem(stage):
        def f(prompt: str) -> str:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODELS[stage]}:generateContent"
            d = _post(url, {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"maxOutputTokens": max_tokens}},
                      {"x-goog-api-key": _key(env, stage)}, timeout)
            return "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
        return f

    def oai(stage):
        def f(prompt: str) -> str:
            d = _post(_OPENAI[stage], {"model": MODELS[stage], "max_tokens": max_tokens,
                                       "messages": [{"role": "user", "content": prompt}]},
                      {"Authorization": f"Bearer {_key(env, stage)}"}, timeout)
            return d["choices"][0]["message"].get("content") or ""
        return f

    def ollama(prompt: str) -> str:
        d = _post("http://127.0.0.1:11434/api/chat", {"model": MODELS["ollama"], "stream": False, "think": False,
                  "messages": [{"role": "user", "content": prompt}]}, {}, 120)
        return d["message"]["content"]

    def claude(prompt: str) -> str:
        r = subprocess.run(["claude", "-p", "--model", MODELS["claude"], prompt], capture_output=True, text=True,
                           encoding="utf-8", timeout=90, env={**os.environ, "PYTHONUTF8": "1"})
        if r.returncode:
            raise HttpFail(f"exit{r.returncode}")
        return r.stdout

    for st in ("gemini", "gemini_2"):
        if _key(env, st):
            callers[st] = gem(st)
    for st in _OPENAI:
        if _key(env, st):
            callers[st] = oai(st)
    callers["ollama"], callers["claude"] = ollama, claude
    return callers


def ping(env: Mapping[str, str] | None = None) -> list[tuple[str, str, str, str, int]]:
    """공급자별 1회 초소형 실측 → (단계, OK|FAIL, 모델, HTTP코드/사유, ms). 키 없음은 SKIP-NOKEY."""
    env = load_env() if env is None else env
    callers = make_callers(env)
    rows = []
    for st in CHAIN:
        if st in KEYED and st not in callers:
            rows.append((st, "FAIL", MODELS[st], "NOKEY", 0))
            continue
        t = time.time()
        try:
            out = callers[st](PING_PROMPT)
            ok, why = bool(str(out).strip()), "200" if str(out).strip() else "EMPTY"
        except HttpFail as e:
            ok, why = False, str(e.code)
        except Exception as e:
            ok, why = False, type(e).__name__
        rows.append((st, "OK" if ok else "FAIL", MODELS[st], why, int((time.time() - t) * 1000)))
    return rows


def cli(argv: list[str], callers: Mapping[str, Callable[[str], str]] | None = None, out=None) -> int:
    """`--task 지시` / `--file 지시파일` → 무료 체인으로 1회 실행. 응답은 stdout, 사용 단계는 stderr 한 줄.
    claude 단계는 호출하지 않는다(클로가 직접 구현해야 하면 rc=2 로 승격 신호)."""
    import argparse
    import sys
    out = out or sys.stdout
    ap = argparse.ArgumentParser(prog="free_chain")
    ap.add_argument("--task", help="지시 문장")
    ap.add_argument("--file", help="지시 파일(UTF-8)")
    ap.add_argument("--max-tokens", type=int, default=None, help="출력 토큰 상한(기본 4096, 환경변수 FREE_CHAIN_MAX_TOKENS)")
    a = ap.parse_args(argv)
    prompt = a.task or (Path(a.file).read_text(encoding="utf-8") if a.file else "")
    if not prompt.strip():
        print("지시가 비었음(--task 또는 --file)", file=sys.stderr)
        return 1
    callers = dict(make_callers(max_tokens=a.max_tokens) if callers is None else callers)
    callers.pop("claude", None)
    chain = FreeChain(callers)
    try:
        stage, text = chain.run(prompt)
    except RuntimeError:
        print("free_chain: 전 단계 실패 -> 클로 승격 필요", file=sys.stderr)
        return 2
    if stage == "claude":
        print("free_chain: 무료 단계 전부 실패 -> 클로 승격 필요", file=sys.stderr)
        return 2
    print(text, file=out)
    print(f"free_chain: stage={stage} model={MODELS.get(stage, '?')} tries={len(chain.trace)}", file=sys.stderr)
    return 0


if __name__ == "__main__":  # 점검: 값 없이 SET/EMPTY 만 + ping 표
    import sys
    if "--task" in sys.argv or "--file" in sys.argv:
        raise SystemExit(cli(sys.argv[1:]))
    for k, v in key_status().items():
        print(f"{k}: {v}")
    print("chain:", " -> ".join(build_chain()))
    if "--ping" in sys.argv:
        for st, ok, m, why, ms in ping():
            print(f"{st:10} {ok:4} | {m} | {why} | {ms}ms")
