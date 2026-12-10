"""LLM 모듈 초안 파이프라인 (작업 지시서 #156).

스펙(.md) → 로컬 LLM/Gemini 초안 → ast 계약 검사 → py_compile → 미니 pytest.
초안은 work/llm_modules/<slug>/ 에만 쓴다. 실경로 병합·git 쓰기 옵션은 없다.
종료코드: 0 통과 / 2 스펙 / 3 생성 / 4 분해 / 5 계약 / 6 pytest / 7 문법.
"""
from __future__ import annotations

import argparse
import ast
import json
import math
import os
import py_compile
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SYSTEM = ("너는 파이썬 표준 라이브러리만 쓰는 모듈을 쓰는 시니어 개발자다. 스펙의 시그니처를 글자 그대로 지키고, "
          "지시한 출력 형식 외의 설명은 쓰지 않는다.")
BANNED_NAMES = {"eval", "exec", "__import__", "print"}
BANNED_ATTRS = {("os", "system")}
GEMINI_CALL_TIMEOUT = 120
OLLAMA_MODELS = ("qwen3:14b", "gemma4:12b")
FEEDBACK_LIMIT = 1500
PROMPT_WARN_CHARS = 20000


class SpecError(ValueError):
    pass


def parse_spec(text: str) -> dict:
    keys = {}
    for m in re.finditer(r"^(module|allowed_imports|max_lines|min_tests):\s*(.+?)\s*$", text, re.M):
        keys[m.group(1)] = m.group(2)
    for k in ("module", "allowed_imports", "max_lines", "min_tests"):
        if k not in keys:
            raise SpecError(f"스펙에 {k} 없음")
    try:
        max_lines, min_tests = int(keys["max_lines"]), int(keys["min_tests"])
    except ValueError as e:
        raise SpecError("max_lines/min_tests 는 정수") from e
    funcs = {}
    for m in re.finditer(r"^- `(def [^`]+)`", text, re.M):
        try:
            fn = ast.parse(m.group(1) + ":\n    pass").body[0]
        except SyntaxError as e:
            raise SpecError(f"시그니처 문법 오류: {m.group(1)[:60]}") from e
        a = fn.args
        funcs[fn.name] = {a_.arg for a_ in a.posonlyargs + a.args + a.kwonlyargs}
        if a.vararg:
            funcs[fn.name].add(a.vararg.arg)
        if a.kwarg:
            funcs[fn.name].add(a.kwarg.arg)
    if not funcs:
        raise SpecError("스펙에서 '- `def ...`' 줄을 못 찾음")
    return {"module": keys["module"], "allowed": {x.strip() for x in keys["allowed_imports"].split(",") if x.strip()},
            "max_lines": max_lines, "min_tests": min_tests, "funcs": funcs}


def build_prompt(spec_text: str, slug: str) -> str:
    rules = ("출력 규칙:\n"
             "1. # === MODULE === 아래와 # === TEST === 아래에 각각 ```python 코드펜스를 정확히 1개씩 둔다.\n"
             "2. 코드 안에는 백틱 3개를 쓰지 않는다(독스트링·문자열 포함).\n"
             "3. 코드펜스 밖에 설명을 쓰지 않는다.\n"
             "4. 모듈은 스펙의 max_lines 줄 안으로 쓴다.\n"
             "5. 테스트는 min_tests 개 이상, 파일은 tmp_path 만 쓴다.\n"
             f"6. 모듈 파일명은 {slug}.py, 테스트는 `from {slug} import ...` 로 가져온다.\n")
    return (f"{rules}\n---\n{spec_text}\n\n---\n위 스펙대로 구현하라.\n{rules}"
            "출력은 정확히 다음 형식이다:\n# === MODULE ===\n```python\n...\n```\n"
            "# === TEST ===\n```python\n...\n```\n"
            "테스트 파일에서 math 등 필요한 stdlib import를 반드시 포함하라.")


_ZERO_WIDTH = dict.fromkeys(map(ord, "﻿​‌‍⁠"))
_MARKER = re.compile(r"^[ \t]*(?P<deco>[#=*\-][#=*\- \t]*)(?P<kind>MODULE|TEST)(?![\w.])"
                     r"[ \t*]*(?:[:(].*?)?[#=*\- \t]*$", re.I)
