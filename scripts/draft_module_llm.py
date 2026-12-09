"""LLM 모듈 초안 파이프라인 (작업 지시서 #156).

스펙(.md) → 로컬 LLM/Gemini 초안 → ast 계약 검사 → py_compile → 미니 pytest.
초안은 work/llm_modules/<slug>/ 에만 쓴다. 실경로 병합·git 쓰기 옵션은 없다.
종료코드: 0 통과 / 2 스펙 / 3 생성 / 4 분해 / 5 계약 / 6 pytest / 7 문법.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import py_compile
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SYSTEM = ("너는 파이썬 표준 라이브러리만 쓰는 모듈을 쓰는 시니어 개발자다. 스펙의 시그니처를 글자 그대로 지키고, "
          "지시한 출력 형식 외의 설명은 쓰지 않는다.")
BANNED_NAMES = {"eval", "exec", "__import__", "print"}
BANNED_ATTRS = {("os", "system")}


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
    return (f"{spec_text}\n\n---\n모듈 파일명은 {slug}.py, 테스트는 `from {slug} import ...` 로 가져온다. "
            f"위 스펙대로 구현하라.\n출력은 정확히 다음 형식이다:\n# === MODULE ===\n```python\n...\n```\n"
            f"# === TEST ===\n```python\n...\n```\n"
            f"테스트 파일에서 math 등 필요한 stdlib import를 반드시 포함하라.")


def split_blocks(raw: str) -> tuple[str, str] | None:
    def grab(marker: str) -> str | None:
        m = re.search(rf"#\s*===\s*{marker}\s*===\s*(.*?)(?=#\s*===\s*(?:MODULE|TEST)\s*===|\Z)", raw, re.S)
        if not m:
            return None
        body = m.group(1)
        f = re.search(r"```(?:python|py)?\s*\n(.*?)```", body, re.S)
        return (f.group(1) if f else body).strip("\n") + "\n"
    mod, test = grab("MODULE"), grab("TEST")
    return (mod, test) if mod and test and mod.strip() and test.strip() else None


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
        r = gemini_text.generate(prompt)
        return {"text": r.get("text"), "error": r.get("error"), "calls": r.get("calls", 1), "model": r.get("model")}
    from ai_gateway.adapters.base import TextRequest
    from ai_gateway.adapters.ollama_text import OllamaTextAdapter
    ad = OllamaTextAdapter(os.environ.get("AI_GATEWAY_OLLAMA", "http://127.0.0.1:11434"))
    res = ad.generate({"id": "local", "ollama_name": model},
                      TextRequest(model=model, prompt=prompt, system=SYSTEM, temperature=temperature,
                                  max_tokens=max_tokens, timeout_sec=timeout))
    return {"text": res.text if res.ok else None, "error": res.error, "calls": 1, "model": model}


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


def run_pytest(outdir: Path, test_file: Path, timeout: int = 180) -> dict:
    py = find_pytest_python()
    if not py:
        return {"ok": False, "error": "No module named pytest (사용 가능한 인터프리터 없음)"}
    env = {**os.environ, "PYTHONPATH": str(outdir)}
    try:
        p = subprocess.run([py, "-m", "pytest", "-q", "-p", "no:cacheprovider", test_file.name],
                           cwd=str(outdir), env=env, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"pytest 시간초과 {timeout}s"}
    out = (p.stdout + p.stderr).decode("utf-8", "replace")
    return {"ok": p.returncode == 0, "exit": p.returncode, "tail": out[-600:]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--slug", default=None)
    ap.add_argument("--source", default="ollama", choices=["ollama", "gemini"])
    ap.add_argument("--model", default="qwen3:14b")
    ap.add_argument("--temperature", type=float, default=0.1)
    ap.add_argument("--max-tokens", type=int, default=1800)
    ap.add_argument("--attempts", type=int, default=2)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--timeout", type=int, default=600)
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
    rep = {"ok": False, "source": a.source, "model": a.model, "calls": 0, "attempts": 0, "contract": [],
           "pytest": None, "files": {}, "elapsed": 0.0}
    code, mod_src, test_src, feedback = 3, "", "", ""
    for n in range(1, max(1, a.attempts) + 1):
        rep["attempts"] = n
        g = generate_text(a.source, a.model, prompt + feedback, a.temperature, a.max_tokens, a.timeout)
        rep["calls"] += g.get("calls") or 1
        raw = g.get("text")
        if not raw:
            rep["error"] = g.get("error") or "빈 응답"
            code = 3
            break
        (outdir / f"raw_{n}.txt").write_text(raw, encoding="utf-8")
        blocks = split_blocks(raw)
        if not blocks:
            code, rep["error"] = 4, "MODULE/TEST 블록 분해 실패"
            feedback = "\n\n[이전 출력 오류] 형식 마커/코드 블록이 없다. 형식을 정확히 지켜라."
            continue
        mod_src, test_src = blocks
        rep["contract"] = check_contract(spec, mod_src, test_src)
        if rep["contract"]:
            code = 5
            feedback = "\n\n[이전 초안 계약 위반 — 고쳐서 다시]\n- " + "\n- ".join(rep["contract"])
            continue
        code = 0
        rep.pop("error", None)
        break
    if code in (0, 5) and mod_src:      # 위반이어도 검토용으로 마지막 초안은 남긴다
        mf, tf = outdir / f"{slug}.py", outdir / f"test_{slug}.py"
        mf.write_text(mod_src, encoding="utf-8")
        tf.write_text(test_src, encoding="utf-8")
        rep["files"] = {"module": str(mf), "test": str(tf)}
    if code == 0:
        try:
            py_compile.compile(str(mf), doraise=True, cfile=str(outdir / f"{slug}.pyc"))
            py_compile.compile(str(tf), doraise=True, cfile=str(outdir / f"test_{slug}.pyc"))
        except py_compile.PyCompileError as e:
            code, rep["error"] = 7, f"문법 오류: {str(e)[:300]}"
        else:
            rep["pytest"] = run_pytest(outdir, tf)
            if not rep["pytest"]["ok"]:
                code = 6
    rep["ok"] = code == 0
    rep["exit_code"] = code
    rep["elapsed"] = round(time.time() - t0, 1)
    (outdir / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.report:
        rp = Path(a.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.stdout.write(f"ok={rep['ok']} exit={code} source={a.source}/{a.model} calls={rep['calls']} attempts={rep['attempts']}\n"
                     f"contract={rep['contract']}\npytest={(rep['pytest'] or {}).get('ok')} {(rep['pytest'] or {}).get('error', '')}\n"
                     f"files={rep['files']}\nerror={rep.get('error')}\nelapsed={rep['elapsed']}s\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
