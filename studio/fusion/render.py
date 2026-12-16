"""Remotion 렌더 + ffmpeg 합성. H1 게이트: ack 불일치면 exit 3."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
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


def run_remotion(raw, props, concurrency, gl_args, *, runner=subprocess.run, cwd=REMOTION, log=None) -> tuple[int, str]:
    cmd = ["npx", "remotion", "render", "src/index.ts", "FusionVideo", str(raw), f"--props={props}", f"--concurrency={concurrency}", "--muted", *gl_args]
    r = runner(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", shell=True)
    text = (r.stdout or "") + (r.stderr or "")
    if log:
        Path(log).open("a", encoding="utf-8").write(text)
    return r.returncode, text


def mux_audio(raw, voice, out, bitrate, codec_args, *, runner=subprocess.run, log=None) -> tuple[int, str]:
    cmd = ["ffmpeg", "-y", "-i", str(raw), "-i", str(voice), "-map", "0:v:0", "-map", "1:a:0", *codec_args, str(out)]
    r = runner(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    text = (r.stdout or "") + (r.stderr or "")
    if log:
        Path(log).open("a", encoding="utf-8").write(text)
    return r.returncode, text


def _is_gl_failure(text) -> bool:
    return bool(re.search(r"\bgl\b|egl|angle|gpu|swiftshader", text or "", re.I))


def render_with_fallback(raw, props, voice, out, bitrate, concurrency, nvenc, *, runner=subprocess.run, env=None, log=None) -> dict:
    from studio.fusion import gpu
    attempts, gl_used, rc = 0, [], 1
    for gl in gpu.gl_retry_order(env):
        attempts += 1
        rc, text = run_remotion(raw, props, concurrency, gl, runner=runner, log=log)
        gl_used = gl
        if rc == 0 or not _is_gl_failure(text):
            break
    if rc:
        return {"rc": rc, "stage": "remotion", "codec_used": "", "gl_used": gl_used, "attempts": attempts}
    rc, _ = mux_audio(raw, voice, out, bitrate, gpu.video_args(nvenc, bitrate), runner=runner, log=log)
    codec = "h264_nvenc" if nvenc else "libx264"
    if rc and nvenc:
        rc, _ = mux_audio(raw, voice, out, bitrate, gpu.video_args(False, bitrate), runner=runner, log=log)
        codec = "libx264(fallback)" if rc == 0 else codec
    stage = "ok" if rc == 0 else "ffmpeg"
    return {"rc": rc, "stage": stage, "codec_used": codec, "gl_used": gl_used, "attempts": attempts}


def _probe_cli(argv) -> int:
    from studio.fusion import gpu
    if "--probe" in argv:
        d = {"gl": gpu.pick_gl(), "gl_order": gpu.gl_retry_order(), "concurrency": gpu.auto_concurrency(), "nvenc": gpu.nvenc_available(), "encoder": ("h264_nvenc" if gpu.nvenc_available() else "libx264")}
        print(json.dumps(d, ensure_ascii=True))
    if "--free-vram" in argv:
        from studio import gemini_text
        print(json.dumps(gemini_text.free_vram(), ensure_ascii=True))
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if "--probe" in argv or "--free-vram" in argv:
        return _probe_cli(argv)
    ap = argparse.ArgumentParser()
    ap.add_argument("--sb", required=True)
    ap.add_argument("--props", required=True)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--ack", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bitrate", default="2.2M")
    # Remotion 은 "auto" 를 거부한다(#365 실측) → 기본 50%
    ap.add_argument("--concurrency", default="50%")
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
