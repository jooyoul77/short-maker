"""곡선 리매핑 눈꺼풀(PCHIP + 열별 세로 리매핑).
#256: 위꺼풀 전용 — 아래꺼풀·홍채 무변경 (blink_upper/frame_for_upper, 파일 끝 추가분)
#257: 눈썹 아래 상한 + 눈꼬리 감쇠(새 함수만, #256 경로 불변)
#250/#251 work/ 구현 이식, 2026-12-12 (work/anchor_blink_250/blink.py + loop251.py fixA/fixB).
파라미터는 #251 그대로: LOW_K=0.5, 1px 페더, x0.90 음영, 코너 높이→0, IRIS_SHIFT_PX=0(홍채·동공 이동 없음),
a>0.55 에서 하이라이트 감쇠(fixA), 코너 8px 가로 평활(fixB). 평평한 띠·눈동자 이동 없음."""
from __future__ import annotations

import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, minimum_filter1d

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


# ---- #254: 다중 깜빡임 + 쉼 기반 간격 배치 (blink_a·pick_blink_start 는 #253 역호환으로 그대로) ----
BLINK_LEN = 0.64   # 0.20 닫힘 + 0.16 유지 + 0.28 열림


def multi_a(t, starts, close_d=0.20, hold_d=0.16, open_d=0.28):
    """여러 깜빡임의 눈감김 a — 겹치면 더 감긴 쪽 우선."""
    return max((blink_a(t, t0, close_d, hold_d, open_d) for t0 in starts), default=0.0)


def pick_blink_plan(silences, dur=11.05, lo=0.9, hi=10.3, gap=(3.0, 5.0), default_iv=4.0,
                    avoid=(), sentence_starts=(), blink_len=BLINK_LEN, max_n=3):
    """[(t, reason)] — ① lo~hi 안에 완전히 들어오는 쉼의 가운데 후보 ② 직전과 gap[0] 이상 떨어진 것만 탐욕 선택
    ③ 간격이 gap[1] 을 넘으면 직전+default_iv 에 보충(쉼이 아니어도 됨, 문장 첫 0.1초·avoid 구간 회피, 가장 가까운 빈 곳)
    ④ 마지막 깜빡임은 hi 전에 끝난다. avoid=[(a,b)] 는 깜빡임이 겹치면 안 되는 구간(시선 이동 중간 프레임 보호)."""
    gmin, gmax = gap
    top = hi - blink_len

    def bad(t):
        if t < lo - 1e-9 or t > top + 1e-9:
            return True
        if any(t < b and t + blink_len > a for a, b in avoid):
            return True
        return any(abs(t - s0) < 0.1 for s0 in sentence_starts)

    def supp(last, target):
        best, t = None, last + gmin
        while t <= min(last + gmax, top) + 1e-9:
            if not bad(t) and (best is None or abs(t - target) < abs(best - target)):
                best = t
            t += 0.05
        return best

    picked = []
    cands = [(round((s + e) / 2, 3), f"쉼 {s:.2f}~{e:.2f}초 가운데") for s, e in sorted(silences or []) if s >= lo and e <= hi]
    cands = [c for c in cands if not bad(c[0])]

    def fill(until):
        while picked and len(picked) < max_n and until - picked[-1][0] > gmax:
            t = supp(picked[-1][0], picked[-1][0] + default_iv)
            if t is None:
                return
            picked.append((round(t, 3), "주기 보충(직전+%.1f초, 쉼 아님)" % default_iv))

    for t, why in cands:
        if len(picked) >= max_n:
            break
        fill(t)
        if len(picked) >= max_n:
            break
        if not picked or t - picked[-1][0] >= gmin - 1e-9:
            picked.append((t, why))
    if not picked and not bad(default_iv):
        picked.append((float(default_iv), "쉼 없음 → 기본 위치"))
    fill(dur)
    return picked


