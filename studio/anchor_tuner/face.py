"""얼굴 슬라이더 → 결정론적 2D 워프·색 보정. 기본값이면 입력과 픽셀 동일(항등)."""
from __future__ import annotations

import cv2
import numpy as np

from . import landmarks as L

H, W = L.H, L.W


def _sstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


class Geo:
    """랜드마크에서 뽑은 기하 정보."""

    def __init__(self, P):
        self.P = P
        self.eyes = []
        for e in (L.EYE_L, L.EYE_R):
            pts = P[e["upper"] + e["lower"]]
            c = pts.mean(0)
            self.eyes.append({"c": c, "hw": (pts[:, 0].max() - pts[:, 0].min()) / 2, "hh": (pts[:, 1].max() - pts[:, 1].min()) / 2,
                              "iris": P[e["iris"]], "r": float(np.mean(np.linalg.norm(P[e["ring"]] - P[e["iris"]], axis=1)))})
        self.mouth_c = P[[61, 291, 0, 17]].mean(0)
        self.mouth_hw = abs(P[291][0] - P[61][0]) / 2
        self.nose_c = P[2]
        self.nose_hw = abs(P[358][0] - P[129][0]) / 2
        self.face_cx = (P[234][0] + P[454][0]) / 2
        self.face_hw = (P[454][0] - P[234][0]) / 2
        self.eye_outer = abs(P[263][0] - P[33][0]) / 2
        self.top_y, self.chin_y = P[10][1], P[152][1]


