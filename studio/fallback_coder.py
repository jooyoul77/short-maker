"""클로드 한도 소진 시 지시서를 이어서 수행하는 경량 코딩 에이전트 (#334).

gemini_text.generate() 의 무료 체인(gemini → groq → openrouter → nvidia → ollama)을 호출만 한다.
커밋·푸시는 하지 않는다 — 작업 트리 수정과 git diff --stat 보고까지.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from studio.core.paths import ROOT


def _env_int(name: str, default: int) -> int:
    try:
        return int((os.environ.get(name) or "").strip() or default)
    except ValueError:
        return default


MAX_TURNS = _env_int("CLAUDE_FALLBACK_MAX_TURNS", 25)       # 모델 호출 횟수 상한
TIMEOUT = _env_int("CLAUDE_FALLBACK_TIMEOUT", 1800)         # 전체 초
CMD_TIMEOUT = _env_int("CLAUDE_FALLBACK_CMD_TIMEOUT", 300)  # run 명령 1건 초
OBS_MAX = 4000        # 도구 결과 1건 최대 글자
PROMPT_MAX = 60000    # 프롬프트 총 글자 상한
FILE_MAX = 200_000    # read 허용 파일 크기
TOOLS = ("read", "write", "edit", "list", "grep", "run", "done")
DENY_DIRS = ("queue", ".git", "kits", "node_modules", ".venv", "venv")

CMD_DENY = re.compile(r"(?i)(\bgit\s+push\b|\bgit\s+reset\s+--hard\b|\bgit\s+clean\s+-[a-z]*f|\bschtasks\b|"
                      r"\btaskkill\b|\bshutdown\b|\bformat\b|\brm\s+-rf\b|\brmdir\s+/s\b|\bdel\s+/[sq]\b|"
                      r"\bpip\s+install\b|\bnpm\s+(i|install)\b|\bwinget\b|\bcurl\b.*\|\s*(ba)?sh\b|"
                      r"24_restart_worker|27_stop_worker|queue[\\/])")

PROMPT_HEAD = """너는 집 PC 의 백업 코딩 에이전트다. 클로드 구독 한도가 차서 네가 대신 지시서를 수행한다.
- 저장소 루트: {root} · 지시서에 적힌 일만 한다(설치·삭제·배포·git push 금지).
- 한 턴에 도구 하나. 출력은 아래 JSON 하나만. 설명·인사·코드펜스 금지.
{{"tool":"read|write|edit|list|grep|run|done","args":{{...}}}}
read{{path,start?,end?}} write{{path,content}} edit{{path,old,new}} list{{path?}} grep{{pattern,glob?}} run{{cmd}} done{{summary}}
예: {{"tool":"edit","args":{{"path":"a.py","old":"x = 1","new":"x = 2"}}}}
[지시서]
{task}
[지금까지]
"""


# ---------------------------------------------------------------- 제공자
def available() -> tuple[bool, str]:
    from studio import gemini_text as g
    if g.api_key():
        return True, "gemini"
    for env, label in (("GROQ_API_KEY", "groq"), ("OPENROUTER_API_KEY", "openrouter"),
                       ("NVIDIA_API_KEY", "nvidia"), ("EXAONE_API_KEY", "exaone")):
        if g.fallback_key(env):
            return True, label
    if g._ollama_status().startswith("기동 중"):
        return True, "ollama"
    return False, "키·로컬 모두 없음"


_CRITIQUE_HINT = "이 트레이스백의 실패만 고친다. 파일 전체를 다시 쓰지 않는다."


def _default_generate(prompt: str, *, think: bool = False, prefer_local: bool = True) -> dict:
    """로컬 우선(코딩). FALLBACK_CODER_LOCAL_ONLY=1 이면 원격 체인 없이 로컬만."""
    from studio import gemini_text
    cfg = {"temperature": 0.1, "maxOutputTokens": 2048}
    if os.environ.get("FALLBACK_CODER_LOCAL_ONLY") == "1":
        r = gemini_text._local_first(prompt, "code", True, think, None, cfg, None)
        return r or {"text": None, "error": "로컬 Ollama 사용 불가", "provider": "ollama"}
    return gemini_text.generate(prompt, config=cfg, task_type="code", prefer_local=True, think=think)


def critique(text, *, generate=None, model=None) -> dict | None:
    gen = generate or _default_generate
    prompt = "다음 코드/JSON을 검토하라. 문법 오류·누락·에지케이스를 1개만 지적하고 고칠 것이 있으면 수정본을 같은 JSON 형식으로 출력하라. 응답은 {\"tool\":\"edit\",\"args\":{\"path\":\"...\",\"old\":\"...\",\"new\":\"...\"}} 하나만 출력하라.\n" + str(text)
    try:
        r = gen(prompt) or {}
    except TypeError:
        try:
            r = gen(prompt, think=True) or {}
        except Exception:
            return None
    except Exception:
        return None
    txt = r.get("text") if isinstance(r, dict) else None
    if not txt:
        return None
    act = parse_action(txt)
    if act is None:
        return None
    if act.get("tool") not in ("edit", "write"):
        return None
    return act


def _trim_pytest(obs: str, limit: int = 1200) -> str:
    if not obs:
        return ""
    keys = ("FAILED", "Traceback", "assert", "Error", "error", "E   ", "rc=", 'File "', "AssertionError")
    kept = [ln for ln in str(obs).splitlines() if any(k in ln for k in keys)]
    if not kept:
        return str(obs)[:limit]
    out = "\n".join(kept)
    return out[:limit]


# ---------------------------------------------------------------- 파싱
def parse_action(text: str):
    """모델 응답 → {"tool","args"} 또는 None."""
    s = re.sub(r"```[a-zA-Z]*", "", text or "")
    dec = json.JSONDecoder()
    pos = s.find("{")
    while pos != -1:
        try:
            obj, _ = dec.raw_decode(s, pos)
        except ValueError:
            pos = s.find("{", pos + 1)
            continue
        if isinstance(obj, dict):
            tool = next((obj[k] for k in ("tool", "action", "name") if isinstance(obj.get(k), str)), None)
            if tool in TOOLS:
                args = next((obj[k] for k in ("args", "arguments", "input") if isinstance(obj.get(k), dict)), {})
                return {"tool": tool, "args": args}
        pos = s.find("{", pos + 1)
    return None


# ---------------------------------------------------------------- 샌드박스
def safe_path(root: Path, p) -> Path:
    """root 하위 경로로 해석. 벗어나거나 금지 대상이면 ValueError."""
    root = Path(root).resolve()
    t = (root / str(p or ".")).resolve()
    try:
        rel = t.relative_to(root)
    except ValueError:
        raise ValueError("거부: 저장소 밖 경로")
    if rel.parts and rel.parts[0] in DENY_DIRS or any(x in (".git", "node_modules", ".venv", "venv") for x in rel.parts):
        raise ValueError(f"거부: 금지 폴더 {rel.parts[0]}")
    if t.name.endswith(".env"):
        raise ValueError("거부: .env")
    return t


def cmd_denied(cmd: str) -> bool:
    return bool(CMD_DENY.search(cmd or ""))


def _clip(s: str, n: int = OBS_MAX) -> str:
    s = s or ""
    return s if len(s) <= n else s[:n // 2] + "\n…(중략)…\n" + s[-n // 2:]


# ---------------------------------------------------------------- 도구
def run_tool(root: Path, tool: str, a: dict) -> str:
    root = Path(root)
    try:
        if tool == "read":
            p = safe_path(root, a.get("path"))
            if not p.is_file():
                return "오류: 파일 없음"
            if p.stat().st_size > FILE_MAX:
                return "거부: 파일이 너무 큼"
            data = p.read_bytes()
            if b"\0" in data[:2048]:
                return "거부: 바이너리"
            lines = data.decode("utf-8", errors="replace").splitlines()
            s, e = int(a.get("start") or 1), int(a.get("end") or len(lines))
            return "\n".join(f"{i}\t{ln}" for i, ln in enumerate(lines[s - 1:e], s))
        if tool == "write":
            p = safe_path(root, a.get("path"))
            p.parent.mkdir(parents=True, exist_ok=True)
            content = str(a.get("content", ""))
            p.write_bytes(content.encode("utf-8"))
            return f"쓰기 완료 {len(content)}자"
        if tool == "edit":
            p = safe_path(root, a.get("path"))
            old, new = str(a.get("old", "")), str(a.get("new", ""))
            if not p.is_file():
                return "오류: 파일 없음"
            raw = p.read_bytes().decode("utf-8")
            n = raw.count(old) if old else 0
            if n != 1:
                return f"오류: old 가 {n}곳 일치(정확히 1곳이어야 함)"
            p.write_bytes(raw.replace(old, new, 1).encode("utf-8"))
            return "수정 완료"
        if tool == "list":
            p = safe_path(root, a.get("path") or ".")
            names = sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir())
            return "\n".join(names[:200])
        if tool == "grep":
            pat = re.compile(str(a.get("pattern", "")))
            out = []
            for f in sorted(root.glob("**/" + str(a.get("glob") or "*"))):
                if not f.is_file():
                    continue
                try:
                    safe_path(root, f.relative_to(root.resolve()) if f.is_absolute() else f)
                except ValueError:
                    continue
                if f.stat().st_size > FILE_MAX:
                    continue
                try:
                    for i, ln in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                        if pat.search(ln):
                            out.append(f"{f.relative_to(root)}:{i}: {ln[:200]}")
                            if len(out) >= 40:
                                return "\n".join(out)
                except (UnicodeDecodeError, OSError):
                    continue
            return "\n".join(out) or "(일치 없음)"
        if tool == "run":
            cmd = str(a.get("cmd", ""))
            if cmd_denied(cmd):
                return "거부: 허용되지 않는 명령"
            try:
                r = subprocess.run(cmd, shell=True, cwd=str(root), capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=CMD_TIMEOUT)
            except subprocess.TimeoutExpired:
                return f"오류: {CMD_TIMEOUT}초 시간 초과"
            return _clip((r.stdout or "") + (r.stderr or ""), OBS_MAX) + f"\nrc={r.returncode}"
    except ValueError as e:
        return str(e)
    except Exception as e:
        return f"오류: {type(e).__name__}: {e}"
    return f"오류: 알 수 없는 도구 {tool}"


# ---------------------------------------------------------------- 프롬프트·루프
def build_prompt(task: str, root, history: list[str]) -> str:
    head = PROMPT_HEAD.format(root=root, task=task)
    low = str(task).lower()
    if any(k in low for k in ("3d", "건물", "blender", "블렌더", "building")):
        head += "\n- 3D·건물 작업이면 먼저 3D_BUILDING_SPEC.md 를 read 하고 그 수치·점검표만 따른다.\n"
    obs = list(history)
    body = "\n".join(obs)
    i = 0
    while len(head) + len(body) > PROMPT_MAX and i < len(obs):   # 오래된 관찰부터 줄인다
        obs[i] = obs[i].split(" → ")[0] + " → (생략)"
        body = "\n".join(obs)
        i += 1
    return head + body


def _diff_stat(root) -> str:
    try:
        r = subprocess.run(["git", "diff", "--stat"], cwd=str(root), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
        return "\n".join(r.stdout.strip().splitlines()[-5:]) if r.returncode == 0 else ""
    except Exception:
        return ""


def run(task_text, root=ROOT, max_turns=None, timeout=None, generate=None, clock=time.monotonic, log=None,
        self_critique=False, critique_generate=None, think=False) -> dict:
    max_turns = max_turns or MAX_TURNS
    timeout = timeout or TIMEOUT
    if generate is None:
        generate = lambda p: _default_generate(p, think=bool(think))
    log = log or (lambda m: None)
    t0 = clock()
    res = {"ok": False, "provider": "", "model": "", "turns": 0, "seconds": 0.0, "label": "",
           "steps": [], "error": "", "diff": "", "critiques": 0}
    history: list[str] = []
    bad = 0

    def finish(ok: bool, err: str = "") -> dict:
        res.update(ok=ok, error=err, seconds=clock() - t0, diff=_diff_stat(root))
        res["label"] = f"[fallback-coder: {res['provider'] or '?'}/{res['model'] or '?'}]"
        return res

    for turn in range(1, max_turns + 1):
        if clock() - t0 > timeout:
            return finish(False, f"전체 시간 상한 {timeout}초 초과")
        r = generate(build_prompt(task_text, root, history)) or {}
        res["turns"] = turn
        res["provider"], res["model"] = r.get("provider") or res["provider"], r.get("model") or res["model"]
        if not r.get("text"):
            return finish(False, f"LLM 응답 없음: {r.get('error')}")
        act = parse_action(r["text"])
        if act is None:
            bad += 1
            history.append(f"{turn}. (응답) → (JSON 아님 — 하나만 출력)")
            res["steps"].append({"turn": turn, "tool": "?", "args": {}, "obs": "(JSON 아님)"})
            if bad >= 3:
                return finish(False, "JSON 형식 3턴 연속 실패")
            continue
        bad = 0
        tool, args = act["tool"], act["args"]
        if tool == "done":
            res["steps"].append({"turn": turn, "tool": "done", "args": args, "obs": ""})
            return finish(True)
        obs = _clip(run_tool(root, tool, args))
        if tool == "run" and any(k in obs for k in ("FAILED", "Traceback", "AssertionError", "Error")):
            obs = _trim_pytest(obs) + "\n" + _CRITIQUE_HINT
        log(f"[fallback-coder] {turn} {tool} {json.dumps(args, ensure_ascii=False)[:120]}")
        res["steps"].append({"turn": turn, "tool": tool, "args": args, "obs": obs[:200]})
        history.append(f"{turn}. {tool}({json.dumps(args, ensure_ascii=False)[:300]}) → {obs}")
        if self_critique and tool in ("write", "edit") and not obs.startswith("오류"):
            c = critique(json.dumps(args, ensure_ascii=False)[:3000], generate=critique_generate)
            if c:
                res["critiques"] += 1
                ok_edit = c["tool"] == "edit" and c["args"].get("path") == args.get("path")
                note = _clip(run_tool(root, "edit", c["args"]))[:100] if ok_edit else "기록만"
                res["steps"].append({"turn": turn, "tool": "critique", "args": c["args"], "obs": note})
    return finish(False, f"턴 상한 {max_turns} 도달")


# ---------------------------------------------------------------- CLI
def self_test() -> bool:
    ok = True

    def chk(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(("OK   " if cond else "실패 ") + name)
    chk("parse 펜스", (parse_action('설명\n```json\n{"tool":"list","args":{}}\n```') or {}).get("tool") == "list")
    chk("parse 별칭", (parse_action('{"action":"read","arguments":{"path":"a"}}') or {}).get("args") == {"path": "a"})
    chk("parse 도구밖", parse_action('{"tool":"rm","args":{}}') is None)
    for bad in ("../x", "queue/a.txt", ".env"):
        try:
            safe_path(ROOT, bad)
            chk(f"샌드박스 {bad}", False)
        except ValueError:
            chk(f"샌드박스 {bad}", True)
    chk("명령거부 git push", cmd_denied("git push origin main"))
    chk("명령거부 pip install", cmd_denied("pip install x"))
    chk("명령허용 git status", not cmd_denied("git status"))
    return ok


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="백업 코딩 에이전트(#334)")
    ap.add_argument("--task")
    ap.add_argument("--max-turns", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--local-only", action="store_true")
    ap.add_argument("--cloud-first", action="store_true", help="로컬 Ollama 보다 클라우드 무료 체인을 먼저 탄다(#372)")
    ap.add_argument("--think", action=argparse.BooleanOptionalAction, default=None)
    ap.add_argument("--self-critique", action="store_true")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.self_test:
        good = self_test()
        print("OK" if good else "실패")
        return 0 if good else 1
    if a.check:
        from studio import gemini_text as g
        for n, k in (("gemini", g.api_key()), ("groq", g.fallback_key("GROQ_API_KEY")),
                     ("openrouter", g.fallback_key("OPENROUTER_API_KEY")), ("nvidia", g.fallback_key("NVIDIA_API_KEY")),
                     ("exaone", g.fallback_key("EXAONE_API_KEY"))):
            print(f"{n}: " + (f"있음 {g.mask(k)}" if k else "없음"))
        print("ollama: " + g._ollama_status())
        print("cloud_first: " + ("on" if g.cloud_first() else "off"))
        ok, d = available()
        print(f"available: {ok} ({d})")
        return 0
    if not a.task:
        ap.error("--task 필요")
    text = Path(a.task).read_text(encoding="utf-8-sig").strip()
    if a.dry_run:
        print(build_prompt(text, ROOT, []))
        return 0
    if a.local_only:
        os.environ["FALLBACK_CODER_LOCAL_ONLY"] = "1"
    if a.cloud_first:
        os.environ["SHORTS_CLOUD_FIRST"] = "1"        # 로컬 우선을 건너뛰고 Gemini→…→K-EXAONE→Ollama 순서로
    think = a.think if a.think is not None else os.environ.get("OLLAMA_THINK", "").lower() in ("1", "true")
    r = run(text, max_turns=a.max_turns, log=print, think=think, self_critique=a.self_critique)
    print(json.dumps({k: r[k] for k in ("ok", "label", "turns", "seconds", "error", "diff")}, ensure_ascii=False, indent=1))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
