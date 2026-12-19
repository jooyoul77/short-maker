"""Remotion 로컬 렌더(외부 발행 없음). 주문서 → props → mp4."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

DIR = Path(__file__).resolve().parent / "remotion"


def render(order: dict, out: Path, timeout: int = 600) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    props = out.with_suffix(".props.json")
    props.write_text(json.dumps({"title": order["title"], "lines": order["lines"]}, ensure_ascii=False), encoding="utf-8")
    npx = "npx.cmd" if __import__("os").name == "nt" else "npx"
    r = subprocess.run([npx, "remotion", "render", "src/index.jsx", "Sample", str(out), f"--props={props}"],
                       cwd=DIR, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if r.returncode or not out.is_file():
        raise RuntimeError("remotion 렌더 실패: " + (r.stderr or r.stdout)[-800:])
    return out
