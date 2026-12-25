"""#8062074368 일본 국방비 v4b 본 렌더(미리보기까지, 업로드·발행 없음).
음성: vox/gate_*.wav(확정 70.4s) · 영상: clips/*.src(DVIDS PD) · 엔화 다발: v4_assets/y3.jpg(CC BY 2.0 폴백) · BGM: 코드 합성(CC0 헌정)
단계: bgm | video | mux  (python build.py all)"""
import json, math, re, subprocess, sys, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

R = Path("D:/shorts-maker"); WD = R / "work/jp_defense_v4c"; VW = WD / "vox"; CL = WD / "clips"
SD = R / "docs/reports/sian_20261225_jp_defense/v4_assets"
NAME = "econ_jp_defense_20261225_v4c"
W, H, FPS, GAP = 1080, 1920, 30, 0.3
RY, RH = 290, 1080  # 비주얼 영역
NAVY, RED, YEL, WH, SUB, GRN = (6, 16, 29), (230, 57, 70), (255, 213, 74), (255, 255, 255), (155, 172, 194), (80, 200, 140)
_F = {}
def ft(sz, bold=True):
    k = (sz, bold)
    if k not in _F: _F[k] = ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf", sz)
    return _F[k]
def ease(x): x = min(1, max(0, x)); return x * x * x * (x * (6 * x - 15) + 10)
def lerp(a, b, x): return a + (b - a) * x
def ff(*a, cwd=None):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-y", *map(str, a)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    if r.returncode: sys.exit(r.stderr[-1500:])
    return r.stderr

WAVS = [VW / f"gate_{i}.wav" for i in range(6)]
def wdur(p):
    with wave.open(str(p)) as f: return f.getnframes() / f.getframerate()
SEGD = [wdur(w) + GAP for w in WAVS]
SEG0 = [sum(SEGD[:i]) for i in range(6)]
TOTAL = sum(SEGD)

# ───────── BGM: 코드 합성(자체 생성물 = CC0 헌정). 긴박한 A단조 펄스, 마지막에 가까울수록 상승
def bgm(path):
    sr = 48000; n = int(sr * (TOTAL + 1)); t = np.arange(n) / sr; rng = np.random.default_rng(7)
    beat = 60 / 118; out = np.zeros(n)
    def env(ts, atk, dec):
        e = np.zeros(n); i0 = int(ts * sr); L = int((atk + dec) * sr); x = np.arange(min(L, n - i0)) / sr
        if len(x): e[i0:i0 + len(x)] = np.where(x < atk, x / atk, np.exp(-(x - atk) / dec * 4))
        return e
    # 드론(서브 + 살짝 어긋난 톱니)
    f0 = 55.0
    for dt, g in ((0, .5), (.6, .18), (-.6, .18)):
        ph = 2 * np.pi * np.cumsum(np.full(n, f0 + dt) / sr); out += g * np.sign(np.sin(ph)) * 0 + g * (2 * ((f0 + dt) * t % 1) - 1) * 0.35
    out += .55 * np.sin(2 * np.pi * f0 * t)
    # 8분음표 베이스 펄스 A-A-C-A / A-A-E-G (포락선 짧게)
    notes = [55, 55, 65.4, 55, 55, 55, 82.4, 98]
    k = 0; ts = 0.0
    while ts < TOTAL:
        fr = notes[k % 8]; e = env(ts, .004, beat / 2 * .9)
        ph = 2 * np.pi * fr * t; out += .5 * e * (np.sin(ph) + .4 * np.sin(2 * ph) + .2 * np.sin(3 * ph)); ts += beat / 2; k += 1
    # 킥(1·3박) + 틱(16분 하이햇 노이즈)
    ts = 0.0; k = 0
    while ts < TOTAL:
        if k % 2 == 0:
            e = env(ts, .002, .16); fr = 50 + 90 * np.exp(-(t - ts).clip(0) * 25); out += .7 * e * np.sin(2 * np.pi * np.cumsum(fr) / sr)
        ts += beat; k += 1
    ts = 0.0
    hh = np.diff(rng.normal(size=n + 1))  # 고역 노이즈
    while ts < TOTAL:
        out += .12 * env(ts, .001, .035) * hh; ts += beat / 4
    # 긴장 패드: A3·C4·E4 톱니 + 느린 트레몰로, 점점 커짐
    pad = np.zeros(n)
    for fr in (110, 130.8, 164.8):
        for dt in (-.7, .7):
            pad += (2 * (((fr + dt) * t) % 1) - 1) * 0.12
    k_lp = int(sr / 900); pad = np.convolve(pad, np.ones(k_lp) / k_lp, mode="same")
    pad *= (.5 + .5 * np.sin(2 * np.pi * t / (beat * 8))) * (.35 + .65 * t / t[-1])
    out += pad * 1.2
    # 라이저(구간 전환부 노이즈 스윕)
    for s0 in SEG0[1:]:
        a = max(0, s0 - 1.5); i0, i1 = int(a * sr), int(s0 * sr); x = np.linspace(0, 1, i1 - i0)
        out[i0:i1] += .10 * x ** 2 * hh[i0:i1]
    out *= np.minimum(1, t / 1.0) * np.minimum(1, np.clip((TOTAL + .3 - t) / 3.0, 0, 1))
    out = out[: int(sr * TOTAL)]; out /= np.abs(out).max() * 1.05
    st = np.stack([out, np.roll(out, 90)], 1)  # 약한 스테레오 폭
    w = wave.open(str(path), "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((st * 32767).astype("<i2").tobytes()); w.close()

# ───────── 비주얼 공통
def gradient():
    a = np.zeros((H, W, 3), "float32")
    top, bot = np.array([10, 24, 44], "float32"), np.array([4, 9, 18], "float32")
    for c in range(3): a[:, :, c] = np.linspace(top[c], bot[c], H)[:, None]
    return Image.fromarray(a.astype("uint8"))
BG = gradient()
def tw(d, txt, f): return d.textlength(txt, font=f)
def ctext(d, cx, y, txt, f, fill, stroke=0, sf=(0, 0, 0)):
    d.text((cx - tw(d, txt, f) / 2, y), txt, font=f, fill=fill, stroke_width=stroke, stroke_fill=sf)
def fit(d, txt, maxw, sz, bold=True):
    while sz > 24 and tw(d, txt, ft(sz, bold)) > maxw: sz -= 4
    return ft(sz, bold)
def rrect(d, xy, r, fill=None, outline=None, width=3): d.rounded_rectangle(xy, radius=r, fill=fill, outline=outline, width=width)

_IMG = {}
def photo(name):
    if name not in _IMG:
        _IMG[name] = Image.open(SD / f"{name}.jpg").convert("RGB")
    return _IMG[name]
def cover(im, w, h, zoom=1.0, cx=.5, cy=.5):
    s = max(w / im.width, h / im.height) * zoom; cw, ch = w / s, h / s; x = (im.width - cw) * cx; y = (im.height - ch) * cy
    return im.resize((w, h), Image.BICUBIC, box=(x, y, x + cw, y + ch))
def darken(im, k):
    return ImageEnhance.Brightness(im).enhance(k)

PANELS = {"himars_t": (14, 590), "himars_m": (612, 698), "himars_b": (1322, 592)}  # 3단 몽타주 원본에서 한 컷만 잘라 쓴다
class VideoPipe:
    """src 구간을 1080x1080 raw 프레임으로 읽는다(무떨림 정수 속도 패닝)."""
    def __init__(self, name, ss, dur, py=.5, pan=2, blur=0):
        src = CL / f"{name.split('_')[0]}.src"; pre = ""
        w, h = [int(x) for x in subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(src)], text=True).strip().split(",")]
        if name in PANELS: py_, ph_ = PANELS[name]; pre = f"crop=1080:{ph_}:0:{py_},"; w, h = 1080, ph_
        if w >= h: sh, sw = 1190, int(1190 * w / h) // 2 * 2; x0 = max(0, (sw - 1080 - pan * dur * FPS) // 2); y0 = 10
        else: sw, sh = 1188, int(1188 * h / w) // 2 * 2; x0 = 0; y0 = int((sh - 1080) * py)
        pan = pan if (sw - 1080) >= pan * dur * FPS + 2 else 0
        vf = pre + f"scale={sw}:{sh},crop=1080:1080:x={x0}+{pan}*n:y={y0},fps={FPS}"
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{ss}", "-t", f"{dur + .2:.3f}", "-i", str(src), "-vf", vf, "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        self.last = Image.new("RGB", (1080, 1080)); self.blur = blur
    def frame(self):
        b = self.p.stdout.read(1080 * 1080 * 3)
        if len(b) == 1080 * 1080 * 3: self.last = Image.frombytes("RGB", (1080, 1080), b)
        return self.last.filter(ImageFilter.GaussianBlur(self.blur)) if self.blur else self.last
    def close(self):
        try: self.p.stdout.close(); self.p.kill()
        except Exception: pass

