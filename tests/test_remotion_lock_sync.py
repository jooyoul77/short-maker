"""sm/engines/remotion: package.json 이 요구하는 버전과 package-lock.json 이 고정한 버전이 같아야 `npm ci` 가 된다.
(어긋나면 깨끗한 Test/QA 에서 렌더가 `could not determine executable to run` 로 실패 — 2026-12-30 사례)"""
import json
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "sm" / "engines" / "remotion"


def test_package_json_and_lock_versions_match():
    pkg = json.loads((DIR / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((DIR / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    wanted = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
    bad = []
    for name, spec in wanted.items():
        locked = (lock.get(f"node_modules/{name}") or {}).get("version")
        exact = spec.lstrip("^~")
        if spec[0] not in "^~" and locked != exact:     # 정확 버전으로 고정된 것만 엄격 비교
            bad.append(f"{name}: package.json {spec} / lock {locked}")
    assert not bad, "; ".join(bad)