_FENCE_OPEN = re.compile(r"^[ \t]*(`{3,})[ \t]*([^`]*)$")
_FILE_HINT = re.compile(r"([A-Za-z0-9_]+)\.py\b")
_TOP_TEST = re.compile(r"^(?:async )?def test_", re.M)


def _marker_kind(line: str) -> str | None:
    m = _MARKER.match(line)
    # 소문자 한 줄 주석(`# test`)은 마커로 보지 않는다
    if m and (m["kind"].isupper() or re.search(r"==|---|\*\*|##", m["deco"])):
        return m["kind"].upper()
    return None


def _syntax_error(src: str) -> SyntaxError | None:
    try:
        ast.parse(src)
    except SyntaxError as e:
        return e
    except ValueError as e:      # NUL 문자 등
        return SyntaxError(str(e))
    return None


def _join(lines: list[str]) -> str:
    return "\n".join(lines).strip("\n") + "\n"


def _fences(lines: list[str]) -> list[dict]:
    """파이썬 코드펜스 목록. 닫기 후보가 여럿이면 문법이 통과하는 첫 후보, 없으면 다음 펜스 전의 마지막 후보."""
    out, i = [], 0
    while i < len(lines):
        m = _FENCE_OPEN.match(lines[i])
        if not m:
            i += 1
            continue
        close_re = re.compile(rf"^[ \t]*`{{{len(m[1])},}}[ \t]*$")
        cands = [j for j in range(i + 1, len(lines)) if close_re.match(lines[j])]
        end = next((j for j in cands if not _syntax_error(_join(lines[i + 1:j]))), None)
        if end is None:
            tagged = next((k for k in range(i + 1, len(lines))
                           if (o := _FENCE_OPEN.match(lines[k])) and o[2].strip()), len(lines))
            end = next((j for j in reversed(cands) if j < tagged), cands[0] if cands else len(lines))
        info = m[2].strip()
        lang = info.split()[0].lower() if info else ""
        body = lines[i + 1:end]
        if any(x.strip() for x in body) and (not lang or lang.startswith("py")):
            out.append({"start": i, "info": info, "body": body})
        i = end + 1
    return out


def _section_code(lines: list[str]) -> str:
    fences = _fences(lines)
    if fences:
        return _join([x for f in fences for x in f["body"]])
    body = [x for x in lines if not re.match(r"^[ \t]*```", x)]
    skip = lambda x: not x.strip() or x.lstrip().startswith("#")
    while body and skip(body[0]):
        body.pop(0)
    while body and skip(body[-1]):
        body.pop()
    return _join(body) if body else ""


def _split_single(src: str) -> tuple[str, str]:
    """모듈+테스트가 한 덩어리: 첫 `def test_` 앞(테스트용 import·데코레이터 포함)에서 자른다."""
    m = _TOP_TEST.search(src)
    if not m:
        return src, ""
    lines, cut = src.split("\n"), src[:m.start()].count("\n")
    while cut and (not lines[cut - 1].strip() or lines[cut - 1].startswith(("import ", "from ", "@", "#"))):
        cut -= 1
    return (_join(lines[:cut]) if cut else ""), _join(lines[cut:])


def _assign_fences(lines: list[str]) -> tuple[str, str]:
    fences = _fences(lines)
    if len(fences) == 1:
        return _split_single(_join(fences[0]["body"]))
    kinds = []
    for f in fences:
        prev = next((x for x in reversed(lines[:f["start"]]) if x.strip()), "")
        first = next((x for x in f["body"] if x.strip()), "")
        hint = None
        for text in (f["info"], first if first.lstrip().startswith("#") else "", "" if "```" in prev else prev):
            hit = _FILE_HINT.search(text)
            if hit:
                hint = "TEST" if hit[1].lower().startswith("test") else "MODULE"
                break
        kinds.append(hint)
    if not any(kinds):
        if len(fences) == 2:
            kinds = ["MODULE", "TEST"]
        else:
            kinds = ["TEST" if _TOP_TEST.search(_join(f["body"])) else "MODULE" for f in fences]
    elif None in kinds:
        other = "TEST" if "MODULE" in kinds else "MODULE"
        kinds = [k or other for k in kinds]
    got = {k: [x for f, fk in zip(fences, kinds) if fk == k for x in f["body"]] for k in ("MODULE", "TEST")}
    return tuple(_join(got[k]) if got[k] else "" for k in ("MODULE", "TEST"))


