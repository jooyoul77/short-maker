"""살아있는 모션 레이어 (작업 지시서 #210). numpy/opencv 만 사용 — GPU·ComfyUI 불필요.

모든 레이어는 (frame_bgr float32 1080x1920x3, t초) 기준으로 결정적(seed 고정)이다.
"""
from __future__ import annotations

import math

import cv2
import numpy as np

W, H = 1920, 1080
OUT_W, OUT_H = 1080, 1920
TAU = 2 * math.pi


def smooth(a: float, b: float, x: float) -> float:
    u = min(1.0, max(0.0, (x - a) / (b - a)))
    return u * u * (3 - 2 * u)


def ssum(t: float, comps) -> float:
    return sum(a * math.sin(TAU * t / p + ph) for a, p, ph in comps)


def box_px(box, w: int = W, h: int = H) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    return int(round(x0 * w)), int(round(y0 * h)), int(round(x1 * w)), int(round(y1 * h))


def _roi_mask(img: np.ndarray, box, cond, sigma: float) -> np.ndarray:
    h, w = img.shape[:2]
    x0, y0, x1, y1 = box_px(box, w, h)
    m = np.zeros((h, w), np.float32)
    m[y0:y1, x0:x1] = cond(img[y0:y1, x0:x1].astype(np.float32)).astype(np.float32)
    m = cv2.GaussianBlur(m, (0, 0), sigma)
    top = float(m.max())
    return m / top if top > 1e-6 else m


def warm_mask(img: np.ndarray, box, dR: float = 18, Rmin: float = 90) -> np.ndarray:
    return _roi_mask(img, box, lambda r: ((r[..., 2] - r[..., 0]) > dR) & (r[..., 2] > Rmin), 4)


def sky_mask(img: np.ndarray, box, d: float = 16) -> np.ndarray:
    def cond(r):
        lum = 0.114 * r[..., 0] + 0.587 * r[..., 1] + 0.299 * r[..., 2]
        return ((r[..., 0] - r[..., 2]) > d) & (lum > 12)
    return _roi_mask(img, box, cond, 2.5)


def ellipse_mask(h: int, w: int, cx: float, cy: float, rx: float, ry: float, blur: float = 9) -> np.ndarray:
    m = np.zeros((h, w), np.float32)
    cv2.ellipse(m, (int(cx), int(cy)), (int(rx), int(ry)), 0, 0, 360, 1.0, -1)
    return cv2.GaussianBlur(m, (0, 0), blur)


def pick_points(img: np.ndarray, mask: np.ndarray, n: int, seed: int, min_dist: float) -> list[tuple[int, int]]:
    ys, xs = np.nonzero(mask > 0.3)
    if not len(xs):
        return []
    lum = img[ys, xs].astype(np.float32).sum(axis=1)
    pts: list[tuple[int, int]] = []
    for i in np.argsort(-lum, kind="stable"):
        x, y = int(xs[i]), int(ys[i])
        if all((x - a) ** 2 + (y - b) ** 2 >= min_dist ** 2 for a, b in pts):
            pts.append((x, y))
            if len(pts) >= n:
                break
    order = np.random.default_rng(seed).permutation(len(pts))
    return [pts[i] for i in order]


def bbox(mask: np.ndarray, pad: int = 0, thr: float = 0.004):
    ys, xs = np.nonzero(mask > thr)
    if not len(xs):
        return None
    h, w = mask.shape
    return (max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad),
            min(w, int(xs.max()) + 1 + pad), min(h, int(ys.max()) + 1 + pad))


def _grid(x0: int, y0: int, x1: int, y1: int):
    return np.meshgrid(np.arange(x0, x1, dtype=np.float32), np.arange(y0, y1, dtype=np.float32))


def _dot(layer: np.ndarray, x: float, y: float, r: float, value: float) -> None:
    cv2.circle(layer, (int(round(x * 16)), int(round(y * 16))), int(round(r * 16)), float(value), -1, cv2.LINE_8, 4)


