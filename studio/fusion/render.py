"""Remotion 렌더 + ffmpeg 합성. H1 게이트: ack 불일치면 exit 3."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REMOTION = ROOT / "studio" / "fusion" / "remotion"
PUBLIC = REMOTION / "public"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def gate(sb: Path, ack: Path) -> str | None:
    """H1: 통과면 None, 실패면 사유."""
    if not ack.exists():
        return "ack 없음"
    a = json.loads(ack.read_text(encoding="utf-8"))
    if a.get("schema") != "ack_v1":
        return "schema != ack_v1"
    if a.get("sb_sha256") != _sha(sb):
        return "sb_sha256 불일치"
    try:
        t = dt.datetime.fromisoformat(a["approved_at"])
    except Exception:
        return "approved_at 형식 오류"
    if t.tzinfo is None:
        t = t.astimezone()
    if t.timestamp() < sb.stat().st_mtime - 1:
        return "approved_at < storyboard mtime"
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sb", required=True)
    ap.add_argument("--props", required=True)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--ack", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bitrate", default="2.2M")
    ap.add_argument("--concurrency", type=int, default=4)
    a = ap.parse_args(argv)
    sb, props, audio, ack, out = (Path(x).resolve() for x in (a.sb, a.props, a.audio, a.ack, a.out))
    why = gate(sb, ack)
    if why:
        print(f"H1 게이트 실패: {why}", file=sys.stderr)
        return 3
    out.parent.mkdir(parents=True, exist_ok=True)
    (out.parent / "logs").mkdir(exist_ok=True)
    raw = out.parent / "raw.mp4"
    voice = PUBLIC / "voice.mp3"
    if not voice.exists():
        shutil.copy2(audio, voice)
    log = out.parent / "logs" / "render.log"
    with log.open("w", encoding="utf-8") as lf:
        r = subprocess.run(["npx", "remotion", "render", "src/index.ts", "FusionVideo", str(raw), f"--props={props}",
                            f"--concurrency={a.concurrency}", "--muted"], cwd=REMOTION, stdout=lf, stderr=subprocess.STDOUT, shell=True)
        if r.returncode:
            print("remotion 렌더 실패", log, file=sys.stderr)
            return r.returncode
        cmd = ["ffmpeg", "-y", "-i", str(raw), "-i", str(voice), "-map", "0:v:0", "-map", "1:a:0",
               "-c:v", "libx264", "-preset", "slow", "-b:v", a.bitrate, "-maxrate", "2.5M", "-bufsize", "5M",
               "-pix_fmt", "yuv420p", "-g", "60", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
               "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "1", "-af", "apad=whole_dur=18.9667",
               "-movflags", "+faststart", str(out)]
        r = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT)
    if r.returncode:
        print("ffmpeg 실패", log, file=sys.stderr)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