def vig(im, k=.55):
    a = np.asarray(im, "float32"); yy, xx = np.mgrid[0:im.height, 0:im.width]
    r = np.sqrt(((xx - im.width / 2) / (im.width / 2)) ** 2 + ((yy - im.height / 2) / (im.height / 2)) ** 2)
    m = 1 - k * np.clip(r - .55, 0, 1) ** 1.5; return Image.fromarray((a * m[..., None]).clip(0, 255).astype("uint8"))

# ───────── 컷 전용 오버레이 그리기 (모두 region 1080x1080 좌표)
def pop(t, t0, d=.35): return ease((t - t0) / d)
def tag(d, x, y, txt, col=YEL, fg=NAVY, sz=36):
    f = ft(sz); w = tw(d, txt, f) + 36; rrect(d, [x, y, x + w, y + sz + 24], 14, fill=col); d.text((x + 18, y + 8), txt, font=f, fill=fg); return w

def ov_hook(d, t, dur):
    a = pop(t, .15); ctext(d, 540, 600 - 30 * (1 - a), "일본, 앞으로 5년", ft(76), WH, 6)
    b = pop(t, .9, .6); ctext(d, 540, 700 + 60 * (1 - b), "국방비 얼마?", fit(d, "국방비 얼마?", 960, 170), YEL, 8)

def ov_yen(d, t, dur):
    v = 66.3 * ease(t / 1.4); ctext(d, 540, 60, f"{v:.1f}조 엔", ft(190), YEL, 9)
    ctext(d, 540, 840, "66조 3천억 엔", ft(80), WH, 6) if t > 1.4 else None
    ctext(d, 540, 960, "엔화 1만 엔권 다발", ft(44, False), SUB, 3)

def lin(x): return min(1.0, max(0.0, x))
def ov_bar43(d, t, dur):
    h = 620 * 43 / 66.3 * lin(t / 2.6); x0 = 340
    rrect(d, [x0, 940 - h, x0 + 400, 940], 18, fill=(70, 120, 190)); v = 43 * lin(t / 2.6)
    ctext(d, 540, 940 - h - 100, f"{v:.0f}조 엔", ft(90), WH, 6); ctext(d, 540, 960, "4년 전 계획", ft(52), SUB, 4)

def ov_bars(d, t, dur):
    base = 980; sc = 700 / 66.3
    ha = 43 * sc * lin(t / 2.4); hb = 66.3 * sc * lin(t / 3.0)
    rrect(d, [160, base - ha, 460, base], 16, fill=(70, 120, 190)); rrect(d, [620, base - hb, 920, base], 16, fill=RED)
    ctext(d, 310, base - ha - 90, f"{43 * lin(t / 2.4):.0f}조", ft(80), WH, 6); ctext(d, 770, base - hb - 90, f"{66.3 * lin(t / 3.0):.1f}조", ft(80), YEL, 6)
    ctext(d, 310, base + 14, "4년 전 계획", ft(44), SUB, 3); ctext(d, 770, base + 14, "이번 계획", ft(44), WH, 3)
    if t > 2.4:
        k = pop(t, 2.4, .9); y1, y2 = base - 43 * sc, base - 66.3 * sc
        for xx in range(460, 620, 22): d.line([(xx, y1), (xx + 11, y1)], fill=SUB, width=3)
        d.line([(540, y1), (540, lerp(y1, y2 + 6, k))], fill=YEL, width=7); d.polygon([(540, lerp(y1, y2, k) - 6), (522, lerp(y1, y2, k) + 28), (558, lerp(y1, y2, k) + 28)], fill=YEL) if k > .9 else None
        ctext(d, 540, (y1 + y2) / 2 - 36, "+23조", ft(64), YEL, 5)
    if t > 2.4:
        s = pop(t, 2.4, .3); r = 120 + 40 * (1 - s); d.ellipse([540 - r, 260 - r / 2 + 0, 540 + r, 260 + r / 2 + 0], fill=RED) if False else None
        rrect(d, [330, 230, 750, 350], 30, fill=RED); ctext(d, 540, 238, f"+{54 * lin((t - 2.4) / .9):.0f}%", ft(88), WH, 3)

def stackbar(d, t, hl=False, dim=False, strike=0):
    x0, x1, y0, y1 = 60, 1020, 480, 700; g = lin(t / 1.8); pw = (x1 - x0) * g
    rrect(d, [x0, y0, x0 + pw, y1], 22, fill=(18, 40, 70), outline=(110, 150, 200), width=5)
    if t > 1.0:
        iw = (x1 - x0) * 66.3 / 90 * lin((t - 1.0) / 1.6); col = (255, 120, 90) if hl and int(t * 4) % 2 else RED
        if iw > 20: rrect(d, [x0 + 6, y0 + 6, x0 + 6 + iw, y1 - 6], 18, fill=col)
        if iw > 600: ctext(d, x0 + (x1 - x0) * 66.3 / 180, y0 + 62, "방위력 정비 66.3조", ft(54), WH, 4)
    if t > .5: ctext(d, 540, y0 - 90, "안보 관련 경비 포함 약 90조 엔", ft(54), YEL, 4)
    if t > 2.3: ctext(d, x0 + (x1 - x0) * (66.3 / 90 + (1 - 66.3 / 90) / 2), y1 + 24, "그 밖의 경비", ft(38), SUB, 3)

def ov_stack(d, t, dur): stackbar(d, t)
def ov_stack2(d, t, dur):
    stackbar(d, t + 2.6, hl=True)
    k = pop(t, .3, 1.0); y = 900
    d.line([(60, y), (60 + 960 * 66.3 / 90 * k, y)], fill=YEL, width=8)
    if t > .8: ctext(d, 400, y + 24, "이 안에 들어 있는 몫", ft(56), YEL, 4)
def ov_nosum(d, t, dur):
    stackbar(d, 4.0)
    k = lin((t - .2) / 1.0); rrect(d, [160, 760, 920, 930], 24, fill=(20, 8, 12), outline=RED, width=6)
    ctext(d, 540, 790, "66.3조 + 90조", ft(100), WH, 5)
    d.line([(190, 990 - 170 * k), (190 + 700 * k, 990 - 170 * k + 140 * k * 0)], fill=RED, width=14) if False else None
    d.line([(180, 915), (180 + 720 * k, 915 - 140 * k)], fill=RED, width=16)
    if t > 1.0:
        s = pop(t, 1.2, .5); ctext(d, 540, 940 + 40 * (1 - s), "합산 금지", ft(110), RED, 8, (255, 255, 255))

