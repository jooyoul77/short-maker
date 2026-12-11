"""살아있는 18초 세로 쇼츠 3편 (작업 지시서 #210). 업로드는 하지 않는다.

  python -m cozy_lofi.live_short build --scene attic|aurora|xmas [--sec 18] [--src 클립] [--out 이름.mp4] [--cpu] [--no-drive]
  python -m cozy_lofi.live_short all|selftest
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from cozy_lofi import live_motion as L  # noqa: E402

ASSETS = HERE / "assets"
OUT = HERE / "output"
REPORT = OUT / "cozy_live_shorts_report.json"
QC_DIR = ROOT / "rendered" / "cozy_live_qc"
DRIVE_QUEUE = Path(r"G:\내 드라이브\shorts-queue")
DRIVE_DIR = DRIVE_QUEUE / "rendered" / "cozy_live_shorts"
FPS = 24
FONT_TXT = Path(r"C:\Windows\Fonts\segoeuib.ttf")
FONT_EMOJI = Path(r"C:\Windows\Fonts\seguiemj.ttf")
QC_TIMES = (0.5, 3, 6, 9, 13, 17)

# §3-5 정지 폴백용 고양이 좌표 (1920x1080 상대)
CAT_TAIL_BOX = (0.710, 0.558, 0.770, 0.620)
CAT_TAIL_BASE = (0.715, 0.588)
# I2V 컵 윗면 (cx, cy, rx, ry) — 1920x1080 px
MUG_TOPS = ((612, 721, 46, 27), (794, 721, 46, 27), (1233, 749, 70, 43))

SCENES = {
    "attic": {
        "title": "The Whole Room Is Breathing 🌙 10-Hour Cozy Attic Lofi #sleepmusic",
        "hook": "Listen — the whole room is breathing.",
        "cta": "10-hour cozy attic loop → on our channel",
        "tags": "#lofi #sleepmusic #cozyattic #snowfall #stargazing #10hours",
        "link": "https://www.youtube.com/watch?v=0jG2pBAnqZI",
        "link_label": "Full 10-hour stargazing loop",
        "about": "Snow drifts past the window while the fire and lanterns keep the little attic warm.",
        "pinned": "Full 10-hour stargazing loop: https://www.youtube.com/watch?v=0jG2pBAnqZI 🌙 Which corner would you sleep in?",
        "bgm": ASSETS / "bgm" / "cozy_sleep_01.mp3",
        "next": "Next: snowy tent & aurora 🌌",
        "aspect": 1.25, "cx": 0.40, "zoom": 1.035,
        "fire_box": (0.78, 0.52, 0.96, 0.82), "fire_args": dict(dR=30, Rmin=120),
    },
    "aurora": {
        "title": "The Sky Is Dancing Over Your Tent 🌌 10-Hour Aurora Lofi #lofi",
        "hook": "You don't have to move. The sky will.",
        "cta": "10-hour snow tent & aurora loop → on our channel",
        "tags": "#aurora #lofi #sleepmusic #cozytent #winter #10hours",
        "link": "https://www.youtube.com/watch?v=5td2yZXiSQI",
        "link_label": "Full 10-hour snow tent & aurora loop",
        "about": "A warm little tent, a small campfire and slow northern lights over the snow.",
        "pinned": "Full 10-hour snow tent & aurora loop: https://www.youtube.com/watch?v=5td2yZXiSQI ✨ Sleep well under the lights.",
        "bgm": ASSETS / "bgm" / "cozy_sleep_02.mp3",
        "next": "Next: Christmas cabin 🎄",
        "aspect": 1.05, "cx": 0.50, "zoom": 1.025,
        "fire_box": (0.42, 0.70, 0.58, 0.92), "fire_args": dict(dR=30, Rmin=130),
    },
    "xmas": {
        "title": "Nobody's Going Anywhere Tonight 🎄 10-Hour Christmas Lofi #christmas",
        "hook": "The fire knows it's Christmas.",
        "cta": "10-hour Christmas piano loop → on our channel",
        "tags": "#christmas #lofi #cozylofi #pianocarols #winter #10hours",
        "link": "https://www.youtube.com/watch?v=LUjA0AjppEY",
        "link_label": "Full 10-hour Christmas piano loop",
        "about": "A crackling fireplace, warm cocoa and soft piano carols while snow falls outside.",
        "pinned": "Full 10-hour Christmas piano loop: https://www.youtube.com/watch?v=LUjA0AjppEY 🎄 Lights off, cocoa on.",
        "bgm": ASSETS / "cozy_carol_3_jazz_fireplace.mp3",
        "next": "Next: stargazing attic 🌙",
        "aspect": 1.40, "cx": 0.495, "zoom": 1.035,
        "fire_box": (0.12, 0.40, 0.28, 0.70), "fire_args": dict(dR=30, Rmin=120),
    },
}


# ---------------------------------------------------------------- 메타
def build_meta(scene: str) -> str:
    s = SCENES[scene]
    desc = f"{s['link_label']}: {s['link']}\n\n{s['about']}\n\n{s['tags']}"
    text = (f"[제목]\n{s['title']}\n\n[설명]\n{desc}\n\n[해시태그]\n{s['tags']}\n\n"
            f"[태그]\n{', '.join(x.lstrip('#') for x in s['tags'].split())}\n\n[언어]\nEnglish\n\n[고정댓글]\n{s['pinned']}\n")
    values = "".join([s["title"], desc, s["tags"], s["pinned"], s["hook"], s["cta"], s["next"]])
    assert len(s["title"]) <= 100 and not re.search(r"[가-힣]", values), "영문 제목 100자 이하·한글 금지"
    return text


# ---------------------------------------------------------------- 자막
def text_layer(text: str, size: int, max_w: int = 980) -> np.ndarray:
    """흰 볼드 + 검정 외곽선 RGBA. 이모지는 seguiemj."""
    font = ImageFont.truetype(str(FONT_TXT), size)
    emoji = ImageFont.truetype(str(FONT_EMOJI), int(size * 0.92)) if FONT_EMOJI.exists() else None
    split = lambda s: ("".join(c for c in s if ord(c) < 0x2600), "".join(c for c in s if ord(c) >= 0x2600))  # noqa: E731

    def width(s):
        body, emo = split(s)
        return font.getlength(body) + (emoji.getlength(emo) if emoji and emo else 0)

    lines, cur = [], ""
    # CTA 가 넘치면 화살표 앞에서 끊는다 (마지막 단어 하나만 넘어가지 않게)
    parts = text.replace(" →", "\n→").split("\n") if width(text) > max_w else [text]
    for part in parts:
        for word in part.split(" "):
            cand = (cur + " " + word).strip()
            if not cur or width(cand) <= max_w:
                cur = cand
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
        cur = ""
    lh, stroke = int(size * 1.28), max(3, size // 14)
    im = Image.new("RGBA", (1080, lh * len(lines) + 30), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, line in enumerate(lines):
        body, emo = split(line)
        x, y = (1080 - width(line)) / 2, 8 + i * lh
        d.text((x, y), body, font=font, fill=(255, 255, 255, 255), stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
        if emoji and emo:
            d.text((x + font.getlength(body), y + size * 0.1), emo, font=emoji, embedded_color=True)
    return np.asarray(im)


def overlay(frame: np.ndarray, layer: np.ndarray, cy: int, alpha: float) -> None:
    if alpha <= 0:
        return
    h = layer.shape[0]
    y0 = int(cy - h / 2)
    a = layer[..., 3:4].astype(np.float32) / 255.0 * min(1.0, alpha)
    roi = frame[y0:y0 + h]
    frame[y0:y0 + h] = (roi * (1 - a) + layer[..., 2::-1] * a).astype(np.uint8)


def subtitles(frame: np.ndarray, t: float, sec: float, layers, ys) -> np.ndarray:
    fade_in = L.smooth(0, 0.6, t)
    overlay(frame, layers[0], ys[0], fade_in * (1 - L.smooth(8.0, 8.4, t)))
    overlay(frame, layers[1], ys[1], L.smooth(6.5, 7.1, t))
    if t >= 16.4:
        overlay(frame, layers[2], ys[2], L.smooth(16.4, 16.7, t) * (1 - L.smooth(sec - 0.4, sec, t)))
    k = 1 - L.smooth(sec - 0.6, sec, t)
    return frame if k >= 1 else (frame * k).astype(np.uint8)


# ---------------------------------------------------------------- 베이스
def read_clip(path: Path) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(path))
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    if not frames:
        raise SystemExit(f"영상을 읽을 수 없음: {path}")
    return frames


def to_full(f: np.ndarray) -> np.ndarray:
    return f if f.shape[:2] == (L.H, L.W) else cv2.resize(f, (L.W, L.H), interpolation=cv2.INTER_LANCZOS4)


def aurora_base() -> Path | None:
    first = ASSETS / "cozy_aurora_tent_i2v_8s.mp4"
    if first.exists():
        return first
    loops = sorted(OUT.glob("*aurora*loop*.mp4"))
    if loops:
        return loops[0]
    for p in (OUT / "cozy_ep07_preview_30s.mp4", DRIVE_QUEUE / "rendered" / "cozy_ep07_preview_30s.mp4",
              ASSETS / "cozy_aurora_tent_v1.png"):
        if p.exists():
            return p
    return None


def restore_mug_tops(frame: np.ndarray, still: np.ndarray) -> np.ndarray:
    """I2V 가 코코아 컵 위에 만든 촛불 모양 불꽃을 원본 정지 이미지의 마시멜로로 덮는다 (카메라·컵은 고정)."""
    for cx, cy, rx, ry in MUG_TOPS:
        x0, y0, x1, y1 = cx - 2 * rx, cy - 2 * ry, cx + 2 * rx, cy + 2 * ry
        inner = np.zeros((y1 - y0, x1 - x0), np.float32)
        cv2.ellipse(inner, (2 * rx, 2 * ry), (rx, ry), 0, 0, 360, 1.0, -1)
        m = cv2.GaussianBlur(inner, (0, 0), 4)[..., None]
        a, b = frame[y0:y1, x0:x1].astype(np.float32), still[y0:y1, x0:x1].astype(np.float32)
        ring = (m[..., 0] < 0.05)
        gain = a[ring].mean(axis=0) / np.maximum(b[ring].mean(axis=0), 1.0)   # 프레임 밝기·색에 맞춤
        frame[y0:y1, x0:x1] = np.clip(a * (1 - m) + b * gain * m, 0, 255).astype(np.uint8)
    return frame


def load_base(scene: str, src: Path | None = None) -> dict:
    """{'frames': 1920x1080 uint8 순방향 루프, 'is_clip', 'path', ...}."""
    if scene == "attic":
        from cozy_lofi.ai_motion_attic import build_loop
        path = Path(src or ASSETS / "cozy_voxel_attic_i2v_8s.mp4")
        raw = read_clip(path)
        frames = [to_full(f) for f in build_loop(raw, FPS, 1.0)]
        return {"frames": frames, "is_clip": True, "path": path, "src_size": [raw[0].shape[1], raw[0].shape[0]]}
    if scene == "aurora":
        path = Path(src) if src else aurora_base()
        if path is None:
            raise FileNotFoundError("오로라 베이스 없음")
        if path.suffix.lower() == ".png":
            img = cv2.imread(str(path))
            return {"frames": [to_full(img)], "is_clip": False, "path": path, "src_size": [img.shape[1], img.shape[0]]}
        raw = read_clip(path)
        return {"frames": [to_full(f) for f in raw], "is_clip": True, "path": path,
                "src_size": [raw[0].shape[1], raw[0].shape[0]]}
    still = ASSETS / "cozy_xmas_cabin_friends.png"
    img = cv2.imread(str(still))
    full = to_full(img)
    path = Path(src or ASSETS / "cozy_xmas_cabin_i2v_8s.mp4")
    if not path.exists():
        return {"frames": [full], "is_clip": False, "path": still, "src_size": [img.shape[1], img.shape[0]]}
    # I2V 는 1.45 크롭으로 만들었으므로 같은 자리에 되돌려 붙여 비율을 유지한다
    from cozy_lofi.live_i2v_cabin import crop_box
    x0, cw = crop_box()
    raw = read_clip(path)
    frames = []
    for f in raw:
        g = full.copy()
        g[:, x0:x0 + cw] = cv2.resize(f, (cw, L.H), interpolation=cv2.INTER_LANCZOS4)
        frames.append(restore_mug_tops(g, full))
    return {"frames": frames, "is_clip": True, "path": path, "src_size": [raw[0].shape[1], raw[0].shape[0]]}


# ---------------------------------------------------------------- 씬 합성
class Scene:
    def __init__(self, name: str, base: dict, sec: float = 18.0):
        self.name, self.cfg, self.base, self.sec = name, SCENES[name], base, sec
        clip = base["is_clip"]
        ref = base["frames"][0]
        W, H = L.W, L.H
        self.layers: list[str] = ["camera_push", "vertical"]
        self.tuned: dict = {}
        self.fire = L.warm_mask(ref, self.cfg["fire_box"], **self.cfg["fire_args"])
        self.flicker_amp = 0.05
        self.band = self.breath_masks = self.tail = self.steam_box = None
        self.twinkle_pts, self.twinkle_amp = [], 0.4

        pts = lambda lst: [(x * W, y * H, p, ph) for x, y, p, ph in lst]  # noqa: E731
        if name == "attic":
            region = L.sky_mask(ref, (0.20, 0.00, 0.60, 0.62))
            self.snow = L.Particles(102, (40, 110), 14, 7, (1.4, 4.6), seed=31, region=region)
            self.embers = dict(roi=(0.845, 0.60, 0.925, 0.80), n=8)
            self.glow = pts([(0.035, 0.33, 7.3, 0.0), (0.020, 0.60, 9.1, 1.1), (0.745, 0.27, 11.3, 2.2),
                             (0.950, 0.40, 8.2, 3.3)])
            self.glow_amp = 0.07
            tm = L.warm_mask(ref, (0.72, 0.15, 1.00, 0.50))
            self.twinkle_pts = L.pick_points(ref, tm, 8, 7, 30)
        elif name == "aurora":
            f = ref.astype(np.float32)
            g = np.clip(f[..., 1] - np.maximum(f[..., 0], f[..., 2]), 0, None)
            g[int(0.34 * H):] = 0
            top = float(np.percentile(g[g > 0], 99)) if (g > 0).any() else 1.0
            self.band = cv2.GaussianBlur(np.clip(g / max(top, 1.0), 0, 1).astype(np.float32), (0, 0), 9)
            tent = np.zeros((H, W), np.float32)
            poly = [(0.365, 0.60), (0.375, 0.44), (0.50, 0.38), (0.625, 0.44), (0.635, 0.78), (0.50, 0.82)]
            cv2.fillPoly(tent, [np.array([(int(x * W), int(y * H)) for x, y in poly], np.int32)], 1.0)
            region = 1 - cv2.GaussianBlur(tent, (0, 0), 12)
            self.snow = L.Particles(120 if clip else 200, (46, 130), 18, 7, (1.2, 3.8), seed=21, region=region)
            self.embers = dict(roi=(0.455, 0.74, 0.55, 0.90), n=10, life=1.8)
            self.glow = pts([(0.52, 0.82, 3.1, 0.4)])
            self.glow_amp = 0.07
            self.layers.append("aurora_flow")
        else:
            region = L.sky_mask(ref, (0.55, 0.08, 0.92, 0.60), d=10)
            self.snow = L.Particles(120 if clip else 200, (46, 130), 16, 7, (1.5, 5.0), seed=11, region=region)
            self.flicker_amp = 0.05 if clip else 0.10
            self.embers = dict(roi=(0.16, 0.44, 0.245, 0.62), n=9, life=2.0)
            self.glow = pts([(0.118, 0.26, 7.3, 0.0), (0.325, 0.285, 9.1, 1.1), (0.762, 0.36, 11.3, 2.2)])
            self.glow_amp = 0.07 if clip else 0.13
            self.twinkle_amp = 0.4 if clip else 0.75
            tm = L.warm_mask(ref, (0.42, 0.06, 0.61, 0.62))
            self.twinkle_pts = L.pick_points(ref, tm, 26, 7, 26)
            self.steam_box = (0.275, 0.52, 0.40, 0.66)
            self.layers.append("steam")
            if not clip:
                self.breath_masks = np.maximum(
                    L.ellipse_mask(H, W, 0.30 * W, 0.665 * H, 0.07 * W, 0.075 * H),
                    L.ellipse_mask(H, W, 0.45 * W, 0.665 * H, 0.07 * W, 0.075 * H))
                x0, y0, x1, y1 = L.box_px(CAT_TAIL_BOX)
                m = np.zeros((H, W), np.float32)
                cv2.rectangle(m, (x0 + 6, y0 + 6), (x1 - 6, y1 - 6), 1.0, -1)
                m = cv2.GaussianBlur(m, (0, 0), 4)
                bb = L.bbox(m)
                base_xy = (CAT_TAIL_BASE[0] * W - bb[0], CAT_TAIL_BASE[1] * H - bb[1])
                self.tail = (m, base_xy)
                self.layers += ["breath", "tail_wag"]
                self.tuned.update(cat_tail_box=list(CAT_TAIL_BOX), cat_tail_base=list(CAT_TAIL_BASE))
        if name == "xmas" and clip:
            self.tuned["mug_flame_patch"] = [list(x) for x in MUG_TOPS]
        self.snow_region = self.snow.region
        self.layers += ["snow", "fire_wobble", "flicker", "embers", "glow_breath"]
        if self.twinkle_pts:
            self.layers.append("twinkle")
        self.tuned.update(flicker_amp=self.flicker_amp, glow_amp=self.glow_amp, snow_n=len(self.snow.x),
                          twinkle_amp=self.twinkle_amp if self.twinkle_pts else None,
                          twinkle_points=len(self.twinkle_pts), embers=self.embers, zoom=self.cfg["zoom"],
                          aspect=self.cfg["aspect"], cx=self.cfg["cx"], fire_box=list(self.cfg["fire_box"]))

    def full(self, i: int) -> np.ndarray:
        t = i / FPS
        frames = self.base["frames"]
        f = frames[i % len(frames)].astype(np.float32)
        if self.band is not None:
            f = L.aurora_flow(f, t, self.band)
        f = L.fire_wobble(f, t, self.fire)
        f = L.flicker(f, t, self.fire, amp=self.flicker_amp)
        f = L.glow_breath(f, t, self.glow, amp=self.glow_amp)
        if self.twinkle_pts:
            f = L.twinkle(f, t, self.twinkle_pts, amp=self.twinkle_amp)
        if self.breath_masks is not None:
            f = L.breath(f, t, self.breath_masks)
        if self.tail is not None:
            f = L.tail_wag(f, t, self.tail[0], self.tail[1])
        f = self.snow.apply(f, t)
        f = L.embers(f, t, **self.embers)
        if self.steam_box:
            f = L.steam(f, t, self.steam_box)
        return f

    def video(self, i: int) -> np.ndarray:
        """자막 없는 1080x1920."""
        f = L.camera_push(self.full(i), i / FPS, zoom=self.cfg["zoom"], dur=self.sec)
        return L.vertical(f, self.cfg["aspect"], self.cfg["cx"])

    def motion_metrics(self) -> dict:
        a, b = self.video(int(0.5 * FPS)), self.video(3 * FPS)
        diff = cv2.absdiff(a, b).astype(np.float32).mean(axis=2)
        x0, cw, fh, fy = L.vertical_geometry(self.cfg["aspect"], self.cfg["cx"])

        def region(mask):
            m = np.zeros(diff.shape, bool)
            m[fy:fy + fh] = cv2.resize(mask[:, x0:x0 + cw].astype(np.float32), (L.OUT_W, fh)) > 0.3
            return round(float(diff[m].mean()), 2) if m.any() else None

        return {"whole": round(float(diff.mean()), 2), "fire": region(self.fire), "snow": region(self.snow_region)}


# ---------------------------------------------------------------- 렌더
def out_path(scene: str, sec: float, out: Path | None) -> Path:
    if out:
        return OUT / Path(out).name
    p = OUT / f"cozy_short_live_{scene}_{int(sec)}s.mp4"
    return OUT / f"cozy_short_live_{scene}_i2v_{int(sec)}s.mp4" if p.exists() else p


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,codec_name,width,height,r_frame_rate,duration:format=duration,size",
                        "-of", "json", str(path)], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def has_audio(path: Path) -> bool:
    return any(s.get("codec_type") == "audio" for s in probe(path).get("streams", []))


def encode(scene: Scene, out: Path, nvenc: bool) -> float:
    from cozy_lofi import short_ep
    sec, bgm = scene.sec, scene.cfg["bgm"]
    if not bgm.exists() and (DRIVE_QUEUE / bgm.name).exists():
        bgm.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(DRIVE_QUEUE / bgm.name, bgm)
    if not bgm.exists():
        raise SystemExit(f"BGM 없음: {bgm}")
    short_ep.BGM = bgm                       # pick_highlight 로직 재사용 (파일은 수정하지 않음)
    start = short_ep.pick_highlight(sec)
    fade = f"afade=t=in:d=1.5,afade=t=out:st={sec - 2.5:.2f}:d=2.5"
    inputs = ["-ss", f"{start:.2f}", "-t", f"{sec:.2f}", "-i", str(bgm)]
    if scene.base["is_clip"] and has_audio(scene.base["path"]):
        inputs += ["-stream_loop", "-1", "-i", str(scene.base["path"])]
        flt = f"[2:a]volume=0.22[fx];[1:a][fx]amix=inputs=2:duration=first:normalize=0,{fade}[a]"
    else:
        flt = f"[1:a]{fade}[a]"
    enc = (["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "20", "-b:v", "0"] if nvenc
           else ["-c:v", "libx264", "-preset", "medium", "-crf", "18"])
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{L.OUT_W}x{L.OUT_H}", "-r", str(FPS), "-i", "-", *inputs, "-filter_complex", flt,
           "-map", "0:v", "-map", "[a]", *enc, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
           "-t", f"{sec:.2f}", "-movflags", "+faststart", str(out)]
    layers = (text_layer(scene.cfg["hook"], 92), text_layer(scene.cfg["cta"], 54), text_layer(scene.cfg["next"], 46))
    _, _, fh, fy = L.vertical_geometry(scene.cfg["aspect"], scene.cfg["cx"])
    ys = (fy // 2 + 30, fy + fh + 120, fy + fh + 280)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(int(round(sec * FPS))):
        proc.stdin.write(subtitles(scene.video(i), i / FPS, sec, layers, ys).tobytes())
    proc.stdin.close()
    if proc.wait() != 0 or not out.exists():
        raise SystemExit("렌더 실패 (NVENC 문제면 --cpu)")
    return start


def extract_qc(video: Path, scene: str) -> list[str]:
    QC_DIR.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video))
    paths = []
    for t in QC_TIMES:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * FPS)))
        ok, f = cap.read()
        if ok:
            p = QC_DIR / f"{scene}_t{t}.png"
            cv2.imwrite(str(p), f)
            paths.append(str(p))
    cap.release()
    return paths


def load_report() -> dict:
    return json.loads(REPORT.read_text("utf-8")) if REPORT.exists() else {"task": "#210", "upload": "하지 않음"}


def save_report(rep: dict, drive: bool) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    if drive and DRIVE_QUEUE.exists():
        DRIVE_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPORT, DRIVE_DIR / REPORT.name)


def build(name: str, sec: float = 18.0, src: Path | None = None, out: Path | None = None, cpu: bool = False,
          drive: bool = True) -> dict:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    base = load_base(name, src)
    scene = Scene(name, base, sec)
    video = out_path(name, sec, out)
    bgm_start = encode(scene, video, nvenc=not cpu)
    meta = video.with_name(video.stem + "_meta.txt")
    meta.write_text(build_meta(name), encoding="utf-8")
    entry = {
        "scene": name,
        "base": {"path": str(base["path"]), "size": base["src_size"], "is_clip": base["is_clip"],
                 "loop_sec": round(len(base["frames"]) / FPS, 3) if base["is_clip"] else None},
        "layers": scene.layers, "tuned": scene.tuned, "bgm": scene.cfg["bgm"].name, "bgm_start_sec": bgm_start,
        "encoder": "libx264" if cpu else "h264_nvenc", "ffprobe": probe(video), "motion_t0.5_vs_t3": scene.motion_metrics(),
        "video": str(video), "bytes": video.stat().st_size, "meta": str(meta), "qc_frames": extract_qc(video, name),
        "render_sec": round(time.time() - t0, 1),
        "upload_cmd_not_run": f"python youtube_uploader.py --channel \"Cozy Block Lofi\" --video \"{video}\" "
                              f"--meta \"{meta}\" --instrumental",
    }
    if name == "xmas":
        from cozy_lofi.live_i2v_cabin import INFO
        info = json.loads(INFO.read_text("utf-8")) if INFO.exists() else {}
        entry["i2v"] = info
        entry["fallback_used"] = not base["is_clip"]
        entry["fallback_reason"] = None if base["is_clip"] else info.get("fallback_reason", "I2V 클립 없음")
    if drive and DRIVE_QUEUE.exists():
        DRIVE_DIR.mkdir(parents=True, exist_ok=True)
        frames = [Path(p) for p in entry["qc_frames"] if Path(p).stem.split("_t")[-1] in ("0.5", "9", "17")]
        for p in [video, meta, *frames]:
            shutil.copy2(p, DRIVE_DIR / p.name)
        entry["drive_dir"] = str(DRIVE_DIR)
    rep = load_report()
    rep[name] = entry
    save_report(rep, drive)
    print(json.dumps({k: entry[k] for k in ("scene", "video", "bytes", "motion_t0.5_vs_t3", "render_sec")},
                     ensure_ascii=False), flush=True)
    return entry


def selftest() -> None:
    for name in SCENES:
        assert "[언어]\nEnglish" in build_meta(name)
    f = np.zeros((L.H, L.W, 3), np.float32)
    assert L.vertical(f).shape == (1920, 1080, 3)
    assert text_layer("The fire knows it's Christmas.", 92).sum() > 0
    print("selftest OK")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=["build", "all", "selftest"])
    ap.add_argument("--scene", choices=sorted(SCENES))
    ap.add_argument("--sec", type=float, default=18.0)
    ap.add_argument("--src", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--no-drive", action="store_true")
    a = ap.parse_args()
    if a.mode == "selftest":
        selftest()
        return 0
    if a.mode == "build":
        if not a.scene:
            ap.error("--scene 필요")
        build(a.scene, a.sec, a.src, a.out, a.cpu, not a.no_drive)
        return 0
    for name in ("attic", "aurora", "xmas"):
        if name == "aurora" and aurora_base() is None:
            rep = load_report()
            rep["aurora"] = {"skipped": "오로라 베이스 클립·정지 이미지 없음"}
            save_report(rep, not a.no_drive)
            continue
        build(name, a.sec, cpu=a.cpu, drive=not a.no_drive)
    return 0


if __name__ == "__main__":
    sys.exit(main())
