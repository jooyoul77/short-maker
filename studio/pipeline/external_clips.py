"""외부 실사 클립 브리지 (Phase 73, 작업 지시서 #67).

Dreamina·Hailuo 등 외부 무료 크레딧으로 뽑아 드라이브 `shorts-queue/clips/`(또는 로컬 `clips/`)에 넣은
.mp4 를 제품 쇼츠(focus_short) 의 컷 소스로 쓴다. AI 동영상을 우리가 만들지 않고 받은 클립만 자른다.

자동 워터마크 크롭
  - 가로·정사각(가로/세로 > 9/16): 가운데 9:16 세로 크롭(1120x832 → 468x832) → 1080x1920.
    모서리 워터마크(좌상단 'AI'·우하단 'Dreamina AI')가 크롭 밖으로 빠진다.
  - 이미 9:16 세로: 상하·좌우 각 6% 안전 크롭 → 1080x1920.
  - 크롭 상자가 모서리 워터마크 구역(가로 25%·세로 12%, 세로 영상은 6%)과 겹치지 않는지 검사해 리포트에 남긴다.

주문서
  "external_clips": [{"id": "bubble_hand", "path": "dreamina_bubble_hand.mp4", "crop_x": 0.5}]
  (문자열만 줘도 된다) → shot_plan.visuals 에 id 를 쓰면 그 문장 컷에 클립 구간(1.0~1.8초)이 차례로 들어간다.
  같은 클립을 여러 번 쓰면 겹치지 않게 다음 구간을 쓴다 (끝나면 처음부터).
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from studio.core.paths import ROOT

DRIVE_CLIPS = Path(r"G:\내 드라이브\shorts-queue\clips")
LOCAL_CLIPS = ROOT / "clips"
CLIP_EXT = (".mp4", ".mov", ".webm", ".m4v")
SAFE_CROP = 0.06                 # 세로 영상 상하·좌우 안전 크롭
WM_ZONE_LANDSCAPE = (0.25, 0.12)  # 가로 영상 모서리 워터마크 구역 (가로 비율, 세로 비율)
SEG_MIN, SEG_MAX = 1.0, 1.8


def probe(p: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(p)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    d = json.loads(r.stdout or "{}")
    st = (d.get("streams") or [{}])[0]
    return {"width": int(st.get("width") or 0), "height": int(st.get("height") or 0),
            "fps": st.get("r_frame_rate"), "duration": float((d.get("format") or {}).get("duration") or 0)}


def _even(x: float) -> int:
    return max(2, int(x) // 2 * 2)


def watermark_crop(w: int, h: int, crop_x: float = 0.5) -> dict:
    """원본 크기 → {"mode", "w", "h", "x", "y"} (FFmpeg crop). crop_x = 가로 영상에서 크롭 중심 (0~1, 기본 가운데).
    중심을 옮겨도 워터마크 구역에 닿지 않게 clamp 한다."""
    if w <= 0 or h <= 0:
        raise ValueError("클립 크기를 읽지 못했습니다")
    if w / h > 9 / 16 + 0.01:                          # 가로·정사각 → 가운데 9:16
        cw, ch = _even(h * 9 / 16), _even(h)
        zx = WM_ZONE_LANDSCAPE[0] * w
        lo, hi = 0.0, float(w - cw)
        if hi - lo > 2 * zx:                           # 워터마크 구역을 피할 수 있는 폭이면 그 안에서만 움직인다
            lo, hi = zx, w - zx - cw
        else:                                          # 정사각에 가까우면 위아래도 워터마크 높이만큼 잘라 폭을 줄인다
            ch = _even(h * (1 - 2 * WM_ZONE_LANDSCAPE[1]))
            cw = _even(ch * 9 / 16)
            lo, hi = 0.0, float(w - cw)
            if hi - lo > 2 * zx:
                lo, hi = zx, w - zx - cw
        x = min(max(crop_x * w - cw / 2, lo), max(lo, hi))
        return {"mode": "center_9x16", "w": cw, "h": ch, "x": _even(x), "y": (h - ch) // 2}
    # 이미 세로(9:16 이하) → 각 변 6% 안전 크롭 후 9:16 로 맞춘다
    cw, ch = _even(w * (1 - 2 * SAFE_CROP)), _even(h * (1 - 2 * SAFE_CROP))
    if cw / ch > 9 / 16:
        cw = _even(ch * 9 / 16)
    else:
        ch = _even(cw * 16 / 9)
    return {"mode": "safe_6pct", "w": cw, "h": ch, "x": (w - cw) // 2, "y": (h - ch) // 2}


def watermark_check(w: int, h: int, crop: dict) -> dict:
    """크롭 상자가 네 모서리 워터마크 구역과 겹치는지. 겹치는 모서리가 없으면 removed=True."""
    zx, zy = (WM_ZONE_LANDSCAPE if crop["mode"] == "center_9x16" else (SAFE_CROP, SAFE_CROP))
    zw, zh = zx * w, zy * h
    x0, y0, x1, y1 = crop["x"], crop["y"], crop["x"] + crop["w"], crop["y"] + crop["h"]
    corners = {"top_left": (0, 0, zw, zh), "top_right": (w - zw, 0, w, zh),
               "bottom_left": (0, h - zh, zw, h), "bottom_right": (w - zw, h - zh, w, h)}
    hit = [k for k, (a, b, c, d) in corners.items() if x0 < c and x1 > a and y0 < d and y1 > b]
    return {"removed": not hit, "overlapping_corners": hit,
            "corner_zone": {"w_ratio": zx, "h_ratio": zy},
            "kept_ratio": round(crop["w"] * crop["h"] / (w * h), 3)}


def resolve(ref: str, bases: list[Path] | None = None) -> Path | None:
    p = Path(ref)
    if p.is_absolute():
        return p if p.is_file() else None
    for b in [*(bases or []), LOCAL_CLIPS, DRIVE_CLIPS, ROOT]:
        c = Path(b) / p
        if c.is_file():
            return c
    return None


def list_inbox() -> list[Path]:
    """드라이브 shorts-queue/clips/ + 로컬 clips/ 의 영상 파일 (이름순)."""
    out = []
    for d in (DRIVE_CLIPS, LOCAL_CLIPS):
        try:
            out += [p for p in d.iterdir() if p.suffix.lower() in CLIP_EXT and p.is_file()]
        except OSError:
            pass
    return sorted(out, key=lambda p: p.name)


def prepare(src: Path, dst: Path, w: int = 1080, h: int = 1920, fps: int = 30, crop_x: float = 0.5,
            reuse: bool = False) -> dict:
    """워터마크 크롭 → 1080x1920 30fps 무음 H.264 (컷 자르기용 중간 파일). 반환: 크롭 정보."""
    info = probe(src)
    crop = watermark_crop(info["width"], info["height"], crop_x)
    chk = watermark_check(info["width"], info["height"], crop)
    if not (reuse and dst.exists()):
        dst.parent.mkdir(parents=True, exist_ok=True)
        vf = (f"crop={crop['w']}:{crop['h']}:{crop['x']}:{crop['y']},scale={w}:{h}:flags=lanczos,"
              f"setsar=1,fps={fps},format=yuv420p")
        r = subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                            "-i", str(src), "-vf", vf, "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                            "-g", "30", str(dst)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError("클립 크롭 실패: " + r.stderr.strip()[-600:])
    out = probe(dst)
    return {"source": str(src), "source_size": f"{info['width']}x{info['height']}", "source_fps": info["fps"],
            "source_duration_sec": round(info["duration"], 3), "crop": crop,
            "crop_size": f"{crop['w']}x{crop['h']}", "output_size": f"{out['width']}x{out['height']}",
            "duration": round(out["duration"], 3), "watermark": chk, "path": dst}


def collect(order: dict, work: Path, bases: list[Path] | None = None, reuse: bool = False) -> tuple[dict, list[str]]:
    """주문서 external_clips → {id: visual dict(source="external_clip")} 와 경고."""
    vis, warns = {}, []
    for k, ref in enumerate(order.get("external_clips") or []):
        meta = ref if isinstance(ref, dict) else {"path": ref}
        name = str(meta.get("path") or "")
        vid = str(meta.get("id") or Path(name).stem or f"clip{k + 1:02d}")
        src = resolve(name, bases)
        if not src:
            warns.append(f"외부 클립을 찾지 못했습니다: {name} (드라이브 shorts-queue/clips/ 또는 clips/)")
            continue
        try:
            info = prepare(src, work / "clips" / f"{vid}_9x16.mp4", crop_x=float(meta.get("crop_x", 0.5)), reuse=reuse)
        except Exception as e:  # noqa: BLE001
            warns.append(f"외부 클립 {name}: {e}")
            continue
        if not info["watermark"]["removed"]:
            warns.append(f"외부 클립 {name}: 크롭이 모서리 워터마크 구역과 겹칩니다 {info['watermark']['overlapping_corners']}")
        vis[vid] = {"id": vid, "path": info["path"], "source": "external_clip", "origin": name,
                    "clip": {k2: v for k2, v in info.items() if k2 != "path"},
                    "skip_head": float(meta.get("skip_head", 0.0)), "focus": [[0.5, 0.5]]}
    return vis, warns


class ClipCursor:
    """같은 클립을 여러 컷에 쓸 때 겹치지 않는 다음 구간 [in, out] 을 준다 (끝을 넘으면 처음부터)."""

    def __init__(self) -> None:
        self.pos: dict[str, float] = {}

    def take(self, vid: str, length: float, dur: float, head: float = 0.0) -> tuple[float, float]:
        length = min(length, max(0.1, dur - head))
        a = self.pos.get(vid, head)
        if a + length > dur - 0.02:
            # 남은 꼬리가 짧으면 끝에 맞춰 조금 당겨 쓴다(겹침 < 절반) — 처음 장면 반복보다 덜 티 난다
            back = dur - 0.02 - length
            a = back if back >= head and a - back < length / 2 else head
        self.pos[vid] = a + length
        return round(a, 3), round(a + length, 3)
