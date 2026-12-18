"""경제 쇼츠 기본 렌더 엔진: Remotion `StoryGenNews` (떨림 없는 뉴스판).

구형 FFmpeg `zoompan` 은 정수 크롭 좌표 때문에 화면이 울렁거렸다. 이 모듈은 씬의 컷 목록을
`storygen_news_props_v1` 로 바꿔 씬 1개 = Remotion 렌더 1회(무음 mp4)로 만든다.
렌더 결과는 기존 `final_mux`(xfade·자막·오디오)가 그대로 이어받는다.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import news_bridge_to_html as nb  # noqa: E402

REMOTION = nb.DEFAULT_REMOTION


def _plain(lines) -> str:
    out = []
    for ln in lines or []:
        out.append("".join(seg[0] for seg in ln))
    return " ".join(out).strip()


def _tone(v: float) -> str:
    return "up" if v > 0 else "down" if v < 0 else "flat"


def scene_props(ep: dict, s: dict, tags: list[str], frames: list[int], fps: int,
                comp_dir: Path, remotion_dir: Path = REMOTION) -> dict:
    """씬 → StoryGenNews props. frames = 컷 시작 프레임들 + 씬 총 프레임(길이 len(tags)+1)."""
    headline = _plain(s.get("title_lines")) or ep.get("title", "")
    bars = (s.get("chart") or {}).get("bars") or []
    chart = None
    stats: list[dict] = []
    if bars:
        chart = {"kind": "bar", "title": headline, "unit": (s["chart"].get("unit") or ""),
                 "series": [{"label": b["label"], "value": float(b["value"])} for b in bars]}
        stats = [{"label": b["label"], "value": b.get("text") or str(b["value"]), "tone": _tone(float(b["value"]))}
                 for b in bars[:3]]
    shots = []
    for k, tag in enumerate(tags):
        shots.append({
            "duration": (frames[k + 1] - frames[k]) / fps,
            "still": {"assetId": f"{tag}_bg.png"},
            "news": {"headline": headline if k == 0 else None, "chiron": None,
                     "photo": "graphic", "stats": stats if k == 0 else [], "chart": chart if k == 0 else None},
        })
    bridge = {"project": {"template": "news", "aspect": "9:16", "fps": fps,
                          "slug": f"{ep['id']}_{s['id']}", "title": ep.get("title", ""),
                          "news": {"brand": ep.get("channel", ""), "headline": ep.get("title", ""),
                                   "source": ep.get("source", ""), "ticker": []}},
              "shots": shots}
    props, _ = nb.build_props_from_bridge(bridge, [comp_dir], remotion_dir)
    # 0.1초 반올림을 쓰지 않고 프레임을 그대로 박는다(씬 길이·xfade 와 1프레임도 어긋나지 않게).
    for k, sh in enumerate(props["shots"]):
        sh["frames"] = [frames[k], frames[k + 1]]
        sh["start"], sh["end"] = frames[k] / fps, frames[k + 1] / fps
        sh["duration"] = sh["end"] - sh["start"]
    props["format"].update(frames=frames[-1], duration_s=frames[-1] / fps)
    props["audio"] = {"file": None, "muted": True}
    return props


def render_scene(props: dict, out: Path, work: Path, remotion_dir: Path = REMOTION,
                 node_bin: str | None = None, timeout: int = 1800) -> Path:
    """props 를 저장하고 `remotion render StoryGenNews` 로 무음 mp4 생성."""
    work.mkdir(parents=True, exist_ok=True)
    pp = work / f"{props['slug']}_props.json"
    pp.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
    node_bin = nb.find_node_bin(node_bin)
    env = os.environ.copy()
    if node_bin:
        env["PATH"] = node_bin + os.pathsep + env.get("PATH", "")
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [nb._npx_path(node_bin), "remotion", "render", "src/index.ts", "StoryGenNews", str(out),
           f"--props={pp}", "--codec=h264", "--crf=16", "--muted", "--concurrency=2"]
    res = nb._run(cmd, remotion_dir, env, timeout)
    if res.returncode != 0 or not out.is_file():
        tail = "\n".join((res.stderr or res.stdout or "").strip().splitlines()[-6:])
        raise RuntimeError(f"Remotion StoryGenNews 렌더 실패({props['slug']}): {tail}")
    return out
