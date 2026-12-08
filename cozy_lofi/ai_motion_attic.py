"""Cozy Block Lofi 6화 최종 — AI 리얼 모션 실내 루프 + 창밖 10시간 하늘 합성 (Phase 93, 작업 지시서 #100).

  (studio\\.venv\\Scripts\\python.exe 로 실행 — numpy·opencv·ffmpeg 필요, GPU·게임·ComfyUI 불필요)
  python ai_motion_attic.py loop       # 확정본 8초 → 정방향 7초(xf 1초 크로스페이드) 심리스 루프 — 역재생 없음 + 하늘 마스크 점검 이미지
  python ai_motion_attic.py preview    # 30초 최종 미리보기(22초 밤 + 8초 일출) → 드라이브 rendered/cozy_ep06_final_preview_30s.mp4
  python ai_motion_attic.py full       # 10시간(36000초, 9h55m~10h 일출) → output/ep06_stargaze_attic_10h.mp4  (프레임을 ffmpeg 로 스트리밍, 매우 오래 걸림)
  python ai_motion_attic.py light    # 10시간 경량본(순방향 루프만, 하늘 합성 없음) → output/ep06_cozy_10h_loop.mp4
      (다른 에피소드: light --src 클립.mp4 --out-name 본편.mp4 --report-name 리포트.json)
  python ai_motion_attic.py selftest   # 루프 길이·마스크·합성 규격 점검

원본: G:\\내 드라이브\\shorts-queue\\cozy_voxel_attic_i2v_8s.mp4 → assets\\ 복사 (1280x720 24fps 8초, 오디오 포함).
실내(침대·동물·벽난로·랜턴·창틀·마을 지붕·나무)는 영상 모션 그대로, 열린 창·천창의 하늘 픽셀만 마스크로 교체:
  새 별·별자리(10시간 동안 대각선 이동, 비반복) + 유성(3~8분) + 산타 썰매(40~60분) + 눈송이 + 마지막 5분 일출.
오디오: 수면 로파이 3곡 3초 크로스페이드 사이클 + 원본 영상 장작 소리(저볼륨, 1초 이음새 크로스페이드 루프).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE.parent))               # `from cozy_lofi.…` (스크립트로 직접 실행할 때)
import voxel_attic as V  # noqa: E402  (별 캔버스·유성·산타·타임라인·일출 색 재사용)

SRC_DRIVE = Path(r"G:\내 드라이브\shorts-queue\cozy_voxel_attic_i2v_8s.mp4")
SRC = HERE / "assets" / "cozy_voxel_attic_i2v_8s.mp4"
OUT = HERE / "output"
WORK = OUT / "_ep06"
RENDERED = Path(r"G:\내 드라이브\shorts-queue\rendered")
PREVIEW_NAME = "cozy_ep06_final_preview_30s.mp4"
FULL_NAME = "ep06_stargaze_attic_10h.mp4"
DEFAULT_LIGHT_NAME = "ep06_cozy_10h_loop.mp4"
LIGHT_NAME = DEFAULT_LIGHT_NAME
TASK = {"phase": 93, "task": "#100"}          # light 에서 --src 등을 주면 그 에피소드 값으로 바뀐다
REPORT_NAME = "cozy_ep06_report.json"
W, H = 1920, 1080
SW, SH = 1280, 720
K = W / SW                                     # 1.5
XF_SEC = 1.0
FIRE_VOL = 0.22                                # 원본 영상 장작 소리 (BGM 대비 낮게)
HORIZON_Y = 515                                # 1080 좌표계 지평선 평균 (해·여명 위치)
SUN_CX = 735

log = V.log


# ---------------------------------------------------------------- 루프 (정방향 7초(xf 1초 크로스페이드) 심리스 루프 — 역재생 없음)
def read_frames(path: Path) -> tuple[list[np.ndarray], float]:
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    fr = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        fr.append(f)
    cap.release()
    if not fr:
        raise SystemExit(f"영상을 읽을 수 없음: {path}")
    return fr, float(fps)


def build_loop(frames: list[np.ndarray], fps: float, xf_sec: float = XF_SEC) -> list[np.ndarray]:
    """정방향 전용 심리스 루프 (역재생 없음). 길이 = N - xf.
    클립 끝 꼬리(frames[unit]~frames[n-1])를 머리(frames[0]~frames[xf-1])에 알파 0→1로 섞는다.
    out[0] = frames[unit] (앞 클립의 마지막 프레임 다음 장면), out[xf-1] ≈ frames[xf-1], out[-1] = frames[unit-1]
    → out[-1] → out[0] 이 원본의 연속된 두 프레임이라 이음매가 '프레임 1장 차이'로 끝난다.
    눈·불꽃·오로라가 거꾸로 가지 않고 계속 앞으로만 흐른다."""
    n = len(frames)
    xf = max(1, int(round(xf_sec * fps)))
    unit = n - xf
    out: list[np.ndarray] = []
    for t in range(unit):
        if t < xf:
            a = t / xf                       # 0→1: 꼬리에서 머리로 넘어감
            out.append(cv2.addWeighted(frames[unit + t], 1 - a, frames[t], a, 0))
        else:
            out.append(frames[t])
    return out


# ---------------------------------------------------------------- 하늘 마스크 (영상 구도 기준, 720p 좌표)
def build_sky_mask(frames: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(1080p 페더링 마스크 float 0..1, 행별 기본 하늘색 plate BGR float) 반환."""
    med = np.median(np.stack(frames[::8]), axis=0).astype(np.uint8)
    x0, x1, y0, y1 = 270, 720, 0, 445
    roi = med[y0:y1, x0:x1]
    sm = cv2.medianBlur(roi, 9).astype(np.float32)
    B, G, R = sm[..., 0], sm[..., 1], sm[..., 2]
    main = ((B - R) > 22) & (R < 28) & (B > 14) & ((B - G) >= 11)
    loose = ((B - R) > 12) & (R < 32) & (B > 10)                       # 창틀 옆 어두운 가장자리 띠만 (y<250)
    xs_ = np.arange(x0, x1)[None, :]
    ys_ = np.arange(y0, y1)[:, None]
    edge = (((xs_ >= 280) & (xs_ <= 300)) | ((xs_ >= 682) & (xs_ <= 697))) & (ys_ < 250)
    main = main | (loose & edge)
    sky = np.zeros((SH, SW), np.uint8)
    sky[y0:y1, x0:x1] = main.astype(np.uint8) * 255
    # 본창은 y>=95 (창틀 위쪽 제외), 오른쪽 나무 윗선 아래 제외
    # 오른쪽 나무 윗선(확대 격자로 손수 추적, x>=556 에만 적용) — 이보다 아래는 나무·마을이라 마스크 제외
    hor = [(556, 328), (565, 323), (580, 316), (588, 306), (594, 302), (600, 310), (610, 306), (618, 290), (622, 286),
           (628, 298), (636, 283), (642, 266), (650, 273), (660, 260), (668, 246), (672, 242), (678, 256), (686, 288),
           (692, 303), (700, 308)]
    hy = np.interp(np.arange(SW), [p[0] for p in hor], [p[1] for p in hor])
    yy = np.arange(SH)[:, None]
    right = (np.arange(SW)[None, :] >= 556)
    sky[(yy > hy[None, :] - 2) & right] = 0
    sky[:95, :] = 0
    # 천창 3칸: 폴리곤 안에서 완만한 청색 기준
    skyl = np.zeros((SH, SW), np.uint8)
    for poly in ([(329, 0), (448, 0), (448, 92), (329, 60)], [(462, 28), (600, 50), (600, 118), (462, 104)],
                 [(617, 60), (646, 62), (646, 124), (617, 120)]):
        cv2.fillPoly(skyl, [np.array(poly, np.int32)], 255)
    sl = cv2.medianBlur(med, 7).astype(np.float32)
    ok = ((sl[..., 0] - sl[..., 2]) > 8) & (sl[..., 0] >= sl[..., 1]) & (sl[..., 2] < 30)
    skyl[~ok] = 0
    skyl = cv2.erode(skyl, np.ones((5, 5), np.uint8))   # 틈·창틀 가장자리 안쪽으로
    sky = np.maximum(sky, skyl)
    sky = cv2.morphologyEx(sky, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(sky)
    keep = np.zeros_like(sky)
    for i in range(1, n):
        if st[i, 4] > 1500:
            keep[lab == i] = 255
    keep = cv2.dilate(keep, np.ones((3, 3), np.uint8))   # 가장자리 옛 별 흔적 덮기
    # 기본 하늘색 plate: 영역별(천창/본창) 행 중앙값 — 별(밝은 점) 제거됨
    plate = np.zeros((SH, SW, 3), np.float32)
    for lo, hi in ((0, 128), (95, SH)):
        sub = keep.copy()
        sub[:lo] = 0
        sub[hi:] = 0
        if lo == 95:
            sub[:128][(skyl[:128] > 0)] = 0
        prof = np.full((SH, 3), np.nan, np.float32)
        for y in range(SH):
            xs = np.nonzero(sub[y] > 0)[0]
            if len(xs) > 12:
                prof[y] = np.median(med[y, xs].astype(np.float32), axis=0)
        ys = np.arange(SH)
        good = ~np.isnan(prof[:, 0])
        if good.sum() < 5:
            continue
        for c in range(3):
            prof[:, c] = np.interp(ys, ys[good], prof[good, c])
            prof[:, c] = cv2.GaussianBlur(prof[:, c][:, None], (0, 0), 6)[:, 0]
        region = (np.arange(SH) >= lo) & (np.arange(SH) < hi)
        plate[region] = prof[region][:, None, :]
        if lo == 0:
            plate0 = plate.copy()
    # 천창 행(y<128)은 plate0, 나머지는 본창 plate — 겹치는 95~128 구간은 마스크별로 구분
    plate_main = plate.copy()
    out_plate = plate_main
    out_plate[:95] = plate0[:95]
    m_sky = cv2.GaussianBlur(keep.astype(np.float32) / 255, (0, 0), 1.0)
    m_big = cv2.resize(m_sky, (W, H), interpolation=cv2.INTER_CUBIC).clip(0, 1)
    p_big = cv2.resize(out_plate, (W, H), interpolation=cv2.INTER_LINEAR)
    # 천창 영역과 본창 겹침 행(95..128): 천창은 plate0 값을 쓰도록 덧쓰기
    ska = cv2.resize(cv2.GaussianBlur(skyl.astype(np.float32) / 255, (0, 0), 1.0), (W, H)).clip(0, 1)[..., None]
    p0_big = cv2.resize(plate0, (W, H), interpolation=cv2.INTER_LINEAR)
    p_big = p_big * (1 - ska) + p0_big * ska
    return m_big, p_big


# ---------------------------------------------------------------- 합성기
class Comp:
    def __init__(self, sky: bool = True) -> None:
        """sky=False: 루프만 준비(light 모드 — 다른 구도의 클립에는 다락방 하늘 마스크가 맞지 않는다)."""
        if not SRC.exists():
            SRC.parent.mkdir(parents=True, exist_ok=True)
            if SRC_DRIVE is not None and SRC_DRIVE.exists():
                shutil.copy2(SRC_DRIVE, SRC)
            else:
                raise SystemExit(f"확정본 영상 없음: {SRC_DRIVE or SRC}")
        raw, self.src_fps = read_frames(SRC)
        self.src_frames = len(raw)
        self.mask720_ref = raw
        loop = build_loop(raw, self.src_fps)
        self.loop_len = len(loop)
        self.loop_sec = self.loop_len / self.src_fps
        self.loop = loop
        if not sky:
            return
        self.mask, self.plate = build_sky_mask(raw)
        ys, xs = np.nonzero(self.mask > 0.02)
        self.y0, self.y1 = int(ys.min()), int(ys.max()) + 1
        self.x0, self.x1 = int(xs.min()), int(xs.max()) + 1
        self.sk = self.mask[self.y0:self.y1, self.x0:self.x1][..., None].copy()
        self.pl = self.plate[self.y0:self.y1, self.x0:self.x1].copy()
        # 루프 168장은 1080p 로 들고 있지 않는다: 확대는 렌더 때 프레임당
        # 별 캔버스 (voxel_attic 와 동일 생성기, 원점만 이 창 구도에 맞춤)
        st = SimpleNamespace()
        V.Assets._build_stars(st)
        self.st = st
        self.star_origin = (200, -400)
        self.ev_key = None
        # 눈송이
        rng = np.random.default_rng(7)
        n = 90
        bw, bh = self.x1 - self.x0, self.y1 - self.y0
        self.snow = {"x": rng.uniform(0, bw, n), "y": rng.uniform(0, bh, n), "z": rng.uniform(0.3, 1.0, n),
                     "ph": rng.uniform(0, 2 * np.pi, n), "per": rng.uniform(5, 11, n), "wh": (bw, bh)}
        yy = (np.arange(self.y0, self.y1, dtype=np.float32) + 0)[:, None, None]
        self.row_y = yy
        self.col_x = (np.arange(self.x0, self.x1, dtype=np.float32))[None, :, None]
        self.dawn_g = None
        self.sky_cache = (None, None)

    def frame_index(self, t: float) -> int:
        return int((t % self.loop_sec) * self.src_fps) % self.loop_len


def star_offset6(nt: float, total: float, dawn: float) -> tuple[float, float]:
    if total <= 60:
        return (-7.5 * nt, 4.6 * nt)
    f = nt / max(1.0, total - dawn)
    return (-340.0 * f, 210.0 * f)


def _event_active(C: Comp, nt: float) -> bool:
    ev = C.ev
    return (any(0 <= nt - st <= V.METEOR_DUR for st, _ in ev["meteors"])
            or any(0 <= nt - st <= ev["santa_dur"] for st in ev["santas"]))


def sky_layer(C: Comp, t: float, total: float, dawn_len: float, p: float, nt: float, star_fade: float) -> np.ndarray:
    """하늘 ROI(float32 BGR): 별·별자리·유성·산타·일출. 느리게 변하므로 0.5초 단위 캐시(일출·이벤트 중엔 매 프레임)."""
    ox, oy = star_offset6(nt, total, dawn_len)
    cx0, cy0 = C.star_origin
    x0, y0, x1, y1 = C.x0, C.y0, C.x1, C.y1
    M = np.float32([[1, 0, cx0 + ox - x0], [0, 1, cy0 + oy - y0]])
    dsize = (x1 - x0, y1 - y0)

    def samp(c):
        return cv2.warpAffine(c, M, dsize, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

    reg = C.pl.copy()
    tw = 1.0 + 0.10 * np.sin(2 * np.pi * nt / 6.7) + 0.05 * np.sin(2 * np.pi * nt / 2.9 + 1.1)
    if star_fade > 0:
        lay = (samp(C.st.star_faint) * 0.85 + samp(C.st.star_bright) * tw + samp(C.st.star_lines) * 0.8)[..., None]
        reg[:] = np.clip(reg + lay * C.st.star_tint * 0.95 * star_fade, 0, 255)
        V.draw_sky_events(reg, np.ones_like(C.sk), x0, y0, nt, C.ev, star_fade)
    if p > 0:
        top, bot = V.sunrise_colors(p)
        h = y1 - y0
        ty = np.clip((np.arange(h, dtype=np.float32) + y0) / HORIZON_Y, 0, 1)[:, None, None]
        grad = top[None, None, :] * (1 - ty ** 1.4) + bot[None, None, :] * (ty ** 1.4)
        yy, xx = C.row_y, C.col_x
        glowband = np.exp(-((yy - HORIZON_Y) / 150.0) ** 2)
        sun_y = 565 - 150 * float(V.smooth(0, 1, p))
        glow = np.exp(-(((xx - SUN_CX) / 240.0) ** 2 + ((yy - sun_y) / 170.0) ** 2))
        disc = V.smooth(0, 1, (21 - np.sqrt((xx - SUN_CX) ** 2 + (yy - sun_y) ** 2)) / 6)
        w = float(V.smooth(0.0, 0.32, p))
        new = reg * (1 - w) + grad * w
        new = new + glow * (np.array([40, 110, 220], np.float32) * (0.38 * p)) + glowband * grad * 0.04 * p
        a = min(1.0, p * 3)
        new = new * (1 - disc * a) + np.array([150, 215, 255], np.float32) * disc * a
        reg[:] = np.clip(new, 0, 255)
    return reg


def render_frame(C: Comp, t: float, total: float, dawn_len: float) -> np.ndarray:
    if C.ev_key != (total, dawn_len):
        C.ev_key, C.ev = (total, dawn_len), V.sky_events(total, dawn_len)
        C.sky_cache = (None, None)
    tl = V.timeline(t, total, dawn_len)
    p, nt = tl["dawn"], tl["night_t"]
    f = cv2.resize(C.loop[C.frame_index(t)], (W, H), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    y0, y1, x0, x1 = C.y0, C.y1, C.x0, C.x1
    star_fade = 1.0 - float(V.smooth(0.18, 0.72, p))
    # 하늘 캐시: 일출·유성/산타 중엔 매 프레임, 그 외 0.5초 버킷
    bucket = (round(t, 4) if (p > 0 or _event_active(C, nt)) else int(t / 0.5) * 0.5)
    if C.sky_cache[0] != bucket:
        bt = bucket if isinstance(bucket, float) else t
        btl = V.timeline(bt, total, dawn_len)
        C.sky_cache = (bucket, sky_layer(C, bt, total, dawn_len, btl["dawn"], btl["night_t"], 1.0 - float(V.smooth(0.18, 0.72, btl["dawn"]))))
    reg = C.sky_cache[1]
    if star_fade > 0:   # 눈송이 (프레임마다 이동)
        S = C.snow
        bw, bh = S["wh"]
        z = S["z"]
        xs = (S["x"] + (10 + 16 * z) * nt * 0.7 + 8 * np.sin(2 * np.pi * nt / S["per"] + S["ph"])) % bw
        ys = (S["y"] + (14 + 30 * z) * nt) % bh
        layer = np.zeros((bh, bw), np.float32)
        for i in range(len(z)):
            cv2.circle(layer, (int(xs[i]), int(ys[i])), int(round(0.9 + 1.5 * z[i])), float(0.3 + 0.5 * z[i]), -1, cv2.LINE_AA)
        layer = cv2.GaussianBlur(layer, (0, 0), 0.9)[..., None]
        reg = np.clip(reg + layer * np.array([255, 245, 235], np.float32) * 0.8 * star_fade, 0, 255)
    sk = C.sk
    f[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1 - sk) + reg * sk
    if p > 0:   # 실내 아침 틴트 (창가 → 바닥)
        gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
        warm = np.array([110, 180, 255], np.float32)
        g = np.exp(-(((gx - 730) / 700.0) ** 2 + ((gy - 380) / 560.0) ** 2) / 2)[..., None]
        f[:] = np.clip(f + g * warm * (0.19 * p) * (f.mean(axis=2, keepdims=True) / 90.0).clip(0.4, 1.4), 0, 255)
        g2 = np.exp(-(((gx - 800) / 420.0) ** 2 + ((gy - 960) / 140.0) ** 2) / 2)[..., None]
        f[:] = np.clip(f + g2 * warm * (0.10 * p), 0, 255)
    return np.clip(f, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- 오디오
def extract_fire_loop(out_wav: Path, sr: int = 44100) -> Path:
    """원본 영상 오디오 → 끝 1초를 앞 1초와 섞어 이음새 없는 루프 wav."""
    import wave
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(SRC), "-vn", "-ac", "1",
                        "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    y = np.frombuffer(r.stdout, np.float32).copy()
    if len(y) < sr * 2:
        raise SystemExit("원본 영상에 오디오가 없음 — 장작 소리 추출 실패")
    k = int(XF_SEC * sr)
    head = y[:k] * np.linspace(0, 1, k) ** 0.5 + y[-k:] * np.linspace(1, 0, k) ** 0.5   # 등전력 크로스페이드
    u = np.concatenate([head, y[k:-k]])
    u = u / (np.abs(u).max() + 1e-9) * 0.9
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((u * 32767).astype(np.int16).tobytes())
    return out_wav


def has_audio(path: Path) -> bool:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0",
                        str(path)], capture_output=True, text=True)
    return bool(r.stdout.strip())


def make_audio(out_wav: Path) -> Path:
    """수면 로파이 3곡 3초 크로스페이드 사이클 + 원본 영상 장작 소리(저볼륨). 1사이클 wav — ffmpeg 에서 -stream_loop."""
    for n in V.BGM_FILES:
        if not (V.BGM_DIR / n).exists():
            for src in (V.DRIVE_QUEUE / n,):
                if src.exists():
                    V.BGM_DIR.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, V.BGM_DIR / n)
    songs = [V.BGM_DIR / n for n in V.BGM_FILES]
    if not all(x.exists() for x in songs):
        raise SystemExit("수면 로파이 mp3 없음: " + str(V.BGM_DIR))
    durs = [V._dur(x) for x in songs]
    chain_in = songs + [songs[0]]
    fc, last = [], "0:a"
    for i in range(1, len(chain_in)):
        fc.append(f"[{last}][{i}:a]acrossfade=d={V.XFADE}:c1=tri:c2=tri[x{i}]")
        last = f"x{i}"
    t_end = sum(durs) - V.XFADE * (len(songs) - 1)
    fc.append(f"[{last}]atrim=start={V.XFADE}:end={t_end + V.XFADE},asetpts=PTS-STARTPTS,aresample=44100,"
              f"aformat=channel_layouts=stereo[mus]")
    fire = extract_fire_loop(WORK / "fire_from_video_loop.wav") if has_audio(SRC) else None
    if fire:
        fc.append(f"[{len(chain_in)}:a]aformat=channel_layouts=stereo,volume={FIRE_VOL}[fire]")
        fc.append("[mus][fire]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[out]")
    else:                                   # 원본 클립에 소리가 없으면 BGM 만
        fc.append("[mus]alimiter=limit=0.95[out]")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for x in chain_in:
        cmd += ["-i", str(x)]
    if fire:
        cmd += ["-stream_loop", "-1", "-i", str(fire)]
    cmd += ["-filter_complex", ";".join(fc), "-map", "[out]", str(out_wav)]
    log("오디오 사이클: " + " → ".join(x.name for x in chain_in)
        + (f" + 영상 장작소리 {int(FIRE_VOL * 100)}%" if fire else " (원본에 오디오 없음 — 장작소리 층 생략)"))
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not out_wav.exists():
        raise SystemExit("오디오 합성 실패:\n" + (r.stdout + r.stderr)[-1500:])
    return out_wav


def _enc_args(nvenc: bool) -> list[str]:
    return (["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "21", "-b:v", "0"] if nvenc
            else ["-c:v", "libx264", "-preset", "medium", "-crf", "20"])


def make_10h_light(C: Comp, total: float, fps: int, nvenc: bool = True) -> Path:
    """고친 순방향 루프(7초)를 mp4 로 한 번 굽고 -stream_loop -1 로 10시간 본편을 만든다.
    하늘 별 이동·유성·산타·일출 합성은 full 모드 담당. 이 모드는 실내 루프만이라 인코딩이 가볍다."""
    tag = "cozy_ep06" if LIGHT_NAME == DEFAULT_LIGHT_NAME else Path(LIGHT_NAME).stem
    seg = OUT / f"{tag}_loop_{C.loop_sec:.2f}s.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                          "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                          "-an", *_enc_args(nvenc), "-pix_fmt", "yuv420p", str(seg)], stdin=subprocess.PIPE)
    for f in C.loop:
        p.stdin.write(cv2.resize(f, (W, H), interpolation=cv2.INTER_LANCZOS4).tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("루프 세그먼트 인코딩 실패")
    log(f"루프 세그먼트: {seg} ({C.loop_len}프레임 = {C.loop_sec:.2f}초, 역재생 없음)")
    audio = make_audio(WORK / "bgm_fire_cycle.wav")
    out = OUT / LIGHT_NAME
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning", "-stats",
                        "-stream_loop", "-1", "-i", str(seg), "-stream_loop", "-1", "-i", str(audio),
                        "-map", "0:v", "-map", "1:a", "-t", f"{total:.3f}", "-r", str(fps),
                        *_enc_args(nvenc), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                        "-af", f"afade=t=in:d=2,afade=t=out:st={max(0.0, total - 5):.2f}:d=5",
                        "-movflags", "+faststart", "-shortest", str(out)])
    if r.returncode != 0 or not out.exists():
        raise SystemExit("10시간 인코딩 실패")
    return out