def pick_blink_starts(silences, dur=11.05, lo=0.9, hi=10.3, gap=(3.0, 5.0), default_iv=4.0):
    """깜빡임 시작 시각 list[float] (2~3개). 이유는 pick_blink_plan 참고."""
    ss = [e for _, e in (silences or [])]
    return [t for t, _ in pick_blink_plan(silences, dur, lo, hi, gap, default_iv, sentence_starts=ss)]


# ---- #255: 비대칭 깜빡임(닫힘 빠르고 열림 느림) + 쉼 전용 불규칙 배치. blink_a/multi_a/pick_blink_plan 은 역호환으로 그대로 ----
BLINK_LEN3 = 0.36   # 닫힘 0.08(2프레임) + 유지 0.08(3프레임 안팎) + 열림 0.20(5프레임)


def blink_a3(t, t0, close_s=0.08, hold_s=0.08, open_s=0.20, depth=1.0):
    """a = depth x 스무스스텝. 0~close_s 0->depth, hold_s 유지, open_s 동안 depth->0 (닫힘:열림 = 2:5)."""
    u = t - t0
    if u <= 0 or u >= close_s + hold_s + open_s:
        return 0.0
    if u < close_s:
        return depth * _ss(u / close_s)
    if u <= close_s + hold_s:
        return float(depth)
    return depth * (1.0 - _ss((u - close_s - hold_s) / open_s))


def multi_a3(t, starts, close_s=0.08, hold_s=0.08, open_s=0.20, depth=1.0):
    """여러 깜빡임 — 겹치면 깊은 쪽."""
    return max((blink_a3(t, t0, close_s, hold_s, open_s, depth) for t0 in starts), default=0.0)


def pick_blink_plan3(silences, dur=11.05, lo=1.0, hi=10.3, gap=(3.0, 5.0), blink_len=BLINK_LEN3,
                     lead=0.10, margin=0.05, min_diff=0.3, avoid=()):
    """[(t, reason)] — 쉼 안에서만. 쉼 시작+lead 에 시작, 쉼이 짧으면 가운데. 깜빡임 전체가 쉼±margin 안에 들어와야 하고
    쉼이 blink_len+2*margin 미만이면 후보 제외. 쉼이 아닌 곳은 채우지 않는다(횟수가 줄어도 그대로).
    선택: 인접 간격 gap 범위 + 3회 이상이면 인접 간격끼리 min_diff 이상 달라야 함, 가능한 최대 횟수, 같으면 가장 왼쪽 조합."""
    from itertools import combinations
    cands = []
    for s, e in sorted(silences or []):
        if e - s < blink_len + 2 * margin - 1e-9:
            continue
        t = s + lead; why = f"쉼 {s:.3f}~{e:.3f} 시작+{lead:.2f}"
        if t + blink_len > e + margin + 1e-9:
            t = (s + e) / 2 - blink_len / 2; why = f"쉼 {s:.3f}~{e:.3f} 가운데"
        if t < s - margin - 1e-9 or t + blink_len > e + margin + 1e-9:
            continue
        if t < lo - 1e-9 or t + blink_len > hi + 1e-9 or t + blink_len > dur:
            continue
        if any(t < b and t + blink_len > a for a, b in avoid):
            continue
        cands.append((round(t, 3), why))

    def ok(sel):
        ts = [t for t, _ in sel]; g = [b - a for a, b in zip(ts, ts[1:])]
        if any(x < gap[0] - 1e-9 or x > gap[1] + 1e-9 for x in g):
            return False
        return not (len(sel) >= 3 and any(abs(x - y) < min_diff - 1e-9 for x, y in zip(g, g[1:])))
    for n in range(len(cands), 0, -1):
        for combo in combinations(cands, n):
            if ok(combo):
                return list(combo)
    return []


def eye_frame_ids(t0, depth=1.0, fps=25):
    """B 의 첫 깜빡임 기준 프레임 번호: open=i0-1, peak=a 최대(첫 프레임), reopen=peak+3."""
    i0 = int(round(t0 * fps)); vals = [blink_a3(i / fps, t0, depth=depth) for i in range(i0, i0 + 12)]
    pk = i0 + int(max(range(len(vals)), key=lambda k: (round(vals[k], 6), -k)))
    return {"i0": i0, "open": max(i0 - 1, 0), "peak": pk, "reopen": pk + 3}


