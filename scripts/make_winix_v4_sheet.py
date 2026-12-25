"""위닉스 건조기 v4 스틸 시트 + 꿀팁 컷 폴백 프리뷰(모션그래픽 손가락 탭 + 3초 꾹 링 + 삐빅). 렌더·업로드 아님."""
import math, subprocess, wave, struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

R = Path(__file__).resolve().parents[1]
SRC = Path("D:/shorts_preview/winix_dryer_8090724268_files")
OUT = R / "docs/reports/winix_v4"; OUT.mkdir(parents=True, exist_ok=True)
PREV = Path("D:/shorts_preview/winix_v4"); PREV.mkdir(parents=True, exist_ok=True)
names = (R / "tmp/winix_v4/rev.txt").read_text().split("\n")
P = lambda i: Image.open(SRC / names[i]).convert("RGB")
F = lambda s: ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf", s)
CW, CH = 270, 480

def cover(im, w, h, cx=.5, cy=.5):
    s = max(w / im.width, h / im.height); im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x = min(max(int(im.width * cx - w / 2), 0), im.width - w); y = min(max(int(im.height * cy - h / 2), 0), im.height - h)
    return im.crop((x, y, x + w, y + h))

def sub(im, text, y=380, size=20):
    d = ImageDraw.Draw(im); lines = text.split("\n")
    for k, t in enumerate(lines):
        w = d.textlength(t, font=F(size)); x = (CW - w) / 2; yy = y + k * (size + 6)
        d.text((x, yy), t, font=F(size), fill="white", stroke_width=3, stroke_fill="black")
    return im

# (라벨, 이미지, 자막, 비고)
prod = Image.open(SRC / "98013400419412-7c215d75-060d-4ac3-934f-904d7b2a47ab.jpg").convert("RGB")
cuts = [
 ("1 훅 0~3s", cover(P(16), CW, CH, .5, .45), "비 오는 날 빨래\n방 안에 널면 꿉꿉하죠?", "리뷰 실사(좁은 세탁 공간)"),
 ("2 불편 씬 3~6s", cover(P(16), CW, CH, .5, .6).filter(ImageFilter.GaussianBlur(1)), "건조대 꽉 차고\n수건은 사흘째 안 마르고", "ComfyUI 씬 자리(미생성)"),
 ("3 공감 6~9s", cover(P(5), CW, CH, .5, .55), "나만 그런 줄 알았는데\n다들 그랬대요", "리뷰 실사"),
 ("4 체감1 9~14s", cover(P(31), CW, CH, .5, .45), "널고 걷는 일이\n사라졌다는 거예요", "리뷰 실사(드럼 속 빨래)"),
 ("5 체감2 14~20s", cover(P(34), CW, CH, .5, .5), "수건·양말만 돌려도 보송\n손잡이로 혼자 옮겨요", "리뷰 실사(수건)"),
 ("6 꿀팁 20~26s", cover(P(0), CW, CH, .5, .12), "얇은 옷·두꺼운 옷 나눠서\n돌린 뒤엔 문 열고 환기", "조작부 실사 원본 고정 → 폴백 프리뷰"),
 ("7 CTA 26~28s", cover(prod, CW, CH, .5, .45), "어떤 제품인지는\n설명란·고정댓글에", "상품 사진"),
]
GAP = 8; HEAD = 120; LAB = 56
Wd = len(cuts) * (CW + GAP) + GAP; Hd = HEAD + CH + LAB + 10
S = Image.new("RGB", (Wd, Hd), (18, 22, 34)); d = ImageDraw.Draw(S)
d.text((GAP + 4, 10), "위닉스 컴팩트 건조기 4kg v4 — 스틸 시트 (렌더·발행 전 시안)", font=F(26), fill="#f6cf55")
d.text((GAP + 4, 50), "모델명 HS3E400-NEK · 가격 327,420원 (쿠팡 8090724268 페이지 기준, 훅·제목·자막에는 미표기)", font=F(18), fill="#e8edf5")
d.text((GAP + 4, 80), "꿀팁 컷: ComfyUI 손가락 시안 불가(서버 미기동) → 모션그래픽 손가락 탭 + 3초 꾹 링 + 삐빅 SFX 폴백", font=F(17), fill="#ff8a8a")
for i, (lab, im, st, note) in enumerate(cuts):
    x = GAP + i * (CW + GAP); card = sub(im.copy(), st); S.paste(card, (x, HEAD))
    d.text((x, HEAD + CH + 4), lab, font=F(16), fill="#f6cf55"); d.text((x, HEAD + CH + 28), note[:22], font=F(13), fill="#aab6cf")