# ---------------------------------------------------------------- 렌더
_G: dict = {}


def _init_worker() -> None:
    _G["C"] = Comp()


def _render_chunk(args) -> tuple[int, bytes]:
    i0, i1, fps, total, dawn_len = args
    C = _G["C"]
    return i0, b"".join(render_frame(C, i / fps, total, dawn_len).tobytes() for i in range(i0, i1))


def render(out: Path, total: float, dawn_len: float, fps: int, audio: Path, nvenc: bool, C: Comp,
           workers: int = 4) -> dict:
    """프레임 청크(8장)를 workers 프로세스로 병렬 렌더 → 순서대로 ffmpeg 파이프. 대기 청크는 최대 workers*3 개(메모리 상한)."""
    import multiprocessing as mp
    from collections import deque
    n = int(round(total * fps))
    cmd = V.ffmpeg_cmd(out, audio, fps, total, nvenc)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    chunk = 8
    every = fps * (5 if total < 120 else 120)
    next_log = 0
    if workers <= 1 or total < 120:
        for i in range(n):
            proc.stdin.write(render_frame(C, i / fps, total, dawn_len).tobytes())
            if i % every == 0:
                log(f"{i}/{n} 프레임 ({100 * i / n:.1f}%) {time.time() - t0:.0f}s")
    else:
        pool = mp.get_context("spawn").Pool(workers, initializer=_init_worker)
        pend: deque = deque()
        starts = iter(range(0, n, chunk))
        done = 0
        try:
            while True:
                while len(pend) < workers * 3:
                    i0 = next(starts, None)
                    if i0 is None:
                        break
                    pend.append(pool.apply_async(_render_chunk, ((i0, min(n, i0 + chunk), fps, total, dawn_len),)))
                if not pend:
                    break
                i0, data = pend.popleft().get()
                proc.stdin.write(data)
                done = min(n, i0 + chunk)
                if done >= next_log:
                    el = time.time() - t0
                    eta = el / max(1, done) * (n - done)
                    log(f"{done}/{n} 프레임 ({100 * done / n:.1f}%) {el:.0f}s 경과, 남은 약 {eta / 60:.0f}분")
                    write_report({"status": "rendering", "progress_pct": round(100 * done / n, 2),
                                  "frames": f"{done}/{n}", "elapsed_sec": round(el), "eta_min": round(eta / 60)})
                    next_log = done + every
        finally:
            pool.terminate()
    proc.stdin.close()
    rc = proc.wait()
    return {"returncode": rc, "frames": n, "elapsed_sec": round(time.time() - t0, 1), "workers": workers}


