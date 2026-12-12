"""곡선 리매핑 눈꺼풀(PCHIP + 열별 세로 리매핑).
#250/#251 work/ 구현 이식, 2026-12-12 (work/anchor_blink_250/blink.py + loop251.py fixA/fixB).
파라미터는 #251 그대로: LOW_K=0.5, 1px 페더, x0.90 음영, 코너 높이→0, IRIS_SHIFT_PX=0(홍채·동공 이동 없음),
a>0.55 에서 하이라이트 감쇠(fixA), 코너 8px 가로 평활(fixB). 평평한 띠·눈동자 이동 없음."""
from __future__ import annotations

import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d, minimum_filter1d

IRIS_SHIFT_PX = 0
LOW_K = 0.5
SPAN = 26
SIGX = 3.0
SH = 2.5
SHADE = 0.90
CAP = 105.0
E = {"R": ([33, 246, 161, 160, 159, 158, 157, 173, 133], [133, 155, 154, 153, 145, 144, 163, 7, 33]),
     "L": ([362, 398, 384, 385, 386, 387, 388, 466, 263], [263, 249, 390, 373, 374, 380, 381, 382, 362])}


def _ss(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def blink_a(t, t0, close_d=0.20, hold_d=0.16, open_d=0.28):
    """눈감김 a(0=뜸 1=감음). 닫힘 close_d → 감은 채 hold_d(4프레임=0.16초) → 열림 open_d."""
    u = t - t0
    if u <= 0 or u >= close_d + hold_d + open_d:
        return 0.0
    if u < close_d:
        return _ss(u / close_d)
    if u <= close_d + hold_d:
        return 1.0
    return 1.0 - _ss((u - close_d - hold_d) / open_d)


def pick_blink_start(silences, lo=1.0, hi=10.4, total=0.64, default=5.0):
    """쉼(silences=[(s,e)]) 중 가장 긴 곳의 한가운데에 깜빡임을 놓는다. 없으면 default."""
    best = None
    for s, e in silences or []:
        s2, e2 = max(s, lo), min(e, hi)
        if e2 - s2 > 0 and (best is None or e2 - s2 > best[1] - best[0]):
            best = (s2, e2)
    if best is None:
        return float(default)
    return float(max(lo, min((best[0] + best[1]) / 2 - total / 2, hi - total)))


def curves(P, k):
    up, lo = E[k]

    def f(ix):
        p = P[ix]; o = np.argsort(p[:, 0]); x = p[o, 0]; y = p[o, 1]
        x, u = np.unique(x, return_index=True); y = y[u]
        return PchipInterpolator(x, y, extrapolate=False), x[0], x[-1]
    fu, xa, xb = f(up); fl, _, _ = f(lo)
    return fu, fl, xa, xb


def blink(img, P, a):
    if a <= 0:
        return img.copy()
    out = img.astype(np.float32).copy(); src = img.astype(np.float32)
    for k in E:
        fu, fl, xa, xb = curves(P, k)
        x0, x1 = int(np.ceil(xa)) - 10, int(np.floor(xb)) + 10
        xs = np.arange(x0, x1 + 1); xc = np.clip(xs, xa, xb)
        YU = fu(xc); YL = fl(xc)
        H0 = np.where((xs >= xa) & (xs <= xb), np.maximum(YL - YU, 0), 0)
        HS = np.maximum(gaussian_filter1d(H0, SIGX, mode="constant"), H0)
        yy0 = int(YU.min() - SPAN - 4); yy1 = int(YL.max() + SPAN + 4)
        ys = np.arange(yy0, yy1 + 1, dtype=np.float32)
        mu = np.zeros((len(ys), len(xs)), np.float32); ml = mu.copy(); au = mu.copy(); al = mu.copy()
        mx = np.tile(xs.astype(np.float32), (len(ys), 1))
        for j in range(len(xs)):
            yu = float(YU[j]); yl = float(YL[j]); h = float(HS[j])
            d = (1 - LOW_K) * a * h; up_ = yu + d; lo_ = yl - LOW_K * a * h
            Y0 = yu - SPAN; g = np.linspace(Y0, yu, 200); t = (g - Y0) / (yu - Y0); s = t * t * (3 - 2 * t)
            mu[:, j] = np.interp(ys, g + d * s, g); mu[ys < Y0, j] = ys[ys < Y0]
            Y1 = yl + SPAN; g2 = np.linspace(yl, Y1, 200); t = (g2 - yl) / (Y1 - yl); s = 1 - (t * t * (3 - 2 * t))
            ml[:, j] = np.interp(ys, g2 - (LOW_K * a * h) * s, g2); ml[ys > Y1, j] = ys[ys > Y1]
            if up_ > lo_ - 1e-6:
                ub = lb = (up_ + lo_) / 2
            else:
                ub, lb = up_, lo_
            au[:, j] = np.clip((ub - ys) + 0.5, 0, 1); al[:, j] = np.clip((ys - lb) + 0.5, 0, 1)
        U = cv2.remap(src, mx, mu, cv2.INTER_CUBIC); Lw = cv2.remap(src, mx, ml, cv2.INTER_CUBIC)
        I = src[yy0:yy1 + 1, x0:x1 + 1]
        w_u = au[..., None]; w_l = al[..., None]; w_i = np.clip(1 - w_u - w_l, 0, 1)
        out[yy0:yy1 + 1, x0:x1 + 1] = U * w_u + Lw * w_l + I * w_i
        if a > 0.5:
            k2 = (a - 0.5) / 0.5
            for j, x in enumerate(xs):
                yu = float(YU[j]); yl = float(YL[j]); h = float(HS[j])
                m = yl - LOW_K * a * h if a >= 1 else (yu + (1 - LOW_K) * a * h + yl - LOW_K * a * h) / 2
                f = np.clip(1 - (ys - m) / SH, 0, 1) * (ys >= m - 0.5) * np.clip(h / 6, 0, 1)
                out[yy0:yy1 + 1, x] = out[yy0:yy1 + 1, x] * (1 - (1 - SHADE) * k2 * f)[:, None]
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def _gray(f):
    return cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)