def ov_date(d, t, dur):
    rrect(d, [60, 640, 1020, 880], 28, fill=(6, 16, 29), outline=YEL, width=6)
    d.text((100, 668), "2026년 4월 21일", font=ft(70), fill=YEL); d.text((100, 768), "일본 내각, 수출 규칙 개정", font=ft(64), fill=WH)

def ov_types5(d, t, dur):
    ctext(d, 540, 70, "완성품 수출을 비전투 목적으로만", ft(54), SUB, 3)
    for i in range(5):
        y = 150 + i * 160; x = 100
        if t < .1 + i * .12: continue
        rrect(d, [x, y, x + 880, y + 130], 22, fill=(16, 36, 62), outline=(90, 130, 190), width=4)
        d.text((x + 40, y + 28), f"유형 {i + 1}", font=ft(66), fill=WH)
        s = 1.0 if t >= .5 + i * .22 else 0.0
        if s > 0: d.line([(x + 20, y + 65), (x + 20 + 840 * s, y + 65)], fill=RED, width=12)
        if s >= 1: d.text((x + 640, y + 36), "폐지", font=ft(58), fill=RED)

def ov_kill(d, t, dur):
    a = pop(t, .1, .4); ctext(d, 540, 560, "살상 능력 무기도", ft(86), WH, 6); ctext(d, 540, 680, "원칙적으로 수출 가능", fit(d, "원칙적으로 수출 가능", 980, 100), YEL, 7)
    if t > 1.4:
        s = pop(t, 1.4, .4); rrect(d, [90, 860 + 40 * (1 - s), 990, 990 + 40 * (1 - s)], 24, fill=(6, 16, 29), outline=SUB, width=4)
        ctext(d, 540, 880 + 40 * (1 - s), "대상: 비밀보호협정 체결국 등 · 정부 심사", fit(d, "대상: 비밀보호협정 체결국 등 · 정부 심사", 840, 44, False), WH, 0)

def ov_kaiken(d, t, dur):
    p = photo("b7"); pw = 400; ph = int(p.height * pw / p.width); ph = min(ph, 520)
    img = p.resize((pw, int(p.height * pw / p.width)), Image.LANCZOS).crop((0, 0, pw, ph))
    x = 60; d._image.paste(img, (x, 280)); d.rectangle([x - 4, 276, x + pw + 3, 280 + ph + 3], outline=YEL, width=5)
    ctext(d, 540 + 230, 330, "다카이치 총리", ft(60), WH, 4) if False else None
    d.text((x + pw + 40, 300), "다카이치", font=ft(80), fill=YEL); d.text((x + pw + 40, 400), "총리", font=ft(70), fill=WH)
    b = pop(t, .8, .4); rrect(d, [60, 880, 1020, 1040], 28, fill=RED if b < 1 else (190, 30, 50)); ctext(d, 540, 905, "자위대를 헌법에 적는 개헌", fit(d, "자위대를 헌법에 적는 개헌", 900, 76), WH, 4)

def ov_pending(label, delay=.1):
    def f(d, t, dur):
        a = pop(t, .1, .4); rrect(d, [90, 520 - 100 * (1 - a) + 100, 990, 800 + 100], 30, fill=(8, 20, 36), outline=(120, 160, 210), width=5)
        ctext(d, 540, 660 + 100 * 0 - 100 * (1 - a), label, fit(d, label, 820, 100), WH, 4)
        if t > .8:
            s = pop(t, .8, .4); ctext(d, 540, 735 + 50 * (1 - s), "미정", ft(150), RED, 8, (255, 255, 255))
    return f

def ov_sub(d, t, dur):
    a = pop(t, .1, .4); ctext(d, 540, 520 - 40 * (1 - a), "원자력 추진 잠수함", ft(92), WH, 7); ctext(d, 540, 650 + 40 * (1 - pop(t, .5, .5)), "검토", ft(190), YEL, 10)
    rrect(d, [60, 1000, 1020, 1060], 14, fill=(0, 0, 0)); ctext(d, 540, 1004, "※ 화면은 해상자위대 잠수함(원자력 아님) 참고 영상", ft(34, False), SUB, 0)

def ov_notfixed(d, t, dur):
    ctext(d, 540, 500, "도입은", ft(100), WH, 7)
    s = pop(t, .4, .5); ctext(d, 540, 640 + 60 * (1 - s), "확정 아님", ft(210), RED, 10, (255, 255, 255))

def ov_timeline(d, t, dur):
    y = 640; x0, x1 = 190, 860; k = ease((t - .2) / 1.6)
    d.line([(x0, y), (x1, y)], fill=(70, 100, 140), width=10); d.line([(x0, y), (lerp(x0, x1, k), y)], fill=YEL, width=14)
    for x, a, b, c in ((x0, "2026.12", "이번 문서", SUB), (x1, "2027 회계연도", "결론 시점", YEL)):
        d.ellipse([x - 26, y - 26, x + 26, y + 26], fill=c); ctext(d, x, y + 50, a, ft(54), WH, 3); ctext(d, x, y + 120, b, ft(44, False), c, 0)
    ctext(d, 540, 380, "결론은 2027 회계연도 안에", fit(d, "결론은 2027 회계연도 안에", 980, 86), WH, 6)
    d.ellipse([lerp(x0, x1, k) - 20, y - 20, lerp(x0, x1, k) + 20, y + 20], fill=WH)

def reaction(who, quote, srcs, col):
    def f(d, t, dur):
        a = pop(t, .1, .35); y = 460 + 120 * (1 - a)
        rrect(d, [60, y, 1020, y + 480], 36, fill=(6, 16, 29), outline=col, width=7)
        tag(d, 100, y + 40, who, col, WH if col != YEL else NAVY, 60)
        ctext(d, 540, y + 190, quote, fit(d, quote, 860, 120), WH, 5)
        d.text((100, y + 400), "출처 " + srcs, font=ft(32, False), fill=SUB)
    return f
def ov_korea(d, t, dur):
    a = pop(t, .1, .35); y = 430 + 120 * (1 - a); rrect(d, [60, y, 1020, y + 520], 36, fill=(6, 16, 29), outline=(90, 160, 230), width=7)
    tag(d, 100, y + 40, "한국 정부", (60, 120, 200), WH, 60); ctext(d, 540, y + 190, "역내 평화·안정에", ft(96), WH, 5); ctext(d, 540, y + 310, "기여하는 방향이어야", ft(96), YEL, 5)
    d.text((100, y + 440), "출처 코리안센터·SBS", font=ft(32, False), fill=SUB)

def ov_intro(d, t, dur):
    a = pop(t, .1, .4); ctext(d, 540, 520 - 50 * (1 - a), "발표 직후", ft(96), SUB, 5); ctext(d, 540, 640, "반응이 쏟아졌다", ft(120), WH, 8)
    if t > 2.0:
        s = pop(t, 2.0, .3); y = 800 + 100 * (1 - s); rrect(d, [60, y, 1020, y + 240], 30, fill=(6, 16, 29), outline=RED, width=7)
        tag(d, 100, y + 24, "중국", RED, WH, 52); ctext(d, 540, y + 100, "엄중히 항의", ft(110), WH, 5)