def write_report(extra: dict) -> None:
    p = OUT / REPORT_NAME
    cur = {}
    if p.exists():
        try:
            cur = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            cur = {}
    if cur.get("task") != TASK["task"]:
        cur = {}
    cur.update({**TASK, "source": str(SRC_DRIVE or SRC), "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")})
    cur.update(extra)
    p.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,r_frame_rate,duration",
                        "-of", "json", str(path)], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def save_checks(C: Comp, total: float, dawn: float, tag: str) -> list[str]:
    paths = []
    for label, tt in (("night", 5.0), ("night_late", total - dawn - 1), ("dawn_mid", total - dawn * 0.5), ("dawn_end", total - 0.3)):
        pth = OUT / f"cozy_ep06_{tag}_{label}.png"
        cv2.imwrite(str(pth), render_frame(C, max(0.0, tt), total, dawn))
        paths.append(str(pth))
    return paths


def main() -> None:
    global SRC, SRC_DRIVE, WORK, LIGHT_NAME, REPORT_NAME, TASK
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["loop", "preview", "full", "light", "selftest"])
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--hours", type=float, default=10.0)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--no-upload", action="store_true", help="드라이브 복사·유튜브 자동 업로드 끄기")
    ap.add_argument("--no-short", action="store_true", help="full 모드에서 유입용 9:16 쇼츠(#106) 자동 생성 끄기")
    ap.add_argument("--src", type=Path, default=None, help="light 전용: 루프 원본 클립")
    ap.add_argument("--out-name", default=None, help=f"light 전용: output/ 아래 본편 파일명 (기본 {DEFAULT_LIGHT_NAME})")
    ap.add_argument("--report-name", default=None, help=f"light 전용: output/ 아래 리포트 파일명 (기본 {REPORT_NAME})")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    if a.src or a.out_name or a.report_name:
        if a.mode != "light":
            ap.error("--src/--out-name/--report-name 은 light 모드 전용")
        if a.src:
            if not (a.out_name and a.report_name):
                ap.error("--src 를 주면 --out-name 과 --report-name 도 필요 (ep06 결과물 덮어쓰기 방지)")
            SRC, SRC_DRIVE = a.src.resolve(), None
            WORK = OUT / f"_{Path(a.out_name).stem}"
            TASK = {"episode": Path(a.out_name).stem, "task": "#130"}
        LIGHT_NAME = a.out_name or LIGHT_NAME
        REPORT_NAME = a.report_name or REPORT_NAME
    WORK.mkdir(parents=True, exist_ok=True)

    C = Comp(sky=a.mode != "light")
    if a.mode in ("loop", "selftest"):
        sec = C.loop_sec
        xf = max(1, int(round(XF_SEC * C.src_fps)))
        assert abs(sec - (C.src_frames - xf) / C.src_fps) < 0.1, f"루프 길이 {sec}"
        seam = float(np.abs(C.loop[-1].astype(np.int16) - C.loop[0].astype(np.int16)).mean())
        step = float(np.mean([np.abs(C.loop[i].astype(np.int16) - C.loop[i + 1].astype(np.int16)).mean() for i in range(0, C.loop_len - 1, 9)]))
        for t in (0.0, 10.0, 24.0, 29.9):
            fr = render_frame(C, t, V.PREVIEW_SEC, V.PREVIEW_DAWN_SEC)
            assert fr.shape == (H, W, 3) and fr.dtype == np.uint8
        cv2.imwrite(str(WORK / "skymask.png"), (C.mask * 255).astype(np.uint8))
        log(f"루프 {C.loop_len}프레임 = {sec:.2f}초, 이음새 차이 {seam:.2f} (평균 프레임간 {step:.2f}), 하늘 ROI {C.x0},{C.y0}-{C.x1},{C.y1}")
        write_report({"loop": {"frames": C.loop_len, "sec": round(sec, 3), "forward_sec": round(C.src_frames / C.src_fps, 3), "reverse_sec": 0.0,
                               "crossfade_sec": XF_SEC, "seam_diff": round(seam, 3), "normal_frame_diff": round(step, 3)}})
        if a.mode == "selftest":
            print("selftest OK")
        return

    if a.mode == "light":
        total = a.hours * 3600.0
        t0 = time.time()
        out = make_10h_light(C, total, a.fps, nvenc=not a.cpu)
        info = {"status": "done", "mode": "light", "output": str(out), "duration_sec": total, "ffprobe": probe(out),
                "size_bytes": out.stat().st_size, "elapsed_sec": round(time.time() - t0),
                "audio": {"tracks": V.BGM_FILES, "crossfade_sec": V.XFADE, "source_clip_has_audio": has_audio(SRC),
                          "video_fire_volume": FIRE_VOL if has_audio(SRC) else None},
                "loop": {"frames": C.loop_len, "sec": round(C.loop_sec, 3), "crossfade_sec": XF_SEC, "reverse_sec": 0.0},
                "layers": "실내=AI 리얼 모션 순방향 루프(역재생 없음) 반복 — 하늘 별 이동·일출 합성 없음",
                "made_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        write_report(info)
        log(f"완료: {out}")
        return

    if a.mode == "preview":
        total, dawn_len, fps = V.PREVIEW_SEC, V.PREVIEW_DAWN_SEC, a.fps
        out = a.out or OUT / PREVIEW_NAME
        tag = "preview"
    else:
        total, dawn_len, fps = a.hours * 3600.0, V.FULL_DAWN_SEC, a.fps
        out = a.out or OUT / FULL_NAME
        tag = "full"
    audio = make_audio(WORK / "bgm_fire_cycle.wav")
    checks = save_checks(C, total, dawn_len, tag)
    write_report({"status": "rendering", "mode": a.mode, "output": str(out), "fps": fps, "duration_sec": total,
                  "dawn_sec": dawn_len, "check_frames": checks})
    res = render(out, total, dawn_len, fps, audio, not a.cpu, C)
    if res["returncode"] != 0 or not out.exists():
        write_report({"status": "failed", "render": res})
        raise SystemExit(f"렌더 실패 rc={res['returncode']}")
    info = {"status": "done", "mode": a.mode, "output": str(out), "render": res, "ffprobe": probe(out),
            "sky_events": {k: v for k, v in V.sky_events(total, dawn_len).items()},
            "audio": {"tracks": V.BGM_FILES, "crossfade_sec": V.XFADE, "video_fire_volume": FIRE_VOL},
            "layers": "실내=AI 리얼 모션 순방향 루프 7.0초(역재생 없음, XF 1.0) / 하늘=마스크 합성(별자리·유성·산타·눈송이·일출)",
            "made_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    if a.mode == "full":   # #105: 10시간 본편 영문 메타(제목·설명·태그·언어 English) 자동 생성
        from cozy_lofi.metadata_en import build_meta
        meta = out.with_name(out.stem + "_meta.txt")
        meta.write_text(build_meta("stargaze_10h"), encoding="utf-8")
        info["meta_en"] = str(meta)
        log(f"영문 메타: {meta}")
        if not a.no_short:   # #106: 본편과 함께 유입용 9:16 쇼츠 1편 (렌더·영문 메타·업로드 명령까지)
            from cozy_lofi.short_ep import build_short
            info["short"] = build_short(upload=not a.no_upload, nvenc=not a.cpu)
    write_report(info)
    if not a.no_upload and RENDERED.parent.exists() and a.mode == "preview":
        RENDERED.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out, RENDERED / out.name)
        shutil.copy2(OUT / REPORT_NAME, RENDERED / REPORT_NAME)
        log(f"드라이브 업로드: {RENDERED / out.name}")
    log(f"완료: {out}")
    # #112: 10시간 본편은 4프레임 검수 통과 시 @CozyBlockLofi 자동 공개 업로드 (시험용 짧은 렌더는 제외)
    if a.mode == "full" and not a.no_upload and a.hours >= 10:
        from cozy_lofi.auto_upload import run as auto_upload
        short = Path(info["short"]["output"]) if info.get("short") else None
        rc = auto_upload(out, short)
        if rc:
            raise SystemExit(rc)


if __name__ == "__main__":
    main()
