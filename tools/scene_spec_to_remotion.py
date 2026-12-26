"""scene_spec_v1 → Remotion props 경량 변환기(초안). Remotion 은 실행하지 않는다.

HTML 시안에서 OK 난 컷 1개(--scene id)만 변환한다.
shortcut: StoryGenNews 컷(NewsShot) 최소 필드만 채움, 차트·스탯 상세는 시안 OK 후 확장.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

FPS = 30
ROLES = {"hook", "twist", "data", "kr_impact", "divergence", "check"}


def load(path: str | Path) -> dict:
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    if spec.get("schema") != "scene_spec_v1" or not spec.get("scenes"):
        raise ValueError("scene_spec_v1 형식이 아닙니다")
    return spec


def scene_to_props(spec: dict, scene_id: str) -> dict:
    scenes = spec["scenes"]
    idx = next((i for i, s in enumerate(scenes) if s["id"] == scene_id), None)
    if idx is None:
        raise KeyError(f"scene id 없음: {scene_id}")
    s = scenes[idx]
    if s["hook_role"] not in ROLES:
        raise ValueError(f"hook_role 오류: {s['hook_role']}")
    facts = spec.get("facts", {})
    stats = [{"label": r, "value": facts[r]} for r in s["facts_refs"] if r in facts]
    frames = round(s["duration_sec"] * FPS)
    return {
        "schema": "storygen_news_props_v1",
        "slug": f"{spec['slug']}_{s['id']}",
        "template": "news",
        "format": {"width": 1080, "height": 1920, "fps": FPS, "frames": frames,
                   "duration_s": s["duration_sec"], "aspect": "9:16"},
        "skin": s["style_skin"],
        "shots": [{
            "index": 0, "id": s["id"], "start": 0, "end": s["duration_sec"],
            "duration": s["duration_sec"], "frames": [0, frames],
            "headline": s["narration"], "chiron": None, "stats": stats, "chart": None,
            "photo": "real" if s["media_assets"] else "graphic",
            "background": {"kind": "still", "asset": (s["media_assets"] or [None])[0]},
            "component": s["visual_component"], "hook_role": s["hook_role"],
        }],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--scene", required=True)
    ap.add_argument("-o", "--out")
    a = ap.parse_args(argv)
    out = json.dumps(scene_to_props(load(a.spec), a.scene), ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).write_text(out, encoding="utf-8")
    else:
        sys.stdout.write(out + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
