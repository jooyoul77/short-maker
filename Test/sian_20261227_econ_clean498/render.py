import sys, subprocess, time
from pathlib import Path
from playwright.sync_api import sync_playwright
D=Path(r"D:/shorts_preview/sian_20261227_econ_live_v3"); DUR=57.92; FPS=30; N=int(DUR*FPS)
out=Path(sys.argv[1]); only=int(sys.argv[2]) if len(sys.argv)>2 else None
ff=subprocess.Popen(["ffmpeg","-hide_banner","-y","-loglevel","error","-f","image2pipe","-framerate",str(FPS),"-c:v","mjpeg","-i","-","-i",str(D/"voice_sian_clean.mp3"),
 "-c:v","libx264","-pix_fmt","yuv420p","-crf","18","-preset","medium","-r",str(FPS),"-c:a","aac","-b:a","192k","-shortest","-movflags","+faststart",str(out)],stdin=subprocess.PIPE)
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1080,"height":1920})
    pg.goto((D/"index.html").as_uri()+"?cap"); pg.wait_for_timeout(1500)
    pg.evaluate("document.getElementById('au').pause()")
    t0=time.time()
    for f in range(N):
        t=f/FPS
        pg.evaluate(f"capT={t}")
        if f in (0,) or f%90==0: pg.wait_for_timeout(60)
        ff.stdin.write(pg.screenshot(type="jpeg",quality=95))
        if f%150==0: print(f,N,round(time.time()-t0),flush=True)
    b.close()
ff.stdin.close(); ff.wait(); print("done",out)