# ---- #256: 위꺼풀 전용 워프. 아래꺼풀·하안검·눈동자는 워프하지 않는다(아래 영역 = 원본 비트 그대로). 기존 blink/frame_for 는 위에서 그대로 ----
def upper_geom(P, k, a, sigx=SIGX):
    """눈 k 의 열별 기하: YU/YL 경계, H0=열린 높이, HS=평활 높이, d=min(a*HS, H0)=위꺼풀 변위(a=1 이면 d=H0 → 경계가 YL 에 닿음)."""
    fu, fl, xa, xb = curves(P, k)
    x0, x1 = int(np.ceil(xa)) - 10, int(np.floor(xb)) + 10
    xs = np.arange(x0, x1 + 1); xc = np.clip(xs, xa, xb)
    YU = fu(xc); YL = fl(xc)
    H0 = np.where((xs >= xa) & (xs <= xb), np.maximum(YL - YU, 0), 0)
    HS = np.maximum(gaussian_filter1d(H0, sigx, mode="constant"), H0)
    return {"xs": xs, "x0": x0, "x1": x1, "YU": YU, "YL": YL, "H0": H0, "HS": HS, "d": np.minimum(a * HS, H0),
            "xa": xa, "xb": xb, "fu": fu, "fl": fl}


def blink_upper(img, P, a, *, span=26, band=12, shade=SHADE, sigx=SIGX, fallback_band=False):
    """위꺼풀(+속눈썹·쌍꺼풀)만 d 만큼 내린다. 소스 구간을 span+d 로 늘려 세로 늘임을 줄임(fallback_band=True 면 상단 band px 는 평행이동).
    out = U*w_u + I*(1-w_u), w_u = clip(yu+d-ys+0.5,0,1): 새 경계 위쪽 1px 페더, 경계 아래는 원본(아래 레이어·w_l 없음)."""
    if a <= 0:
        return img.copy()
    out = img.astype(np.float32).copy(); src = out.copy()
    for k in E:
        G = upper_geom(P, k, a, sigx); xs, YU, YL, HS, d, x0, x1 = G["xs"], G["YU"], G["YL"], G["HS"], G["d"], G["x0"], G["x1"]
        pad = span + (band if fallback_band else 0)
        yy0 = int(YU.min() - pad - d.max() - 4); yy1 = int(np.ceil(YL.max())) + 4
        ys = np.arange(yy0, yy1 + 1, dtype=np.float32)
        mu = np.zeros((len(ys), len(xs)), np.float32); au = mu.copy(); mx = np.tile(xs.astype(np.float32), (len(ys), 1))
        for j in range(len(xs)):
            yu = float(YU[j]); dj = float(d[j])
            if fallback_band:
                Y0 = yu - span - band; g = np.linspace(Y0, yu, 200); t = np.clip((g - Y0) / span, 0, 1)
            else:
                Y0 = yu - (span + dj); g = np.linspace(Y0, yu, 200); t = (g - Y0) / (yu - Y0)
            s_ = t * t * (3 - 2 * t)
            mu[:, j] = np.interp(ys, g + dj * s_, g); mu[ys < Y0, j] = ys[ys < Y0]
            au[:, j] = np.clip((yu + dj) - ys + 0.5, 0, 1)
        U = cv2.remap(src, mx, mu, cv2.INTER_CUBIC); I = src[yy0:yy1 + 1, x0:x1 + 1]
        w_u = au[..., None]
        out[yy0:yy1 + 1, x0:x1 + 1] = U * w_u + I * (1 - w_u)
        if a > 0.5:
            k2 = (a - 0.5) / 0.5
            for j, x in enumerate(xs):
                m = float(YU[j] + d[j])
                f = np.clip(1 - (m - ys) / SH, 0, 1) * (ys <= m + 0.5) * np.clip(float(HS[j]) / 6, 0, 1)   # 위쪽으로만(아래꺼풀 쪽 0)
                out[yy0:yy1 + 1, x] = out[yy0:yy1 + 1, x] * (1 - (1 - shade) * k2 * f)[:, None]
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def fix_a_upper(f, P, a):
    """fix_a 와 같은 하이라이트 감쇠. 단 수정 행을 새 위꺼풀 경계+1 · 아래꺼풀 경계(YL) 이하로 제한 → 아래꺼풀 밴드 불변."""
    if a <= 0.55:
        return f
    w = min((a - 0.55) / 0.45, 1.0); ff = f.astype(np.float32); g8 = _gray(f); g = g8.astype(np.float32)
    mu = minimum_filter1d(g, 5, axis=0, origin=2); md = minimum_filter1d(g, 5, axis=0, origin=-2)
    m = np.zeros(g.shape, np.float32)
    for k in "RL":
        G = upper_geom(P, k, a)
        for x in range(int(np.ceil(G["xa"])), int(G["xb"]) + 1):
            j = x - G["x0"]; yc = _closure_y(g8, G["fu"], G["fl"], x)
            hi = min(yc + 4, int(np.floor(min(G["YL"][j], G["YU"][j] + G["d"][j] + 1))) + 1)
            if hi > yc - 5:
                m[yc - 5:hi, x] = 1
    enc = ((g > CAP) & (mu < CAP) & (md < CAP) & (m > 0)).astype(np.float32)
    enc = np.maximum(enc, cv2.dilate(enc, np.ones((3, 1), np.uint8)) * 0.6) * m
    scale = 1 - w * enc * np.clip(1 - CAP / np.maximum(g, 1), 0, 1)
    return np.clip(ff * scale[..., None] + 0.5, 0, 255).astype(np.uint8)


