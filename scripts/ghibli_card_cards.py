r"""지브리풍 2D 수채화 알파 카드 절차 생성 (PIL+numpy, 외부 API 없음). 출력: <out>/cards/*.png
사용: studio/.venv\Scripts\python.exe scripts/ghibli_card_cards.py [out_dir]"""
from __future__ import annotations
import math, random, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\shorts_preview\ghibli_card_npr_v1") / "cards"
OUT.mkdir(parents=True, exist_ok=True)
FONT = r"C:\Windows\Fonts\malgunbd.ttf"


def blur(a, r):
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r)), dtype=np.float32) / 255


def noise(h, w, cell, rng):
    gh, gw = max(2, h // cell + 2), max(2, w // cell + 2)
    g = rng.random((gh, gw)).astype(np.float32)
    im = Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
    return np.asarray(im, dtype=np.float32) / 255


def fbm(h, w, base, rng, octs=4):
    t, amp, s = np.zeros((h, w), np.float32), 1.0, 0.0
    for i in range(octs):
        t += amp * noise(h, w, max(2, base >> i), rng); s += amp; amp *= 0.5
    return t / s


def finish(rgb, mask, rng, edge=0.35, rough=0.22):
    """수채화 마감: 거친 가장자리 + 가장자리 안료 고임 + 종이결 + 번짐 얼룩."""
    h, w = mask.shape
    n = fbm(h, w, 24, rng)
    m = np.clip((mask + rough * (n - 0.5)) * 1.0, 0, 1)
    m = np.clip((m - 0.35) / 0.3, 0, 1)
    m = blur(m, 0.8)
    e = np.clip(m - blur(m, 5), 0, 1); e = e / (e.max() + 1e-6)
    wash = 0.9 + 0.2 * fbm(h, w, 40, rng)[..., None]
    grain = 0.97 + 0.06 * rng.random((h, w, 1)).astype(np.float32)
    col = rgb * wash * grain * (1 - edge * e[..., None])
    a = m * (0.93 + 0.07 * n)
    return np.dstack([np.clip(col, 0, 1), np.clip(a, 0, 1)])


def save(arr, name):
    Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8)).save(OUT / name)


def leaf(draw_rgb, draw_m, cx, cy, ang, L, W, col):
    pts = []
    for t in np.linspace(0, 1, 14):
        pts.append((t * L, W * math.sin(math.pi * t) ** 0.8 * (1 - 0.25 * t)))
    pts += [(p[0], -p[1]) for p in reversed(pts)]
    ca, sa = math.cos(ang), math.sin(ang)
    P = [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts]
    draw_rgb.polygon(P, fill=col); draw_m.polygon(P, fill=255)
    mid = (cx + L * 0.9 * ca, cy + L * 0.9 * sa)
    lc = tuple(min(255, int(c * 1.25 + 14)) for c in col)
    draw_rgb.line([(cx, cy), mid], fill=lc, width=max(1, int(W * 0.12)))


GREENS = [(62, 120, 58), (88, 152, 66), (120, 172, 74), (46, 98, 70), (152, 190, 88), (74, 140, 96)]


# 같은 파스텔 햇빛 기준(소녀·나무·덤불 ColorRamp 와 동일 색온도) — Blender 쪽 SUN_RAMP 와 짝
TONE_HI, TONE_MID, TONE_LO = (1.10, 1.08, 0.86), (0.98, 1.00, 0.94), (0.62, 0.72, 0.80)


def tone3(rgb, mask, rng):
    """붓터치 3단 톤: 햇빛쪽(위·오른쪽) 하이라이트 연두 / 미드 초록 / 아래·안쪽 깊은 암부(AO, 청록 쪽).
    밝기+위치+붓결 노이즈로 3단계(constant)로 끊고 경계는 살짝만 번지게 한다."""
    h, w = mask.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    lum = rgb.mean(-1)
    lum = (lum - lum.min()) / (np.ptp(lum) + 1e-6)
    light = 0.45 * lum + 0.30 * (1 - yy / h) + 0.15 * (xx / w) + 0.35 * (fbm(h, w, 36, rng) - 0.5)
    ao = blur(mask, 18); light -= 0.25 * np.clip(ao - 0.55, 0, 1)   # 덩어리 안쪽은 더 어둡게
    step = np.where(light > 0.58, 2, np.where(light > 0.33, 1, 0))
    tint = np.array([TONE_LO, TONE_MID, TONE_HI], np.float32)[step]
    out = rgb * blur_rgb(tint, 1.5)
    return np.clip(out, 0, 1)


