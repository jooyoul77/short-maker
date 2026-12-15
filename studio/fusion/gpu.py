import os
import shutil
import subprocess

_CACHE: dict = {}
_TAIL = ["-pix_fmt", "yuv420p", "-g", "60", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "1", "-af", "apad=whole_dur=18.9667", "-movflags", "+faststart"]
_BASE_GL = [["--gl=angle"], ["--gl=swangle"], []]

def _which(name) -> bool:
    return shutil.which(name) is not None

def nvenc_available(ffmpeg="ffmpeg", *, runner=None) -> bool:
    flag = os.environ.get("SHORTS_NVENC", "")
    if flag == "0":
        return False
    if flag == "1":
        return True
    if ffmpeg in _CACHE:
        return _CACHE[ffmpeg]
    try:
        run = runner or subprocess.run
        p = run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        ok = "h264_nvenc" in ((p.stdout or "") + (p.stderr or ""))
    except Exception:
        ok = False
    _CACHE[ffmpeg] = ok
    return ok

def pick_gl(env=None) -> list[str]:
    v = ((os.environ if env is None else env).get("REMOTION_GL") or "").strip()
    if not v:
        return ["--gl=angle"]
    return [] if v == "off" else ["--gl=" + v]

def gl_retry_order(env=None) -> list[list[str]]:
    v = ((os.environ if env is None else env).get("REMOTION_GL") or "").strip()
    if not v:
        return [list(s) for s in _BASE_GL]
    if v == "off":
        return [[]]
    head = ["--gl=" + v]
    return [head] + [list(s) for s in _BASE_GL if s != head]

def auto_concurrency(cpu=None, env=None) -> int:
    src = os.environ if env is None else env
    try:
        n = int((src.get("REMOTION_CONCURRENCY") or "").strip())
        if n >= 1:
            return n
    except Exception:
        pass
    cores = (os.cpu_count() or 2) if cpu is None else cpu
    return min(4, max(1, cores // 2))

def video_args(nvenc: bool, bitrate: str = "2.2M") -> list[str]:
    head = ["-c:v", "libx264", "-preset", "slow"]
    if nvenc:
        head = ["-c:v", "h264_nvenc", "-preset", "p4", "-tune", "hq", "-rc", "vbr", "-cq", "20"]
    return head + ["-b:v", bitrate, "-maxrate", "2.5M", "-bufsize", "5M"] + list(_TAIL)
