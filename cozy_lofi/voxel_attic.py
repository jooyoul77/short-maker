"""Cozy Block Lofi 4화 — 2D 복셀 다락방 (게임 미실행, 정지 일러스트 + OpenCV 애니메이션) (Phase 90, 작업 지시서 #94).

  (studio\\.venv\\Scripts\\python.exe 로 실행 — numpy·opencv 필요, 마인크래프트 서버·GPU 불필요)
  python voxel_attic.py preview            # 30초 미리보기(22초 밤 + 8초 일출) → 드라이브 rendered/cozy_ep05_voxel_preview_30s.mp4
  python voxel_attic.py full               # 10시간(36000초, 마지막 5분 일출). 프레임을 ffmpeg 로 직접 스트리밍 (매우 오래 걸림)
  python voxel_attic.py full --fps 12 --hours 10 --out x.mp4
  python voxel_attic.py selftest           # 짧은 5프레임 + 규격 점검

원본: assets/cozy_voxel_attic_v2.png (G:\\내 드라이브\\shorts-queue\\cozy_voxel_attic_v2.png 복사본) → 1920x1080.
애니메이션 4종: ① 랜턴 4개 숨쉬기 글로우 ② 벽난로 불꽃 일렁임·불티·바닥 반사 ③ 주인공 이불·강아지·고양이 호흡(4.5초, ~1.6px)
               ④ 창밖: 눈송이 + 별자리 대각선 이동(10시간 비반복) + 마지막 5분 일출(+ 실내 아침 틴트).
오디오: 수면 로파이 3곡(assets/bgm) 3초 크로스페이드 + 장작 12%. 창밖: 유성(3~8분)·산타 썰매(40~60분).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ASSET = HERE / "assets" / "cozy_voxel_attic_v2.png"
DRIVE_SRC = Path(r"G:\내 드라이브\shorts-queue\cozy_voxel_attic_v2.png")
OUT = HERE / "output"
RENDERED = Path(r"G:\내 드라이브\shorts-queue\rendered")
REPORT_NAME = "cozy_ep05_report.json"
PRESET = "stargaze_piano"
W, H = 1920, 1080
SRC_W, SRC_H = 1672, 941          # 원본 좌표계 — 아래 모든 좌표는 원본 기준, S 배로 확대
SX, SY = W / SRC_W, H / SRC_H
FPS = 30

PREVIEW_SEC, PREVIEW_DAWN_SEC = 30.0, 8.0
FULL_SEC, FULL_DAWN_SEC = 36000.0, 300.0
BREATH_PERIOD = 4.5
BREATH_PX = 1.6


def log(m: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] [voxel] {m}", flush=True)


def sc(pts):
    return np.array([(x * SX, y * SY) for x, y in pts], np.float32)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ssum(t, comps):
    """다중 사인파 (진폭, 주기초, 위상) 합 — 펄린 대용 미세 일렁임."""
    return sum(a * np.sin(2 * np.pi * t / p + ph) for a, p, ph in comps)


# ---------------------------------------------------------------- 타임라인 (순수 함수)
def timeline(t: float, total: float, dawn: float) -> dict:
    night_t = min(t, total - dawn)
    p = float(smooth(0.0, 1.0, (t - (total - dawn)) / dawn)) if t > total - dawn else 0.0
    return {"night_t": night_t, "dawn": p}


def star_offset(night_t: float, total: float, dawn: float) -> tuple[float, float]:
    """별자리 대각선 이동량(px). 본편 = 10시간 동안 (-340,+210) 총 이동, 미리보기 = 눈에 띄게 가속."""
    if total <= 60:
        return (-7.5 * night_t, 4.6 * night_t)
    f = night_t / max(1.0, total - dawn)
    return (-340.0 * f, 210.0 * f)


# ---------------------------------------------------------------- 자산(마스크·판) 준비
class Assets:
    def __init__(self) -> None:
        if not ASSET.exists() and DRIVE_SRC.exists():
            ASSET.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(DRIVE_SRC, ASSET)
        im = cv2.imread(str(ASSET))
        if im is None:
            raise SystemExit(f"원본 이미지 없음: {ASSET}")
        self.src_size = im.shape[1::-1]
        im = cv2.resize(im, (W, H), interpolation=cv2.INTER_LANCZOS4)
        yy, xx = np.mgrid[0:H, 0:W]
        self.yy, self.xx = yy.astype(np.float32), xx.astype(np.float32)

        # --- 창밖 하늘 마스크 (창틀·지붕·나무 실루엣 제외)
        hor = [(360, 355), (420, 362), (460, 385), (500, 398), (560, 398), (640, 396), (700, 402),
               (740, 385), (780, 372), (800, 350), (850, 342), (910, 335)]
        hx = np.interp(np.arange(W) / SX, [p[0] for p in hor], [p[1] for p in hor]) * SY
        region = (xx > 368 * SX) & (xx < 908 * SX) & (yy < hx[None, :])
        f = im.astype(np.float32)
        blue = cv2.GaussianBlur(f[..., 0] - f[..., 2], (0, 0), 2)
        sky = (region & (blue > 14)).astype(np.uint8) * 255
        sky = cv2.morphologyEx(sky, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        self.sky = cv2.GaussianBlur(sky.astype(np.float32) / 255, (0, 0), 3.0)

        # --- 유리 전체(눈송이용): 큰 창 + 천창 (나무·마을 앞에도 내림)
        glass = np.zeros((H, W), np.uint8)
        cv2.fillPoly(glass, [np.round(sc([(368, 124), (906, 191), (906, 572), (368, 572)])).astype(np.int32)], 255)
        cv2.fillPoly(glass, [np.round(sc([(437, 0), (845, 0), (845, 150), (437, 118)])).astype(np.int32)], 255)
        glass = glass.astype(np.float32) / 255
        glass *= np.clip(blue_or_dark(f), 0, 1)  # 갈색 창틀 제외
        self.glass = cv2.GaussianBlur(glass, (0, 0), 1.4)

        # --- 베이스 별 제거 (원본에 그려진 별·별자리선·눈송이 아이콘 → 인페인트, 새 별 레이어가 대신 움직임)
        y0, y1, x0, x1 = 0, int(565 * SY), int(360 * SX), int(912 * SX)
        roi = im[y0:y1, x0:x1]
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        th = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (33, 33)))
        star = ((th > 9) & (self.sky[y0:y1, x0:x1] > 0.3)).astype(np.uint8) * 255
        star = cv2.dilate(star, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
        clean = cv2.inpaint(roi, star, 5, cv2.INPAINT_TELEA)
        # 인페인트 얼룩 완화: 하늘 안쪽만 약한 블러 혼합
        sm = cv2.GaussianBlur(clean, (0, 0), 2.2)
        mk = (star.astype(np.float32) / 255)[..., None]
        clean = (clean * (1 - mk) + (clean * 0.35 + sm * 0.65) * mk).astype(np.uint8)
        im[y0:y1, x0:x1] = clean
        self.plate = im  # 별 없는 실내+창 판 (uint8 BGR)
        self.sky_roi = (y0, y1, x0, x1)

        self._build_stars()
        self._build_lanterns()
        self._build_fire()
        self._build_breath()
        self._build_snow()

    # ---- 별·별자리 캔버스 (프로그래밍 생성, 1920 좌표 기준 큰 캔버스)
    def _build_stars(self) -> None:
        rng = np.random.default_rng(94)
        cw, ch = 1500, 1150
        self.star_origin = (360, -60)  # 캔버스 (0,0) 이 화면 좌표 (360,-60) 에 놓임 (오프셋 0 일 때)
        faint = np.zeros((ch, cw), np.float32)
        bright = np.zeros((ch, cw), np.float32)
        lines = np.zeros((ch, cw), np.float32)
        for _ in range(1500):
            x, y = rng.uniform(0, cw), rng.uniform(0, ch)
            v = rng.uniform(0.25, 0.8) ** 1.5
            cv2.circle(faint, (int(x), int(y)), 0 if rng.random() < 0.75 else 1, float(v), -1, cv2.LINE_AA)
        # 별자리: 가까운 5~7 별 + 연결선
        centers = []
        for _ in range(11):
            cx, cy = rng.uniform(220, cw - 220), rng.uniform(180, ch - 180)
            if all(np.hypot(cx - a, cy - b) > 300 for a, b in centers):
                centers.append((cx, cy))
        for cx, cy in centers:
            n = int(rng.integers(5, 8))
            pts = [(cx, cy)]
            for _ in range(n - 1):
                ax, ay = pts[int(rng.integers(0, len(pts)))]
                ang, d = rng.uniform(0, 2 * np.pi), rng.uniform(55, 120)
                pts.append((ax + d * np.cos(ang), ay + d * np.sin(ang)))
            # 연결선: 최근접 트리
            for i in range(1, len(pts)):
                j = min(range(i), key=lambda k: np.hypot(pts[k][0] - pts[i][0], pts[k][1] - pts[i][1]))
                a = (int(pts[j][0]), int(pts[j][1]))
                b = (int(pts[i][0]), int(pts[i][1]))
                L = float(np.hypot(a[0] - b[0], a[1] - b[1]))
                for s in np.arange(0, L, 9.0):  # 점선
                    u0, u1 = s / L, min(L, s + 5.0) / L
                    p0 = (int(a[0] + (b[0] - a[0]) * u0), int(a[1] + (b[1] - a[1]) * u0))
                    p1 = (int(a[0] + (b[0] - a[0]) * u1), int(a[1] + (b[1] - a[1]) * u1))
                    cv2.line(lines, p0, p1, 0.55, 1, cv2.LINE_AA)
            for k, (px, py) in enumerate(pts):
                r = 3 if k == 0 else int(rng.integers(2, 4))
                cv2.circle(bright, (int(px), int(py)), r, 1.0, -1, cv2.LINE_AA)
                g = np.zeros_like(bright)
                cv2.circle(g, (int(px), int(py)), r, 1.0, -1, cv2.LINE_AA)
                g = cv2.GaussianBlur(g, (0, 0), 6)
                bright += g * 1.5
                # 십자 반짝임
                L2 = 13 if k == 0 else 8
                cv2.line(bright, (int(px) - L2, int(py)), (int(px) + L2, int(py)), 0.7, 1, cv2.LINE_AA)
                cv2.line(bright, (int(px), int(py) - L2), (int(px), int(py) + L2), 0.7, 1, cv2.LINE_AA)
        self.star_faint, self.star_bright, self.star_lines = faint, np.clip(bright, 0, 1.4), lines
        self.star_tint = np.array([255, 236, 214], np.float32)  # BGR 약간 푸른 흰색 (B 높음)

    # ---- 랜턴 4개
    def _build_lanterns(self) -> None:
        # (원본 좌표 중심, 반경 σ, 주기초, 위상) — 침대 앞·왼쪽 벽·책장 위·벽난로 위
        self.lantern_def = [
            ((42, 640), 46, 7.3, 0.0), ((65, 295), 42, 9.1, 1.7),
            ((1245, 245), 44, 11.3, 3.1), ((1608, 375), 40, 8.2, 4.6),
        ]
        self.lantern_masks = []
        for (cx, cy), r, _, _ in self.lantern_def:
            sx_, sy_ = r * SX, r * SY
            x0, x1 = max(0, int(cx * SX - 4 * sx_)), min(W, int(cx * SX + 4 * sx_))
            y0, y1 = max(0, int(cy * SY - 4 * sy_)), min(H, int(cy * SY + 4 * sy_))
            xx = self.xx[y0:y1, x0:x1]; yy = self.yy[y0:y1, x0:x1]
            m = np.exp(-(((xx - cx * SX) / sx_) ** 2 + ((yy - cy * SY) / sy_) ** 2) / 2)
            self.lantern_masks.append(((y0, y1, x0, x1), m.astype(np.float32)[..., None]))

    # ---- 벽난로
    def _build_fire(self) -> None:
        x0, x1, y0, y1 = int(1405 * SX), int(1585 * SX), int(525 * SY), int(752 * SY)
        self.fire_roi = (y0, y1, x0, x1)
        roi = self.plate[y0:y1, x0:x1].astype(np.float32)
        lum = roi[..., 2] * 0.6 + roi[..., 1] * 0.4
        m = smooth(110, 190, lum) * (roi[..., 2] > roi[..., 0] + 40)
        m = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 4)
        self.fire_mask = m
        h, w = m.shape
        gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        self.fire_grid = (gx, gy)
        # 바닥 반사 (벽난로 앞 바닥, 원본 y 745~900)
        self.floor_roi = (int(748 * SY), int(905 * SY), int(1180 * SX), W)
        fy0, fy1, fx0, fx1 = self.floor_roi
        xx = self.xx[fy0:fy1, fx0:fx1]; yy = self.yy[fy0:fy1, fx0:fx1]
        g = np.exp(-(((xx - 1490 * SX) / (230 * SX)) ** 2 + ((yy - 760 * SY) / (75 * SY)) ** 2) / 2)
        self.floor_mask = g.astype(np.float32)[..., None]

    # ---- 호흡 마스크 (이불·주인공 몸통 + 강아지·고양이, 머리·창틀 고정)
    def _build_breath(self) -> None:
        m = np.zeros((H, W), np.uint8)
        blanket = [(302, 618), (345, 590), (380, 580), (428, 660), (436, 800), (422, 826), (306, 822)]
        cv2.fillPoly(m, [np.round(sc(blanket)).astype(np.int32)], 255)
        cv2.ellipse(m, (int(566 * SX), int(612 * SY)), (int(207 * SX), int(50 * SY)), -3, 0, 360, 255, -1)
        # 침대 이불 윗면 일부(체크무늬) 같이 숨쉬기
        cv2.fillPoly(m, [np.round(sc([(420, 650), (770, 628), (860, 700), (872, 770), (430, 800)])).astype(np.int32)], 140)
        mm = cv2.GaussianBlur(m.astype(np.float32) / 255, (0, 0), 9)
        # 위쪽 가장자리(창틀·마을)가 끌려가지 않도록 약간 약화: 아래로 갈수록 0 (침대 몸체)
        self.breath_roi = (int(535 * SY), int(850 * SY), int(280 * SX), int(900 * SX))
        y0, y1, x0, x1 = self.breath_roi
        self.breath_mask = mm[y0:y1, x0:x1]
        gx, gy = np.meshgrid(np.arange(x1 - x0, dtype=np.float32), np.arange(y1 - y0, dtype=np.float32))
        self.breath_grid = (gx, gy)
        # 동물 영역 마스크(눈송이 제외용)
        am = np.zeros((H, W), np.uint8)
        cv2.ellipse(am, (int(566 * SX), int(612 * SY)), (int(215 * SX), int(55 * SY)), -3, 0, 360, 255, -1)
        self.animal_mask = cv2.GaussianBlur(am.astype(np.float32) / 255, (0, 0), 3)
        self.glass *= (1 - self.animal_mask)

    # ---- 눈송이
    def _build_snow(self) -> None:
        rng = np.random.default_rng(7)
        n = 130
        self.snow_box = (int(360 * SX), int(0), int(912 * SX), int(580 * SY))  # x0,y0,x1,y1
        bw, bh = self.snow_box[2] - self.snow_box[0], self.snow_box[3] - self.snow_box[1]
        self.snow = {
            "x": rng.uniform(0, bw, n), "y": rng.uniform(0, bh, n),
            "z": rng.uniform(0.3, 1.0, n),            # 가까울수록 크고 빠르고 밝음
            "ph": rng.uniform(0, 2 * np.pi, n), "per": rng.uniform(5, 11, n),
        }
        self.snow_wh = (bw, bh)


def blue_or_dark(f: np.ndarray) -> np.ndarray:
    """갈색 창틀 제외용: B-R 이 크면 1, 갈색이면 0 (유리 위 스노우 마스크 보조)."""
    b = cv2.GaussianBlur(f[..., 0] - f[..., 2], (0, 0), 1.5)
    return np.clip((b + 4) / 14.0, 0, 1)



# ---------------------------------------------------------------- 창밖 이벤트 (유성·산타 썰매)
METEOR_DUR, SANTA_DUR_PREVIEW, SANTA_DUR_FULL = 1.3, 6.0, 75.0


def sky_events(total: float, dawn: float) -> dict:
    """유성/산타 시작 시각 목록 (결정적). 미리보기: 유성 6초·산타 14초. 본편: 유성 3~8분, 산타 40~60분 간격."""
    if total <= 60:
        return {"meteors": [(6.0, 0)], "santas": [14.0], "santa_dur": SANTA_DUR_PREVIEW}
    rng = np.random.default_rng(95)
    night = total - dawn
    met, t = [], float(rng.uniform(120, 300))
    while t < night - 10:
        met.append((t, int(rng.integers(1 << 30))))
        if rng.random() < 0.3 and t + 9 < night:  # 가끔 1~2개 연달아
            met.append((t + float(rng.uniform(4, 9)), int(rng.integers(1 << 30))))
        t += float(rng.uniform(180, 480))
    san, t = [], float(rng.uniform(900, 1800))
    while t < night - SANTA_DUR_FULL - 5:
        san.append(t)
        t += float(rng.uniform(2400, 3600))
    return {"meteors": met, "santas": san, "santa_dur": SANTA_DUR_FULL}


def draw_sky_events(reg: np.ndarray, sk: np.ndarray, bx0: int, by0: int, nt: float, ev: dict, fade: float) -> None:
    """reg(하늘 ROI, BGR float)에 유성 꼬리·산타 썰매 실루엣을 하늘 마스크 sk 로 더한다."""
    if fade <= 0:
        return
    h, w = reg.shape[:2]
    lay = np.zeros((h, w), np.float32)
    x_lo, x_hi = 380 * SX, 900 * SX
    # 유성
    for st, seed in ev["meteors"]:
        u = (nt - st) / METEOR_DUR
        if not 0 <= u <= 1:
            continue
        r = np.random.default_rng(seed + int(st))
        ang = np.deg2rad(r.uniform(20, 55))
        sgn = 1 if r.random() < 0.5 else -1
        L = r.uniform(170, 230) * SX
        x0 = (r.uniform(480, 800) if sgn > 0 else r.uniform(500, 820)) * SX - sgn * L * 0.5 * np.cos(ang)
        y0 = r.uniform(190, 250) * SY - L * 0.5 * np.sin(ang)
        dx, dy = sgn * np.cos(ang), np.sin(ang)
        hu = u ** 0.8
        hx, hy = x0 + dx * L * hu, y0 + dy * L * hu
        # 원근 페이드아웃: 지평선 쪽(아래)으로 갈수록 작아지고 아득하게 사라진다
        persp = 1.0 - 0.8 * u
        al = float(smooth(0, 0.1, u) * (1.0 - u) ** 1.3)
        tail = L * 0.45 * persp
        for k in range(14):
            a0, a1 = k / 14, (k + 1) / 14
            p0 = (hx - dx * tail * a0 - bx0, hy - dy * tail * a0 - by0)
            p1 = (hx - dx * tail * a1 - bx0, hy - dy * tail * a1 - by0)
            cv2.line(lay, (int(p0[0] * 8), int(p0[1] * 8)), (int(p1[0] * 8), int(p1[1] * 8)),
                     al * (1 - a0) ** 1.6, max(1, int(round((1.6 * (1 - a0) + 0.6) * persp))), cv2.LINE_AA, 3)
        cv2.circle(lay, (int((hx - bx0) * 8), int((hy - by0) * 8)), int(max(0.5, 1.6 * persp) * 8), al, -1, cv2.LINE_AA, 3)
    lay = cv2.GaussianBlur(lay, (0, 0), 1.3)
    # 산타 썰매 (복셀 블록 실루엣, 은은하게)
    sl = np.zeros((h, w), np.float32)
    for st in ev["santas"]:
        u = (nt - st) / ev["santa_dur"]
        if not 0 <= u <= 1:
            continue
        # 원근 페이드아웃: 가로지르며 지평선(아래) 쪽으로 점점 작아지고 흐려진다
        al = float(smooth(0, 0.12, u) * (1.0 - smooth(0.35, 1.0, u))) * 0.55
        persp = 1.0 - 0.75 * smooth(0.0, 1.0, u)
        cx = (x_lo - 40 * SX) + (x_hi - x_lo + 80 * SX) * u
        cy = (205 - 18 * np.sin(u * np.pi * 0.6) + 45 * u * u) * SY + 3 * persp * np.sin(u * 26)
        b = 4.0 * SX * persp  # 복셀 한 칸(멀어질수록 작아짐)
        # (dx칸, dy칸, 가로칸, 세로칸) — 오른쪽으로 진행: 루돌프 2마리 + 줄 + 썰매 + 산타
        blocks = [(-14, 0, 3, 1), (-14, -1, 1, 1), (-13, 1, 1, 1), (-11, 1, 1, 1),   # 루돌프 앞
                  (-9, 0, 3, 1), (-9, -1, 1, 1), (-8, 1, 1, 1), (-6, 1, 1, 1),       # 루돌프 뒤
                  (-5, 0, 3, 0.3), (-2, 0, 6, 1.5), (-2, -1, 1, 1), (4, -1, 1, 1),   # 줄·썰매 몸체·곡선
                  (-1, -2, 2, 2), (-1, -3, 2, 1),                                     # 산타·모자
                  (-3, 2, 9, 0.4)]                                                    # 활주
        for bxk, byk, bw_, bh_ in blocks:
            x1_, y1_ = cx + bxk * b - bx0, cy + byk * b - by0
            cv2.rectangle(sl, (int(x1_), int(y1_)), (int(x1_ + bw_ * b), int(y1_ + bh_ * b)), al, -1)
        cv2.circle(sl, (int(cx - 14 * b - bx0 + 0.5 * b), int(cy - 0.3 * b - by0)), 2, al * 1.3, -1)  # 루돌프 코 포인트
    sl = cv2.GaussianBlur(sl, (0, 0), 0.8)
    warm = np.array([200, 235, 255], np.float32)   # BGR 은은한 따뜻한 흰빛
    santa_c = np.array([150, 190, 255], np.float32)
    reg[:] = np.clip(reg + (lay[..., None] * warm * 150 + sl[..., None] * santa_c * 0.95) * sk * fade, 0, 255)


# ---------------------------------------------------------------- 프레임 렌더
def sunrise_colors(p: float) -> tuple[np.ndarray, np.ndarray]:
    """(위쪽, 지평선쪽) BGR — 밤 남색 → 보라 → 주황 → 여명."""
    keys = [
        (0.00, (62, 38, 20), (88, 52, 28)),
        (0.30, (120, 60, 70), (150, 85, 130)),
        (0.62, (140, 100, 140), (85, 120, 225)),
        (1.00, (185, 140, 130), (80, 150, 240)),
    ]
    ps = [k[0] for k in keys]
    top = np.array([np.interp(p, ps, [k[1][c] for k in keys]) for c in range(3)], np.float32)
    bot = np.array([np.interp(p, ps, [k[2][c] for k in keys]) for c in range(3)], np.float32)
    return top, bot


def render_frame(A: Assets, t: float, total: float, dawn_len: float) -> np.ndarray:
    key = (total, dawn_len)
    if getattr(A, '_ev_key', None) != key:
        A._ev_key, A._ev = key, sky_events(total, dawn_len)
    ev = A._ev
    tl = timeline(t, total, dawn_len)
    p, nt = tl["dawn"], tl["night_t"]
    f = A.plate.astype(np.float32)

    # ③ 호흡 — 마스크 가중 수직 변위 (이불 + 동물)
    y0, y1, x0, x1 = A.breath_roi
    gx, gy = A.breath_grid
    dy = BREATH_PX * (np.sin(2 * np.pi * t / BREATH_PERIOD) + 0.25 * np.sin(4 * np.pi * t / BREATH_PERIOD + 0.6)) / 1.25
    my = (gy - dy * A.breath_mask).astype(np.float32)  # 위로 올라올 때 이미지가 위로 이동
    f[y0:y1, x0:x1] = cv2.remap(np.ascontiguousarray(f[y0:y1, x0:x1]), gx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    # ④ 창밖 — 하늘 판, 별자리 이동, 일출, 눈송이
    sky = A.sky[..., None] if False else None
    by0, by1, bx0, bx1 = A.sky_roi
    sk = A.sky[by0:by1, bx0:bx1][..., None]
    gl = A.glass[by0:by1, bx0:bx1][..., None]
    reg = f[by0:by1, bx0:bx1]
    ox, oy = star_offset(nt, total, dawn_len)
    cx0, cy0 = A.star_origin
    # 화면 ROI(x0..x1,y0..y1) 에 대응하는 캔버스 구간 샘플 (부화소 이동)
    Mtr = np.float32([[1, 0, cx0 + ox - bx0], [0, 1, cy0 + oy - by0]])
    dsize = (bx1 - bx0, by1 - by0)

    def samp(c):
        return cv2.warpAffine(c, Mtr, dsize, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

    star_fade = 1.0 - float(smooth(0.18, 0.72, p))
    tw = 1.0 + 0.10 * np.sin(2 * np.pi * nt / 6.7) + 0.05 * np.sin(2 * np.pi * nt / 2.9 + 1.1)
    if star_fade > 0:
        lay = (samp(A.star_faint) * 0.85 + samp(A.star_bright) * tw + samp(A.star_lines) * 0.8)[..., None]
        reg_add = lay * A.star_tint * 0.95 * star_fade
        reg[:] = np.clip(reg + reg_add * sk, 0, 255)
    draw_sky_events(reg, sk, bx0, by0, nt, ev, star_fade)
    if p > 0:
        top, bot = sunrise_colors(p)
        h = reg.shape[0]
        ty = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        grad = (top[None, None, :] * (1 - ty ** 1.4) + bot[None, None, :] * (ty ** 1.4))
        # 지평선 근처가 더 밝게 (실제 지평선 y≈398*SY)
        hz = 398 * SY
        yy = (np.arange(h, dtype=np.float32) + by0)[:, None, None]
        glowband = np.exp(-((yy - hz) / (130 * SY)) ** 2)
        sun_cx = 640 * SX
        sun_y = (430 - 105 * float(smooth(0, 1, p))) * SY
        xx = (np.arange(reg.shape[1], dtype=np.float32) + bx0)[None, :, None]
        glow = np.exp(-(((xx - sun_cx) / (210 * SX)) ** 2 + ((yy - sun_y) / (150 * SY)) ** 2))
        disc = smooth(0, 1, (19 * SX - np.sqrt(((xx - sun_cx)) ** 2 + ((yy - sun_y) * 1.0) ** 2)) / 6)
        sunrgb = np.array([150, 215, 255], np.float32)  # BGR 따뜻한 노랑
        w = float(smooth(0.0, 0.32, p))
        new = reg * (1 - w * sk) + grad * (w * sk)
        new = new + sk * (glow * (np.array([40, 110, 220], np.float32) * (0.38 * p)) + glowband * grad * 0.04 * p)
        new = new * (1 - disc * sk * min(1.0, p * 3)) + sunrgb * disc * sk * min(1.0, p * 3)
        reg[:] = np.clip(new, 0, 255)

    if p > 0:  # 지평선 아래(구릉·나무·마을)에도 낮게 번지는 여명 빛
        rim = (A.glass[by0:by1, bx0:bx1] * (1 - A.sky[by0:by1, bx0:bx1]))[..., None]
        lowband = np.exp(-(((np.arange(reg.shape[0], dtype=np.float32) + by0)[:, None, None] - 470 * SY) / (110 * SY)) ** 2)
        reg[:] = np.clip(reg + rim * lowband * np.array([50, 110, 200], np.float32) * (0.45 * p), 0, 255)

    # 눈송이 (유리 영역만, 나무·마을 앞에도)
    sx0, sy0, sx1, sy1 = A.snow_box
    bw, bh = A.snow_wh
    S = A.snow
    layer = np.zeros((bh, bw), np.float32)
    z = S["z"]
    xs = (S["x"] + (10 + 16 * z) * nt * 0.7 + 8 * np.sin(2 * np.pi * nt / S["per"] + S["ph"])) % bw
    ys = (S["y"] + (14 + 30 * z) * nt) % bh
    for i in range(len(z)):
        r = 0.9 + 1.7 * z[i]
        cv2.circle(layer, (int(xs[i] * 16) >> 4, int(ys[i] * 16) >> 4), int(round(r)), float(0.35 + 0.55 * z[i]), -1, cv2.LINE_AA)
    layer = cv2.GaussianBlur(layer, (0, 0), 0.9)[..., None]
    sub = f[sy0:sy1, sx0:sx1]
    glm = A.glass[sy0:sy1, sx0:sx1][..., None]
    sub[:] = np.clip(sub + layer * glm * np.array([255, 245, 235], np.float32) * (1.0 - 0.25 * p), 0, 255)

    # ① 랜턴 숨쉬기 (±13%)
    for ((ry0, ry1, rx0, rx1), m), (_, _, per, ph) in zip(A.lantern_masks, A.lantern_def):
        a = 0.13 * np.sin(2 * np.pi * t / per + ph) + 0.03 * np.sin(2 * np.pi * t / (per * 0.37) + ph * 2)
        r = f[ry0:ry1, rx0:rx1]
        r[:] = np.clip(r * (1 + a * m) + m * a * 70 * np.array([0.25, 0.6, 1.0], np.float32), 0, 255)

    # ② 벽난로 불꽃 일렁임 + 불티 + 바닥 반사
    fy0, fy1, fx0, fx1 = A.fire_roi
    gx, gy = A.fire_grid
    fm = A.fire_mask
    wob = ssum(t, [(1.0, 1.3, 0.0), (0.6, 0.77, 1.9), (0.4, 2.3, 4.2)])
    dx = (1.3 * np.sin(gy * 0.11 + t * 4.2) + 0.9 * np.sin(gy * 0.23 - t * 6.1 + 1.0) + 0.5 * wob) * fm
    dyf = (0.8 * np.sin(gx * 0.13 + t * 3.3) + 0.5 * np.sin(gx * 0.31 - t * 5.0)) * fm
    fr = cv2.remap(np.ascontiguousarray(f[fy0:fy1, fx0:fx1]), (gx + dx).astype(np.float32), (gy + dyf).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    flick = 1.0 + 0.07 * ssum(t, [(1.0, 0.9, 0.3), (0.6, 0.41, 2.0), (0.5, 1.7, 5.0)])
    f[fy0:fy1, fx0:fx1] = np.clip(fr * (1 + (flick - 1) * fm[..., None]) , 0, 255)
    # 불티 3개 (위로 상승, 흔들림, 페이드)
    ember = np.zeros((fy1 - fy0, fx1 - fx0), np.float32)
    for k in range(3):
        per = 2.1 + 0.4 * k
        u = ((t + k * 0.7) / per) % 1.0
        seed = int((t + k * 0.7) // per) * 7 + k * 13
        r0 = np.random.default_rng(seed).uniform(-1, 1, 2)
        ex = (1490 + r0[0] * 28) * SX - fx0 + 6 * np.sin(u * 9 + k) * (u + 0.2)
        ey = (700 - 120 * u ** 0.85) * SY - fy0 + r0[1] * 6
        al = float(np.sin(np.pi * min(1, u * 1.05)) ** 0.8)
        cv2.circle(ember, (int(ex * 8) >> 3, int(ey * 8) >> 3), 2 if u < 0.6 else 1, al, -1, cv2.LINE_AA)
    ember = cv2.GaussianBlur(ember, (0, 0), 1.2)[..., None]
    ember_add = np.zeros((fy1 - fy0, fx1 - fx0, 3), np.float32)
    ember_add[:] = ember * np.array([80, 190, 255], np.float32) * 1.4
    f[fy0:fy1, fx0:fx1] = np.clip(f[fy0:fy1, fx0:fx1] + ember_add, 0, 255)
    # 바닥 반사 플리커
    ly0, ly1, lx0, lx1 = A.floor_roi
    fl = 0.075 + 0.04 * ssum(t, [(1.0, 0.9, 0.3), (0.7, 0.53, 1.3), (0.5, 1.9, 4.4)])
    f[ly0:ly1, lx0:lx1] = np.clip(f[ly0:ly1, lx0:lx1] + A.floor_mask * fl * np.array([40, 120, 255], np.float32), 0, 255)

    # 일출 — 실내 창가 아침 햇살 틴트
    if p > 0:
        g = np.exp(-(((A.xx - 640 * SX) / (520 * SX)) ** 2 + ((A.yy - 360 * SY) / (420 * SY)) ** 2) / 2)[..., None]
        warm = np.array([110, 180, 255], np.float32)  # BGR
        f[:] = np.clip(f + g * warm * (0.19 * p) * (f.mean(axis=2, keepdims=True) / 90.0).clip(0.4, 1.4), 0, 255)
        # 창 아래 바닥으로 번지는 햇살
        g2 = np.exp(-(((A.xx - 800 * SX) / (330 * SX)) ** 2 + ((A.yy - 790 * SY) / (110 * SY)) ** 2) / 2)[..., None]
        f[:] = np.clip(f + g2 * warm * (0.10 * p), 0, 255)

    return f.astype(np.uint8)


# ---------------------------------------------------------------- 오디오
BGM_DIR = HERE / "assets" / "bgm"
BGM_FILES = ["cozy_sleep_01.mp3", "cozy_sleep_02.mp3", "cozy_sleep_03.mp3"]
DRIVE_QUEUE = Path(r"G:\내 드라이브\shorts-queue")
XFADE = 3.0
FIRE_VOL = 0.12


def _dur(f: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def make_fire_wav(out: Path, sec: float = 60.0, sr: int = 44100) -> Path:
    """아주 옅은 장작 타는 소리(저역 럼블 + 드문 탁탁 클릭) — 루프 가능하도록 끝을 처음에 섞는다."""
    import wave
    rng = np.random.default_rng(7)
    n = int(sec * sr)
    lo = np.cumsum(rng.normal(0, 1, n)); lo -= np.convolve(lo, np.ones(sr // 2) / (sr // 2), "same")
    lo = cv2.GaussianBlur(lo.astype(np.float32)[None, :], (0, 0), sigmaX=40).ravel()
    lo = lo / (np.abs(lo).max() + 1e-9) * 0.35
    y = lo.copy()
    for _ in range(int(sec * 5)):
        i = int(rng.integers(0, n - 4000))
        m = int(rng.integers(300, 3000))
        env = np.exp(-np.arange(m) / (m / 5.0))
        y[i:i + m] += rng.normal(0, 1, m) * env * float(rng.uniform(0.1, 0.8))
    k = sr  # 1초 크로스페이드로 이음새 제거
    y[:k] = y[:k] * np.linspace(0, 1, k) + y[-k:] * np.linspace(1, 0, k)
    y = y[:-k]
    y = y / (np.abs(y).max() + 1e-9) * 0.9
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((y * 32767).astype(np.int16).tobytes())
    return out


def make_audio(minutes: float, out_wav: Path) -> Path:
    """수면 로파이 3곡 3초 크로스페이드 루프 사이클(이음새까지 크로스페이드) + 장작 소리 12% 믹스.
    반환 파일은 1사이클 — ffmpeg 에서 -stream_loop -1 로 반복."""
    BGM_DIR.mkdir(parents=True, exist_ok=True)
    for n in BGM_FILES:
        if not (BGM_DIR / n).exists() and (DRIVE_QUEUE / n).exists():
            shutil.copy2(DRIVE_QUEUE / n, BGM_DIR / n)
    songs = [BGM_DIR / n for n in BGM_FILES]
    if not all(x.exists() for x in songs):
        raise SystemExit("수면 로파이 mp3 없음: " + str(BGM_DIR))
    durs = [_dur(x) for x in songs]
    chain_in = songs + [songs[0]]
    fc, last = [], "0:a"
    for i in range(1, len(chain_in)):
        fc.append(f"[{last}][{i}:a]acrossfade=d={XFADE}:c1=tri:c2=tri[x{i}]")
        last = f"x{i}"
    t_end = sum(durs) - XFADE * (len(songs) - 1)      # 마지막 1번 곡이 시작되는 시각
    fc.append(f"[{last}]atrim=start={XFADE}:end={t_end + XFADE},asetpts=PTS-STARTPTS,aresample=44100,"
              f"aformat=channel_layouts=stereo[mus]")
    fire = make_fire_wav(OUT / "cozy_ep05_fire.wav")
    k = len(chain_in)
    fc.append(f"[{k}:a]aformat=channel_layouts=stereo,volume={FIRE_VOL}[fire]")
    fc.append("[mus][fire]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[out]")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for x in chain_in:
        cmd += ["-i", str(x)]
    cmd += ["-stream_loop", "-1", "-i", str(fire), "-filter_complex", ";".join(fc), "-map", "[out]", str(out_wav)]
    log("BGM 사이클 합성: " + " → ".join(x.name for x in chain_in) + f" + 장작 {int(FIRE_VOL * 100)}%")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not out_wav.exists():
        raise SystemExit("BGM 합성 실패:\n" + (r.stdout + r.stderr)[-1500:])
    return out_wav


def ffmpeg_cmd(out: Path, audio: Path, fps: int, dur: float, nvenc: bool) -> list[str]:
    enc = (["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21", "-b:v", "0"] if nvenc
           else ["-c:v", "libx264", "-preset", "medium", "-crf", "19"])
    return ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
            "-stream_loop", "-1", "-i", str(audio), "-t", f"{dur:.3f}", *enc, "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-af", f"afade=t=in:d=1.5,afade=t=out:st={max(0, dur - 3):.2f}:d=3",
            "-movflags", "+faststart", "-shortest", str(out)]


def render(out: Path, total: float, dawn_len: float, fps: int, audio: Path, nvenc: bool) -> dict:
    A = Assets()
    n = int(round(total * fps))
    proc = subprocess.Popen(ffmpeg_cmd(out, audio, fps, total, nvenc), stdin=subprocess.PIPE)
    t0 = time.time()
    first = None
    for i in range(n):
        fr = render_frame(A, i / fps, total, dawn_len)
        if first is None:
            first = fr
        proc.stdin.write(fr.tobytes())
        if i % (fps * (5 if total < 120 else 600)) == 0:
            log(f"{i}/{n} 프레임 ({100 * i / n:.1f}%) {time.time() - t0:.0f}s")
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0 and nvenc:
        log("NVENC 실패 → libx264 로 재시도 불가(스트림 소진). 다시 실행하며 --cpu 를 쓰세요.")
    return {"returncode": rc, "frames": n, "elapsed_sec": round(time.time() - t0, 1), "A": A}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["preview", "full", "selftest"])
    ap.add_argument("--fps", type=int, default=None)
    ap.add_argument("--hours", type=float, default=10.0)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--cpu", action="store_true", help="NVENC 대신 libx264")
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)

    if a.mode == "selftest":
        A = Assets()
        for t in (0.0, 10.0, 24.0, 29.9):
            fr = render_frame(A, t, PREVIEW_SEC, PREVIEW_DAWN_SEC)
            assert fr.shape == (H, W, 3) and fr.dtype == np.uint8
        tl = timeline(FULL_SEC - 10, FULL_SEC, FULL_DAWN_SEC)
        assert tl["dawn"] > 0.95 and timeline(100, FULL_SEC, FULL_DAWN_SEC)["dawn"] == 0
        print("selftest OK")
        return

    if a.mode == "preview":
        total, dawn_len, fps = PREVIEW_SEC, PREVIEW_DAWN_SEC, a.fps or FPS
        out = a.out or OUT / "cozy_ep05_voxel_preview_30s.mp4"
        slug = "ep05_voxel_preview_30s"
    else:
        total, dawn_len, fps = a.hours * 3600.0, FULL_DAWN_SEC, a.fps or 15
        out = a.out or OUT / "cozy_ep05_voxel_attic_10h.mp4"
        slug = "ep05_voxel_attic_10h"
    audio = make_audio(0, OUT / "cozy_ep05_bgm_cycle.wav")
    res = render(out, total, dawn_len, fps, audio, not a.cpu)
    A = res.pop("A")
    if res["returncode"] != 0 or not out.exists():
        raise SystemExit(f"렌더 실패 rc={res['returncode']}")
    # 점검 프레임 4장
    thumbs = []
    for label, tt in (("night", 5.0), ("night_late", total - dawn_len - 1), ("dawn_mid", total - dawn_len * 0.5), ("dawn_end", total - 0.3)):
        p_ = OUT / f"cozy_ep05_{a.mode}_{label}.png"
        cv2.imwrite(str(p_), render_frame(A, max(0.0, tt), total, dawn_len))
        thumbs.append(str(p_))
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,r_frame_rate,duration",
                            "-of", "json", str(out)], capture_output=True, text=True)
    report = {
        "episode": slug, "work_order": "#95", "phase": 91, "mode": a.mode,
        "source_image": str(ASSET), "source_size": list(A.src_size), "output_size": [W, H], "fps": fps,
        "duration_sec": total, "dawn_sec": dawn_len, "audio": {"tracks": BGM_FILES, "crossfade_sec": XFADE, "fire_volume": FIRE_VOL}, "game_required": False,
        "animations": {
            "lanterns": [{"center_src": d[0], "period_sec": d[2], "amplitude": "±13%"} for d in A.lantern_def],
            "fireplace": "다중 사인 불꽃 일렁임 + 불티 3 + 바닥 주황 반사 플리커",
            "breathing": {"period_sec": BREATH_PERIOD, "amplitude_px": BREATH_PX, "targets": "이불·강아지·고양이 (머리·창틀 고정)"},
            "window": {"snow_flakes": 130, "star_drift_px_total": ([-340, 210] if total > 60 else [round(-7.5 * (total - dawn_len)), round(4.6 * (total - dawn_len))]),
                       "sunrise": f"마지막 {dawn_len:.0f}초: 보라→주황→여명, 해 상승, 실내 창가 아침 틴트"},
        },
        "sky_events": {k_: v_ for k_, v_ in sky_events(total, dawn_len).items()},
        "render": res, "output": str(out), "check_frames": thumbs,
        "ffprobe": json.loads(probe.stdout or "{}"),
        "made_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    rp = OUT / REPORT_NAME
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not a.no_upload and RENDERED.parent.exists():
        RENDERED.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out, RENDERED / out.name)
        shutil.copy2(rp, RENDERED / REPORT_NAME)
        log(f"드라이브 업로드: {RENDERED / out.name}")
    log(f"완료: {out}")


if __name__ == "__main__":
    main()