def _roi(cx, cy, rx, ry):
    x0, x1 = max(int(cx - rx) - 1, 0), min(int(cx + rx) + 2, W)
    y0, y1 = max(int(cy - ry) - 1, 0), min(int(cy + ry) + 2, H)
    Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    r2 = ((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2
    w = np.clip(1 - r2, 0, 1) ** 2
    return x0, x1, y0, y1, X, Y, w.astype(np.float32)


def displacement(face: dict, P):
    """소스 좌표 오프셋(dsx, dsy). 항등이면 None. 출력 p 의 색은 p+ds 에서 가져온다."""
    g = Geo(P)
    dsx = np.zeros((H, W), np.float32)
    dsy = np.zeros((H, W), np.float32)
    used = False

    def add(roi, ax, ay):
        nonlocal used
        x0, x1, y0, y1 = roi
        dsx[y0:y1, x0:x1] += ax; dsy[y0:y1, x0:x1] += ay; used = True

    if face["eye_size"] != 1.0:
        for e in g.eyes:
            x0, x1, y0, y1, X, Y, w = _roi(e["c"][0], e["c"][1], e["hw"] * 1.5, max(e["hh"] * 2.6, 9))
            k = 1 + (face["eye_size"] - 1) * w
            add((x0, x1, y0, y1), 0, (Y - e["c"][1]) * (1 / k - 1))
    if face["eye_spacing_px"] != 0:  # 각 눈이 반대로 px/2 씩 → 간격 변화 = px
        for i, e in enumerate(g.eyes):
            sgn = -1 if i == 0 else 1
            x0, x1, y0, y1, X, Y, w = _roi(e["c"][0], e["c"][1] - e["hw"] * 0.3, e["hw"] * 1.6, e["hw"] * 1.0)
            add((x0, x1, y0, y1), -sgn * face["eye_spacing_px"] / 2 * w, 0)
    if face["nose_height_px"] != 0:  # 2D 근사: 코밑점 영역을 세로로 이동
        x0, x1, y0, y1, X, Y, w = _roi(g.nose_c[0], g.nose_c[1], g.nose_hw * 1.3, g.nose_hw * 0.9)
        add((x0, x1, y0, y1), 0, -face["nose_height_px"] * w)
    if face["mouth_size"] != 1.0:
        x0, x1, y0, y1, X, Y, w = _roi(g.mouth_c[0], g.mouth_c[1], g.mouth_hw * 1.8, g.mouth_hw * 1.1)
        k = 1 + (face["mouth_size"] - 1) * w
        add((x0, x1, y0, y1), (X - g.mouth_c[0]) * (1 / k - 1), (Y - g.mouth_c[1]) * (1 / k - 1))
    if face["face_width"] != 1.0:  # 눈·코·입 안쪽은 고정, 광대~턱 바깥쪽만 가로 배율
        x0, x1 = max(int(g.face_cx - g.face_hw * 1.4), 0), min(int(g.face_cx + g.face_hw * 1.4), W)
        y0, y1 = int(g.top_y), int(g.chin_y + 20)
        Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        ax = np.abs(X - g.face_cx)
        inner = g.eye_outer * 1.15
        wr = _sstep((ax - inner) / max(g.face_hw - inner, 1)) * (1 - _sstep((ax - g.face_hw) / (0.25 * g.face_hw)))
        hgt = g.chin_y - g.top_y
        wy = _sstep((Y - g.top_y) / (0.15 * hgt)) * (1 - _sstep((Y - (g.chin_y - 0.05 * hgt)) / (0.12 * hgt)))
        add((x0, x1, y0, y1), (X - g.face_cx) * (1 / face["face_width"] - 1) * wr * wy, 0)
    return (dsx, dsy) if used else None


def _poly_mask(P, idx, grow=0):
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [P[idx].astype(np.int32)], 255)
    if grow:
        m = cv2.dilate(m, np.ones((grow * 2 + 1, grow * 2 + 1), np.uint8))
    return m


def skin_mask(img, P):
    oval = cv2.erode(_poly_mask(P, L.OVAL), np.ones((9, 9), np.uint8))
    ycc = cv2.cvtColor(img, cv2.COLOR_RGB2YCrCb)
    skin = ((ycc[..., 1] >= 133) & (ycc[..., 1] <= 180) & (ycc[..., 2] >= 77) & (ycc[..., 2] <= 135)).astype(np.uint8) * 255
    excl = np.zeros((H, W), np.uint8)
    for idx in (L.EYE_L["upper"] + L.EYE_L["lower"], L.EYE_R["upper"] + L.EYE_R["lower"], L.MOUTH_OUTER, L.BROW_L, L.BROW_R):
        excl |= _poly_mask(P, idx, grow=7)
    m = cv2.bitwise_and(cv2.bitwise_and(oval, skin), cv2.bitwise_not(excl))
    return cv2.GaussianBlur(m, (0, 0), 2.0).astype(np.float32) / 255.0


# 블레이저 영역 다각형(1080x1920 기준). 이 도구는 #185 기준 사진 한 장에 고정이라 사진에서 눈으로 잡은 값.
# 색 임계만 쓰면 왼쪽 모니터·책상 유리 반사가 같이 바뀌어서 다각형 안쪽으로 제한한다.
JACKET_POLY = [(412, 770), (675, 770), (812, 907), (905, 1282), (880, 1420), (625, 1450), (250, 1465), (205, 1270), (200, 1045), (250, 920)]


def outfit_mask(img, P):
    """블레이저(네이비) 마스크: 다각형 ROI ∩ 파랑·남보라 색 임계 ∩ 턱 아래 + feather. 머리·배경·피부·블라우스는 색으로 제외."""
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
    col = ((hsv[..., 0] >= 95) & (hsv[..., 0] <= 150) & (hsv[..., 1] >= 40) & (hsv[..., 2] <= 150)).astype(np.uint8)
    roi = np.zeros((H, W), np.uint8)
    cv2.fillPoly(roi, [np.array(JACKET_POLY, np.int32)], 1)
    m = (col & roi) * 255
    m[: int(P[152][1]) + 5] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    return cv2.GaussianBlur(m, (0, 0), 1.2).astype(np.float32) / 255.0


def apply_color(img, face, P):
    out = img
    if face["skin_tone"] != 0:
        t = face["skin_tone"]; a = skin_mask(img, P)[..., None]
        f = img.astype(np.float32)
        gray = f.mean(2, keepdims=True)
        tone = gray + (f - gray) * (1 + 0.04 * t)                      # 채도
        tone = tone * np.array([1 + 0.015 * t, 1.0, 1 - 0.02 * t], np.float32)  # 따뜻/차갑
        out = np.clip(f * (1 - a) + tone * a, 0, 255).astype(np.uint8)
    if face["outfit_color_hue"] != 0:
        a = outfit_mask(img, P)
        hsv = cv2.cvtColor(out, cv2.COLOR_RGB2HSV)
        h2 = hsv.copy(); h2[..., 0] = ((hsv[..., 0].astype(np.int32) + int(round(face["outfit_color_hue"] / 2))) % 180).astype(np.uint8)
        rot = cv2.cvtColor(h2, cv2.COLOR_HSV2RGB).astype(np.float32)
        out = np.clip(out.astype(np.float32) * (1 - a[..., None]) + rot * a[..., None], 0, 255).astype(np.uint8)
    return out


def apply_face(face: dict, base=None, P=None):
    """반환: (워프된 RGB 이미지, 워프 후 랜드마크 근사 P2, 변위장 또는 None)."""
    base = L.load_base_rgb() if base is None else base
    P = L.load() if P is None else P
    img = apply_color(base, face, P)
    ds = displacement(face, P)
    if ds is None:
        return img.copy(), P.copy(), None
    dsx, dsy = ds
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    rem = cv2.remap(img, X + dsx, Y + dsy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    ch = (np.abs(dsx) + np.abs(dsy)) > 1e-6
    out = img.copy(); out[ch] = rem[ch]
    ix = np.clip(np.round(P[:, 0]).astype(int), 0, W - 1); iy = np.clip(np.round(P[:, 1]).astype(int), 0, H - 1)
    P2 = P - np.stack([dsx[iy, ix], dsy[iy, ix]], 1)   # 1차 근사: 새 위치 ≈ p - ds(p)
    return out, P2, ds