def fix_b_upper(f, P, a):
    """fix_b(왼쪽 바깥 코너 평활)와 같되 새 위꺼풀 경계 이하(y > YU+d)의 행은 건드리지 않는다."""
    if a < 0.55:
        return f
    g = _gray(f).astype(np.float32); R = f.astype(np.float32); out = R.copy()
    G = upper_geom(P, "L", a); fu, fl, xa, xb = G["fu"], G["fl"], G["xa"], G["xb"]; xi = int(xb)
    xs = np.arange(xi - 16, xi + 2); wmax = min((a - 0.55) / 0.45, 1.0)
    yc = np.array([(int(fu(min(x, xb))) - 12) + int(g[int(fu(min(x, xb))) - 12:int(fl(min(x, xb))) + 8, x].argmin()) for x in xs], float)
    yc = gaussian_filter1d(yc, 1.2, mode="nearest")
    for x, y0 in zip(xs, yc):
        wx = wmax * np.clip((x - (xi - 12)) / 6.0, 0, 1)
        if wx <= 0:
            continue
        j = int(min(x, xb)) - G["x0"]; lim = float(G["YU"][j] + G["d"][j])
        y0 = int(round(y0)); top = R[y0 - 7, x]; bot = R[y0 - 1, x]
        for y in range(y0 - 6, y0 - 1):
            if y <= lim and g[y, x] < 135:
                t = (y - (y0 - 7)) / 6.0
                out[y, x] = R[y, x] * (1 - wx) + (top * (1 - t) + bot * t) * wx
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def frame_for_upper(img, P, a):
    """#256: img(RGB uint8)·P → 위꺼풀만 내려온 프레임(frame_for 와 별개 경로)."""
    if a <= 0:
        return img
    return fix_b_upper(fix_a_upper(blink_upper(img, P, a), P, a), P, a)


