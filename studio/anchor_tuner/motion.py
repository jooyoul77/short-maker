"""깜빡임·눈동자·눈꺼풀 속도·시선·고개 → 프레임 변형. 움직임이 없으면 입력과 픽셀 동일."""
from __future__ import annotations

import math

import cv2
import numpy as np

from . import landmarks as L
from .schema import EYELID_SPEEDS

GAZE_VEC = {"front": (0.0, 0.0), "graph": (-0.7, -0.7), "script": (0.7, 0.7)}  # graph=#249 DIR left-up, script=오른쪽 아래(원고 쪽)
GAZE_RAMP = 0.35
NOD_DUR = 0.5
HOLD = 0.04


def smooth(p):
    p = min(max(p, 0.0), 1.0)
    return p * p * (3 - 2 * p)


def eyelid_c(t, blink_times, close_d):
    """0=뜸 1=감음. 닫힘 close_d초, 유지 0.04초, 열림 close_d*1.5초."""
    open_d, c = close_d * 1.5, 0.0
    for tb in blink_times:
        u = t - tb
        if u < 0:
            continue
        if u < close_d: v = smooth(u / close_d)
        elif u < close_d + HOLD: v = 1.0
        elif u < close_d + HOLD + open_d: v = 1 - smooth((u - close_d - HOLD) / open_d)
        else: continue
        c = max(c, v)
    return c


def shift_events(events, offsets):
    """manual_offsets 를 종류별로 적용한 새 목록."""
    key = {"gaze": "gaze_s", "pupil": "gaze_s", "gesture": "gaze_s", "blink": "blink_s", "nod": "nod_s"}
    return sorted(({**e, "t": round(e["t"] + float(offsets.get(key.get(e["kind"], ""), 0.0)), 3)} for e in events), key=lambda e: e["t"])


def gaze_vec(t, events):
    cur, prev, t0 = (0.0, 0.0), (0.0, 0.0), -1e9
    for e in events:
        if e["kind"] == "gaze" and e["t"] <= t:
            prev = cur
            cur = GAZE_VEC.get(e["value"], (0.0, 0.0)); t0 = e["t"]
            # 진행 중이던 램프는 단순화: 이전 목표에서 새 목표로 선형
    k = smooth((t - t0) / GAZE_RAMP)
    return (prev[0] + (cur[0] - prev[0]) * k, prev[1] + (cur[1] - prev[1]) * k)


def state(t, motion, events):
    """시각 t 의 변형 상태: eyelid c, 이동 dx/dy(px), 회전 deg, 홍채 이동 px."""
    blinks = [e["t"] for e in events if e["kind"] == "blink"] if motion["blink_interval_s"] is not None else []
    c = eyelid_c(t, blinks, EYELID_SPEEDS[motion["eyelid_speed"]])
    ns, ts = motion["nod_strength"], motion["tilt_strength"]
    dy = rot = 0.0
    for e in events:
        if e["kind"] == "nod":
            u = (t - e["t"]) / NOD_DUR
            if 0 <= u <= 1:
                sn = math.sin(math.pi * u) ** 2
                dy += 6.0 * ns * sn          # 상하 최대 6px
                rot += 0.5 * ns * sn         # 최대 0.5도
    rot += 0.6 * ts * math.sin(2 * math.pi * t / 7.0)   # 느린 기울기(최대 0.6도)
    gx, gy = gaze_vec(t, events)
    kk = min(1.0, ts / 0.15)             # 눈동자 고정일 때 시선은 고개 미세 이동·기울기로만(#249: 크게 하면 SSIM 급락)
    rot += gx * 0.3 * kk
    dx = gx * 1.5 * kk
    dy += gy * 1.0 * kk
    iris = 0.0
    if motion["pupil_motion"]:           # 홍채 ±3px, 첫 시선 이동 1회만
        gz = [e for e in events if e["kind"] == "gaze"]
        first = next((e for e in gz if e["value"] != "front"), None)
        if first is not None:
            ret = next((e for e in gz if e["t"] > first["t"] and e["value"] == "front"), None)
            sgn = 1 if GAZE_VEC[first["value"]][0] > 0 else -1
            iris = 3.0 * sgn * smooth((t - first["t"]) / GAZE_RAMP) * (1 - (smooth((t - ret["t"]) / GAZE_RAMP) if ret else 0.0))
    return {"c": c, "dx": dx, "dy": dy, "rot": rot, "iris": iris}