class Particles:
    def __init__(self, n: int, v=(40, 110), wind: float = 14, sway: float = 7, size=(1.4, 4.6), seed: int = 0,
                 alpha: float = 0.9, color=(245, 240, 235), region: np.ndarray | None = None, rise: bool = False,
                 w: int = W, h: int = H):
        rng = np.random.default_rng(seed)
        self.w, self.h, self.v, self.wind, self.sway = w, h, v, wind, sway
        self.size_max, self.alpha, self.color, self.region, self.rise = size[1], alpha, color, region, rise
        self.x, self.y = rng.uniform(0, w, n), rng.uniform(0, h, n)
        self.z = rng.uniform(0.25, 1.0, n)
        self.ph, self.per = rng.uniform(0, TAU, n), rng.uniform(4, 10, n)

    def layer(self, t: float) -> np.ndarray:
        z = self.z
        vy = self.v[0] + (self.v[1] - self.v[0]) * z
        if self.rise:
            vy = -vy
        xs = (self.x + self.wind * z * t + self.sway * z * np.sin(TAU * t / self.per + self.ph)) % self.w
        ys = (self.y + vy * t) % self.h
        core = np.zeros((self.h, self.w), np.float32)
        halo = np.zeros_like(core)
        for x, y, zz in zip(xs, ys, z):
            r = max(1, round(0.7 + zz * self.size_max * 0.6))
            a = self.alpha * (0.35 + 0.65 * zz)
            _dot(core, x, y, r, a)
            if zz > 0.62:
                _dot(halo, x, y, r + 2, a * 0.45)
        out = np.minimum(core + cv2.GaussianBlur(halo, (0, 0), 2.2), 1.0)
        if self.region is not None:
            out *= self.region
        return out

    def apply(self, f: np.ndarray, t: float) -> np.ndarray:
        a = self.layer(t)[..., None]
        return f + a * np.array(self.color, np.float32)


def flicker(f: np.ndarray, t: float, mask: np.ndarray, amp: float = 0.10, warm=(30, 90, 210)) -> np.ndarray:
    a = amp * ssum(t, [(1, 0.90, 0.3), (0.6, 0.41, 2.0), (0.5, 1.70, 5.0)]) / 2.1
    m = mask[..., None]
    out = f * (1 + a * m)
    if a > 0:
        out += m * a * np.array(warm, np.float32) * 0.55
    return out.astype(np.float32)


def fire_wobble(f: np.ndarray, t: float, mask: np.ndarray) -> np.ndarray:
    bb = bbox(mask)
    if bb is None:
        return f
    x0, y0, x1, y1 = bb
    gx, gy = _grid(x0, y0, x1, y1)
    m = mask[y0:y1, x0:x1]
    dx = (1.5 * np.sin(gy * 0.10 + t * 4.2) + 1.0 * np.sin(gy * 0.23 - t * 6.1 + 1.0)) * m
    dy = (0.9 * np.sin(gx * 0.13 + t * 3.3) + 0.6 * np.sin(gx * 0.31 - t * 5.0)) * m
    out = f.copy()
    out[y0:y1, x0:x1] = cv2.remap(f, gx + dx, gy + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out


def glow_breath(f: np.ndarray, t: float, points, sigma: float = 40, amp: float = 0.13) -> np.ndarray:
    """points = [(cx_px, cy_px, 주기, 위상)]."""
    out = f.copy()
    h, w = f.shape[:2]
    rad = int(sigma * 3)
    for cx, cy, per, ph in points:
        x0, y0 = max(0, int(cx) - rad), max(0, int(cy) - rad)
        x1, y1 = min(w, int(cx) + rad), min(h, int(cy) + rad)
        gx, gy = _grid(x0, y0, x1, y1)
        m = np.exp(-((gx - cx) ** 2 + (gy - cy) ** 2) / (2 * sigma ** 2))[..., None]
        a = amp * math.sin(TAU * t / per + ph) + 0.03 * math.sin(TAU * t / (per * 0.37) + 2 * ph)
        out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 + a * m) + m * a * 70 * np.array((0.25, 0.6, 1.0), np.float32)
    return out