def ov_watch(d, t, dur):
    items = [("1", "핵잠 결론"), ("2", "개헌 일정"), ("3", "2031 회계연도 GDP 3% 목표")]
    for i, (n, s_) in enumerate(items):
        a = pop(t, .1 + i * 1.1 if i < 2 else 2.0, .4); y = 300 + i * 250 + 120 * (1 - a)
        rrect(d, [60, y, 1020, y + 210], 30, fill=(6, 16, 29), outline=YEL if i == 2 else (110, 150, 200), width=6)
        d.ellipse([90, y + 45, 210, y + 165], fill=YEL); ctext(d, 150, y + 62, n, ft(84), NAVY, 0)
        d.text((240, y + 62), s_, font=fit(d, s_, 740, 74), fill=WH)

def ov_gauge(d, t, dur):
    cx, cy, r = 540, 640, 330; k = ease(t / 1.6)
    d.arc([cx - r, cy - r, cx + r, cy + r], 150, 390, fill=(40, 70, 110), width=60)
    d.arc([cx - r, cy - r, cx + r, cy + r], 150, 150 + 240 * k, fill=YEL, width=60)
    ctext(d, cx, cy - 100, f"약 {3 * k:.0f}%", ft(180), WH, 9)
    ctext(d, cx, cy + 150, "2031 회계연도", ft(56), YEL, 4); ctext(d, cx, cy + 230, "국내총생산 대비 목표", ft(50, False), WH, 3)

def ov_end(d, t, dur):
    for i, (a_, b_) in enumerate((("출처", "설명란"), ("정리", "고정댓글"))):
        s = pop(t, .1 + i * .5, .4); y = 380 + i * 330 + 100 * (1 - s); pul = 1
        rrect(d, [100, y, 980, y + 270], 40, fill=(6, 16, 29), outline=YEL, width=7)
        ctext(d, 540, y + 25, a_, ft(70, False), SUB, 0); ctext(d, 540, y + 105, b_, ft(int(120 * pul)), YEL, 6)

# ═════════ v4c 수술: 안전영역·중복문구 제거·밝은 엔화 그래픽·아나운서체 ═════════
SUBL = (226, 236, 250)
def _noop(d, t, dur): pass
def fitc(d, cx, y, txt, maxw, sz, col, stroke=0, bold=True):
    ctext(d, cx, y, txt, fit(d, txt, maxw, sz, bold), col, stroke)

# ── 밝은 엔화 다발 그래픽(자체 제작, CC0 헌정): 위에서 본 1만 엔권 다발 2묶음
def _bg_blue():
    a = np.zeros((1080, 1080, 3), "float32"); top, bot = np.array([52, 138, 214], "float32"), np.array([16, 70, 148], "float32")
    for c in range(3): a[:, :, c] = np.linspace(top[c], bot[c], 1080)[:, None]
    yy, xx = np.mgrid[0:1080, 0:1080]; r = np.sqrt((xx - 540) ** 2 + (yy - 480) ** 2) / 700; a += (60 * np.clip(1 - r, 0, 1) ** 2)[..., None]
    rng = np.random.default_rng(3); a += rng.normal(0, 5, a.shape[:2])[..., None]  # 정지 질감(위상 상관 고정용)
    for k in range(0, 1080, 60): a[k:k + 2, :, :] += 14; a[:, k:k + 2, :] += 14
    return Image.fromarray(a.clip(0, 255).astype("uint8"))
_BGB = None
def bgblue():
    global _BGB
    if _BGB is None: _BGB = _bg_blue()
    return _BGB.copy()

