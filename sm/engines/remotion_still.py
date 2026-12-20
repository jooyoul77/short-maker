"""시안 표준: `npx remotion still` 로 StoryGenNews 컷별 스틸 PNG 를 뽑는다 (Test·QA 공용, 외부 발행 없음).

SM_ENV 는 test/qa 만 허용(prod 거부). 두 환경은 같은 프로젝트·같은 명령을 쓴다.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "studio" / "fusion" / "remotion"
COMPOSITION = "StoryGenNews"
ALLOWED_ENV = ("test", "qa")


def build_cmd(frame: int, out: Path, props: Path | None = None) -> list[str]:
    npx = shutil.which("npx") or "npx"
    cmd = [npx, "remotion", "still", "src/index.ts", COMPOSITION, str(out), f"--frame={frame}"]
    if props:
        cmd.append(f"--props={props}")
    return cmd


def cut_frames(props: dict) -> list[int]:
    """props.shots[*].frames[0] + 한가운데 프레임(차트가 그려진 뒤)."""
    out = []
    for s in props.get("shots", []):
        a, b = s["frames"]
        out.append(a + max(0, (b - a) // 2))
    return out


def still(out: Path, frame: int = 30, props: Path | None = None, env: str | None = None, timeout: int = 300) -> Path:
    env = env or os.environ.get("SM_ENV", "test")
    if env not in ALLOWED_ENV:
        raise PermissionError(f"still 은 SM_ENV in {ALLOWED_ENV} 에서만 실행(현재 {env!r})")
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(build_cmd(frame, out, Path(props).resolve() if props else None), cwd=PROJECT,
                       capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if r.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
        raise RuntimeError(f"remotion still 실패 rc={r.returncode}: {(r.stderr or r.stdout)[-400:]}")
    return out


def stills_for_props(props_json: Path, out_dir: Path, env: str | None = None) -> list[Path]:
    props = json.loads(Path(props_json).read_text(encoding="utf-8"))
    out_dir = Path(out_dir)
    return [still(out_dir / f"cut{i + 1:02d}.png", f, props_json, env) for i, f in enumerate(cut_frames(props))]


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--frame", type=int, default=30)
    ap.add_argument("--props")
    a = ap.parse_args()
    print(still(Path(a.out), a.frame, Path(a.props) if a.props else None))