def embers(f: np.ndarray, t: float, roi, n: int = 9, life: float = 2.0, seed: int = 5) -> np.ndarray:
    h, w = f.shape[:2]
    x0, y0, x1, y1 = box_px(roi, w, h)
    rw, rh = x1 - x0, y1 - y0
    rng = np.random.default_rng(seed)
    xs, ys, phs = rng.uniform(0.15, 0.85, n) * rw, rng.uniform(0.65, 0.95, n) * rh, rng.uniform(0, life, n)
    layer = np.zeros((rh, rw), np.float32)
    for i in range(n):
        u = ((t + phs[i]) / life) % 1
        y = ys[i] - ys[i] * 0.55 * u
        x = xs[i] + 4 * math.sin(5 * u + i)
        _dot(layer, x, y, 2 - u, math.sin(math.pi * u) ** 0.8)
    layer = cv2.GaussianBlur(layer, (0, 0), 1.2)
    out = f.copy()
    out[y0:y1, x0:x1] += layer[..., None] * np.array((80, 195, 255), np.float32)
    return out


def twinkle(f: np.ndarray, t: float, pts, amp: float = 0.75) -> np.ndarray:
    layer = np.zeros(f.shape[:2], np.float32)
    for i, (x, y) in enumerate(pts):
        per = 2.2 + (i * 0.37) % 3.4
        b = 0.5 + 0.5 * math.sin(TAU * t / per + i * 1.7)
        _dot(layer, x, y, 2 if b > 0.55 else 1, amp * (0.35 + 0.65 * b))
    layer = cv2.GaussianBlur(layer, (0, 0), 2.2)
    return f + layer[..., None] * np.array((150, 235, 255), np.float32)


def steam(f: np.ndarray, t: float, box, n: int = 7, amp: float = 26) -> np.ndarray:
    h, w = f.shape[:2]
    x0, y0, x1, y1 = box_px(box, w, h)
    bh, mid = y1 - y0, (x0 + x1) / 2
    layer = np.zeros((h, w), np.float32)
    for i in range(n):
        per = 3.2 + (i % 3) * 0.6
        u = ((t / per) + i / n) % 1
        cx = mid + amp * math.sin(3.1 * u + i) * 0.5
        cy = y1 - bh * (0.15 + 1.15 * u)
        a = 0.32 * max(0.0, math.sin(math.pi * min(1.0, 1.05 * u))) ** 0.9
        puff = np.zeros_like(layer)
        _dot(puff, cx, cy, 4 + 10 * u, a)
        layer = np.maximum(layer, puff)
    layer = cv2.GaussianBlur(layer, (0, 0), 7)
    return f + layer[..., None] * np.array((235, 240, 245), np.float32) * 0.55


def breath(f: np.ndarray, t: float, mask: np.ndarray, px: float = 1.6, period: float = 4.5) -> np.ndarray:
    bb = bbox(mask, pad=4)
    if bb is None:
        return f
    x0, y0, x1, y1 = bb
    dy = px * (math.sin(TAU * t / period) + 0.25 * math.sin(2 * TAU * t / period + 0.6)) / 1.25
    gx, gy = _grid(x0, y0, x1, y1)
    out = f.copy()
    out[y0:y1, x0:x1] = cv2.remap(f, gx, gy - dy * mask[y0:y1, x0:x1], cv2.INTER_CUBIC,
                                  borderMode=cv2.BORDER_REPLICATE)
    return out


