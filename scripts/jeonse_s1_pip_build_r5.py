"""전세난 S1 r5: PIP 창에 공용 B-roll(apt_canyon_flythrough_v1.mp4)을 핑퐁 루프+미세 줌으로 재생. 레이아웃은 r3/r4와 동일."""
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
import jeonse_s1_pip_build as b3

R = Path(__file__).resolve().parents[1]
BROLL = R / "assets/broll/apt_canyon_flythrough_v1.mp4"
X, Y, W, H, RAD, BW = b3.X, b3.Y, b3.W, b3.H, b3.RAD, b3.BW


def run(*a):
    subprocess.run(["ffmpeg", "-hide_banner", "-y", *map(str, a)], check=True, capture_output=True,
                   text=True, encoding="utf-8", errors="replace")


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
    # 핑퐁 루프(정+역) 1사이클, 창 비율로 cover 크롭 후 2배 업스케일
    pp = wd / "pingpong.mp4"
    run("-i", BROLL, "-filter_complex",
        f"[0:v]fps={fps},scale={iw * 2}:{ih * 2}:force_original_aspect_ratio=increase,crop={iw * 2}:{ih * 2},split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1:a=0,format=yuv420p[o]",
        "-map", "[o]", "-c:v", "libx264", "-crf", "10", "-preset", "fast", pp)
    z = f"1+0.06*on/{n}"
    run("-stream_loop", "-1", "-i", pp, "-loop", "1", "-framerate", fps, "-i", wd / "base.png",
        "-loop", "1", "-framerate", fps, "-i", wd / "mask.png", "-loop", "1", "-framerate", fps, "-i", wd / "top.png",
        "-filter_complex",
        f"[0:v]zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={iw}x{ih}:fps={fps},format=rgba[ph];"
        f"[2:v]format=gray[mk];[ph][mk]alphamerge[pm];[1:v][pm]overlay={X + BW}:{Y + BW}:format=auto[a];"
        f"[a][3:v]overlay=0:0:format=auto,format=yuv420p[o]",
        "-map", "[o]", "-frames:v", n, "-r", fps, "-c:v", "libx264", "-crf", "12", "-preset", "fast", wd / "s1.mp4")
    return wd / "s1.mp4"