class Eye:
    """한 눈의 눈꺼풀 합성 준비물(워프 후 이미지·랜드마크 기준)."""

    def __init__(self, img, P, spec):
        up = P[spec["upper"]]; lo = P[spec["lower"]]
        ou, ol = np.argsort(up[:, 0]), np.argsort(lo[:, 0])
        self.x0 = int(math.floor(min(up[:, 0].min(), lo[:, 0].min()))) - 1
        self.x1 = int(math.ceil(max(up[:, 0].max(), lo[:, 0].max()))) + 2
        xs = np.arange(self.x0, self.x1, dtype=np.float32)
        self.top = np.interp(xs, up[ou, 0], up[ou, 1]).astype(np.float32)
        self.bot = np.interp(xs, lo[ol, 0], lo[ol, 1]).astype(np.float32)
        self.y0 = int(self.top.min()) - 7
        self.y1 = int(self.bot.max()) + 5
        # 감은 눈꺼풀 색: 눈 위(윗눈꺼풀 피부)·아래(눈 밑 피부) 중앙값 → 세로 그라디언트. 열마다 따로 뽑으면 이음선·얼룩이 생김
        up_s = np.array([img[int(self.top[i]) - 10:int(self.top[i]) - 6, self.x0 + i] for i in range(len(xs))], np.float32).reshape(-1, 3)
        lo_s = np.array([img[int(self.bot[i]) + 5:int(self.bot[i]) + 9, self.x0 + i] for i in range(len(xs))], np.float32).reshape(-1, 3)
        self.cu, self.cl = np.median(up_s, 0), np.median(lo_s, 0)
        self.tm, self.bm = float(self.top.mean()), float(self.bot.mean())
        lash = np.array([img[int(self.top[i]), self.x0 + i] for i in range(len(xs))], np.float32).mean(0)
        self.dark = np.minimum(lash, np.array([70, 52, 48], np.float32)) * 0.8
        self.iris = P[spec["iris"]]
        self.irs = float(np.mean(np.linalg.norm(P[spec["ring"]] - P[spec["iris"]], axis=1)))
        self.Y = np.arange(self.y0, self.y1, dtype=np.float32)[:, None]
        n = len(xs)
        self.taper = np.clip(np.minimum(np.arange(n), n - 1 - np.arange(n)) / 5.0, 0, 1)[None, :].astype(np.float32)

    def close(self, img, c):
        edge = (self.top + c * (self.bot - self.top) + c * 1.0)[None, :]
        Y = self.Y
        a = np.clip(edge + 0.5 - Y, 0, 1) * np.clip((Y - (self.top[None, :] - 4)) / 2.5, 0, 1) * self.taper
        roi = img[self.y0:self.y1, self.x0:self.x1].astype(np.float32)
        tt = np.clip((Y - self.tm) / max(self.bm - self.tm, 1.0), 0, 1)[..., None]
        fill = self.cu[None, None, :] * (1 - tt) + self.cl[None, None, :] * tt
        roi = roi * (1 - a[..., None]) + fill * a[..., None]
        la = min(1.0, c * 2.0) * 0.8 * np.exp(-(((Y - edge) / 1.25) ** 2)) * self.taper
        roi = roi * (1 - la[..., None]) + self.dark[None, None, :] * la[..., None]
        img[self.y0:self.y1, self.x0:self.x1] = np.clip(roi, 0, 255).astype(np.uint8)

    def shift_iris(self, img, base, dx):
        r = self.irs * 1.25
        x0, x1, y0, y1 = int(self.iris[0] - r) - 2, int(self.iris[0] + r) + 3, int(self.iris[1] - r) - 2, int(self.iris[1] + r) + 3
        roi = base[y0:y1, x0:x1]
        M = np.float32([[1, 0, dx], [0, 1, 0]])
        sh = cv2.warpAffine(roi, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        w = np.clip(1 - (((X - self.iris[0]) / r) ** 2 + ((Y - self.iris[1]) / r) ** 2), 0, 1) ** 1.0
        # 눈 contour 안쪽(눈꺼풀 아래)에서만 이동: 위·아래 경계에서 부드럽게 0
        xi = np.clip((X - self.x0).astype(int), 0, len(self.top) - 1)
        inside = np.clip((Y - self.top[xi]) / 2.0, 0, 1) * np.clip((self.bot[xi] - Y) / 2.0, 0, 1)
        w = (w * inside)[..., None]
        img[y0:y1, x0:x1] = np.clip(roi * (1 - w) + sh * w, 0, 255).astype(np.uint8)


class FrameRenderer:
    def __init__(self, cfg, events, face_img, P2):
        self.m, self.events, self.base = cfg["motion"], events, face_img
        self.eyes = [Eye(face_img, P2, L.EYE_L), Eye(face_img, P2, L.EYE_R)]
        self.center = (float(P2[168][0]), float(P2[168][1]))

    def frame(self, t):
        s = state(t, self.m, self.events)
        img = self.base
        if s["c"] > 0 or s["iris"]:
            img = self.base.copy()
            if s["iris"]:
                for e in self.eyes: e.shift_iris(img, self.base, s["iris"])
            if s["c"] > 0:
                for e in self.eyes: e.close(img, s["c"])
        if abs(s["dx"]) + abs(s["dy"]) + abs(s["rot"]) > 1e-4:
            M = cv2.getRotationMatrix2D(self.center, s["rot"], 1.0)
            M[0, 2] += s["dx"]; M[1, 2] += s["dy"]
            img = cv2.warpAffine(img, M, (L.W, L.H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        return img, s
