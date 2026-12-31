"""Test → QA → Prod 승격을 한 명령으로: `python tools/ship.py` (규격 docs/specs/ship_tool.md).

판단은 순수 함수(overlap·worker_restart_needed·plan, free_chain 이 작성)에 두고, 실행은 main 이 조립한다.
재사용: tools/promote.py 의 next_tag·is_idle·qa_marker. 푸시·queue/ 접근·외부 발행은 하지 않는다.
shortcut: Prod 작업 폴더(D:\\shorts-maker-prod)가 없어 main 을 제자리에서 빨리감기한다. 전용 prod 폴더가 생기면 promote.promote 로 교체.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import promote as P  # noqa: E402

PROD_MAIN = Path(r"D:\shorts-maker")
TEST_BRANCH = "test/main-20261230"

WORKER_OWNED = ("queue/", "state/", "output/", "logs/", "rendered/", "work/")


def is_worker_owned(path: str) -> bool:
    normalized = path.replace("\\", "/")
    return normalized.startswith(WORKER_OWNED)


def overlap(changed: list[str], dirty: list[str]) -> list[str]:
    """두 목록의 교집합을 정렬해서 반환."""
    filtered_changed = [p for p in changed if not is_worker_owned(p)]
    filtered_dirty = [p for p in dirty if not is_worker_owned(p)]
    return sorted(list(set(filtered_changed) & set(filtered_dirty)))


def worker_only(paths: list[str]) -> bool:
    return all(is_worker_owned(p) for p in paths)


def worker_restart_needed(changed: list[str]) -> bool:
    """changed 에 조건을 만족하는 파이썬 파일 경로가 있으면 True 반환."""
    prefixes = ("studio/", "ai_gateway/", "tools/")
    for path in changed:
        if path.startswith(prefixes) and path.endswith(".py") and "tests/" not in path:
            return True
    return False


def plan(qa_sha: str, head_sha: str, idle: bool, changed: list[str], dirty: list[str], qa_to_head_files: list[str] | None = None) -> dict:
    """배포 가능 여부와 사유를 판정하여 딕셔너리로 반환."""
    if not changed:
        return {"ok": False, "reason": "nothing_to_ship"}
    if qa_sha != head_sha:
        if qa_to_head_files is not None and worker_only(qa_to_head_files):
            pass
        else:
            return {"ok": False, "reason": "qa_not_passed"}
    if not idle:
        return {"ok": False, "reason": "not_idle"}

    intersect = overlap(changed, dirty)
    if intersect:
        return {"ok": False, "reason": "overlap:" + ",".join(intersect)}

    return {"ok": True, "reason": ""}


# ---- 조립 (아래는 git·프로세스를 만지므로 단위 테스트 대신 실제 실행으로 검증) ----
def _lines(repo: Path, *args: str) -> list[str]:
    return [x for x in P.git(repo, *args).splitlines() if x.strip()]


def _qa_sha() -> str:
    """`just qa` 가 Test 에서 남긴 output/sm/state.json 의 key(검사한 커밋). test·qa 단계가 모두 PASS 일 때만 돌려준다."""
    try:
        d = json.loads((Path(TEST_ROOT) / "output" / "sm" / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    st = d.get("stages") or {}
    ok = all((st.get(k) or {}).get("status") == "PASS" for k in ("test", "qa"))
    return str(d.get("key") or "") if ok else ""


TEST_ROOT = str(Path(__file__).resolve().parents[1])


def _worker_status(prod: Path) -> dict:
    try:
        return json.loads((prod / "output" / "worker" / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Test→QA→Prod 승격 한 줄 도구")
    ap.add_argument("--dry-run", action="store_true", help="판단만 출력하고 아무것도 바꾸지 않는다")
    a = ap.parse_args(argv)
    test, prod = Path(TEST_ROOT), PROD_MAIN
    head = P.git(test, "rev-parse", TEST_BRANCH)
    changed = _lines(prod, "diff", "--name-only", "main", TEST_BRANCH)
    dirty = sorted(set(_lines(prod, "diff", "--name-only")) | set(_lines(prod, "ls-files", "--others", "--exclude-standard")))
    
    qa_sha = _qa_sha()
    qa_to_head_files = None
    if qa_sha:
        qa_to_head_files = _lines(test, "diff", "--name-only", qa_sha, head)
    
    p = plan(qa_sha, head, P.is_idle(prod), changed, dirty, qa_to_head_files=qa_to_head_files)
    print(f"계획: {'OK' if p['ok'] else '중단'} {p['reason']} | 변경 {len(changed)}개 | 워커 재기동 {'필요' if worker_restart_needed(changed) else '불필요'}")
    if not p["ok"] or a.dry_run:
        return 0 if a.dry_run and p["ok"] else (0 if p["reason"] == "nothing_to_ship" else 2)
    tag = P.next_tag(P.prod_tags(prod))
    P.git(prod, "tag", tag, TEST_BRANCH)
    P.git(prod, "merge", "--ff-only", TEST_BRANCH)
    if P.QA.is_dir():
        P.git(P.QA, "checkout", "-q", "--detach", "main")
    print(f"승격 완료: main={P.git(prod, 'rev-parse', '--short', 'main')} 롤백 태그={tag}")
    if worker_restart_needed(changed):
        subprocess.Popen(["cmd", "/c", str(prod / "24_restart_worker.bat")], creationflags=0x00000008 | 0x00000200,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(45)
        st = _worker_status(prod)
        q = st.get("queue", {})
        print(f"워커 확인: 갱신 {st.get('updated_at')} 대기 {q.get('pending')} 처리 {q.get('processing')}")
        if not st:
            print(f"⚠ 워커 상태를 읽지 못했다 — 롤백은 `git tag` 로 {tag} 를 확인하고 사람이 복원(자동 reset 금지)")
            return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
