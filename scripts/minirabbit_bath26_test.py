"""미니토끼 욕실편 [26번] 7컷 35초 테스트본 (QA용, 발행 금지). 4컷 제품·5컷 비포/애프터는 실사(assets/studio_kit/props/homsuta_mold_gel_26/real), 나머지는 플랫 카툰."""
import math, subprocess, wave, struct, random, json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "shorts-queue/rendered/minirabbit_bath26_test"
OUT.mkdir(parents=True, exist_ok=True)
FONT = str(ROOT / "assets/studio_kit/fonts/Jua-Regular.ttf")
W, H, FPS, SR = 1080, 1920, 30, 44100
def F(s): return ImageFont.truetype(FONT, s)
CUTS = [(0,3),(3,7),(7,12),(12,16),(16,22),(22,28),(28,35)]
random.seed(7)

def rabbit(d, cx, cy, s=1.0, mood="tired", sweater=True, wet=False):
    """플랫 치비 토끼. cx,cy = 몸통 중심."""
    k = s
    wh, ol = (255,255,255), (70,60,60)
    # 귀
    for dx, tilt in ((-120,-30),(120,30)):
        d.ellipse([cx+dx*k-45*k, cy-420*k, cx+dx*k+45*k, cy-170*k], fill=wh, outline=ol, width=6)
        d.ellipse([cx+dx*k-22*k, cy-380*k, cx+dx*k+22*k, cy-210*k], fill=(255,205,215))
    # 몸
    d.rounded_rectangle([cx-150*k, cy-20*k, cx+150*k, cy+330*k], 90*k, fill=(245,200,70) if sweater else wh, outline=ol, width=6)
    for y in (60,140,220):
        d.line([cx-120*k, cy+y*k, cx+120*k, cy+y*k], fill=(225,170,40), width=8)
    # 팔·발
    d.ellipse([cx-190*k, cy+60*k, cx-110*k, cy+200*k], fill=wh, outline=ol, width=6)
    d.ellipse([cx+110*k, cy+60*k, cx+190*k, cy+200*k], fill=wh, outline=ol, width=6)
    d.ellipse([cx-130*k, cy+300*k, cx-20*k, cy+370*k], fill=wh, outline=ol, width=6)
    d.ellipse([cx+20*k, cy+300*k, cx+130*k, cy+370*k], fill=wh, outline=ol, width=6)
    # 머리
    d.ellipse([cx-190*k, cy-290*k, cx+190*k, cy+30*k], fill=wh, outline=ol, width=6)
    d.ellipse([cx-150*k, cy-120*k, cx-90*k, cy-70*k], fill=(255,190,200))
    d.ellipse([cx+90*k, cy-120*k, cx+150*k, cy-70*k], fill=(255,190,200))
    ey = cy-160*k
    if mood == "tired":
        for ex in (-70,70):
            d.arc([cx+ex*k-28*k, ey-14*k, cx+ex*k+28*k, ey+30*k], 200, 340, fill=ol, width=7)
        d.arc([cx-30*k, cy-100*k, cx+30*k, cy-60*k], 200, 340, fill=ol, width=6)
        d.ellipse([cx+150*k, cy-260*k, cx+175*k, cy-230*k], fill=(150,200,255))  # 땀
    elif mood == "shock":
        for ex in (-70,70):
            d.ellipse([cx+ex*k-34*k, ey-34*k, cx+ex*k+34*k, ey+34*k], fill=wh, outline=ol, width=6)
            d.ellipse([cx+ex*k-8*k, ey-8*k, cx+ex*k+8*k, ey+8*k], fill=ol)
        d.ellipse([cx-28*k, cy-110*k, cx+28*k, cy-50*k], fill=(120,50,60), outline=ol, width=5)
    elif mood == "yuck":
        for ex in (-70,70):
            d.line([cx+ex*k-30*k, ey-10*k, cx+ex*k+30*k, ey+10*k if ex<0 else ey-30*k], fill=ol, width=8)
        d.line([cx-40*k, cy-80*k, cx-20*k, cy-100*k, cx, cy-80*k, cx+20*k, cy-100*k, cx+40*k, cy-80*k], fill=ol, width=7)
    elif mood == "happy":
        for ex in (-70,70):
            d.arc([cx+ex*k-30*k, ey-20*k, cx+ex*k+30*k, ey+30*k], 200, 340, fill=ol, width=8)
        d.chord([cx-40*k, cy-110*k, cx+40*k, cy-50*k], 0, 180, fill=(200,80,90), outline=ol, width=5)
    elif mood == "sleep":
        for ex in (-70,70):
            d.arc([cx+ex*k-30*k, ey-5*k, cx+ex*k+30*k, ey+30*k], 20, 160, fill=ol, width=8)
        d.arc([cx-20*k, cy-90*k, cx+20*k, cy-65*k], 20, 160, fill=ol, width=6)
    if wet:
        for i in range(8):
            x = cx-170*k+i*48*k; d.ellipse([x, cy-330*k, x+16*k, cy-300*k], fill=(150,210,255))