# ---- #257: 눈썹 아래 상한 + 눈꼬리 감쇠. 위 #256 함수는 그대로, 아래는 새 함수만 ----
_G256 = upper_geom
BROW_LOW = {"R": [46, 53, 52, 65, 55], "L": [276, 283, 282, 295, 285]}    # 눈썹 아래쪽 5점(mediapipe 478)
BROW_UP = {"R": [70, 63, 105, 66, 107], "L": [300, 293, 334, 296, 336]}   # 눈썹 위쪽 5점(게이트 측정용)


def brow_floor(P, k, xs, margin=2.0):
    """열별 눈썹 아래끝+margin (PCHIP, 눈 x 가 눈썹 구간 밖이면 끝값 유지, 열 좌우 2px 최대값=더 내려온 털 포함)."""
    p = np.asarray(P)[BROW_LOW[k]]; o = np.argsort(p[:, 0]); x = p[o, 0]; y = p[o, 1]
    x, u = np.unique(x, return_index=True); y = y[u]
    yy = PchipInterpolator(x, y, extrapolate=False)(np.clip(np.asarray(xs, float), x[0], x[-1]))
    return maximum_filter1d(yy, 5, mode="nearest") + margin


def upper_geom257(P, k, a, sigx=SIGX, span=26, brow_margin=2.0, taper_out=14.0, taper_in=6.0, tap_floor=0.35):
    """upper_geom + 눈꼬리 감쇠 tap + 눈썹 상한 Y0. 바깥 눈꼬리는 눈별로 R=xa쪽, L=xb쪽(눈 안쪽 코너는 taper_in)."""
    G = dict(_G256(P, k, a, sigx)); xs = G["xs"]; xa, xb = G["xa"], G["xb"]
    do = (xs - xa) if k == "R" else (xb - xs); di = (xb - xs) if k == "R" else (xs - xa)
    tap = np.array([(tap_floor + (1 - tap_floor) * _ss(u / taper_out)) * (0.70 + 0.30 * _ss(v / taper_in)) for u, v in zip(do, di)])
    d = np.minimum(gaussian_filter1d(G["d"] * tap, 1.5, mode="constant"), G["H0"])
    bf = brow_floor(P, k, xs, brow_margin)
    Y0 = np.minimum(np.maximum(G["YU"] - (span + d), bf), G["YU"] - 3.0)
    G.update(d256=G["d"], d=d, tap=tap, browFloor=bf, Y0=Y0)
    return G


