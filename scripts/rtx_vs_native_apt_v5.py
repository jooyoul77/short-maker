"""apt_living_v5: 720p 저샘플 + RTX Video SR 4K  vs  네이티브 1080p 256spp 비교 (로컬 전용, 업로드 없음).
사용: studio\\.venv\\Scripts\\python.exe scripts/rtx_vs_native_apt_v5.py render|sr|sheet [--telegram]
기존 v5 산출물은 건드리지 않고 D:\\shorts_preview\\apt_living_v5_rtx\\ 에만 쓴다."""
import json, os, subprocess, sys, threading, time, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
OUT = r"D:\shorts_preview\apt_living_v5_rtx"; os.makedirs(OUT, exist_ok=True)
COMFY_PY = r"D:\ComfyUI\ComfyUI_windows_portable\python_embeded\python.exe"
SRC = os.path.join(HERE, "mbuild_apt_living_real_v5.py")

def vram_peak(stop, box):
    while not stop.is_set():
        try:
            v = int(subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True).split()[0])
            box[0] = max(box[0], v)
        except Exception: pass
        time.sleep(1)

def run_render(tag, res, samples):
    import mbuild_apt_living_real_v5 as V5
    V5.OUT = os.path.join(OUT, "_" + tag); os.makedirs(V5.OUT, exist_ok=True)
    stop = threading.Event(); box = [0]; th = threading.Thread(target=vram_peak, args=(stop, box), daemon=True); th.start()
    t = time.time(); rc = V5.launcher(["still", "--samples", str(samples), "--res", res]); dt = time.time() - t
    stop.set(); th.join(2)
    dst = os.path.join(OUT, f"{tag}.png"); shutil.copy(os.path.join(V5.OUT, "living_v5_hero.png"), dst)
    return {"tag": tag, "res": res, "samples": samples, "rc": rc, "seconds": round(dt, 1), "vram_peak_mib": box[0]}

def sr():
    code = r'''
import sys, time, torch, numpy as np, nvvfx
from PIL import Image
src, dst = sys.argv[1], sys.argv[2]
im = np.asarray(Image.open(src).convert("RGB")).astype("float32")/255.0
x = torch.from_numpy(im).permute(2,0,1).contiguous().cuda()
h, w = x.shape[1:]; torch.cuda.reset_peak_memory_stats(); t = time.time()
with nvvfx.VideoSuperRes(quality=nvvfx.QualityLevel.ULTRA, device=0) as v:
    v.output_width, v.output_height = 3840, 2160; v.load()
    o = v.run(x).image
    y = torch.from_dlpack(o).clone().float().cpu()
torch.cuda.synchronize(); dt = time.time() - t
a = (y.clamp(0,1).permute(1,2,0).numpy()*255).astype("uint8"); Image.fromarray(a).save(dst)
print("SR_SEC", round(dt,2), "TORCH_PEAK_MIB", round(torch.cuda.max_memory_allocated()/2**20), a.shape)
'''
    p = os.path.join(OUT, "_sr.py"); open(p, "w").write(code)
    r = subprocess.run([COMFY_PY, "-I", p, os.path.join(OUT, "r720.png"), os.path.join(OUT, "r720_sr4k.png")], capture_output=True, text=True)
    print(r.stdout[-500:], r.stderr[-1500:]); return r.stdout.strip().splitlines()[-1] if r.returncode == 0 else "FAIL"

def sheet(tele):
    from PIL import Image, ImageDraw, ImageFont
    m = json.load(open(os.path.join(OUT, "metrics.json"), encoding="utf-8"))
    ft = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 40)
    W, H = 1600, 900; im = Image.new("RGB", (W*2, H), (15,15,15))
    items = [(os.path.join(OUT, "r720_sr4k.png"), f"720p {m['r720']['samples']}spp {m['r720']['seconds']}s + RTX SR 4K {m.get('sr_sec','?')}s"),
             (os.path.join(OUT, "r1080.png"), f"native 1080p 256spp {m['r1080']['seconds']}s")]
    d = ImageDraw.Draw(im)
    for i, (p, t) in enumerate(items):
        im.paste(Image.open(p).convert("RGB").resize((W, H), Image.LANCZOS), (i*W, 0)); d.text((i*W+20, 16), t, font=ft, fill=(255,255,255), stroke_width=4, stroke_fill=(0,0,0))
    out = os.path.join(OUT, "apt_living_v5_rtx_vs_native.jpg"); im.save(out, quality=90)
    # 디테일 크롭 (중앙 800x450 @4K 기준 동일 영역)
    a = Image.open(os.path.join(OUT, "r720_sr4k.png")).convert("RGB"); b = Image.open(os.path.join(OUT, "r1080.png")).convert("RGB").resize(a.size, Image.LANCZOS)
    box = (1400, 800, 2200, 1250); c = Image.new("RGB", (1600, 450)); c.paste(a.crop(box), (0, 0)); c.paste(b.crop(box), (800, 0)); c.save(os.path.join(OUT, "crop_detail.jpg"), quality=92)
    print("SHEET", out)
    if tele:
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools")); import telegram_notify as tn, urllib.request
        from pathlib import Path
        tok, cid = tn._creds()
        cap = (f"apt_living_v5 RTX Video SR vs 네이티브 (로컬 전용·업로드 없음)\n720p {m['r720']['samples']}spp {m['r720']['seconds']}s(VRAM {m['r720']['vram_peak_mib']}MiB)+SR {m.get('sr_sec')}\n"
               f"1080p 256spp {m['r1080']['seconds']}s(VRAM {m['r1080']['vram_peak_mib']}MiB)")
        body, ct = tn._multipart({"chat_id": cid, "caption": cap}, "photo", Path(out))
        print("telegram", urllib.request.urlopen(urllib.request.Request(tn.API.format(token=tok, method="sendPhoto"), data=body, headers={"Content-Type": ct}), timeout=60).status)

if __name__ == "__main__":
    mp = os.path.join(OUT, "metrics.json"); m = json.load(open(mp)) if os.path.exists(mp) else {}
    cmd = sys.argv[1]
    if cmd == "render":
        m["r720"] = run_render("r720", "1280x720", 64); json.dump(m, open(mp, "w"), indent=1)
        m["r1080"] = run_render("r1080", "1920x1080", 256)
    elif cmd == "sr": m["sr_sec"] = sr()
    elif cmd == "sheet": sheet("--telegram" in sys.argv)
    json.dump(m, open(mp, "w"), indent=1, ensure_ascii=False); print(json.dumps(m, ensure_ascii=False))
