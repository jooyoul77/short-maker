"""1층 눈: 창이 있는 모니터 1장 캡처(multimon) + OmniParser JSON.
OmniParser 는 무거워(로드 ~11초·VRAM ~2GB) 필요할 때만(use_omni=True) 별도 venv 서브프로세스로 호출."""
from __future__ import annotations
import json, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESKDIVE = HERE.parent / "deskdive"
sys.path.insert(0, str(DESKDIVE / "multimon"))
OMNI_PY = DESKDIVE / "omniparser" / ".venv" / "Scripts" / "python.exe"
SHOTS = HERE / "logs" / "shots"


def capture(window_title: str | None = None, monitor_id=None) -> tuple[Path, dict]:
    from monitors import capture_target
    img, mon = capture_target(window_title=window_title, monitor_id=monitor_id)
    SHOTS.mkdir(parents=True, exist_ok=True)
    p = SHOTS / f"shot_{int(time.time())}.png"
    img.save(p)
    return p, {"monitor": str(mon), "size": list(img.size)}


def omni_parse(png: Path, timeout=180) -> dict:
    out = png.with_suffix(".omni.json")
    r = subprocess.run([str(OMNI_PY), str(HERE / "omni_cli.py"), str(png), str(out)],
                       capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not out.exists():
        raise RuntimeError(f"omniparser failed rc={r.returncode}: {r.stderr[-300:]}")
    return json.loads(out.read_text(encoding="utf-8"))


def summarize(parsed: dict, max_items=80) -> str:
    """LLM 프롬프트용 요약: 상호작용 요소 우선, 중심좌표 포함."""
    els = sorted(parsed["elements"], key=lambda e: not e["interactivity"])[:max_items]
    lines = []
    for e in els:
        x1, y1, x2, y2 = e["bbox_px"]
        lines.append(f'[{e["id"]}] {e["type"]} "{str(e["content"])[:40]}" @({(x1+x2)//2},{(y1+y2)//2})')
    return "\n".join(lines)


def perceive(window_title=None, use_omni=False) -> dict:
    png, meta = capture(window_title)
    res = {"screenshot": str(png), **meta, "elements_text": ""}
    if use_omni:
        parsed = omni_parse(png)
        res.update(parse_s=parsed["parse_s"], n_elements=len(parsed["elements"]),
                   elements_text=summarize(parsed))
    return res