S.save(OUT / "sheet_v4.jpg", quality=90); S.save(PREV / "sheet_v4.jpg", quality=90)

# ---- 폴백 프리뷰: 조작부 원본 고정 + 손가락 탭 + 3초 링 ----
fw, fh, fps = 540, 960, 30
base = cover(P(0), fw, fh, .5, .15)
# 조작부 확대: 원본 위쪽 영역을 크게 쓰기
panel = P(0).crop((0, 0, 320, 150)).resize((fw, int(150 * fw / 320)), Image.LANCZOS)
bg = Image.new("RGB", (fw, fh), (20, 24, 34)); bg.paste(panel, (0, 260))
tx, ty = 270, 468; tx2 = 237   # 전원/UV 버튼 근처 누름 지점(대략)
def finger(im, cx, cy, press):
    L = Image.new("RGBA", (fw, fh), (0, 0, 0, 0)); g = ImageDraw.Draw(L); sc = 1 - .12 * press
    r = int(18 * sc)
    g.ellipse((cx - r, cy - r + 8, cx + r, cy + r + 8), fill=(255, 255, 255, 150), outline=(255, 255, 255, 235), width=4)
    L = L.filter(ImageFilter.GaussianBlur(.6)); return Image.alpha_composite(im.convert("RGBA"), L).convert("RGB")
def ring(im, cx, cy, prog):
    L = Image.new("RGBA", (fw, fh), (0, 0, 0, 0)); g = ImageDraw.Draw(L); R_ = 46
    g.ellipse((cx - R_, cy - R_, cx + R_, cy + R_), outline=(255, 255, 255, 70), width=6)
    g.arc((cx - R_, cy - R_, cx + R_, cy + R_), -90, -90 + 360 * prog, fill=(246, 207, 85, 255), width=8)
    return Image.alpha_composite(im.convert("RGBA"), L).convert("RGB")
T = 4.5; fdir = R / "tmp/winix_v4/frames"; fdir.mkdir(parents=True, exist_ok=True)
for f in fdir.glob("*.png"): f.unlink()
for n in range(int(T * fps)):
    t = n / fps; im = bg.copy()
    # 0~0.4 접근, 0.4~3.4 꾹(링 3초), 3.4~3.8 뗌
    press = 0 if t < .4 else (1 if t < 3.4 else max(0, 1 - (t - 3.4) / .3))
    app = min(1, t / .4); cy = ty + int(60 * (1 - app)); cx = tx + int(30 * (1 - app))
    if t >= .4 and t < 3.4: im = ring(im, tx, ty + 4, (t - .4) / 3.0)
    if t < 3.8: im = finger(finger(im, cx - 34, cy, press), cx + 34, cy, press)
    d2 = ImageDraw.Draw(im)
    cap = "버튼 두 개를 3초 꾹" if t < 3.4 else "삐빅! 설정 완료"
    w = d2.textlength(cap, font=F(40)); d2.text(((fw - w) / 2, 700), cap, font=F(40), fill="white", stroke_width=5, stroke_fill="black")
    im.save(fdir / f"{n:04d}.png")
# 삐빅 SFX (탭 0.4s 짧게, 3.4s 확인음 2회)
sr = 44100; au = [0.0] * int(sr * T)
def beep(t0, dur, fr, vol=.5):
    for k in range(int(sr * dur)):
        i = int(sr * t0) + k
        if i < len(au): au[i] += vol * math.sin(2 * math.pi * fr * k / sr) * min(1, k / 300, (int(sr * dur) - k) / 300)
beep(.4, .08, 1800, .35); beep(3.4, .12, 2400); beep(3.58, .12, 2400)
with wave.open(str(R / "tmp/winix_v4/beep.wav"), "w") as w_:
    w_.setnchannels(1); w_.setsampwidth(2); w_.setframerate(sr); w_.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32000)) for v in au))
out = PREV / "tip_fallback_preview.mp4"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(fdir / "%04d.png"), "-i", str(R / "tmp/winix_v4/beep.wav"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)], check=True)
print(OUT / "sheet_v4.jpg", out)
