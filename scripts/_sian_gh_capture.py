import subprocess, sys, time, json
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image, ImageStat
D = Path("D:/shorts_preview/sian_20261227_gh_reverse_api")
out = sys.argv[1]
ts = [1.5, 9, 13, 20, 26, 35, 41, 46, 52, 58]
srv = subprocess.Popen([sys.executable, "-m", "http.server", "8811", "--bind", "127.0.0.1"], cwd=D, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.5)
frames = []
try:
    with sync_playwright() as p:
        br = p.chromium.launch(); pg = br.new_page(viewport={"width": 540, "height": 960})
        errs = []
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto("http://127.0.0.1:8811/index.html?aspect=9:16&capture=1"); pg.wait_for_timeout(1500)
        pg.evaluate("document.fonts.ready"); print("errors", errs, "STAGE", pg.evaluate("!!window.STAGE"))
        for t in ts:
            pg.evaluate(f"window.seekTo({t})"); pg.wait_for_timeout(250)
            f = D / f"_f{t}.png"; pg.locator("canvas").first.screenshot(path=str(f)); frames.append(f)
        br.close()
finally:
    srv.terminate()
ims = [Image.open(f).convert("RGB") for f in frames]
for t, im in zip(ts, ims): print(t, [round(x) for x in ImageStat.Stat(im).mean], [round(x) for x in ImageStat.Stat(im).stddev])
h = 640; ims = [i.resize((int(i.width * h / i.height), h)) for i in ims]
cols = 5; w = ims[0].width
sheet = Image.new("RGB", (cols * w, 2 * h))
for i, im in enumerate(ims): sheet.paste(im, ((i % cols) * w, (i // cols) * h))
sheet.save(D / out, quality=90); m = ImageStat.Stat(sheet).mean; print(out, sheet.size, m)
for f in frames: f.unlink()