def _bill_flat(Wd=880, Hd=400):
    im = Image.new("RGBA", (Wd, Hd), (214, 226, 214, 255)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, Wd - 1, Hd - 1], outline=(40, 96, 110), width=10); d.rectangle([22, 22, Wd - 23, Hd - 23], outline=(90, 140, 150), width=4)
    d.ellipse([Wd - 330, 60, Wd - 70, 320], fill=(176, 160, 214), outline=(120, 100, 170), width=6); d.ellipse([Wd - 290, 100, Wd - 110, 280], outline=(240, 230, 255), width=5)
    d.ellipse([70, 80, 250, 260], fill=(196, 214, 204), outline=(90, 140, 150), width=5)
    d.text((290, 40), "NIPPON GINKO KEN", font=ft(40), fill=(40, 96, 110)); d.text((290, 120), "10000", font=ft(150), fill=(26, 74, 92))
    d.text((300, 300), "¥ 10000 ¥", font=ft(48), fill=(60, 110, 124)); d.text((110, 120), "¥", font=ft(100), fill=(60, 110, 124))
    d.rectangle([0, 160, Wd, 250], fill=(226, 70, 70, 235)); d.text((Wd // 2 - 150, 172), "1,000,000", font=ft(64), fill=(255, 255, 255))  # 지폐 띠지(100장=100만 엔)
    return im
_BILL = None
def _persp(canvas, flat, O, u, v, shade=1.0):
    Wd, Hd = flat.size; M = np.linalg.inv(np.array([[u[0], v[0]], [u[1], v[1]]], "float64"))
    data = (Wd * M[0, 0], Wd * M[0, 1], -Wd * (M[0, 0] * O[0] + M[0, 1] * O[1]), Hd * M[1, 0], Hd * M[1, 1], -Hd * (M[1, 0] * O[0] + M[1, 1] * O[1]))
    f = ImageEnhance.Brightness(flat.convert("RGB")).enhance(shade).convert("RGBA"); f.putalpha(flat.getchannel("A"))
    lay = f.transform(canvas.size, Image.AFFINE, data, Image.BICUBIC); canvas.alpha_composite(lay)
def _bundle(canvas, O, shade=1.0, T=120):
    global _BILL
    if _BILL is None: _BILL = _bill_flat()
    u, v = (700, -60), (120, 260); d = ImageDraw.Draw(canvas)
    P = lambda p, q: (O[0] + u[0] * p + v[0] * q, O[1] + u[1] * p + v[1] * q)
    cream, cream2 = tuple(int(x * shade) for x in (238, 232, 206)), tuple(int(x * shade) for x in (206, 200, 172))
    d.polygon([P(0, 1), P(1, 1), (P(1, 1)[0], P(1, 1)[1] + T), (P(0, 1)[0], P(0, 1)[1] + T)], fill=cream)
    d.polygon([P(1, 0), P(1, 1), (P(1, 1)[0], P(1, 1)[1] + T), (P(1, 0)[0], P(1, 0)[1] + T)], fill=cream2)
    for k in range(1, 14):
        yk = T * k / 14; d.line([(P(0, 1)[0], P(0, 1)[1] + yk), (P(1, 1)[0], P(1, 1)[1] + yk)], fill=tuple(int(x * shade) for x in (190, 184, 156)), width=2)
        d.line([(P(1, 0)[0], P(1, 0)[1] + yk), (P(1, 1)[0], P(1, 1)[1] + yk)], fill=tuple(int(x * shade) for x in (170, 164, 138)), width=2)
    _persp(canvas, _BILL, O, u, v, shade)
_YEN = None
def yen_base():
    global _YEN
    if _YEN is None:
        c = bgblue().convert("RGBA"); sh = Image.new("RGBA", c.size, (0, 0, 0, 0)); ImageDraw.Draw(sh).ellipse([90, 700, 1040, 900], fill=(0, 20, 60, 120)); c.alpha_composite(sh.filter(ImageFilter.GaussianBlur(26)))
        _bundle(c, (230, 150), .86); _bundle(c, (130, 400), 1.0); _YEN = c.convert("RGB")
    return _YEN
def gfx_region(kind, t, n):
    if kind == "plain": return bgblue()
    z = 1.0 + .07 * t / max(n / FPS, .1); im = yen_base(); cw = 1080 / z
    return im.resize((1080, 1080), Image.BICUBIC, box=((1080 - cw) * .5, (1080 - cw) * .55, (1080 - cw) * .5 + cw, (1080 - cw) * .55 + cw))

# ── 오버레이(내레이션 되풀이 문구 삭제 · 안전영역 안으로 정리)
ov_hook = _noop
ov_yen = _noop
def ov_bar43(d, t, dur):
    h = 560 * ease(t / 2.6); x0 = 340
    rrect(d, [x0, 900 - h, x0 + 400, 900], 18, fill=(255, 255, 255), outline=(70, 120, 190), width=6)
    ctext(d, 540, 930, "4년 전 계획", ft(52), WH, 4)
def ov_bars(d, t, dur):
    base = 960; sc = 560 / 66.3
    ha = 43 * sc * ease(t / 2.4); hb = 66.3 * sc * ease(t / 3.0)
    rrect(d, [160, base - ha, 460, base], 16, fill=(255, 255, 255), outline=(70, 120, 190), width=5); rrect(d, [620, base - hb, 920, base], 16, fill=RED)
    ctext(d, 310, base - ha - 90, "43조", ft(80), WH, 6); ctext(d, 770, base - hb - 90, "66.3조", ft(80), YEL, 6)
    ctext(d, 310, base + 12, "4년 전 계획", ft(44), WH, 3); ctext(d, 770, base + 12, "이번 계획", ft(44), WH, 3)
    if t > 2.4:
        k = pop(t, 2.4, .9); y1, y2 = base - 43 * sc, base - 66.3 * sc
        for xx in range(460, 620, 22): d.line([(xx, y1), (xx + 11, y1)], fill=WH, width=3)
        d.line([(540, y1), (540, lerp(y1, y2 + 6, k))], fill=YEL, width=7)
        if k > .9: d.polygon([(540, y2 - 6), (522, y2 + 28), (558, y2 + 28)], fill=YEL)
        ctext(d, 540, (y1 + y2) / 2 - 36, "+23조", ft(64), YEL, 5)
        rrect(d, [330, 110, 750, 230], 30, fill=RED); ctext(d, 540, 118, "+54%", ft(88), WH, 3)
def stackbar(d, t, hl=False, strike=0):
    x0, x1, y0, y1 = 70, 1010, 330, 520; g = ease(t / 1.8); pw = (x1 - x0) * g
    rrect(d, [x0, y0, x0 + pw, y1], 22, fill=(18, 40, 70), outline=(190, 215, 245), width=5)
    if t > 1.0:
        iw = (x1 - x0) * 66.3 / 90 * ease((t - 1.0) / 1.6); col = (255, 120, 90) if hl and int(t * 4) % 2 else RED
        if iw > 20: rrect(d, [x0 + 6, y0 + 6, x0 + 6 + iw, y1 - 6], 18, fill=col)
        if iw > 600: ctext(d, x0 + (x1 - x0) * 66.3 / 180, y0 + 62, "방위력 정비 66.3조", ft(50), WH, 4)
    if t > .5: fitc(d, 540, y0 - 86, "안보 관련 경비 포함 약 90조 엔", 900, 54, YEL, 4)
    if t > 2.3: ctext(d, x0 + (x1 - x0) * (66.3 / 90 + (1 - 66.3 / 90) / 2), y1 + 16, "그 밖의 경비", ft(36), WH, 3)
def ov_stack(d, t, dur): stackbar(d, t)
def ov_stack2(d, t, dur):
    stackbar(d, t + 2.6, hl=True)
    k = pop(t, .3, 1.0); y = 660
    d.line([(70, y), (70 + 940 * 66.3 / 90 * k, y)], fill=YEL, width=8)
    if t > .8: ctext(d, 420, y + 24, "이 안에 들어 있는 몫", ft(56), YEL, 4)
def ov_nosum(d, t, dur):
    stackbar(d, 4.0)
    k = ease((t - .2) / 1.0); rrect(d, [150, 640, 930, 810], 24, fill=(20, 8, 12), outline=RED, width=6)
    ctext(d, 540, 668, "66.3조 + 90조", ft(100), WH, 5)
    d.line([(170, 795), (170 + 740 * k, 795 - 140 * k)], fill=RED, width=16)
def ov_date(d, t, dur):
    rrect(d, [70, 620, 1010, 860], 28, fill=(6, 16, 29), outline=YEL, width=6)
    d.text((110, 648), "2026년 4월 21일", font=ft(70), fill=YEL); d.text((110, 750), "일본 내각, 수출 규칙 개정", font=fit(d, "일본 내각, 수출 규칙 개정", 820, 64), fill=WH)
def ov_himars(d, t, dur): pass
def ov_kill(d, t, dur):
    s = pop(t, .3, .4); rrect(d, [80, 780 + 40 * (1 - s), 1000, 940 + 40 * (1 - s)], 24, fill=(6, 16, 29), outline=YEL, width=5)
    fitc(d, 540, 800 + 40 * (1 - s), "살상 능력 무기도 원칙적으로 수출 가능", 840, 52, YEL, 0)
    fitc(d, 540, 870 + 40 * (1 - s), "대상: 비밀보호협정 체결국 등 · 정부 심사", 840, 40, WH, 0, False)
def ov_kaiken(d, t, dur):
    p = photo("b7"); pw = 400; ph = min(int(p.height * pw / p.width), 520)
    img = p.resize((pw, int(p.height * pw / p.width)), Image.LANCZOS).crop((0, 0, pw, ph))
    x = 70; d._image.paste(img, (x, 280)); d.rectangle([x - 4, 276, x + pw + 3, 280 + ph + 3], outline=YEL, width=5)
    d.text((x + pw + 40, 300), "다카이치", font=ft(80), fill=YEL); d.text((x + pw + 40, 400), "총리", font=ft(70), fill=WH)
    b = pop(t, .8, .4); rrect(d, [70, 880, 1010, 1030], 28, fill=RED if b < 1 else (190, 30, 50)); fitc(d, 540, 910, "자위대를 헌법에 적는 개헌", 860, 76, WH, 4)
def ov_pending(label, delay=.1):
    def f(d, t, dur):
        a = pop(t, .1, .4); rrect(d, [90, 600 + 100 * (1 - a), 990, 900], 30, fill=(8, 20, 36), outline=(120, 160, 210), width=5)
        fitc(d, 540, 625 + 60 * (1 - a), label, 820, 84, WH, 4)
        if t > .8:
            s = pop(t, .8, .4); ctext(d, 540, 745 + 50 * (1 - s), "미정", ft(120), RED, 8, (255, 255, 255))
    return f
def ov_sub(d, t, dur):
    rrect(d, [60, 990, 1020, 1052], 14, fill=(0, 0, 0)); fitc(d, 540, 1000, "※ 화면은 해상자위대 잠수함(원자력 아님) 참고 영상", 920, 34, SUBL, 0, False)
def ov_notfixed(d, t, dur):
    s = pop(t, .4, .5); rrect(d, [120, 640 + 40 * (1 - s), 960, 860 + 40 * (1 - s)], 30, fill=(6, 16, 29), outline=RED, width=8)
    ctext(d, 540, 670 + 40 * (1 - s), "도입 확정 아님", fit(d, "도입 확정 아님", 760, 130), RED, 6, (255, 255, 255))
def ov_timeline(d, t, dur):
    y = 600; x0, x1 = 230, 800; k = ease((t - .2) / 1.6)
    d.line([(x0, y), (x1, y)], fill=(160, 190, 225), width=10); d.line([(x0, y), (lerp(x0, x1, k), y)], fill=YEL, width=14)
    for x, a, b, c in ((x0, "2026.12", "이번 문서", WH), (x1, "2027 회계연도", "결론 시점", YEL)):
        d.ellipse([x - 26, y - 26, x + 26, y + 26], fill=c); ctext(d, x, y + 50, a, ft(46), WH, 3); ctext(d, x, y + 112, b, ft(40, False), c, 0)
    d.ellipse([lerp(x0, x1, k) - 20, y - 20, lerp(x0, x1, k) + 20, y + 20], fill=WH)
def ov_korea(d, t, dur):
    a = pop(t, .1, .35); y = 430 + 120 * (1 - a); rrect(d, [60, y, 1020, y + 520], 36, fill=(6, 16, 29), outline=(90, 160, 230), width=7)
    tag(d, 100, y + 40, "한국 정부", (60, 120, 200), WH, 60); fitc(d, 540, y + 190, "역내 평화·안정에", 840, 96, WH, 5); fitc(d, 540, y + 310, "기여하는 방향이어야", 840, 96, YEL, 5)
    d.text((100, y + 440), "출처 코리안센터·SBS", font=ft(32, False), fill=SUB)
def ov_intro(d, t, dur):
    if t > .6:
        s = pop(t, .6, .3); y = 700 + 100 * (1 - s); rrect(d, [70, y, 1010, y + 240], 30, fill=(6, 16, 29), outline=RED, width=7)
        tag(d, 110, y + 24, "중국", RED, WH, 52); fitc(d, 540, y + 100, "엄중히 항의", 820, 110, WH, 5)

# ── 컷 정의: (seg, 시작, 끝, 태그, 제목, 비주얼, 오버레이, 스탯, 크레딧)
FOOT = "영상: 미 국방부·DVIDS (퍼블릭 도메인)"
YEN = "엔화 다발: 자체 제작 그래픽 (CC0)"
OLDD = [8.48 + GAP, 12.0 + GAP, 19.68 + GAP, 9.6 + GAP, 11.04 + GAP, 9.6 + GAP]  # v4b 구간 길이(컷 경계 비례 환산용)
CUTS = []
def cut(seg, a, b, tg, title, vis, ov, stat, cred):
    f = SEGD[seg] / OLDD[seg]; bb = SEGD[seg] if b >= OLDD[seg] - 1e-6 else b * f
    CUTS.append(dict(seg=seg, a=a * f, b=min(bb, SEGD[seg]), tag=tg, title=title, vis=vis, ov=ov, stat=stat, cred=cred))
# seg0
cut(0, 0, 3.4, "일본 국방비", "5년 국방비, 얼마일까요", ("video", "missile", 6.0), ov_hook, ("text", "5년 국방비", "일본 방위력 정비 총액은?", YEL), FOOT)
cut(0, 3.4, 5.7, "일본 국방비", "향후 5년 총액입니다", ("gfx", "yen"), ov_yen, ("count", 66.3, 1, "조 엔", "FY2027~31 방위력 정비 총액", YEL, 43.0), YEN)
cut(0, 5.7, OLDD[0], "일본 국방비", "4년 전 계획은 43조 엔이었는데", ("gfx", "plain"), ov_bar43, ("text", "43조 엔", "직전 5년 계획(2022)", (110, 160, 230)), "")
# seg1
cut(1, 0, 3.9, "증가폭", "23조 엔이 늘어난 겁니다", ("gfx", "plain"), ov_bars, ("count", 54, 0, "%", "23조 엔 증액 · 직전 계획 대비", RED, 40), "")
cut(1, 3.9, 7.9, "주의", "안보 관련 경비까지 묶으면", ("gfx", "plain"), ov_stack, ("count", 90, 0, "조 엔(약)", "안보 관련 경비 포함 총액", YEL, 66), "")
cut(1, 7.9, 10.2, "주의", "66조는 90조 안에 들어 있습니다", ("gfx", "plain"), ov_stack2, ("text", "한 덩어리", "66.3조는 90조 안에 들어 있습니다", YEL), "")
cut(1, 10.2, OLDD[1], "주의", "둘을 더하시면 안 됩니다", ("gfx", "plain"), ov_nosum, ("text", "합산 금지", "더하면 같은 돈이 두 번 잡힙니다", RED), "")
# seg2
cut(2, 0, 2.1, "무기 수출", "무기 규칙도 달라지고 있습니다", ("video", "himars_t", 8.0), ov_himars, ("text", "무기 수출", "규칙이 바뀌고 있습니다", YEL), FOOT)
cut(2, 2.1, 5.9, "무기 수출", "올해 4월 내각이 결정했습니다", ("video", "tank", 6.0), ov_date, ("text", "2026.04", "일본 내각 · 수출 규칙 개정", YEL), FOOT)
cut(2, 5.9, 8.1, "무기 수출", "5가지 유형을 없앴습니다", ("blur", "missile", 2.0), ov_types5, ("text", "5가지 유형", "비전투 목적 묶음 폐지", RED), FOOT)
cut(2, 8.1, 11.9, "무기 수출", "살상 무기도 팔 수 있게 됐습니다", ("video", "himars_b", 12.0), ov_kill, ("text", "원칙 허용", "살상 능력 무기 수출", RED), FOOT)
cut(2, 11.9, 15.5, "개헌", "개헌도 추진하고 있는데요", ("blur", "tank", 14.0), ov_kaiken, ("text", "개헌 추진", "다카이치 총리", YEL), "사진: 일본 내각관방(CC BY 4.0) · 영상: DVIDS(PD)")
cut(2, 15.5, 17.8, "개헌", "조문은 아직 정해지지 않았습니다", ("blur", "drone", 3.0), ov_pending("구체적인 조문"), ("text", "조문", "아직 정해지지 않았습니다", RED), FOOT)
cut(2, 17.8, OLDD[2], "개헌", "국민투표 시점도 정해지지 않았습니다", ("blur", "drone", 9.0), ov_pending("국민투표 시점"), ("text", "시점", "아직 정해지지 않았습니다", RED), FOOT)
# seg3
cut(3, 0, 3.9, "핵추진 잠수함", "문서에 이렇게 적혀 있습니다", ("video", "sub", 60.0), ov_sub, ("text", "핵잠 검토", "원자력 추진 잠수함", YEL), "영상: 미 해군·DVIDS(PD) · 해상자위대 잠수함")
cut(3, 3.9, 6.9, "핵추진 잠수함", "도입이 정해진 건 아닙니다", ("blur", "sub", 120.0), ov_notfixed, ("text", "검토 단계", "도입이 정해진 건 아닙니다", RED), "영상: 미 해군·DVIDS (퍼블릭 도메인)")
cut(3, 6.9, OLDD[3], "핵추진 잠수함", "결론은 언제 나올까요", ("blur", "sub", 160.0), ov_timeline, ("count", 2027, 0, " 회계연도", "이 안에 결론", YEL), "영상: 미 해군·DVIDS (퍼블릭 도메인)")
# seg4
cut(4, 0, 3.5, "주변국 반응", "주변국 반응이 바로 나왔습니다", ("blur", "tank", 18.0), ov_intro, ("switch", 2.0, ("text", "반응", "발표 직후", YEL), ("text", "중국", "엄중히 항의했습니다", RED)), FOOT)
cut(4, 3.5, 6.6, "주변국 반응", "북한은 전쟁국가라고 불렀습니다", ("blur", "missile", 9.0), reaction("북한", "전쟁국가", "The Star·SCMP", (150, 60, 200)), ("text", "북한", "일본을 '전쟁국가'라고 불렀습니다", (190, 120, 240)), FOOT)
cut(4, 6.6, 9.0, "주변국 반응", "한국 정부는 이렇게 밝혔습니다", ("blur", "himars_m", 14.0), ov_korea, ("text", "한국 정부", "역내 평화·안정에 기여해야 한다고 밝혔습니다", (110, 170, 240)), FOOT)
cut(4, 9.0, OLDD[4], "주변국 반응", "한국 정부는 이렇게 밝혔습니다", ("blur", "drone", 12.0), ov_korea, ("text", "한국 정부", "역내 평화·안정에 기여해야 한다고 밝혔습니다", (110, 170, 240)), FOOT)
# seg5
cut(5, 0, 3.2, "지켜볼 것", "지켜봐 주실 건 세 가지입니다", ("blur", "tank", 20.0), ov_watch, ("text", "3가지", "앞으로 지켜볼 것", YEL), FOOT)
cut(5, 3.2, 6.9, "지켜볼 것", "국내총생산 3% 목표입니다", ("blur", "missile", 11.0), ov_gauge, ("count", 3, 0, "%(약)", "2031 회계연도 목표", YEL, 2), FOOT)
cut(5, 6.9, OLDD[5], "마무리", "출처와 정리는 여기 있습니다", ("blur", "drone", 6.0), ov_end, ("text", "설명란 · 고정댓글", "출처와 정리", YEL), FOOT)
CUTS_DONE = True

for c in CUTS: c["A"] = SEG0[c["seg"]] + c["a"]; c["B"] = SEG0[c["seg"]] + c["b"]; c["n"] = round((c["B"] - c["A"]) * FPS)
for c, nx in zip(CUTS, CUTS[1:] + [None]):  # 프레임 연속(반올림 누적 방지)
    pass
_acc = 0
for c in CUTS: c["f0"] = _acc; c["n"] = round(c["B"] * FPS) - round(c["A"] * FPS); _acc += c["n"]

def stat_panel(im, d, spec, t):
    if spec[0] == "switch": spec = spec[2] if t < spec[1] else spec[3]
    col = spec[-1] if spec[0] == "text" else spec[5]
    rrect(d, [50, 1530, 1030, 1800], 40, fill=(5, 12, 22), outline=col, width=6)
    if spec[0] == "count":
        _, v, dec, suf, lab, _c = spec; x = ease(t / 1.2); cur = v * x
        txt = (f"{cur:.{dec}f}" if dec else f"{cur:,.0f}".replace(",", "") if v >= 1000 else f"{cur:.0f}") + suf
        if v == 2027: txt = f"{int(lerp(2026, 2027, x))}" + suf
    else: _, txt, lab, _c = spec
    ctext(d, 540, 1550, txt, fit(d, txt, 900, 120), col, 5); ctext(d, 540, 1725, lab, fit(d, lab, 900, 44, False), WH, 0)

def compose(c, t, vframe, bgimg):
    im = BG.copy(); d = ImageDraw.Draw(im)
    kind = c["vis"][0]
    if kind == "photo" and c["vis"][1] == "y3fit":
        bg = darken(cover(photo("y3"), 1080, 1080, 1.0, .5, .5), .28); z = 1 + .14 * t / (c["n"] / FPS); bw = 1840 / z; bh = bw * 470 / 1080
        fg = photo("y3").resize((1080, 470), Image.BICUBIC, box=(980 - bw / 2, 590 - bh / 2, 980 + bw / 2, 590 + bh / 2))
        reg = bg.copy(); reg.paste(fg, (0, 310))
    elif kind == "photo":
        k = 1.0 + .08 * (t / (c["n"] / FPS)); reg = darken(cover(photo(c["vis"][1]), 1080, 1080, k, .5, .6), .38)
    else:
        reg = vframe if kind == "video" else darken(vframe, .45)
        if kind == "video": reg = darken(reg, .9)
    reg = vig(reg, .25 if c["vis"][1] == "y3fit" else .45); im.paste(reg, (0, RY)); d = ImageDraw.Draw(im)
    # 비주얼 영역 위 오버레이(좌표는 region 기준 → 임시 RGBA 레이어)
    lay = Image.new("RGBA", (1080, 1080), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay); ld._image = lay
    c["ov"](ld, t, c["n"] / FPS)
    f_ = min(1.0, t / .25); lay.putalpha(lay.getchannel("A").point(lambda v: int(v * f_)))
    im.paste(lay, (0, RY), lay); d = ImageDraw.Draw(im)
    d.rectangle([0, RY - 4, W, RY], fill=RED if c["seg"] % 2 == 0 else YEL); d.rectangle([0, RY + RH, W, RY + RH + 4], fill=RED if c["seg"] % 2 == 0 else YEL)
    tag(d, 50, 70, c["tag"], YEL, NAVY, 38); d.text((50, 150), c["title"], font=fit(d, c["title"], 980, 84), fill=WH, stroke_width=3, stroke_fill=(0, 0, 0))
    stat_panel(im, d, c["stat"], t)
    d.text((50, 1840), c["cred"], font=ft(26, False), fill=(130, 150, 175))
    if t < .12: im = ImageEnhance.Brightness(im).enhance(.35 + .65 * t / .12)
    return im

# ═════════ v4c: stat_panel(시작값)·compose(gfx·안전영역) 재정의 ═════════
def stat_panel(im, d, spec, t):
    if spec[0] == "switch": spec = spec[2] if t < spec[1] else spec[3]
    col = spec[5] if spec[0] == "count" else spec[-1]
    rrect(d, [50, 1530, 1030, 1800], 40, fill=(5, 12, 22), outline=col, width=6)
    if spec[0] == "count":
        _, v, dec, suf, lab, _c = spec[:6]; v0 = spec[6] if len(spec) > 6 else v * .8; x = ease(t / 1.2); cur = v0 + (v - v0) * x
        txt = (f"{cur:.{dec}f}" if dec else f"{cur:.0f}") + suf
        if v == 2027: txt = f"{int(lerp(2026, 2027, x))}" + suf
    else: _, txt, lab, _c = spec
    ctext(d, 540, 1550, txt, fit(d, txt, 860, 120), col, 5); ctext(d, 540, 1725, lab, fit(d, lab, 860, 44, False), WH, 0)

def compose(c, t, vframe, bgimg):
    im = BG.copy(); d = ImageDraw.Draw(im); kind = c["vis"][0]
    if kind == "gfx": reg = gfx_region(c["vis"][1], t, c["n"])
    else:
        reg = vframe if kind == "video" else darken(vframe, .45)
        if kind == "video": reg = darken(reg, .9)
        reg = vig(reg, .45)
    im.paste(reg, (0, RY)); d = ImageDraw.Draw(im)
    lay = Image.new("RGBA", (1080, 1080), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay); ld._image = lay
    c["ov"](ld, t, c["n"] / FPS)
    f_ = min(1.0, t / .25); lay.putalpha(lay.getchannel("A").point(lambda v: int(v * f_)))
    im.paste(lay, (0, RY), lay); d = ImageDraw.Draw(im)
    d.rectangle([0, RY - 4, W, RY], fill=RED if c["seg"] % 2 == 0 else YEL); d.rectangle([0, RY + RH, W, RY + RH + 4], fill=RED if c["seg"] % 2 == 0 else YEL)
    tag(d, 60, 70, c["tag"], YEL, NAVY, 38); d.text((60, 150), c["title"], font=fit(d, c["title"], 940, 84), fill=WH, stroke_width=3, stroke_fill=(0, 0, 0))
    stat_panel(im, d, c["stat"], t)
    d.text((60, 1840), c["cred"], font=fit(d, c["cred"], 960, 26, False), fill=(130, 150, 175))
    if t < .12: im = ImageEnhance.Brightness(im).enhance(.35 + .65 * t / .12)
    return im

def video():
    out = WD / "silent.mp4"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    for ci, c in enumerate(CUTS):
        dur = c["n"] / FPS; kind = c["vis"][0]; vp = None
        if kind in ("video", "blur"): vp = VideoPipe(c["vis"][1], c["vis"][2], dur, blur=22 if kind == "blur" else 0)
        for i in range(c["n"]):
            vf = vp.frame() if vp else None
            enc.stdin.write(compose(c, i / FPS, vf, None).tobytes())
        if vp: vp.close()
        print("cut", ci + 1, c["n"], flush=True)
    enc.stdin.close(); enc.wait(); print(out, sum(c["n"] for c in CUTS) / FPS)

# ───────── 자막(ASS) — 문장별 시간은 Whisper 정렬(words.json), 한 줄 16자 이내, 1단어 강조
DISPLAY = [
    ["일본이 앞으로 5년 동안 쓸 국방비, 얼마일까요?", "66조 3천억 엔입니다", "4년 전 계획은 43조 엔이었는데 여기서 끝이 아닙니다"],
    ["23조 엔이 더해져서 54%가 늘어난 겁니다", "안보 관련 경비까지 묶으면 약 90조 엔인데 66조는 이 안에 들어 있는 몫이라 둘을 더하시면 안 됩니다"],
    ["무기를 둘러싼 규칙도 달라지고 있습니다", "올해 4월 일본 내각은 무기 수출을 비전투 목적으로 묶어 둔 5가지 유형을 없앴습니다", "이제 살상 능력이 있는 무기도 원칙적으로 팔 수 있게 된 겁니다",
     "다카이치 총리는 자위대를 헌법에 적는 개헌도 추진하고 있는데 구체적인 조문과 국민투표 시점은 아직 정해지지 않았습니다"],
    ["이번 문서에는 원자력 추진 잠수함을 검토한다고 적혀 있습니다", "도입이 정해진 건 아니고 결론은 2027 회계연도 안에 나옵니다"],
    ["발표 직후 주변국 반응도 바로 나왔습니다", "중국은 엄중히 항의했고 북한은 일본을 전쟁국가라고 불렀습니다", "한국 정부는 역내 평화와 안정에 기여하는 방향이어야 한다고 밝혔습니다"],
    ["핵잠 결론과 개헌 일정 2031 회계연도 국내총생산 3% 목표 이 셋을 지켜봐 주시기 바랍니다", "출처는 설명란 정리는 고정댓글에 있습니다"],
]
YA = "&H004AD5FF"
def chunk(text, lim=16):
    out, cur = [], ""
    for w in text.split():
        if cur and len(cur) + 1 + len(w) > lim: out.append(cur); cur = w
        else: cur = (cur + " " + w).strip()
    return out + ([cur] if cur else [])
def hl(c):
    ws = c.split(); k = next((j for j, w in enumerate(ws) if re.search(r"\d", w)), None)
    if k is None: k = next((j for j, w in enumerate(ws) if re.search(r"핵|잠수함|항의|전쟁국가|반대|개헌|미정|합산|출처|정리|반응|무기|평화", w)), None)
    if k is None: k = max(range(len(ws)), key=lambda j: len(ws[j]))
    ws[k] = r"{\c" + YA + "&}" + ws[k] + r"{\c&H00FFFFFF&}"; return " ".join(ws)
def subs():
    words = json.loads((WD / "words.json").read_text(encoding="utf-8")); spoken = (VW / "tts_text.txt").read_text(encoding="utf-8").strip().split("\n")
    ts = lambda x: f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"
    ev, srt, n, mx, cps = [], [], 0, 0, 0
    for s, (ws, sp, disp) in enumerate(zip(words, spoken, DISPLAY)):
        sents = [x for x in re.split(r"(?<=[.?!])\s+", sp) if x]; assert len(sents) == len(disp), (s, len(sents), len(disp))
        k = 0
        for sent, text in zip(sents, disp):
            m = len(sent.split()); s0, s1 = ws[k][1], ws[k + m - 1][2]; k += m
            chunks = chunk(text); tot = sum(len(x) for x in chunks); t = SEG0[s] + s0
            for x in chunks:
                dd = (s1 - s0) * len(x) / tot; mx = max(mx, len(x)); n += 1; cps = max(cps, len(x.replace(" ", "")) / dd)
                ev.append(f"Dialogue: 0,{ts(t)},{ts(t + dd)},S,,0,0,0,,{hl(x)}")
                srt.append(f"{n}\n{ts(t).replace('.', ',')} --> {ts(t + dd).replace('.', ',')}\n{x}\n"); t += dd
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
            "Style: S,Malgun Gothic,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,40,40,455,1\n\n"
            "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    (WD / "subs.ass").write_text(head + "\n".join(ev) + "\n", encoding="utf-8"); (WD / f"{NAME}.srt").write_text("\n".join(srt), encoding="utf-8")
    print("자막 최장 줄", mx, "자 · 최대 초당", round(cps, 1), "자")

def mux():
    subs()
    ins, flt = [], []
    for i, w in enumerate(WAVS):
        ins += ["-i", w]; flt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,apad=whole_dur={SEGD[i]:.4f}[a{i}]")
    ff(*ins, "-filter_complex", ";".join(flt) + ";" + "".join(f"[a{i}]" for i in range(6)) + "concat=n=6:v=0:a=1[o]", "-map", "[o]", "-ac", "2", WD / "voice_mix.wav")
    def meas(p, af="loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json"):
        m = ff("-i", p, "-af", af, "-f", "null", "-"); return json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    m = meas(WD / "voice_mix.wav"); g = min(-16 - float(m["input_i"]), -2 - float(m["input_tp"]))
    ff("-i", WD / "voice_mix.wav", "-af", f"volume={g:.2f}dB", "-ar", 48000, WD / "voice.wav")
    bgm(WD / "bgm_raw.wav"); mb = meas(WD / "bgm_raw.wav"); vi = float(meas(WD / "voice.wav")["input_i"])
    tgt = vi - 22  # 목소리 대비 -22dB
    ff("-i", WD / "bgm_raw.wav", "-af", f"volume={tgt - float(mb['input_i']):.2f}dB", "-ar", 48000, WD / "bgm.wav")
    ff("-i", WD / "voice.wav", "-i", WD / "bgm.wav", "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89[o]", "-map", "[o]", WD / "mix.wav")
    m2 = meas(WD / "mix.wav")
    ff("-i", WD / "mix.wav", "-af", f"loudnorm=I=-16:TP=-1.8:LRA=11:measured_I={m2['input_i']}:measured_TP={m2['input_tp']}:measured_LRA={m2['input_lra']}:measured_thresh={m2['input_thresh']}:offset={m2['target_offset']}:linear=true", "-ar", 48000, WD / "final_audio.wav")
    print("LUFS(mix)", m2["input_i"], "BGM vs voice", round(tgt - vi, 1))
    out = WD / f"{NAME}.mp4"
    ff("-i", "silent.mp4", "-i", "final_audio.wav", "-vf", "subtitles=subs.ass", "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", 18, "-preset", "medium", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-ar", 48000, "-shortest", "-movflags", "+faststart", out.name, cwd=WD)
    print(out, f"총 {TOTAL:.2f}s")

if __name__ == "__main__":
    for s in (sys.argv[1:] or ["all"]):
        if s == "all": video(); mux()
        elif s == "cutlist": [print(i + 1, round(c["n"] / FPS, 2), c["title"]) for i, c in enumerate(CUTS)]
        else: {"bgm": lambda: bgm(WD / "bgm_raw.wav"), "video": video, "mux": mux}[s]()
