"""전세난 S1 r4: PIP 창에 서울 고가 아파트 실사 4컷(사진 3종)을 크로스페이드+미세 줌으로 순환. 시안 r3 레이아웃 재사용.
출처(Wikimedia Commons): Mok-dong Hyperion(PD) · Samsung Tower Palace/Yangjaecheon 1·3(CC BY-SA 4.0) · Lotte Castle Gold seen from Lotte World Tower(CC BY-SA 4.0)"""
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
import jeonse_s1_pip_build as b3

R = Path(__file__).resolve().parents[1]
DL = R / "work/jeonse_r4/dl"
# (파일, 세로 앵커 0=위 1=아래) 순서: 강남 타워팰리스 → 잠실 롯데캐슬골드 → 목동 하이페리온 → 타워팰리스
SLOTS = [("p2.jpg", .30), ("p4.jpg", .45), ("p1.jpg", .15), ("p3.jpg", .30)]
XF = 15   # 크로스페이드 프레임(0.5초)
X, Y, W, H, RAD, BW = b3.X, b3.Y, b3.W, b3.H, b3.RAD, b3.BW


def build(wd, line, n, fps):
    wd.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1080, "height": 1920})
        pg.set_content(b3._base_html(line), wait_until="load")
        pg.wait_for_timeout(200)
        pg.screenshot(path=str(wd / "base.png"))
        pg.set_content(b3._top_html(), wait_until="load")
        pg.screenshot(path=str(wd / "top.png"), omit_background=True)
        br.close()
    iw, ih = W - 2 * BW, H - 2 * BW
    mk = Image.new("L", (iw, ih), 0)
    ImageDraw.Draw(mk).rounded_rectangle((0, 0, iw - 1, ih - 1), radius=RAD - BW, fill=255)
    mk.save(wd / "mask.png")
    k = len(SLOTS)
    ns = -(-(n + (k - 1) * XF) // k)
    for i, (f, ay) in enumerate(SLOTS):
        im = Image.open(DL / f).convert("RGB")
        ch = round(im.width * ih / iw)
        y0 = round((im.height - ch) * ay)
        im.crop((0, y0, im.width, y0 + ch)).resize((3600, round(3600 * ih / iw)), Image.LANCZOS).save(wd / f"ph{i}.jpg", quality=95)
    inp, flt = [], []
    for i in range(k):
        inp += ["-loop", "1", "-framerate", str(fps), "-t", f"{ns / fps:.4f}", "-i", wd / f"ph{i}.jpg"]
        z = f"1+0.08*on/{ns}" if i % 2 == 0 else f"1.08-0.08*on/{ns}"
        flt.append(f"[{i}:v]zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={iw}x{ih}:fps={fps},format=yuv420p,settb=1/{fps}[z{i}]")
    last = "z0"
    for i in range(1, k):
        flt.append(f"[{last}][z{i}]xfade=transition=fade:duration={XF / fps:.4f}:offset={i * (ns - XF) / fps:.4f}[xf{i}]")
        last = f"xf{i}"
    inp += ["-loop", "1", "-framerate", str(fps), "-i", wd / "base.png", "-loop", "1", "-framerate", str(fps), "-i", wd / "mask.png",
            "-loop", "1", "-framerate", str(fps), "-i", wd / "top.png"]
    flt.append(f"[{last}]format=rgba[ph];[{k + 1}:v]format=gray[mk];[ph][mk]alphamerge[pm];"
               f"[{k}:v][pm]overlay={X + BW}:{Y + BW}:format=auto[a];[a][{k + 2}:v]overlay=0:0:format=auto,format=yuv420p[o]")
    out = wd / "s1.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", *map(str, inp), "-filter_complex", ";".join(flt), "-map", "[o]",
                    "-frames:v", str(n), "-r", str(fps), "-c:v", "libx264", "-crf", "12", "-preset", "fast", out],
                   check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return out