def blur_rgb(a, r):
    return np.dstack([blur(a[..., i] / 1.5, r) * 1.5 for i in range(3)])


def punch_holes(mask, rng, dome=False, frac=0.16):
    """잎 덩어리를 꽉 막지 않도록 노이즈 기반 구멍(하늘·햇빛이 비침). 가장자리·줄기는 보존하고
    위쪽/안쪽에 몰아서 뚫는다. frac = 구멍 면적 비율 목표."""
    h, w = mask.shape
    n = fbm(h, w, 70, rng) * 0.7 + fbm(h, w, 22, rng) * 0.3
    inner = np.clip(blur(mask, 14) - 0.5, 0, 1) * 2            # 덩어리 안쪽일수록 1
    yy = np.mgrid[0:h, 0:w][0].astype(np.float32) / h
    bias = 1.0 - 0.5 * yy if dome else 1.0                      # 덤불은 위쪽 위주
    score = n + 0.0 * inner
    thr = np.quantile(score[mask > 0.5], 1 - frac) if (mask > 0.5).any() else 1
    hole = np.clip((score - thr) / 0.04, 0, 1) * np.clip(inner * bias, 0, 1)
    return mask * (1 - blur(hole, 1.2))


def foliage(w, h, branches, seed, density, dome=False):
    rng = np.random.default_rng(seed); rnd = random.Random(seed)
    rgb = Image.new("RGB", (w, h), (0, 0, 0)); m = Image.new("L", (w, h), 0)
    dr, dm = ImageDraw.Draw(rgb), ImageDraw.Draw(m)
    for (x0, y0, x1, y1, bend) in branches:  # 줄기 + 잎
        N = 60
        for i in range(N):
            t = i / (N - 1)
            x = x0 + (x1 - x0) * t + bend * math.sin(t * math.pi)
            y = y0 + (y1 - y0) * t + bend * 0.4 * math.sin(t * math.pi * 1.3)
            r = 7 * (1 - t) + 2
            dr.ellipse([x - r, y - r, x + r, y + r], fill=(84, 66, 48)); dm.ellipse([x - r, y - r, x + r, y + r], fill=255)
            if rnd.random() < density * 0.5 + t * 0.4:
                for k in range(2):
                    ang = math.atan2(y1 - y0, x1 - x0) + rnd.choice([-1, 1]) * rnd.uniform(0.5, 1.4)
                    L = rnd.uniform(60, 120) * (0.7 + 0.5 * (1 - t)); Wd = L * rnd.uniform(0.2, 0.3)
                    base = rnd.choice(GREENS)
                    if y < h * 0.4: base = tuple(min(255, int(c * 1.18)) for c in base)  # 위=햇빛
                    leaf(dr, dm, x, y, ang, L, Wd, base)
    if dome:  # 덤불 돔
        for _ in range(int(density * 900)):
            a = rnd.uniform(math.pi, 2 * math.pi); r = (rnd.random() ** 0.5) * w * 0.46
            x = w / 2 + r * math.cos(a); y = h * 0.96 + r * math.sin(a) * 0.95
            base = rnd.choice(GREENS)
            k = 1.25 - 0.55 * ((y - h * 0.15) / h) + 0.12 * (0.5 - x / w)
            base = tuple(min(255, int(c * k)) for c in base)
            leaf(dr, dm, x, y, rnd.uniform(0, 2 * math.pi), rnd.uniform(45, 95), rnd.uniform(11, 22), base)
    rgbf = np.asarray(rgb, np.float32) / 255
    mf = blur(np.asarray(m, np.float32) / 255, 1.2)
    if dome or len(branches) > 0:
        rgbf = tone3(rgbf, mf, rng)          # 붓터치 3단계 톤(하이라이트/미드/암부 AO)
        mf = punch_holes(mf, rng, dome)      # ⑥ 葉に穴を開ける: 잎 덩어리에 틈
    return finish(rgbf, mf, rng)