def split_blocks_detail(raw: str) -> tuple[tuple[str, str] | None, str]:
    """((module, test) | None, 이유). 문법 오류는 블록을 돌려주되 이유에 남긴다."""
    lines = raw.translate(_ZERO_WIDTH).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for i in range(1, len(lines)):       # ```python 바로 안쪽에 마커를 쓴 경우 마커를 펜스 밖으로
        o = _FENCE_OPEN.match(lines[i - 1])
        if o and o[2].strip() and _marker_kind(lines[i]):
            lines[i - 1], lines[i] = lines[i], lines[i - 1]
    marks = [(i, k) for i, line in enumerate(lines) if (k := _marker_kind(line))]
    why = []
    if marks:
        code = {}
        for kind in ("MODULE", "TEST"):
            start = next((i for i, k in marks if k == kind), None)
            if start is None:
                why.append(f"{kind} 마커 없음")
                code[kind] = ""
                continue
            end = next((i for i, k in marks if i > start and k != kind), len(lines))
            code[kind] = _section_code(lines[start + 1:end])
        mod, test = code["MODULE"], code["TEST"]
    else:
        mod, test = _assign_fences(lines)
        if not (mod.strip() and test.strip()):
            why.append("MODULE/TEST 마커 없음, 코드펜스로도 구분 불가")
    for kind, src in (("MODULE", mod), ("TEST", test)):
        if not src.strip():
            why.append(f"{kind} 블록 비어 있음")
        elif e := _syntax_error(src):
            why.append(f"{kind} 블록 문법 오류: line {e.lineno}")
    return ((mod, test) if mod.strip() and test.strip() else None), ", ".join(why)


def split_blocks(raw: str) -> tuple[str, str] | None:
    return split_blocks_detail(raw)[0]


def check_contract(spec: dict, module_src: str, test_src: str) -> list[str]:
    bad = []
    lines = len(module_src.splitlines())
    if lines > spec["max_lines"]:
        bad.append(f"줄 수 {lines} > {spec['max_lines']}")
    try:
        tree = ast.parse(module_src)
    except SyntaxError as e:
        return bad + [f"모듈 문법 오류: {e.msg} (줄 {e.lineno})"]
    for node in tree.body:
        if isinstance(node, ast.Import):
            names = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [(node.module or "").split(".")[0]] if node.level == 0 else ["<relative>"]
        else:
            continue
        for n in names:
            if n != "__future__" and n not in spec["allowed"]:
                bad.append(f"허용 밖 import: {n}")
    defs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for name, want in spec["funcs"].items():
        fn = defs.get(name)
        if fn is None:
            bad.append(f"함수 없음: {name}")
            continue
        a = fn.args
        have = {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs}
        if have != want:
            bad.append(f"{name} 인자 불일치: 기대 {sorted(want)} / 실제 {sorted(have)}")
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            bad.append(f"금지 이름: {node.id} (줄 {node.lineno})")
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and (node.value.id, node.attr) in BANNED_ATTRS):
            bad.append(f"금지 호출: {node.value.id}.{node.attr}")
    try:
        t = ast.parse(test_src)
        n_tests = sum(1 for n in ast.walk(t) if isinstance(n, ast.FunctionDef) and n.name.startswith("test"))
        if n_tests < spec["min_tests"]:
            bad.append(f"테스트 {n_tests}개 < {spec['min_tests']}")
    except SyntaxError as e:
        bad.append(f"테스트 문법 오류: {e.msg}")
    return bad


