"""전세난 S1: PIP 창에 실사 정지컷(CC0)+미세 줌을 넣은 클립 생성. 시안 r3 레이아웃 재사용."""
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
import make_jeonse_s1_pip_r3 as p3
import make_jeonse_sheet_r2 as m

R = Path(__file__).resolve().parents[1]
PHOTO = R / "work/jeonse_r3/dl/seoul_skyline.jpg"   # Wikimedia Commons, Pixabay 원본 CC0
X, Y, W, H, RAD, BW = 60, 190, 960, 540, 36, 4


def _base_html(line):
    h = p3.s1(line)
    a = h.index('<div style="position:absolute;top:190px')
    b = h.index("</div></div>", h.index("Pexels / Pixabay")) + len("</div></div>")
    pip = (f'<div style="position:absolute;top:{Y}px;left:{X}px;width:{W}px;height:{H}px;border-radius:{RAD}px;background:#101A2E;"></div>')
    h = h[:a] + pip + h[b:]
    return h.replace("▲ 카운트업 0 → 4.8", "전세지수 104.5 → 109.5")


def _top_html():
    return ('<html><body style="margin:0;background:transparent;width:1080px;height:1920px;position:relative;">'
            f'<div style="position:absolute;top:{Y}px;left:{X}px;width:{W - 2 * BW}px;height:{H - 2 * BW}px;border-radius:{RAD}px;'
            f'border:{BW}px solid #f6cf55;box-shadow:0 0 40px rgba(246,207,85,.25);overflow:hidden;">'
            '<div style="position:absolute;inset:0;background:linear-gradient(transparent 60%,rgba(11,18,32,.75));"></div>'
            '<div style="position:absolute;top:18px;left:20px;background:#ff3b30;color:#fff;font:700 28px \'Malgun Gothic\';'
            'padding:4px 16px;border-radius:8px;">● LIVE</div></div></body></html>')


def build(wd, line, n, fps):
    wd.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1080, "height": 1920})
        pg.set_content(_base_html(line), wait_until="load")
        pg.wait_for_timeout(200)
        pg.screenshot(path=str(wd / "base.png"))
        pg.set_content(_top_html(), wait_until="load")
        pg.screenshot(path=str(wd / "top.png"), omit_background=True)
        br.close()
    iw, ih = W - 2 * BW, H - 2 * BW
    mk = Image.new("L", (iw, ih), 0)
    ImageDraw.Draw(mk).rounded_rectangle((0, 0, iw - 1, ih - 1), radius=RAD - BW, fill=255)
    mk.save(wd / "mask.png")
    im = Image.open(PHOTO).convert("RGB")
    cw = int(im.height * iw / ih)
    x0 = (im.width - cw) // 2
    im.crop((x0, 0, x0 + cw, im.height)).resize((3600, round(3600 * ih / iw)), Image.LANCZOS).save(wd / "photo.jpg", quality=95)
    out = wd / "s1.mp4"
    zp = f"zoompan=z='1+0.08*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={iw}x{ih}:fps={fps}"
    flt = (f"[1:v]{zp},format=rgba[ph];[2:v]format=gray[mk];[ph][mk]alphamerge[pm];"
           f"[0:v][pm]overlay={X + BW}:{Y + BW}:format=auto[a];[a][3:v]overlay=0:0:format=auto,format=yuv420p[o]")
    subprocess.run(["ffmpeg", "-hide_banner", "-y", "-loop", "1", "-framerate", str(fps), "-i", wd / "base.png",
                    "-loop", "1", "-framerate", str(fps), "-i", wd / "photo.jpg",
                    "-loop", "1", "-framerate", str(fps), "-i", wd / "mask.png",
                    "-loop", "1", "-framerate", str(fps), "-i", wd / "top.png",
                    "-filter_complex", flt, "-map", "[o]", "-frames:v", str(n), "-r", str(fps),
                    "-c:v", "libx264", "-crf", "12", "-preset", "fast", out],
                   check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return out