def sky(w=1440, h=2560, seed=3):
    rng = np.random.default_rng(seed); rnd = random.Random(seed)
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    top, mid, hor = np.array([.34, .58, .90]), np.array([.62, .82, .96]), np.array([.97, .93, .84])
    t = np.clip(y / 0.62, 0, 1)
    col = np.where(t < .55, top + (mid - top) * (t / .55), mid + (hor - mid) * ((t - .55) / .45)) * np.ones((1, w, 1))
    col = col * (0.96 + 0.08 * fbm(h, w, 200, rng)[..., None])
    # 구름
    cm = Image.new("L", (w, h), 0)
    for cx, cy, sc in [(420, 1010, 0.62), (900, 930, 0.5), (760, 1190, 0.78), (380, 1230, 0.42), (1060, 1130, 0.6), (620, 840, 0.45), (1000, 780, 0.4), (500, 700, 0.35), (880, 650, 0.35)]:
        one = Image.new("L", (w, h), 0); d = ImageDraw.Draw(one)
        for _ in range(24):
            r = rnd.uniform(50, 120) * sc * 0.8
            x = cx + rnd.gauss(0, 130 * sc); yy = cy + rnd.gauss(0, 45 * sc) - r * 0.4 * (1 - abs(rnd.gauss(0, .6)))
            d.ellipse([x - r, yy - r, x + r, yy + r], fill=255)
        d.rectangle([0, cy + 70 * sc, w, h], fill=0)  # 평평한 바닥
        cm = Image.fromarray(np.maximum(np.asarray(cm), np.asarray(one)))
    cmf = np.asarray(cm, np.float32) / 255
    hgt = blur(cmf, 34); gy, gx = np.gradient(hgt)
    sh = np.clip(0.78 + 14 * (gx * -0.6 + gy * -0.8), 0, 1)  # 좌상단 광원
    cc = np.array([.70, .76, .92])[None, None] * (1 - sh[..., None]) + np.array([1, .985, .95])[None, None] * sh[..., None]
    cc = cc * (0.94 + 0.1 * fbm(h, w, 30, rng)[..., None])
    a = np.clip((cmf - .4) / .25, 0, 1); a = blur(a, 3)[..., None] * 0.97
    col = col * (1 - a) + cc * a
    # 먼 산 (지평선 ≈ 62%)
    hy = int(h * 0.62)
    for k, (c, amp, base, sd) in enumerate([((.70, .77, .92), 140, 0.0, 11), ((.58, .72, .82), 80, 0.0, 5)]):
        xs = np.arange(w)
        prof = sum(math.sin(xs * f + p) * a_ for f, p, a_ in [(0.004 + k * .002, sd, 1), (0.011, sd * 2, .45), (0.027, sd * 3, .15)] ) if False else None
        ridge = np.zeros(w)
        for f, p, a_ in [(0.0035 + k * .002, sd, 1), (0.011, sd * 2, .45), (0.027, sd * 3, .15)]:
            ridge += np.sin(xs * f + p) * a_
        ridge = hy - 60 - amp * (0.5 + 0.5 * ridge / 1.6) + k * 40
        yy = np.arange(h)[:, None]
        mk = (yy >= ridge[None, :]).astype(np.float32) * (yy <= hy + 260)
        mkb = blur(mk, 1.5)
        shade = 1 - 0.18 * np.clip((yy - ridge[None, :]) / 150, 0, 1)
        mc = (np.array(c)[None, None] * shade[..., None]) * (0.95 + 0.1 * fbm(h, w, 60, rng)[..., None])
        col = col * (1 - mkb[..., None] * 0.96) + mc * mkb[..., None] * 0.96
    # 지평선 아래는 연한 안개(지형이 가림)
    low = (np.arange(h)[:, None] > hy).astype(np.float32); col = col * (1 - low[..., None]) + np.array([.58, .74, .74]) * low[..., None]
    wash = 0.97 + 0.06 * rng.random((h, w, 1)).astype(np.float32)
    save(np.dstack([col * wash, np.ones((h, w))]), "card_sky.png")
    return hy / h