def blink_upper257(img, P, a, *, span=26, band=12, shade=SHADE, sigx=SIGX, brow_margin=2.0, taper_out=14.0, taper_in=6.0):
    """blink_upper + ①소스 상단 Y0=max(yu-(span+d), 눈썹아래끝+2) ②d 에 눈꼬리 감쇠 tap ③음영은 새 경계 위쪽만, 눈 열(H0>0) 밖은 0."""
    if a <= 0:
        return img.copy()
    out = img.astype(np.float32).copy(); src = out.copy()
    for k in E:
        G = upper_geom257(P, k, a, sigx, span, brow_margin, taper_out, taper_in)
        xs, YU, YL, H0, d, Y0a, x0, x1 = G["xs"], G["YU"], G["YL"], G["H0"], G["d"], G["Y0"], G["x0"], G["x1"]
        yy0 = int(np.floor(Y0a.min())) - 2; yy1 = int(np.ceil(YL.max())) + 4
        ys = np.arange(yy0, yy1 + 1, dtype=np.float32)
        mu = np.zeros((len(ys), len(xs)), np.float32); au = mu.copy(); mx = np.tile(xs.astype(np.float32), (len(ys), 1))
        for j in range(len(xs)):
            yu = float(YU[j]); dj = float(d[j]); Y0 = float(Y0a[j])
            g = np.linspace(Y0, yu, 200); t = (g - Y0) / (yu - Y0); s_ = t * t * (3 - 2 * t)
            mu[:, j] = np.interp(ys, g + dj * s_, g); mu[ys < Y0, j] = ys[ys < Y0]
            au[:, j] = np.clip((yu + dj) - ys + 0.5, 0, 1); au[ys < Y0, j] = 0   # Y0 위 = 원본 비트 그대로
        U = cv2.remap(src, mx, mu, cv2.INTER_CUBIC); I = src[yy0:yy1 + 1, x0:x1 + 1]
        w_u = au[..., None]
        out[yy0:yy1 + 1, x0:x1 + 1] = U * w_u + I * (1 - w_u)
        if a > 0.5:
            k2 = (a - 0.5) / 0.5
            for j, x in enumerate(xs):
                m = float(YU[j] + d[j])
                f = np.clip(1 - (m - ys) / SH, 0, 1) * (ys <= m + 0.5) * np.clip(float(H0[j]) / 6, 0, 1)
                out[yy0:yy1 + 1, x] = out[yy0:yy1 + 1, x] * (1 - (1 - shade) * k2 * f)[:, None]
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def fix_a_upper257(f, P, a):
    """fix_a_upper 와 같되 257 기하(tap 적용 d)."""
    if a <= 0.55:
        return f
    w = min((a - 0.55) / 0.45, 1.0); ff = f.astype(np.float32); g8 = _gray(f); g = g8.astype(np.float32)
    mu = minimum_filter1d(g, 5, axis=0, origin=2); md = minimum_filter1d(g, 5, axis=0, origin=-2)
    m = np.zeros(g.shape, np.float32)
    for k in "RL":
        G = upper_geom257(P, k, a)
        for x in range(int(np.ceil(G["xa"])), int(G["xb"]) + 1):
            j = x - G["x0"]; yc = _closure_y(g8, G["fu"], G["fl"], x)
            hi = min(yc + 4, int(np.floor(min(G["YL"][j], G["YU"][j] + G["d"][j] + 1))) + 1)
            if hi > yc - 5:
                m[yc - 5:hi, x] = 1
    enc = ((g > CAP) & (mu < CAP) & (md < CAP) & (m > 0)).astype(np.float32)
    enc = np.maximum(enc, cv2.dilate(enc, np.ones((3, 1), np.uint8)) * 0.6) * m
    scale = 1 - w * enc * np.clip(1 - CAP / np.maximum(g, 1), 0, 1)
    return np.clip(ff * scale[..., None] + 0.5, 0, 255).astype(np.uint8)


def fix_b_upper257(f, P, a):
    """fix_b_upper 와 같되 257 기하."""
    if a < 0.55:
        return f
    g = _gray(f).astype(np.float32); R = f.astype(np.float32); out = R.copy()
    G = upper_geom257(P, "L", a); fu, fl, xa, xb = G["fu"], G["fl"], G["xa"], G["xb"]; xi = int(xb)
    xs = np.arange(xi - 16, xi + 2); wmax = min((a - 0.55) / 0.45, 1.0)
    yc = np.array([(int(fu(min(x, xb))) - 12) + int(g[int(fu(min(x, xb))) - 12:int(fl(min(x, xb))) + 8, x].argmin()) for x in xs], float)
    yc = gaussian_filter1d(yc, 1.2, mode="nearest")
    for x, y0 in zip(xs, yc):
        wx = wmax * np.clip((x - (xi - 12)) / 6.0, 0, 1)
        if wx <= 0:
            continue
        j = int(min(x, xb)) - G["x0"]; lim = float(G["YU"][j] + G["d"][j])
        y0 = int(round(y0)); top = R[y0 - 7, x]; bot = R[y0 - 1, x]
        for y in range(y0 - 6, y0 - 1):
            if y <= lim and g[y, x] < 135:
                t = (y - (y0 - 7)) / 6.0
                out[y, x] = R[y, x] * (1 - wx) + (top * (1 - t) + bot * t) * wx
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def frame_for_upper257(img, P, a):
    """#257: 위꺼풀 전용 + 눈썹 아래 상한 + 눈꼬리 감쇠."""
    if a <= 0:
        return img
    return fix_b_upper257(fix_a_upper257(blink_upper257(img, P, a), P, a), P, a)
