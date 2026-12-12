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


# ---- #254: 시선 = 고개(얼굴 마스크 워프) + 홍채 미세 이동. 배경은 움직이지 않는다 ----
GAZE_AMP = {"front": {"dx": 0.0, "dy": 0.0, "rot": 0.0, "iris": 0.0},
            "graph": {"dx": -5.0, "dy": -3.0, "rot": -0.50, "iris": -2.0},
            "script": {"dx": 4.0, "dy": 3.0, "rot": 0.40, "iris": 1.5}}
RAMP2 = 0.45
CLIP_S = 11.05


def gaze_amp(motion=None):
    """GAZE_AMP 기본값 + motion.gaze 덮어쓰기(선택 키)."""
    amp = {k: dict(v) for k, v in GAZE_AMP.items()}
    for k, v in ((motion or {}).get("gaze") or {}).items():
        if k in amp:
            amp[k].update({a: float(b) for a, b in v.items() if a in amp[k]})
    return amp


def gaze_pose(t, windows, amp=None, ramp=RAMP2):
    """gaze_windows=[{start,end,target}] → {dx,dy,rot,iris}. start 부터 ramp 초 스무스스텝 in, end 부터 ramp 초 out(front 복귀)."""
    amp = amp or GAZE_AMP
    out = {"dx": 0.0, "dy": 0.0, "rot": 0.0, "iris": 0.0}
    for w in windows or []:
        a = amp.get(w["target"])
        if not a:
            continue
        k = smooth((t - w["start"]) / ramp) * (1.0 - smooth((t - w["end"]) / ramp))
        if k > 0:
            for key in out:
                out[key] += a[key] * k
    return out


def pose2(t, motion, events, windows):
    """#254 시각 t 의 고개·홍채 상태. 끄덕임·느린 기울기는 기존 state(), 시선은 gaze_pose(옛 gaze 이벤트는 쓰지 않는다)."""
    m = dict(motion); m["blink_interval_s"] = None; m["pupil_motion"] = False
    s = state(min(t, CLIP_S), m, [e for e in events if e["kind"] == "nod"])
    g = gaze_pose(min(t, CLIP_S), windows, gaze_amp(motion))
    return {"dx": s["dx"] + g["dx"], "dy": s["dy"] + g["dy"], "rot": s["rot"] + g["rot"], "iris": g["iris"]}


_MASK: dict = {}


def head_mask(P, dilate=26, feather=24):
    """OVAL+눈썹 볼록 다각형 → dilate px 팽창 → 가우시안 페더(feather px). 1회 계산 캐시. 밖은 정확히 0."""
    key = (round(float(P[168][0]), 1), round(float(P[168][1]), 1), dilate, feather)
    if key not in _MASK:
        hull = cv2.convexHull(P[L.OVAL + L.BROW_L + L.BROW_R].astype(np.float32)).astype(np.int32)
        m = np.zeros((L.H, L.W), np.uint8); cv2.fillConvexPoly(m, hull, 255)
        m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * dilate + 1, 2 * dilate + 1)))
        f = cv2.GaussianBlur(m.astype(np.float32) / 255.0, (0, 0), feather / 2.0)
        f[f < 1e-3] = 0.0
        _MASK[key] = f
    return _MASK[key]


def warp_head(img, base, center, rot, dx, dy, mask):
    """img 를 (center 기준 rot도 회전 + dx,dy 이동)한 레이어(BORDER_REPLICATE)를 mask 페더로 base 위에 합성.
    mask==0 인 픽셀은 base 와 완전히 동일(정수 연산 보존)."""
    if abs(rot) + abs(dx) + abs(dy) < 1e-4:
        return base
    A = cv2.getRotationMatrix2D(center, rot, 1.0); A[0, 2] += dx; A[1, 2] += dy
    warped = cv2.warpAffine(img, A, (L.W, L.H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    ys, xs = np.nonzero(mask.any(axis=1))[0], np.nonzero(mask.any(axis=0))[0]
    y0, y1, x0, x1 = ys[0], ys[-1] + 1, xs[0], xs[-1] + 1
    m = mask[y0:y1, x0:x1, None]
    b = base[y0:y1, x0:x1].astype(np.float32)
    out = base.copy()
    out[y0:y1, x0:x1] = np.clip(np.rint(b + (warped[y0:y1, x0:x1].astype(np.float32) - b) * m), 0, 255).astype(np.uint8)
    return out


def iris_shift(eye, img, base, dx):
    """#255: 홍채를 가로 dx px 통째로 이동. 가중치 d<=1.15*irs 는 1.0(림벌 링 포함), 1.15~1.45*irs 에서 0 으로 페더, ROI=1.6*irs.
    눈 윤곽 밖 0. 홍채가 빠진 자리(초승달)에 어두운 잔재가 남으면 공막 밝기(눈 흰자 중앙값)로 채운다."""
    irs = eye.irs; r = 1.6 * irs
    x0, x1, y0, y1 = int(eye.iris[0] - r) - 2, int(eye.iris[0] + r) + 3, int(eye.iris[1] - r) - 2, int(eye.iris[1] + r) + 3
    roi = base[y0:y1, x0:x1]
    M = np.float32([[1, 0, dx], [0, 1, 0]])
    sh = cv2.warpAffine(roi, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d = np.sqrt((X - eye.iris[0]) ** 2 + (Y - eye.iris[1]) ** 2) / irs
    u = np.clip((d - 1.15) / 0.30, 0, 1); w = 1 - u * u * (3 - 2 * u)
    xi = np.clip((X - eye.x0).astype(int), 0, len(eye.top) - 1)
    ap = np.clip((Y - eye.top[xi]) / 2.0, 0, 1) * np.clip((eye.bot[xi] - Y) / 2.0, 0, 1)
    g = roi.astype(np.float32).mean(axis=2)
    sm = (ap > 0.99) & (d > 1.1) & (g > np.percentile(g[(ap > 0.99) & (d > 1.1)], 50) if ((ap > 0.99) & (d > 1.1)).any() else False)
    if sm.sum() >= 10:
        scl = np.median(roi[sm].reshape(-1, 3), axis=0).astype(np.float32); sg = float(scl.mean())
        m0 = ((d <= 1.05) & (ap > 0.5)).astype(np.uint8)
        m1 = cv2.warpAffine(m0, M, (x1 - x0, y1 - y0), flags=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT)
        vac = cv2.GaussianBlur(((m0 > 0) & (m1 == 0)).astype(np.float32), (0, 0), 0.7)
        dark = (sh.mean(axis=2) < sg - 20).astype(np.float32)
        fw = (vac * dark)[..., None]
        sh = sh * (1 - fw) + scl[None, None, :] * fw
    w = (w * ap)[..., None]
    img[y0:y1, x0:x1] = np.clip(img[y0:y1, x0:x1] * (1 - w) + sh * w + 0.5, 0, 255).astype(np.uint8)