def sign(text_lines, name, seed, size=(560, 400), board=(176, 132, 84), arrow=None):
    rng = np.random.default_rng(seed); w, h = size
    rgb = Image.new("RGB", (w, h), (0, 0, 0)); m = Image.new("L", (w, h), 0)
    dr, dm = ImageDraw.Draw(rgb), ImageDraw.Draw(m)
    bx = [18, 22, w - 18, h - 22]
    dr.rounded_rectangle(bx, 26, fill=board); dm.rounded_rectangle(bx, 26, fill=255)
    for i in range(7):  # 나뭇결
        yy = 40 + i * (h - 80) / 6 + rng.integers(-6, 6)
        dr.line([(30, yy), (w - 30, yy + rng.integers(-8, 8))], fill=tuple(int(c * .86) for c in board), width=3)
    dr.rounded_rectangle([bx[0] + 14, bx[1] + 14, bx[2] - 14, bx[3] - 14], 18, outline=(250, 240, 214), width=7)
    n = len(text_lines); fs = int(min(86, (h - 110) / n * .8))
    f = ImageFont.truetype(FONT, fs)
    while max(dr.textlength(t, font=f) for t in text_lines) > w - 110 and fs > 20:
        fs -= 3; f = ImageFont.truetype(FONT, fs)
    for i, t in enumerate(text_lines):
        tw = dr.textlength(t, font=f); y = h / 2 - n * fs * .55 + i * fs * 1.15
        dr.text(((w - tw) / 2, y), t, font=f, fill=(252, 244, 222))
    if arrow:
        dr.polygon([(w - 90, h / 2 + 60), (w - 150, h / 2 + 30), (w - 150, h / 2 + 90)] if arrow == "r" else [(90, h / 2 + 60), (150, h / 2 + 30), (150, h / 2 + 90)], fill=(252, 244, 222))
    mm = np.asarray(m, np.float32) / 255
    save(finish(np.asarray(rgb, np.float32) / 255, mm, rng, edge=.3, rough=.1), name)


def person(seed=5):
    rng = np.random.default_rng(seed); w, h = 220, 520
    rgb = Image.new("RGB", (w, h), (70, 74, 120)); m = Image.new("L", (w, h), 0); d = ImageDraw.Draw(m)
    d.ellipse([88, 60, 136, 108], fill=255); d.pieslice([70, 40, 150, 100], 180, 360, fill=255); d.rectangle([62, 76, 160, 84], fill=255)  # 밀짚모자
    d.rounded_rectangle([82, 110, 142, 290], 22, fill=255)                      # 몸
    d.polygon([(84, 270), (140, 270), (160, 380), (66, 380)], fill=255)         # 치마
    d.rounded_rectangle([140, 130, 176, 240], 12, fill=255)                      # 배낭
    d.rectangle([92, 380, 108, 480], fill=255); d.rectangle([118, 376, 134, 476], fill=255)
    d.line([(82, 140), (60, 250)], fill=255, width=14)
    mm = blur(np.asarray(m, np.float32) / 255, 1.5)
    save(finish(np.asarray(rgb, np.float32) / 255, mm, rng, edge=.2, rough=.12), "card_person.png")