def _closure_y(g, fu, fl, x):
    y0 = int(fu(x)) - 12; y1 = int(fl(x)) + 8
    return y0 + int(g[y0:y1, x].argmin())


def fix_a(f, P, a):
    """감는 정도 a>0.55 에서 감은 선에 낀 하이라이트 감쇠."""
    if a <= 0.55:
        return f
    w = min((a - 0.55) / 0.45, 1.0); ff = f.astype(np.float32); g8 = _gray(f); g = g8.astype(np.float32)
    mu = minimum_filter1d(g, 5, axis=0, origin=2); md = minimum_filter1d(g, 5, axis=0, origin=-2)
    m = np.zeros(g.shape, np.float32)
    for k in "RL":
        fu, fl, xa, xb = curves(P, k)
        for x in range(int(np.ceil(xa)), int(xb) + 1):
            yc = _closure_y(g8, fu, fl, x); m[yc - 5:yc + 4, x] = 1
    enc = ((g > CAP) & (mu < CAP) & (md < CAP) & (m > 0)).astype(np.float32)
    enc = np.maximum(enc, cv2.dilate(enc, np.ones((3, 1), np.uint8)) * 0.6) * m
    scale = 1 - w * enc * np.clip(1 - CAP / np.maximum(g, 1), 0, 1)
    return np.clip(ff * scale[..., None] + 0.5, 0, 255).astype(np.uint8)


def fix_b(f, P, a):
    """코너 8px 가로 평활(왼쪽 눈 바깥 코너 어두운 잔재)."""
    if a < 0.55:
        return f
    g = _gray(f).astype(np.float32); R = f.astype(np.float32); out = R.copy()
    fu, fl, xa, xb = curves(P, "L"); xi = int(xb)
    xs = np.arange(xi - 16, xi + 2); wmax = min((a - 0.55) / 0.45, 1.0)
    yc = np.array([(int(fu(min(x, xb))) - 12) + int(g[int(fu(min(x, xb))) - 12:int(fl(min(x, xb))) + 8, x].argmin()) for x in xs], float)
    yc = gaussian_filter1d(yc, 1.2, mode="nearest")
    for x, y0 in zip(xs, yc):
        wx = wmax * np.clip((x - (xi - 12)) / 6.0, 0, 1)
        if wx <= 0:
            continue
        y0 = int(round(y0)); top = R[y0 - 7, x]; bot = R[y0 - 1, x]
        for y in range(y0 - 6, y0 - 1):
            if g[y, x] < 135:
                t = (y - (y0 - 7)) / 6.0
                out[y, x] = R[y, x] * (1 - wx) + (top * (1 - t) + bot * t) * wx
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def frame_for(img, P, a):
    """img(RGB uint8)·랜드마크 P(478x2) → 눈감김 a 가 적용된 프레임."""
    if a <= 0:
        return img
    return fix_b(fix_a(blink(img, P, a), P, a), P, a)
