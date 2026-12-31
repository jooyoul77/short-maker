"""Test→QA→Prod 승격/롤백 (Phase 1). 사용: python tools/promote.py promote|rollback|status|link-assets|size-guard

- 데몬·스케줄러는 prod worktree(D:\\shorts-maker-prod)만 바라본다. prod 가 없으면 승격은 거부된다(프로덕션 무변경).
- 승격 조건: QA 통과 마커(output/qa/last_pass.json)의 sha == 승격 대상 sha, 큐 idle, promote.lock 획득.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = Path(os.environ.get("SHORTS_MAIN_ROOT") or ROOT)
PROD = Path(os.environ.get("SHORTS_PROD_ROOT", r"D:\shorts-maker-prod"))
QA = Path(os.environ.get("SHORTS_QA_ROOT", r"D:\shorts-maker-qa"))
SHARED = Path(os.environ.get("SHORTS_SHARED_ASSETS", r"D:\shared_assets"))
MAX_BYTES = 5 * 1024 * 1024
BAD_EXT = {".mp4", ".mov", ".blend", ".wav", ".safetensors", ".ckpt", ".pt", ".gguf"}


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def qa_marker(main: Path = MAIN) -> Path:
    return main / "output" / "qa" / "last_pass.json"


def write_qa_pass(sha: str, main: Path = MAIN) -> None:
    p = qa_marker(main)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"sha": sha, "at": dt.datetime.now().isoformat(timespec="seconds")}), encoding="utf-8")


STATUS_MAX_AGE_S = 300


def is_idle(main: Path = MAIN) -> bool:
    """워커 status.json 이 신선(300초 이내)하면 그 처리 건수를 믿고, 아니면 processing 폴더로 판정한다.
    (폴더의 고아 파일은 워커가 세지 않는다 — studio/queue/store.py: 등록된 항목만 집계)"""
    try:
        data = json.loads((main / "output" / "worker" / "status.json").read_text(encoding="utf-8"))
        age = (dt.datetime.now() - dt.datetime.strptime(data["updated_at"], "%Y-%m-%d %H:%M:%S")).total_seconds()
        if age <= STATUS_MAX_AGE_S:
            if int(data["queue"]["processing"]) == 0:
                return True
            # 끊긴 작업이 '처리 중'으로 남아도(워커 강제 재기동 뒤) 지금 실행 중인 작업이 없으면 쉬는 것이다.
            # shortcut: 워커가 작업을 집은 직후 current 가 비는 짧은 틈은 무시, lease 복구가 막아 준다
            return "current" in (data.get("worker") or {}) and data["worker"]["current"] is None
    except Exception:  # noqa: BLE001 - 상태 파일이 없거나 깨지면 폴더 검사로
        pass
    d = main / "queue" / "processing"
    return not (d.is_dir() and any(d.iterdir()))


@contextmanager
def promote_lock(main: Path = MAIN):
    p = main / "output" / "worker" / "promote.lock"
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError("promote.lock 이 이미 있다(다른 승격 진행 중)")
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield p
    finally:
        try:
            p.unlink()
        except FileNotFoundError:
            pass


def prod_tags(repo: Path) -> list[str]:
    out = git(repo, "tag", "--list", "prod/*", "--sort=creatordate")
    return [t for t in out.splitlines() if t]


def next_tag(existing: list[str], today: dt.date | None = None) -> str:
    day = (today or dt.date.today()).strftime("%Y%m%d")
    n = sum(1 for t in existing if t.startswith(f"prod/{day}-"))
    return f"prod/{day}-{n + 1}"


def _check_common(main: Path, prod: Path) -> None:
    if not prod.is_dir():
        raise RuntimeError(f"prod worktree 없음({prod}) — 승격 거부(프로덕션 무변경)")
    if not is_idle(main):
        raise RuntimeError("큐가 idle 이 아니다(queue/processing 에 작업 있음) — 나중에 다시")


def promote(sha: str | None = None, main: Path = MAIN, prod: Path = PROD) -> str:
    sha = git(main, "rev-parse", sha or "HEAD")
    m = qa_marker(main)
    if not m.is_file() or json.loads(m.read_text(encoding="utf-8")).get("sha") != sha:
        raise RuntimeError("QA 통과 기록이 이 커밋과 다르다 — `just qa` 먼저")
    _check_common(main, prod)
    with promote_lock(main):
        prev = git(prod, "rev-parse", "HEAD")
        tag = next_tag(prod_tags(main))
        git(main, "tag", tag, sha)
        try:
            git(prod, "checkout", "--detach", tag)
        except RuntimeError:
            git(prod, "checkout", "--detach", prev)
            raise
    return tag


def rollback(main: Path = MAIN, prod: Path = PROD) -> str:
    _check_common(main, prod)
    with promote_lock(main):
        tags = prod_tags(main)
        cur = git(prod, "rev-parse", "HEAD")
        shas = [(t, git(main, "rev-list", "-n1", t)) for t in tags]
        idx = [i for i, (_, s) in enumerate(shas) if s == cur]
        if not idx or idx[-1] == 0:
            raise RuntimeError("되돌릴 직전 prod 태그가 없다")
        tag = shas[idx[-1] - 1][0]
        git(prod, "checkout", "--detach", tag)
    return tag


def link_assets(worktree: Path = QA, shared: Path = SHARED) -> str:
    """worktree\\shared_assets 정션 → D:\\shared_assets (없으면 생성). 이미 있으면 그대로."""
    shared.mkdir(parents=True, exist_ok=True)
    link = worktree / "shared_assets"
    if link.exists():
        return f"이미 있음: {link}"
    if os.name == "nt":
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(shared)], capture_output=True)
        if r.returncode:
            raise RuntimeError((r.stdout + r.stderr).decode("cp949", "replace"))
    else:
        link.symlink_to(shared, target_is_directory=True)
    return f"정션: {link} -> {shared}"


def size_guard(repo: Path = ROOT, rev: str = "HEAD") -> list[str]:
    """5MB 초과·영상/블렌드/모델 확장자 추적 파일을 찾는다(커밋 전 점검용)."""
    bad = []
    for line in git(repo, "ls-tree", "-r", "-l", rev).splitlines():
        meta, path = line.split("\t", 1)
        size = meta.split()[-1]
        size = int(size) if size.isdigit() else 0
        if size > MAX_BYTES or Path(path).suffix.lower() in BAD_EXT:
            bad.append(f"{path} ({size // 1024} KB)")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["promote", "rollback", "status", "link-assets", "size-guard", "qa-pass"])
    ap.add_argument("--sha")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "promote":
            print("승격:", promote(a.sha))
        elif a.cmd == "rollback":
            print("롤백:", rollback())
        elif a.cmd == "link-assets":
            print(link_assets())
        elif a.cmd == "qa-pass":
            write_qa_pass(git(QA if QA.is_dir() else MAIN, "rev-parse", "HEAD"))
            print("QA 통과 기록")
        elif a.cmd == "size-guard":
            bad = size_guard()
            print("\n".join(bad) or "OK")
            return 1 if bad and os.environ.get("SIZE_GUARD_STRICT") else 0
        else:
            print(f"idle={is_idle()} prod={'있음' if PROD.is_dir() else '없음'} qa={'있음' if QA.is_dir() else '없음'}")
            print("tags:", prod_tags(MAIN)[-3:])
    except RuntimeError as e:
        print("거부:", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