def aurora_flow(f: np.ndarray, t: float, band: np.ndarray, amp: float = 7.0) -> np.ndarray:
    bb = bbox(band, pad=2)
    if bb is None:
        return f
    x0, y0, x1, y1 = bb
    gx, gy = _grid(x0, y0, x1, y1)
    b = band[y0:y1, x0:x1]
    dx = (amp * np.sin(gy * 0.012 + t * 0.55) + 0.5 * amp * np.sin(gx * 0.004 - t * 0.31)) * b
    dy = 0.35 * amp * np.sin(gx * 0.006 + t * 0.42) * b
    warped = cv2.remap(f, gx + dx, gy + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    wb = ((0.5 + 0.5 * np.sin(gy * 0.016 - t * 1.1 + 1.3)) * b)[..., None]
    out = f.copy()
    out[y0:y1, x0:x1] = warped * (1 + 0.16 * wb) + 0.05 * wb * np.array((90, 210, 60), np.float32)
    return out


def camera_push(img: np.ndarray, t: float, zoom: float = 1.035, rot: float = 0, dur: float = 18) -> np.ndarray:
    k = smooth(0, 1, t / dur)
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), rot * k, 1 + (zoom - 1) * k)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def vertical_geometry(aspect: float = 1.25, cx: float = 0.44) -> tuple[int, int, int, int]:
    """(크롭 x0, 크롭 폭, fg 높이, fg 세로 시작 y)."""
    cw = min(W, round(H * aspect))
    x0 = min(max(int(round(cx * W - cw / 2)), 0), W - cw)
    fh = round(OUT_W * H / cw)
    return x0, cw, fh, (OUT_H - fh) // 2


def vertical(f: np.ndarray, aspect: float = 1.25, cx: float = 0.44) -> np.ndarray:
    f = np.clip(f, 0, 255).astype(np.float32)
    x0, cw, fh, fy = vertical_geometry(aspect, cx)
    # 밴드: 세로 그라디언트 + 같은 프레임의 흐린 확대본 (1/4 해상도에서 블러)
    sw, sh = OUT_W // 4, OUT_H // 4
    cover_w = int(round(W * sh / H))
    small = cv2.resize(f, (cover_w, sh), interpolation=cv2.INTER_AREA)
    off = (cover_w - sw) // 2
    blur = cv2.GaussianBlur(small[:, off:off + sw], (0, 0), 30 / 4)
    blur = cv2.resize(blur, (OUT_W, OUT_H), interpolation=cv2.INTER_LINEAR)
    k = np.linspace(0, 1, OUT_H, dtype=np.float32)[:, None, None]
    top, bot = np.array((26, 17, 10), np.float32), np.array((10, 6, 4), np.float32)
    out = top * (1 - k) + bot * k + blur * 0.22
    out[fy:fy + fh] = cv2.resize(f[:, x0:x0 + cw], (OUT_W, fh), interpolation=cv2.INTER_LANCZOS4)
    return np.clip(out, 0, 255).astype(np.uint8)


def tail_wag(f: np.ndarray, t: float, mask: np.ndarray, base_xy, amp: float = 6.0, period: float = 1.9) -> np.ndarray:
    """꼬리 살랑 (I2V 폴백 전용). base_xy = 마스크 bbox 로컬 좌표의 꼬리 뿌리. 뿌리는 고정, 끝이 amp px 움직인다."""
    bb = bbox(mask)
    if bb is None or amp == 0:
        return f
    amp = min(amp, 8.0)
    x0, y0, x1, y1 = bb
    lx, ly = _grid(0, 0, x1 - x0, y1 - y0)
    dist = np.hypot(lx - base_xy[0], ly - base_xy[1])
    r = dist / max(1.0, float(dist.max()))
    wgt = np.clip(r, 0, 1) ** 1.5
    dx = amp * wgt * np.sin(TAU * t / period + 0.6 * r) * mask[y0:y1, x0:x1]
    gx, gy = lx + x0, ly + y0
    out = f.copy()
    out[y0:y1, x0:x1] = cv2.remap(f, (gx - dx).astype(np.float32), (gy - 0.35 * dx).astype(np.float32),
                                  cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out