def ground(w=2304, h=3456, seed=11):
    """위에서 본 풀밭+흙길+철길 한 장 (월드 30x45m, y=-15..30). 붓질 스트로크 포함."""
    rng = np.random.default_rng(seed); rnd = random.Random(seed)
    W, L = 30.0, 45.0
    def px(x, y): return ((x / W + .5) * w, (1 - (y + 15) / L) * h)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    X = (xx / w - .5) * W; Y = (1 - yy / h) * L - 15
    n1, n2, n3 = fbm(h, w, 120, rng), fbm(h, w, 40, rng), fbm(h, w, 14, rng)
    g1, g2, g3 = np.array([.45, .70, .30]), np.array([.62, .82, .38]), np.array([.30, .58, .36])
    t = np.clip(n1 * 1.4 - .2, 0, 1)[..., None]
    grass = g3 + (g1 - g3) * np.clip(t * 2, 0, 1) + (g2 - g1) * np.clip(t * 2 - 1, 0, 1)
    grass = grass * (0.92 + 0.16 * n2[..., None])
    # 길 중심선
    def rx(y): return 0.9 * np.clip((y - 8) / 20, 0, None) ** 2
    cx = rx(Y); half = np.clip(2.5 - 0.05 * (Y + 15), 0.85, 2.3) + 0.25 * (n2 - .5)
    d = np.abs(X - cx) / half
    road = np.clip((1.0 - d) * 6, 0, 1)
    dirt = np.array([.80, .66, .46]) * (0.92 + 0.14 * n2[..., None]); dirt = dirt + np.array([.05, .02, -.03]) * (n3[..., None] - .5) * 3
    rut = np.exp(-((np.abs(X - cx) - half * .42) / (half * .13)) ** 2)[..., None] * 0.14
    dirt = dirt * (1 - rut)
    edge_grass = np.clip((1.25 - d) * 3, 0, 1) * (1 - road)  # 길 가장자리 풀 번짐 → 짙은 녹색
    col = grass * (1 - road[..., None]) + dirt * road[..., None]
    # 철길 (y≈8 가로)
    ry = np.abs(Y - 8.0)
    bal = np.clip((1.1 - ry) * 5, 0, 1)[..., None]
    gravel = np.array([.62, .60, .62]) * (0.88 + .2 * n3[..., None])
    col = col * (1 - bal * .92) + gravel * bal * .92
    # 길이 철길 위로 이어지게(판자 건널목)
    plank = np.clip((half - np.abs(X - cx)) * 6, 0, 1) * np.clip((0.9 - ry) * 6, 0, 1)
    col = col * (1 - plank[..., None] * .8) + np.array([.55, .42, .30]) * plank[..., None] * .8
    # 붓질: 짧은 스트로크
    im = Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8)); d = ImageDraw.Draw(im, "RGBA")
    for _ in range(20000):
        x = rnd.uniform(0, w); y = rnd.uniform(0, h); X0 = (x / w - .5) * W; Y0 = (1 - y / h) * L - 15
        onroad = abs(X0 - rx(Y0)) < 1.7 and abs(Y0 - 8) > 1.2
        c = rnd.choice([(150, 205, 90), (96, 160, 80), (190, 220, 110), (70, 130, 80)] if not onroad else [(210, 180, 130), (170, 140, 100), (230, 205, 160)])
        sc = max(0.25, 1 - (Y0 + 15) / 60)
        L_ = rnd.uniform(20, 60) * (0.6 + sc); a = rnd.uniform(-1.9, -1.2)
        d.line([(x, y), (x + L_ * math.cos(a), y + L_ * math.sin(a))], fill=c + (rnd.randint(40, 90),), width=rnd.randint(2, 5))
    for _ in range(600):  # 들꽃
        x = rnd.uniform(0, w); y = rnd.uniform(0, h); X0 = (x / w - .5) * W; Y0 = (1 - y / h) * L - 15
        if abs(X0 - rx(Y0)) < 2.4 or abs(Y0 - 8) < 1.3: continue
        c = rnd.choice([(255, 244, 200), (255, 190, 200), (255, 226, 120)]); r = rnd.uniform(3, 6)
        d.ellipse([x - r, y - r, x + r, y + r], fill=c + (230,))
    arr = np.asarray(im, np.float32) / 255
    arr = arr * (0.97 + 0.06 * rng.random((h, w, 1)).astype(np.float32))
    save(np.dstack([arr, np.ones((h, w))]), "card_ground.png")


if __name__ == "__main__":
    hz = sky(); print("sky horizon frac", hz)
    save(foliage(1100, 900, [(-40, 40, 900, 560, 90), (200, 20, 1000, 330, -60)], 21, .7), "card_branch_a.png")
    save(foliage(1000, 1000, [(1040, 60, 120, 640, -120), (1000, 300, 340, 840, 60), (960, -20, 560, 420, 40)], 22, .8), "card_branch_b.png")
    bush = foliage(1100, 640, [], 23, 1.0, dome=True)
    fade = np.clip((640 - np.arange(640)) / 90.0, 0, 1)[:, None]; bush[..., 3] *= fade
    save(bush, "card_bush.png")
    sign(["건널목", "멈춰서 둘러보기"], "card_sign_cross.png", 31)
    sign(["참새 방앗간", "700m"], "card_sign_mill.png", 32, board=(150, 150, 96), arrow="r")
    sign(["달리지 마세요"], "card_sign_slow.png", 33, size=(520, 260), board=(190, 120, 90))
    person(); ground(); print("cards ok", sorted(p.name for p in OUT.iterdir()))