def generate_text(source: str, model: str, prompt: str, temperature: float, max_tokens: int, timeout: int) -> dict:
    """{"text","error","calls"} — 테스트에서 이 함수를 바꿔 끼운다."""
    if source == "gemini":
        from studio import gemini_text
        cfg = {"temperature": temperature, "maxOutputTokens": max_tokens}
        r = gemini_text.generate(prompt, config=cfg)
        calls = r.get("calls", 1)
        if "MAX_TOKENS" in (r.get("error") or "") and max_tokens < 8192:
            r = gemini_text.generate(prompt, config={**cfg, "maxOutputTokens": 8192})
            calls += r.get("calls", 1)
        cut = "MAX_TOKENS" in (r.get("error") or "")      # 잘린 응답은 쓰지 않는다
        return {"text": None if cut else r.get("text"), "error": r.get("error"), "calls": calls,
                "model": r.get("model")}
    from ai_gateway.adapters.base import TextRequest
    from ai_gateway.adapters.ollama_text import OllamaTextAdapter
    ad = OllamaTextAdapter(os.environ.get("AI_GATEWAY_OLLAMA", "http://127.0.0.1:11434"))
    res = ad.generate({"id": "local", "ollama_name": model},
                      TextRequest(model=model, prompt=prompt, system=SYSTEM, temperature=temperature,
                                  max_tokens=max_tokens, timeout_sec=timeout))
    return {"text": res.text if res.ok else None, "error": res.error, "calls": 1, "model": model}


def build_chain(source: str, model: str | None, fallback: bool = True) -> list[tuple[str, str | None]]:
    gemini = [("gemini", None)]
    ollama = [("ollama", m) for m in dict.fromkeys((model or OLLAMA_MODELS[0], *OLLAMA_MODELS[1:]))]
    chain = ollama + gemini if source == "ollama" else gemini + ollama
    return chain if fallback else chain[:1]


def call_chain(chain: list[dict], deadline: float | None = None) -> tuple[dict | None, list[dict], bool]:
    """chain=[{"caller","model","timeout","fn(timeout)->dict"}] 를 텍스트가 나올 때까지 차례로 부른다.

    반환 (성공 결과 | None, 호출자별 기록, 예산 초과 여부). 시간을 넘긴 호출은 daemon 스레드에 두고 넘어간다.
    """
    log, exceeded = [], False
    for c in chain:
        limit = c["timeout"]
        if deadline is not None:
            left = deadline - time.time()
            if left <= 0:
                exceeded = True
                break
            limit = min(limit, left)
        box = {}

        def work(fn=c["fn"], box=box, sec=max(1, math.ceil(limit))):
            try:
                box["r"] = fn(sec)
            except Exception as e:  # noqa: BLE001
                box["r"] = {"text": None, "error": f"{type(e).__name__}: {e}"}

        t0 = time.time()
        th = threading.Thread(target=work, daemon=True)
        th.start()
        th.join(limit)
        r = box.get("r")
        if r is None:
            r = {"text": None, "error": f"timeout {limit:.1f}s"}
            exceeded = exceeded or limit < c["timeout"]
        entry = {"caller": c["caller"], "model": r.get("model") or c["model"], "elapsed": round(time.time() - t0, 1),
                 "error": None if r.get("text") else (r.get("error") or "빈 응답"), "calls": r.get("calls", 1)}
        log.append(entry)
        if r.get("text"):
            return r, log, exceeded
    return None, log, exceeded


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 4] + "…생략"


def trim_pytest_output(text: str, limit: int = 1200) -> str:
    """ANSI 를 지우고 실패 핵심 줄만 남겨 마지막 limit 자."""
    text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text or "").replace("\r", "")
    keep = re.compile(r'^_{3,} .+ _{3,}$|^E   |^FAILED |File "|^>?\s*assert|Error')
    out = "\n".join(x for x in text.split("\n") if keep.search(x)) or text.strip()
    return out if len(out) <= limit else "…생략\n" + out[-(limit - 4):]


def find_pytest_python() -> str | None:
    cands = [sys.executable, str(ROOT / "venv" / "Scripts" / "python.exe"),
             str(ROOT / "studio" / ".venv" / "Scripts" / "python.exe")]
    for c in cands:
        if c and Path(c).is_file():
            try:
                if subprocess.run([c, "-c", "import pytest"], capture_output=True, timeout=60).returncode == 0:
                    return c
            except Exception:
                continue
    return None


