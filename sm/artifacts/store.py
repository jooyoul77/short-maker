"""아티팩트 저장소 + 상태 전이 + sha256 잠금.

상태: TEST_BUILT → QA_PASSED → APPROVED → PROD_READY → PUBLISHED
환경: SM_ENV=test(제작) / qa(검증) / prod(발행). 단계마다 허용 환경이 다르다.
"""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

from sm.core.atomic import read_json, write_json

STATES = ["TEST_BUILT", "QA_PASSED", "APPROVED", "PROD_READY", "PUBLISHED"]
ENV_FOR = {"build": "test", "qa": "qa", "publish": "prod"}


def root() -> Path:
    return Path(os.environ.get("SM_ARTIFACT_ROOT", r"D:\shared_assets\artifacts"))


def require_env(step: str) -> None:
    want = ENV_FOR[step]
    if os.environ.get("SM_ENV") != want:
        raise PermissionError(f"{step} 는 SM_ENV={want} 에서만 실행(현재 {os.environ.get('SM_ENV')!r})")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def bundle_sha(files: dict[str, str]) -> str:
    return hashlib.sha256("\n".join(f"{k}:{v}" for k, v in sorted(files.items())).encode()).hexdigest()


class Artifact:
    def __init__(self, aid: str):
        self.id = aid
        self.dir = root() / aid
        self.meta_path = self.dir / "artifact.json"

    def exists(self) -> bool:
        return self.meta_path.is_file()

    @property
    def data(self) -> dict:
        d = read_json(self.meta_path)
        if d is None:
            raise FileNotFoundError(f"아티팩트 없음: {self.id}")
        return d

    def save(self, d: dict) -> None:
        write_json(self.meta_path, d)

    def create(self, kind: str, files: list[str], meta: dict | None = None) -> dict:
        """dir 안의 files 를 해시 잠금하고 TEST_BUILT 로 기록."""
        hashes = {n: sha256_file(self.dir / n) for n in files}
        d = {"id": self.id, "kind": kind, "state": "TEST_BUILT", "files": hashes,
             "bundle_sha": bundle_sha(hashes), "meta": meta or {},
             "history": [{"state": "TEST_BUILT", "env": os.environ.get("SM_ENV"), "ts": time.time()}]}
        self.save(d)
        return d

    def verify_hash(self) -> list[str]:
        d = self.data
        errs = []
        for n, h in d["files"].items():
            p = self.dir / n
            if not p.is_file():
                errs.append(f"파일 없음: {n}")
            elif sha256_file(p) != h:
                errs.append(f"해시 불일치: {n}")
        if bundle_sha(d["files"]) != d["bundle_sha"]:
            errs.append("bundle_sha 불일치")
        return errs

    def transition(self, src: str, dst: str, **extra) -> dict:
        d = self.data
        if d["state"] != src:
            raise PermissionError(f"{self.id}: 상태 {d['state']} — {src} 여야 {dst} 로 전이")
        d["state"] = dst
        d.update(extra)
        d["history"].append({"state": dst, "env": os.environ.get("SM_ENV"), "ts": time.time()})
        self.save(d)
        return d
