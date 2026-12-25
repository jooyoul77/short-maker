"""검증 완료 Blender 확장 7종 공용 레지스트리(읽기 전용). 원본은 Test/ 에 두고 경로만 연결한다.

사용: from studio.blender_kit import extensions as ext
  ext.list_ext(stage="detail") / ext.get("grit") / ext.verify() → 경로 누락 목록
"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = Path(__file__).parent / "data" / "extensions.json"


def load() -> dict:
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


def list_ext(stage: str | None = None) -> list[dict]:
    return [e for e in load()["extensions"] if stage in (None, e["stage"])]


def get(ext_id: str) -> dict | None:
    return next((e for e in load()["extensions"] if e["id"] == ext_id), None)


def path_of(ext_id: str) -> Path:
    e = get(ext_id)
    if e is None:
        raise KeyError(ext_id)
    return ROOT / e["path"]


def verify() -> list[str]:
    """등록된 path·entry·doc 중 존재하지 않는 항목을 반환(빈 리스트=정상)."""
    missing = []
    for e in load()["extensions"]:
        for k in ("path", "entry", "doc"):
            if e.get(k) and not (ROOT / e[k]).exists():
                missing.append(f"{e['id']}.{k}={e[k]}")
    return missing
