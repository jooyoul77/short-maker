"""3단계 PASS 상태 파일(state.json).

단계: test → qa → render(품질 게이트). 앞 단계가 PASS 가 아니면 뒤 단계는 PASS 로 못 바꾼다.
sha(또는 작업 키)가 바뀌면 모든 단계가 초기화된다(옛 PASS 재사용 금지).
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from .atomic import read_json, write_json

STAGES = ("test", "qa", "render")


class StateError(RuntimeError):
    pass


class PassState:
    def __init__(self, path: Path, key: str):
        self.path, self.key = Path(path), key
        d = read_json(self.path, {}) or {}
        if d.get("key") != key:
            d = {"key": key, "stages": {}}
        self.data = d

    def status(self, stage: str) -> str:
        return self.data["stages"].get(stage, {}).get("status", "PENDING")

    def all_pass(self) -> bool:
        return all(self.status(s) == "PASS" for s in STAGES)

    def next_stage(self) -> str | None:
        return next((s for s in STAGES if self.status(s) != "PASS"), None)

    def mark(self, stage: str, ok: bool, note: str = "") -> None:
        if stage not in STAGES:
            raise StateError(f"알 수 없는 단계: {stage}")
        if ok:
            for prev in STAGES[: STAGES.index(stage)]:
                if self.status(prev) != "PASS":
                    raise StateError(f"{prev} 가 PASS 가 아니라 {stage} 를 PASS 처리할 수 없다")
        self.data["stages"][stage] = {
            "status": "PASS" if ok else "FAIL",
            "note": note,
            "at": dt.datetime.now().isoformat(timespec="seconds"),
        }
        if not ok:  # 실패하면 뒤 단계 무효화
            for nxt in STAGES[STAGES.index(stage) + 1 :]:
                self.data["stages"].pop(nxt, None)
        write_json(self.path, self.data)
