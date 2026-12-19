"""뉴스 엔진(테스트계): raw → StoryGenNews props(storygen_news_props_v1) + 대본 + voice_studio 계획.

렌더(Remotion 굽기)·실합성은 하지 않는다. 산출물은 해시 잠금 가능한 JSON 묶음이다.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from sm.plugins import voice_studio

ROOT = Path(__file__).resolve().parents[2]
DEFAULTS = ROOT / "studio" / "fusion" / "remotion" / "src" / "storygenNewsDefaultProps.json"


def build_props(raw: dict, shots_per_item: int = 1) -> dict:
    p = copy.deepcopy(json.loads(DEFAULTS.read_text(encoding="utf-8")))
    items = raw["items"][:6]
    base = p["shots"][0]
    shots, t = [], 0
    for i, it in enumerate(items):
        s = copy.deepcopy(base)
        dur = 5
        s.update({"index": i, "id": f"shot_{i+1:02d}", "start": t, "end": t + dur, "duration": dur,
                  "frames": [t * 30, (t + dur) * 30], "headline": it["title"][:30], "chiron": raw.get("source", "")[:20],
                  "narration": it.get("text") or it["title"], "stats": [], "chart": None, "photo": "graphic"})
        shots.append(s)
        t += dur
    p["shots"] = shots
    p["title"] = items[0]["title"]
    p["headline"] = items[0]["title"][:30]
    p["source"] = raw.get("source", "")
    p["audio"] = voice_studio.audio_contract(None)
    return p


def script_lines(props: dict) -> list[str]:
    return [s["narration"] for s in props["shots"]]


def build_bundle(raw: dict, out: Path) -> dict:
    """out 디렉터리에 news_props.json·script.json·meta.json 을 쓰고 meta 를 돌려준다."""
    out.mkdir(parents=True, exist_ok=True)
    props = build_props(raw)
    lines = script_lines(props)
    plan = voice_studio.plan(lines)
    (out / "news_props.json").write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "script.json").write_text(json.dumps({"lines": lines, "tts_plan": plan}, ensure_ascii=False, indent=2), encoding="utf-8")
    meta = {"title": props["title"], "title_candidates": [props["title"]], "kind": "news",
            "source": raw.get("source"), "raw_kind": raw.get("kind"), "voice": props["audio"]}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta
