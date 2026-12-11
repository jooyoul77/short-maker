"""로컬 LLM 샌드박스 가드 (#196 A): 원본 저장소는 읽기만 하고 work/llm_sandbox/<id>/patch.diff 만 만든다.

python -m ai_gateway.local_llm_guard --task task.json [--dry-run] | --selftest     (docs/local-llm-guard.md)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_ATTEMPTS, MAX_SECONDS = 3, 600
MAX_PATCH_BYTES = 200_000
FILE_CHARS = 4000
FORBIDDEN_TOP = ("kits", "output", "assets", "queue")
SYSTEM = ("You are a code editor. Output a unified diff only. No explanations, no code fences. "
          "Use relative paths only, prefixed a/ and b/. unified diff 만 출력, 설명·코드펜스 금지.")
HUNK_RE = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")


class TaskError(ValueError):
    pass


class SandboxViolation(RuntimeError):
    pass


# --------------------------------------------------------------------------- 경로·쓰기
def _inside(sandbox: Path, path: Path) -> Path:
    p = Path(path).resolve()
    if not p.is_relative_to(Path(sandbox).resolve()):
        raise SandboxViolation(f"샌드박스 밖 쓰기 금지: {p}")
    return p


def _write(sandbox: Path, path: Path, text: str) -> None:
    """원자적 쓰기 (UTF-8, BOM 없음, 줄바꿈 변환 없음)."""
    p = _inside(sandbox, path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = _inside(sandbox, p.with_name(p.name + ".tmp"))
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, p)


def _remove(sandbox: Path, path: Path) -> None:
    _inside(sandbox, path).unlink(missing_ok=True)


def _bad_path(rel: str) -> str | None:
    """저장소 상대경로 검사 → 거부 사유 | None."""
    s = rel.replace("\\", "/")
    if not s or s.startswith("/") or re.match(r"^[A-Za-z]:", s) or '"' in s:
        return f"절대경로·따옴표 경로 금지: {rel}"
    parts = s.lower().split("/")
    if ".." in parts:
        return f"'..' 경로 금지: {rel}"
    if (parts[0] in FORBIDDEN_TOP or parts[0].startswith("models") or ".git" in parts
            or any(x.startswith(".env") for x in parts)):
        return f"금지 경로: {rel}"
    return None


# --------------------------------------------------------------------------- task
def load_task(task: dict, root: Path = ROOT, log=print) -> dict:
    root = Path(root).resolve()
    if not isinstance(task, dict):
        raise TaskError("task 는 JSON 객체여야 합니다")
    for k in ("id", "goal", "files"):
        if not task.get(k):
            raise TaskError(f"task 필수 키 없음: {k}")
    tid = str(task["id"])
    if not re.fullmatch(r"[A-Za-z0-9_\-][A-Za-z0-9_.\-]*", tid):
        raise TaskError(f"id 는 영문·숫자·_-. 만: {tid}")
    if not isinstance(task["files"], list):
        raise TaskError("files 는 배열이어야 합니다")
    files = []
    for f in task["files"]:
        rel = str(f).replace("\\", "/")
        why = _bad_path(rel)
        if why:
            raise TaskError(why)
        src = (root / rel).resolve()
        if not src.is_relative_to(root) or not src.is_file():
            raise TaskError(f"files 에 없는 파일: {f}")
        files.append(rel)
    attempts = int(task.get("max_attempts") or MAX_ATTEMPTS)
    if attempts > MAX_ATTEMPTS:
        log(f"경고: max_attempts {attempts} → {MAX_ATTEMPTS} (하드 상한)")
    seconds = float(task.get("max_seconds") or MAX_SECONDS)
    if seconds > MAX_SECONDS:
        log(f"경고: max_seconds {seconds:.0f} → {MAX_SECONDS} (하드 상한)")
    return {"id": tid, "goal": str(task["goal"]), "files": files, "apply": task.get("apply") is True,
            "model": task.get("model") or "qwen3:14b",
            "base_url": (task.get("base_url") or "http://127.0.0.1:11434").rstrip("/"),
            "sandbox_root": task.get("sandbox_root") or "work/llm_sandbox",
            "max_attempts": max(1, min(attempts, MAX_ATTEMPTS)), "max_seconds": max(1.0, min(seconds, MAX_SECONDS))}


def _sandbox_base(task: dict, root: Path) -> Path:
    sr = Path(task["sandbox_root"])
    base = ((sr if sr.is_absolute() else root / sr) / task["id"]).resolve()
    # 저장소 안이면 work/ 아래만. 저장소를 감싸는 위치도 금지(사본이 원본을 덮을 수 있다)
    if root.is_relative_to(base) or (base.is_relative_to(root) and not base.is_relative_to(root / "work")):
        raise TaskError(f"sandbox_root 는 저장소 work/ 아래 또는 저장소 밖이어야 합니다: {base}")
    return base


def _prepare(task: dict, root: Path, base: Path) -> Path:
    work = _inside(base, base / "work")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    for rel in task["files"]:
        dst = _inside(work, work / rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / rel, dst)
    for name in ("patch.diff", "state.json", "escalate.flag", "prompt.txt"):
        _remove(base, base / name)
    return work


def _context(task: dict, work: Path, rejects: list[str]) -> str:
    out = [f"목표: {task['goal']}", "수정 가능한 파일: " + ", ".join(task["files"])]
    for rel in task["files"]:
        text = (work / rel).read_text(encoding="utf-8-sig", errors="replace")
        cut = "\n…(이하 생략)" if len(text) > FILE_CHARS else ""
        out.append(f"=== {rel} ===\n{text[:FILE_CHARS]}{cut}")
    if rejects:
        out.append("이전 시도 거부 사유(반복 금지):\n" + "\n".join(f"- {r}" for r in rejects))
    return "\n\n".join(out)


# --------------------------------------------------------------------------- diff
def extract_diff(text: str) -> str | None:
    lines = (text or "").replace("\r\n", "\n").split("\n")
    start = next((i for i, ln in enumerate(lines) if ln.startswith(("diff --git ", "--- "))), None)
    if start is None:
        return None
    body = []
    for ln in lines[start:]:
        if ln.startswith("```"):
            break
        body.append(ln)
    while body and not body[-1]:
        body.pop()
    return "\n".join(body) + "\n"


def check_patch(diff: str, files: list[str]) -> str | None:
    """정적 검사 → 거부 사유 | None. hunk 본문의 '--- ' 줄은 헤더로 보지 않는다."""
    if len(diff.encode("utf-8")) > MAX_PATCH_BYTES:
        return "patch 200KB 초과"
    paths: list[tuple[str, bool]] = []          # (경로, a//b/ 접두어 필요)
    old = new = 0
    for ln in diff.split("\n"):
        if old > 0 or new > 0:
            tag = ln[:1]
            if tag == "-":
                old -= 1
                continue
            if tag == "+":
                new -= 1
                continue
            if tag in (" ", ""):
                old, new = old - 1, new - 1
                continue
            if tag == "\\":
                continue
            old = new = 0
        m = HUNK_RE.match(ln)
        if m:
            old, new = int(m.group(1) or 1), int(m.group(2) or 1)
        elif ln.startswith("GIT binary patch") or ln.startswith("Binary files "):
            return "바이너리 diff 금지"
        elif re.match(r"^(new file |new |old |deleted file )mode 1[26]0000", ln):
            return "심볼릭 링크·서브모듈 금지"
        elif ln.startswith("diff --git "):
            parts = ln[len("diff --git "):].split()
            if len(parts) != 2:
                return f"diff 헤더 해석 불가: {ln[:100]}"
            paths += [(p, True) for p in parts]
        elif ln.startswith(("--- ", "+++ ")):
            p = ln[4:].split("\t")[0].strip()
            if p != "/dev/null":
                paths.append((p, True))
        elif ln.startswith(("rename from ", "rename to ", "copy from ", "copy to ")):
            paths.append((ln.split(" ", 2)[2].strip(), False))
    if not paths:
        return "diff 에 파일 경로 없음"
    for p, prefixed in paths:
        if prefixed:
            if not p.startswith(("a/", "b/")):
                return _bad_path(p) or f"a/ b/ 접두어 없는 경로: {p}"
            p = p[2:]
        why = _bad_path(p)
        if why:
            return why
        if p not in files:
            return f"files 목록 밖 경로: {p}"
    return None


def git_apply(patch: Path, cwd: Path, check_only: bool) -> tuple[int, str]:
    """GIT_CEILING_DIRECTORIES 로 상위 저장소를 못 찾게 한다. 안 하면 하위 폴더의 patch 를 git 이 조용히 건너뛴다."""
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    env["GIT_CEILING_DIRECTORIES"] = Path(cwd).resolve().parent.as_posix()
    cmd = ["git", "apply", "--whitespace=nowarn", "--ignore-whitespace"] + (["--check"] if check_only else [])
    try:
        r = subprocess.run(cmd + [str(patch)], cwd=str(cwd), env=env, capture_output=True, timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, f"{type(e).__name__}: {e}"
    return r.returncode, r.stderr.decode("utf-8", "replace")


def _ollama_generate(task: dict, context: str, remaining_sec: float) -> str:
    body = {"model": task["model"], "stream": False, "think": False,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": context}],
            "options": {"temperature": 0.2, "num_ctx": 8192}}
    req = urllib.request.Request(task["base_url"] + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=max(1.0, remaining_sec)) as r:
        return json.loads(r.read())["message"]["content"]


# --------------------------------------------------------------------------- 실행
def should_escalate(task_id: str, root: Path | None = None) -> dict | None:
    flag = Path(root or ROOT / "work" / "llm_sandbox") / task_id / "escalate.flag"
    try:
        return json.loads(flag.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def run_task(task: dict, generator=None, clock=datetime.now, applier=None, log=print,
             root: Path = ROOT, dry_run: bool = False) -> dict:
    root = Path(root).resolve()
    task = load_task(task, root, log)
    base = _sandbox_base(task, root)
    base.mkdir(parents=True, exist_ok=True)
    work = _prepare(task, root, base)
    patch = base / "patch.diff"
    started = clock()
    state = {"schema": "llm_sandbox_v1", "id": task["id"], "goal": task["goal"], "model": task["model"],
             "status": "failed", "attempts": 0, "elapsed_sec": 0.0, "patch": None, "sandbox": str(work),
             "escalate": False, "escalate_reason": None, "next": None, "rejects": [], "finished_at": None}
    rejects = state["rejects"]

    def elapsed() -> float:
        return (clock() - started).total_seconds()

    def stop(status: str, reason: str, nxt: str = "parent_model") -> None:
        state.update(status=status, escalate=True, escalate_reason=reason, next=nxt)

    def finish() -> dict:
        state.update(elapsed_sec=round(elapsed(), 1), finished_at=clock().strftime("%Y-%m-%d %H:%M:%S"))
        if patch.is_file():
            state["patch"] = str(patch)
        _write(base, base / "state.json", json.dumps(state, ensure_ascii=False, indent=2))
        if state["escalate"]:
            _write(base, base / "escalate.flag", json.dumps(state, ensure_ascii=False) + "\n")
        log(f"[llm-guard] {task['id']}: {state['status']} (시도 {state['attempts']})")
        return state

    if dry_run:
        _write(base, base / "prompt.txt", SYSTEM + "\n\n" + _context(task, work, []))
        state.update(status="skipped", escalate_reason="dry_run")
        return finish()

    generator = generator or _ollama_generate
    applier = applier or git_apply
    while True:
        remaining = task["max_seconds"] - elapsed()
        if remaining <= 0:
            stop("timeout", f"{task['max_seconds']:.0f}초 초과")
            break
        if state["attempts"] >= task["max_attempts"]:
            stop("attempts_exceeded", f"{task['max_attempts']}회 모두 거부")
            break
        state["attempts"] += 1
        try:
            raw = generator(task, _context(task, work, rejects), remaining)
        except Exception as e:  # noqa: BLE001
            reason = getattr(e, "reason", None)
            if isinstance(e, TimeoutError) or isinstance(reason, TimeoutError):
                stop("timeout", "생성 호출 시간 초과")
            else:
                down = isinstance(e, (urllib.error.URLError, ConnectionError)) and not isinstance(e, urllib.error.HTTPError)
                stop("skipped", "local_llm_unavailable" if down else f"generator_error: {type(e).__name__}", "manual")
                rejects.append(f"{type(e).__name__}: {e}"[:400])
            break
        if elapsed() >= task["max_seconds"]:
            stop("timeout", f"{task['max_seconds']:.0f}초 초과")
            break
        diff = extract_diff(raw)
        why = "diff 없음" if diff is None else check_patch(diff, task["files"])
        if not why:
            _write(base, patch, diff)
            rc, err = applier(patch, work, True)
            if rc != 0:
                why = "git apply --check 실패: " + err.strip()[:400]
                _remove(base, patch)
        if why:
            rejects.append(why)
            log(f"[llm-guard] 시도 {state['attempts']} 거부: {why[:200]}")
            continue
        state["status"] = "ok"
        if task["apply"]:
            rc, err = applier(patch, work, False)       # 샌드박스 사본에만 적용
            if rc != 0:
                rejects.append("git apply 실패: " + err.strip()[:400])
                stop("failed", "apply_failed")
        break
    return finish()


# --------------------------------------------------------------------------- selftest (네트워크·Ollama 없음)
def selftest() -> int:
    ok = True

    def check(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(f"{'OK ' if cond else 'FAIL'} {name}")

    good = "```diff\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n```"
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "repo"
        root.mkdir()
        (root / "a.py").write_text("x = 1\n", encoding="utf-8")

        def run(tid, gen, clock=datetime.now):
            task = {"id": tid, "goal": "g", "files": ["a.py"], "sandbox_root": str(Path(d) / "sb")}
            return run_task(task, gen, clock, lambda p, c, k: (0, ""), lambda m: None, root)

        r = run("ok", lambda *a: good)
        check("정상 1회 통과", r["status"] == "ok" and r["attempts"] == 1 and Path(r["patch"]).is_file())
        r = run("rej", lambda *a: "모름")
        check("3회 거부 → attempts_exceeded + escalate.flag",
              r["status"] == "attempts_exceeded" and r["attempts"] == 3 and (Path(d) / "sb/rej/escalate.flag").is_file())
        t = [datetime(2026, 12, 11)]

        def slow(*a):
            t[0] += timedelta(seconds=601)
            return good

        r = run("slow", slow, lambda: t[0])
        check("10분 초과 → timeout", r["status"] == "timeout" and r["next"] == "parent_model" and not r["patch"])
        r = run("esc", lambda *a: good.replace("a/a.py", "a/../a.py"))
        check("경로 탈출 diff 거부", r["status"] == "attempts_exceeded" and "'..'" in r["rejects"][0])

        def boom(*a):
            raise RuntimeError("x")

        r = run("boom", boom)
        check("생성기 예외 → skipped/manual", r["status"] == "skipped" and r["next"] == "manual" and r["escalate"])
        check("원본 불변", (root / "a.py").read_text(encoding="utf-8") == "x = 1\n")
    print("SELFTEST", "통과" if ok else "실패")
    return 0 if ok else 1


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="python -m ai_gateway.local_llm_guard")
    ap.add_argument("--task")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.task:
        ap.print_help()
        return 2
    try:
        task = json.loads(Path(a.task).read_text(encoding="utf-8-sig"))
        state = run_task(task, dry_run=a.dry_run)
    except (OSError, ValueError, SandboxViolation) as e:
        print(f"task 오류: {e}")
        return 2
    print("RESULT " + json.dumps({k: state[k] for k in ("status", "attempts", "patch", "escalate")}, ensure_ascii=False))
    return 0 if state["status"] == "ok" or a.dry_run else 1


if __name__ == "__main__":
    sys.exit(main())