def bubble(d, x, y, w, h, text, size=64, tail=(0,0), fill=(255,255,255)):
    d.rounded_rectangle([x, y, x+w, y+h], 60, fill=fill, outline=(60,50,50), width=7)
    if tail != (0,0):
        tx, ty = tail
        d.polygon([(x+w//2-30, y+h-4), (x+w//2+30, y+h-4), (tx, ty)], fill=fill, outline=(60,50,50))
        d.line([(x+w//2-26, y+h-5), (x+w//2+26, y+h-5)], fill=fill, width=9)
    lines = text.split("\n"); f = F(size); lh = size*1.25
    ty0 = y + (h - lh*len(lines))/2 + 4
    for i, ln in enumerate(lines):
        tw = d.textlength(ln, font=f)
        d.text((x+(w-tw)/2, ty0+i*lh), ln, font=f, fill=(50,40,40))

def caption(d, text, y=1560, size=84, color=(255,255,255)):
    f = F(size)
    for i, ln in enumerate(text.split("\n")):
        tw = d.textlength(ln, font=f); x = (W-tw)/2; yy = y+i*size*1.25
        for ox in range(-6,7,3):
            for oy in range(-6,7,3): d.text((x+ox, yy+oy), ln, font=f, fill=(30,25,25))
        d.text((x, yy), ln, font=f, fill=color)

def sticker(d, x, y, text, bg=(255,90,90), size=60, rot=0):
    f = F(size); tw = d.textlength(text, font=f)
    d.rounded_rectangle([x, y, x+tw+60, y+size+40], 30, fill=bg, outline=(255,255,255), width=6)
    d.text((x+30, y+14), text, font=f, fill=(255,255,255))

def tiles(d, x0, y0, x1, y1, c1=(232,225,205), c2=(170,170,165), step=120):
    d.rectangle([x0,y0,x1,y1], fill=c1)
    for x in range(x0, x1, step): d.line([x,y0,x,y1], fill=c2, width=4)
    for y in range(y0, y1, step): d.line([x0,y,x1,y], fill=c2, width=4)

def mold(d, x, y, r, n=14):
    for _ in range(n):
        a = random.uniform(0, 6.28); rr = random.uniform(0, r)
        px, py = x+math.cos(a)*rr, y+math.sin(a)*rr*0.7; s = random.randint(8, 26)
        d.ellipse([px-s, py-s, px+s, py+s], fill=(45,60,40))

def bath_bg(clean=False):
    im = Image.new("RGB", (W,H)); d = ImageDraw.Draw(im)
    tiles(d, 0, 0, W, 1450); tiles(d, 0, 1450, W, H, step=150)
    d.rectangle([0,1440,W,1470], fill=(150,150,145))
    d.rounded_rectangle([-40, 1000, 420, 1480], 40, fill=(255,255,255), outline=(120,120,120), width=6)  # 욕조
    d.rectangle([560, 330, 900, 640], fill=(190,225,245), outline=(120,120,120), width=10)               # 창
    d.line([730,330,730,640], fill=(120,120,120), width=8)
    d.ellipse([480,1700,600,1760], fill=(90,90,90))                                                      # 배수구
    if not clean:
        for (x,y,r) in ((250,950,110),(930,1300,100),(60,700,90),(700,1420,70)): mold(d,x,y,r)
    else:
        for (x,y) in ((300,300),(150,800),(950,900)):  # 반짝
            d.polygon([(x,y-50),(x+14,y-14),(x+50,y),(x+14,y+14),(x,y+50),(x-14,y+14),(x-50,y),(x-14,y-14)], fill=(255,255,255))
    return im, d

def bed_bg():
    im = Image.new("RGB", (W,H), (240,224,196)); d = ImageDraw.Draw(im)
    d.rectangle([0,1350,W,H], fill=(225,195,150))
    d.rectangle([0,0,260,1350], fill=(235,215,185))
    for x in range(10,260,50): d.line([x,0,x,1350], fill=(215,190,160), width=10)           # 커튼
    d.rounded_rectangle([200,1050,1000,1500], 50, fill=(160,115,70), outline=(100,70,40), width=6)  # 침대
    d.rounded_rectangle([230,1000,980,1330], 60, fill=(252,246,232), outline=(200,190,170), width=6) # 린넨
    d.rounded_rectangle([260,960,560,1090], 50, fill=(255,255,255), outline=(210,200,180), width=5) # 베개
    d.rounded_rectangle([890,1150,1060,1420], 18, fill=(150,105,60))                         # 협탁
    d.ellipse([930,1040,1030,1150], fill=(255,225,140))                                      # 무드등
    glow = Image.new("RGB",(W,H),(0,0,0)); g = ImageDraw.Draw(glow); g.ellipse([730,880,1230,1330], fill=(110,80,30))
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    from PIL import ImageChops
    im = ImageChops.add(im, glow); 
    return im, ImageDraw.Draw(im)

def tube(d, cx, cy, s=1.0, angle=0):
    # 제품 모형(임시): 실제 라벨/로고는 그리지 않는다 — 실사진 대체 자리
    d.polygon([(cx-60*s,cy-170*s),(cx+60*s,cy-170*s),(cx+85*s,cy+170*s),(cx-85*s,cy+170*s)], fill=(250,250,250), outline=(60,60,60))
    d.rectangle([cx-85*s,cy+170*s,cx+85*s,cy+215*s], fill=(40,150,90), outline=(60,60,60), width=5)
    d.rectangle([cx-40*s,cy-230*s,cx+40*s,cy-170*s], fill=(40,150,90), outline=(60,60,60), width=5)
    d.rectangle([cx-70*s,cy-60*s,cx+70*s,cy+70*s], fill=(40,150,90))
    d.text((cx-52*s, cy-44*s), "곰팡이\n싹", font=F(int(44*s)), fill=(255,255,255))

def burst(d, cx, cy, r1, r2, n=18, fill=(255,230,90)):
    pts = []
    for i in range(n*2):
        a = math.pi*i/n; r = r1 if i%2 else r2; pts.append((cx+math.cos(a)*r, cy+math.sin(a)*r))
    d.polygon(pts, fill=fill, outline=(255,140,40))

def new(bg=None):
    im = bg.copy() if bg else Image.new("RGB",(W,H),(250,240,225)); return im, ImageDraw.Draw(im)

frames = {}
# 1 현관
im = Image.new("RGB",(W,H),(236,226,206)); d = ImageDraw.Draw(im)
d.rectangle([0,1400,W,H], fill=(210,175,125)); d.rectangle([60,200,560,1400], fill=(120,90,60), outline=(80,55,35), width=10)
d.polygon([(560,200),(760,260),(760,1340),(560,1400)], fill=(75,55,38)); d.ellipse([500,780,540,820], fill=(230,200,90))
d.rectangle([760,300,1020,1400], fill=(245,235,215)); rabbit(d, 690, 1020, 1.25, "tired")
bubble(d, 300, 330, 700, 200, "휴... 오늘도\n힘들다", 70, tail=(660,640))
caption(d, "퇴근하고 집에 오면", y=1640); frames[1] = im
# 2 곰팡이 발견
im, d = bath_bg(); rabbit(d, 740, 1130, 1.3, "shock")
d.polygon([(0,0),(150,60),(150,1500),(0,1500)], fill=(150,115,80))  # 열린 문
bubble(d, 230, 230, 680, 230, "어...? 여기\n또 곰팡이가...", 68, tail=(560,720))
d.text((860,720), "!!", font=F(150), fill=(230,50,50)); caption(d, "욕실 문을 열었더니", y=1640); frames[2] = im
# 3 상상컷
im, d = new(); d.rectangle([0,0,W,H], fill=(222,228,240)); rabbit(d, 540, 1240, 1.3, "yuck")
for i,(x,y,s) in enumerate(((130,200,0),(600,150,0))): pass
bubble(d, 60, 160, 470, 360, "락스 냄새\n머리 아파...", 56, tail=(380,760), fill=(255,250,235))
d.ellipse([300,610,360,660], fill=(255,250,235), outline=(60,50,50), width=5); d.ellipse([360,700,400,740], fill=(255,250,235), outline=(60,50,50), width=5)
bubble(d, 560, 330, 460, 330, "휴지 붙이고\n기다리기...", 56, tail=(720,900), fill=(255,250,235))
for i in range(5): d.rectangle([640+i*12, 700+i*8, 900+i*12, 770+i*8], fill=(255,255,255), outline=(190,190,190), width=3)
d.polygon([(110,1180),(180,1100),(230,1170),(300,1110),(350,1180),(280,1260),(180,1260)], fill=(180,220,120))
caption(d, "락스? 휴지팩?\n생각만 해도 스트레스", y=1620, size=76); frames[3] = im
# 4 반전 — 실사 제품컷 (쿠팡 대표 이미지, 홈스타 바르는 곰팡이 싹 세정제 120ml x2)
REAL = ROOT / "assets/studio_kit/props/homsuta_mold_gel_26/real"
im, d = new(); d.rectangle([0,0,W,H], fill=(255,244,200)); burst(d, 540, 800, 330, 480, n=22)
prod = Image.open(REAL/"coupang_main.png").convert("RGB").crop((125,464,953,1376))
prod = prod.resize((int(prod.width*1.1), int(prod.height*1.1)), Image.LANCZOS)
card = Image.new("RGB", (prod.width+40, prod.height+40), (255,255,255)); card.paste(prod, (20,20))
im.paste(card, ((W-card.width)//2, 420)); d = ImageDraw.Draw(im)
sticker(d, 150, 260, "젤 타입!", bg=(255,90,90), size=100)
sticker(d, 520, 1500, "바르기만 하면 OK", bg=(40,150,90), size=64)
caption(d, "반전! 바르는 젤 타입", y=1660, color=(255,255,255)); frames[4] = im
# 5 비포/애프터 — 실제 욕실 타일 곰팡이 실사 (같은 구석 전/후)
im = Image.new("RGB",(W,H),(30,30,30))
def _fit(path, w, h):
    r = Image.open(path).convert("RGB"); sc = max(w/r.width, h/r.height); r = r.resize((int(r.width*sc)+1, int(r.height*sc)+1), Image.LANCZOS)
    x = (r.width-w)//2; y = (r.height-h)//2; return r.crop((x,y,x+w,y+h))
im.paste(_fit(REAL/"before.png", W, 880), (0,0)); im.paste(_fit(REAL/"after.png", W, 880), (0,920)); d = ImageDraw.Draw(im)
sticker(d, 40, 40, "BEFORE", bg=(90,90,90), size=70); sticker(d, 40, 960, "AFTER", bg=(40,150,90), size=70)
d.rectangle([0,880,W,920], fill=(255,255,255)); caption(d, "발라두기만 했는데 이 차이", y=1630, size=70); frames[5] = im
# 6 샤워
im, d = bath_bg(True); d.rectangle([380,60,700,140], fill=(170,170,170)); d.ellipse([440,130,640,200], fill=(150,150,150))
rabbit(d, 540, 1150, 1.3, "happy", sweater=False, wet=True)
for i in range(40):
    x = random.randint(400,700); y = random.randint(220,900); d.line([x,y,x-6,y+36], fill=(120,190,250), width=6)
bubble(d, 640, 420, 400, 170, "아~ 상쾌해!", 60, tail=(660,600)); caption(d, "이제 마음 편하게 샤워", y=1640); frames[6] = im
# 7 침실
im, d = bed_bg(); rabbit(d, 620, 1050, 0.9, "sleep", sweater=False)
d.rounded_rectangle([250,1060,980,1330], 60, fill=(252,246,232), outline=(200,190,170), width=6)  # 이불 덮기
for i,(x,y,s) in enumerate(((760,760,90),(860,640,70),(940,540,56))): d.text((x,y),"Z",font=F(s*2),fill=(110,90,170))
sticker(d, 140, 260, "프로필 [26번]", bg=(255,90,90), size=96); caption(d, "곰팡이 걱정 끝, 푹 자요\n프로필에서 [26번] 확인", y=1580, size=70); frames[7] = im

# 이미지 저장
for i, im in frames.items(): im.save(OUT / f"cut{i}.png")

# 컷별 모션 (zoompan + shake)
motion = {1:"zoom_in", 2:"zoom_shake", 3:"zoom_in", 4:"punch", 5:"pan", 6:"zoom_in", 7:"zoom_out"}
def vf(i, dur):
    n = int(dur*FPS)
    if motion[i]=="zoom_shake":
        z = "1.08+0.0005*on"; x = f"iw/2-(iw/zoom/2)+14*sin(on*1.9)"; y = f"ih/2-(ih/zoom/2)+12*cos(on*2.3)"
    elif motion[i]=="punch":
        z = "if(lt(on,10),1.5-0.05*on,1.0+0.0004*on)"; x = "iw/2-(iw/zoom/2)"; y = "ih/2-(ih/zoom/2)"
    elif motion[i]=="zoom_out":
        z = "1.15-0.0006*on"; x = "iw/2-(iw/zoom/2)"; y = "ih/2-(ih/zoom/2)"
    elif motion[i]=="pan":
        z = "1.06"; x = "iw/2-(iw/zoom/2)+20*sin(on/20)"; y = "ih/2-(ih/zoom/2)"
    else:
        z = "1.0+0.0009*on"; x = "iw/2-(iw/zoom/2)"; y = "ih/2-(ih/zoom/2)"
    return f"scale=2160:3840,zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W}x{H}:fps={FPS},format=yuv420p"
clips = []
for i,(a,b) in enumerate(CUTS, 1):
    p = OUT / f"cut{i}.mp4"
    subprocess.run(["ffmpeg","-y","-loglevel","error","-loop","1","-i",str(OUT/f"cut{i}.png"),"-vf",vf(i,b-a),"-t",str(b-a),"-r",str(FPS),"-c:v","libx264","-preset","fast","-crf","18",str(p)], check=True)
    clips.append(p)
(OUT/"list.txt").write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
subprocess.run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",str(OUT/"list.txt"),"-c","copy",str(OUT/"silent.mp4")], check=True)

# SFX 합성 (TTS 없음)
N = 35*SR; au = np.zeros(N, dtype=np.float32)
def add(t, sig, g=0.6):
    s = int(t*SR); e = min(N, s+len(sig)); au[s:e] += g*sig[:e-s]
def tt(d): return np.linspace(0, d, int(d*SR), endpoint=False)
def noise(d, f=None):
    x = np.random.uniform(-1,1,int(d*SR)).astype(np.float32); return x
def env(x, a=0.01, r=0.2):
    n=len(x); e=np.ones(n); na=int(a*SR); e[:na]=np.linspace(0,1,na); e[-int(r*SR):]=np.linspace(1,0,int(r*SR)); return x*e
def tone(f, d, wave_="sin"): t=tt(d); return env(np.sin(2*np.pi*f*t).astype(np.float32), 0.005, d*0.6)
def sweep(f0,f1,d): t=tt(d); ph=2*np.pi*(f0*t+(f1-f0)*t*t/(2*d)); return env(np.sin(ph).astype(np.float32),0.01,d*0.5)
def door(): n=noise(0.25); return env(n*np.sin(2*np.pi*60*tt(0.25)),0.002,0.2)+env(sweep(140,70,0.25),0.002,0.2)
def whoosh(d=0.5): n=noise(d); return env(n*np.sin(np.pi*tt(d)/d),0.05,0.3)*0.5
def pop(): return sweep(300,900,0.12)
def sparkle(): return sum(env(tone(f,0.3),0.002,0.25)*0.4 for f in (1568,2093,2637))
def water(d): n=noise(d); return env(n*0.35, 0.3, 0.4)
def stinger(): return sweep(700,180,0.45)
def boing(): return sweep(200,500,0.25)
def snore(d): t=tt(d); return env((np.sin(2*np.pi*90*t)*(0.5+0.5*np.sin(2*np.pi*0.4*t))).astype(np.float32),0.3,0.6)
add(0.15,door(),0.9); add(1.6,sweep(220,150,0.5),0.4)           # 문 + 한숨
add(3.1,door(),0.9); add(3.9,stinger(),0.7); add(4.0,sweep(1200,400,0.3),0.4)  # 경악
add(7.3,pop(),0.7); add(8.6,pop(),0.7); add(9.6,sweep(400,150,0.6),0.4); add(10.5,pop(),0.6)
add(11.85,whoosh(0.3),0.8); add(12.1,boing(),0.8); add(12.35,sparkle(),0.8); add(13.2,pop(),0.7)
add(16.0,whoosh(0.35),0.8); add(18.0,whoosh(0.4),0.7); add(19.2,sparkle(),0.9)
add(22.0,whoosh(0.3),0.7); add(22.3,water(5.0),0.45); add(26.0,pop(),0.6); add(26.2,sparkle(),0.6)
add(28.2,tone(523,0.5),0.3); add(28.6,tone(659,0.5),0.3); add(29.0,tone(784,0.8),0.3); add(30.0,snore(3.0),0.35); add(33.5,sparkle(),0.4)
# 잔잔한 BGM
t = tt(35); bgm = sum(np.sin(2*np.pi*f*t)*0.04 for f in (262,330,392)) * (0.7+0.3*np.sin(2*np.pi*0.2*t)); au += bgm.astype(np.float32)
au = np.clip(au/ max(1.0, np.abs(au).max()/0.9), -1, 1)
with wave.open(str(OUT/"sfx.wav"),"wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((au*32767).astype("<i2").tobytes())
# 내레이션(TTS, edge SunHi) — 정식 QA 게이트(STT 대조)용. 컷 시작 +0.2초에 배치
NARR = ["퇴근하면 지쳐요", "욕실 문을 열었더니 또 곰팡이가 보여요", "락스 냄새도 휴지 팩도 생각만 해도 스트레스예요",
        "그런데 바르기만 하면 되는 젤 타입이에요", "발라두기만 했는데 이 차이예요", "이제 마음 편하게 샤워해요",
        "곰팡이 걱정 끝, 푹 자요.|프로필에서 이십육 번 확인하세요"]
sys.path.insert(0, str(ROOT))
from ai_gateway.econ_voice import synth_mp3, to_wav
nar = np.zeros(N, dtype=np.float32); srt = []
def ts(t): h=int(t//3600); m=int(t%3600//60); sec=t%60; return f"{h:02d}:{m:02d}:{int(sec):02d},{int(round((sec-int(sec))*1000)):03d}"
for i, ((a_, b_), line) in enumerate(zip(CUTS, NARR), 1):
    t0 = a_+0.2
    for j, sent in enumerate(line.split("|")):
        mp3 = OUT/f"nar{i}_{j}.mp3"; wv = OUT/f"nar{i}_{j}.wav"
        synth_mp3(sent, mp3, voice="ko-KR-SunHiNeural", rate="+10%", pitch="+0Hz"); to_wav(mp3, wv, SR)
        with wave.open(str(wv),"rb") as w: x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32)/32768
        st = int(t0*SR)
        if st+len(x) > int(b_*SR)+(0 if i<7 else SR): raise SystemExit(f"컷{i} 내레이션이 컷 길이 초과")
        nar[st:st+len(x)] += x; srt.append((len(srt)+1, t0, t0+len(x)/SR, sent)); t0 += len(x)/SR + 0.25
au = au*0.45 + nar*1.0
au = np.clip(au/ max(1.0, np.abs(au).max()/0.9), -1, 1)
with wave.open(str(OUT/"sfx.wav"),"wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((au*32767).astype("<i2").tobytes())
final = OUT/"minirabbit_bath26_test_35s.mp4"
subprocess.run(["ffmpeg","-y","-loglevel","error","-i",str(OUT/"silent.mp4"),"-i",str(OUT/"sfx.wav"),"-c:v","copy","-c:a","aac","-b:a","160k","-shortest",str(final)], check=True)
print(final)

(OUT/"minirabbit_bath26_test_35s.srt").write_text("\n".join(f"{i}\n{ts(a_)} --> {ts(b_)}\n{t}\n" for i,a_,b_,t in srt), encoding="utf-8")
(OUT/"minirabbit_bath26_test_35s.script.txt").write_text(" ".join(NARR).replace("|"," ")+"\n", encoding="utf-8")