def run_pytest(outdir: Path, test_file: Path, timeout: int = 120) -> dict:
    py = find_pytest_python()
    if not py:
        return {"ok": False, "error": "No module named pytest (사용 가능한 인터프리터 없음)"}
    # 라운드마다 같은 파일명을 덮어쓰므로 낡은 pyc 가 재사용되지 않게 한다
    shutil.rmtree(outdir / "__pycache__", ignore_errors=True)
    env = {**os.environ, "PYTHONPATH": str(outdir), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        p = subprocess.run([py, "-m", "pytest", "-q", "-p", "no:cacheprovider", test_file.name],
                           cwd=str(outdir), env=env, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"pytest 시간초과 {timeout}s"}
    out = (p.stdout + p.stderr).decode("utf-8", "replace")
    return {"ok": p.returncode == 0, "exit": p.returncode, "tail": out[-1200:], "output": out}


def _run_round(n: int, raw: str, spec: dict, slug: str, outdir: Path, rep: dict, rec: dict) -> tuple[int, str]:
    """분해→계약→파일→py_compile→pytest. (종료코드, 다음 라운드 피드백)."""
    (outdir / f"raw_{n}.txt").write_text(raw, encoding="utf-8")
    blocks, why = split_blocks_detail(raw)
    rec["split_reason"] = rep["split_reason"] = why
    if not blocks:
        rep["error"] = f"MODULE/TEST 블록 분해 실패: {why}"
        return 4, f"[이전 출력 오류] {why}. 형식 마커와 코드펜스를 정확히 지켜라."
    mod_src, test_src = blocks
    rec["contract"] = rep["contract"] = check_contract(spec, mod_src, test_src)
    mf, tf = outdir / f"{slug}.py", outdir / f"test_{slug}.py"
    mf.write_text(mod_src, encoding="utf-8")     # 실패해도 검토용으로 남긴다
    tf.write_text(test_src, encoding="utf-8")
    rep["files"] = {"module": str(mf), "test": str(tf)}
    if rep["contract"]:
        body = "[이전 초안 계약 위반 — 고쳐서 다시]\n- " + "\n- ".join(rep["contract"][:8])
        return 5, _clip(body, 800)
    try:
        for f in (mf, tf):
            py_compile.compile(str(f), doraise=True, cfile=str(outdir / f"{f.stem}.pyc"))
    except py_compile.PyCompileError as e:
        v = e.exc_value
        line = f"{Path(e.file).name}:{getattr(v, 'lineno', '?')}: {getattr(v, 'msg', v)}"
        rep["error"] = rec["error"] = f"문법 오류: {line}"
        return 7, f"[이전 초안 문법 오류]\n{line}"
    result = run_pytest(outdir, tf)
    output = result.pop("output", "") or result.get("tail") or result.get("error", "")
    rep["pytest"] = result
    rec["pytest"] = {"ok": result["ok"], "tail": result.get("tail") or result.get("error", "")}
    if result["ok"]:
        return 0, ""
    return 6, "[이전 초안 pytest 실패 — 고쳐서 모듈과 테스트 전체를 다시]\n" + trim_pytest_output(output)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--slug", default=None)
    ap.add_argument("--source", default="auto", choices=["auto", "ollama", "gemini"])
    ap.add_argument("--model", default=None, help="첫 ollama 모델 (기본 qwen3:14b)")
    ap.add_argument("--temperature", type=float, default=0.1)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--attempts", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--timeout", type=int, default=180, help="ollama 호출당 제한(초)")
    ap.add_argument("--budget", type=float, default=900, help="생성 전체 벽시계 예산(초)")
    ap.add_argument("--no-fallback", action="store_true")
    ap.add_argument("--report", default=None)
    ap.add_argument("--workdir", default=str(ROOT / "work" / "llm_modules"))
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    t0 = time.time()
    spec_path = Path(a.spec)
    slug = a.slug or spec_path.stem
    try:
        spec_text = spec_path.read_text(encoding="utf-8")
        spec = parse_spec(spec_text)
    except (OSError, SpecError) as e:
        sys.stdout.write(f"스펙 오류: {e}\n")
        return 2
    outdir = Path(a.workdir) / slug
    outdir.mkdir(parents=True, exist_ok=True)
    prompt = build_prompt(spec_text, slug)
    (outdir / "spec.md").write_text(spec_text, encoding="utf-8")
    (outdir / "prompt.txt").write_text(prompt, encoding="utf-8")
    if a.dry_run:
        sys.stdout.write(prompt + f"\n\n[dry-run] 프롬프트만 {outdir / 'prompt.txt'} 에 저장\n")
        return 0
    chain = build_chain(a.source, a.model, not a.no_fallback)
    rep = {"ok": False, "source": a.source, "model": a.model or OLLAMA_MODELS[0], "calls": 0, "attempts": 0,
           "contract": [], "pytest": None, "files": {}, "elapsed": 0.0, "budget_exceeded": False,
           "split_reason": "", "attempts_detail": []}
    code, feedback = 3, ""
    for n in range(1, max(1, a.attempts) + 1):
        if time.time() - t0 >= a.budget:
            rep["budget_exceeded"] = True
            break
        sent = prompt + (f"\n\n{_clip(feedback, FEEDBACK_LIMIT)}" if feedback else "")
        (outdir / f"feedback_{n}.txt").write_text(sent, encoding="utf-8")
        if len(sent) > PROMPT_WARN_CHARS:
            sys.stdout.write(f"경고: 프롬프트 {len(sent)}자 — ollama num_ctx 8192 에서 잘릴 수 있음\n")
        callers = [{"caller": src, "model": m,
                    "timeout": GEMINI_CALL_TIMEOUT if src == "gemini" else a.timeout,
                    "fn": lambda sec, src=src, m=m, text=sent: generate_text(
                        src, m, text, a.temperature, a.max_tokens, sec)}
                   for src, m in chain]
        g, log, exceeded = call_chain(callers, t0 + a.budget)
        rep["budget_exceeded"] = rep["budget_exceeded"] or exceeded
        rep["calls"] += sum(x["calls"] for x in log)
        last = log[-1] if log else {}
        rec = {"n": n, "caller": last.get("caller"), "model": last.get("model"),
               "elapsed": round(sum(x["elapsed"] for x in log), 1), "error": last.get("error"),
               "split_reason": "", "contract": [], "pytest": None, "callers": log, "exit": 3}
        rep["attempts_detail"].append(rec)
        if not g:
            if exceeded and n > 1:      # 예산 때문에 못 부른 라운드는 직전 단계 코드를 유지
                rec["exit"] = code
                break
            rep["attempts"], code = n, 3
            rep["error"] = " / ".join(f"{x['caller']}: {x['error']}" for x in log) or "예산 초과"
            continue                     # 피드백은 직전 것을 그대로 쓴다
        rep.update(attempts=n, contract=[], pytest=None)
        rep.pop("error", None)
        code, feedback = _run_round(n, g["text"], spec, slug, outdir, rep, rec)
        rec["exit"] = code
        if code == 0:
            break
    rep["ok"] = code == 0
    rep["exit_code"] = code
    rep["elapsed"] = round(time.time() - t0, 1)
    dumped = json.dumps(rep, ensure_ascii=False, indent=2)
    (outdir / "report.json").write_text(dumped, encoding="utf-8")
    if a.report:
        rp = Path(a.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(dumped, encoding="utf-8")
    names = " → ".join(src if not m else f"{src}:{m}" for src, m in chain)
    sys.stdout.write(f"ok={rep['ok']} exit={code} source={rep['source']}/{rep['model']} calls={rep['calls']} attempts={rep['attempts']}\n"
                     f"chain={names} budget={a.budget:g}s exceeded={rep['budget_exceeded']}\n"
                     f"contract={rep['contract']}\npytest={(rep['pytest'] or {}).get('ok')} {(rep['pytest'] or {}).get('error', '')}\n"
                     f"files={rep['files']}\nerror={rep.get('error')}\nelapsed={rep['elapsed']}s\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
