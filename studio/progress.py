"""워커 실시간 진척률 기록 (Phase 64).

`progress.json` = {"task", "percent"(0~100), "stage", "status"(running|done|failed), "started_at", "updated_at"}
- 드라이브 큐가 있으면 `<shorts-queue>/rendered/progress.json`, 항상 로컬 `output/worker/progress.json` 에도 쓴다.
- 기록 실패(드라이브 동기화 끊김 등)는 워커를 멈추지 않는다.
- 조회: `check_progress.bat` 더블클릭 또는 `python -m studio.progress`.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "output" / "worker" / "progress.json"
NAME = "progress.json"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _write(p: Path, data: dict) -> bool:
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".part")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, p)
        return True
    except OSError:
        return False


class Progress:
    """작업 하나의 진척률. update(percent, stage) 로 갱신, done()/fail() 로 마무리."""

    def __init__(self, task: str, queue: Path | None = None, local: Path | None = LOCAL):
        self.task, self.started = task, _now()
        self.targets = [t for t in ((Path(queue) / "rendered" / NAME) if queue else None, local) if t]
        self.data: dict = {}

    def update(self, percent: float, stage: str, status: str = "running") -> dict:
        self.data = {"task": self.task, "percent": max(0, min(100, int(round(percent)))), "stage": stage,
                     "status": status, "started_at": self.started, "updated_at": _now()}
        for t in self.targets:
            _write(t, self.data)
        return self.data

    def done(self, stage: str = "완료") -> dict:
        return self.update(100, stage, "done")

    def fail(self, stage: str) -> dict:
        return self.update(self.data.get("percent", 0), stage[:300], "failed")


class _Null:
    def update(self, *a, **k):
        return {}

    done = fail = update


NULL = _Null()


def read(queue: Path | None = None) -> dict | None:
    """드라이브 쪽을 먼저, 없으면 로컬 progress.json 을 읽는다."""
    for p in ([Path(queue) / "rendered" / NAME] if queue else []) + [LOCAL]:
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.path.insert(0, str(ROOT))
    q = None
    try:
        from studio.worker import find_queue
        q = find_queue(sys.argv[1] if len(sys.argv) > 1 else None)
    except Exception:
        pass
    d = read(q)
    if not d:
        print("진행 중인 작업 기록이 없습니다 (progress.json 없음).")
        return 1
    bar = "#" * (d.get("percent", 0) // 5) + "-" * (20 - d.get("percent", 0) // 5)
    state = {"running": "진행 중", "done": "완료", "failed": "실패"}.get(d.get("status"), d.get("status", "?"))
    print(f"작업 : {d.get('task')}")
    print(f"진행 : [{bar}] {d.get('percent')}%  ({state})")
    print(f"단계 : {d.get('stage')}")
    print(f"갱신 : {d.get('updated_at')}  (시작 {d.get('started_at')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
