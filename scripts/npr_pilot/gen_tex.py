"""ComfyUI(API)로 지브리 수채화풍 텍스처 생성. 사용: python gen_tex.py <outdir>"""
import json, sys, time, urllib.request, shutil, os
H = "http://127.0.0.1:8188"
OUT = sys.argv[1]
COMFY_OUT = "D:/ComfyUI/ComfyUI_windows_portable/ComfyUI/output"
CK = "Realistic_Vision_V5.1_fp16-no-ema.safetensors"
NEG = "photo, realistic, 3d render, text, watermark, people, objects, border, frame, perspective, dark, noisy"
JOBS = {
 "wood": "flat top-down watercolor painting of warm wooden planks, hand painted wood grain, studio ghibli background art style, soft brush strokes, paper texture, warm brown ochre, seamless pattern",
 "wall": "flat watercolor wash wallpaper texture, studio ghibli background painting, soft cream and pale peach, subtle brush strokes, paper grain, seamless pattern",
 "fabric": "flat top-down watercolor painting of a cozy linen cloth with soft woven checks, studio ghibli style, muted teal and cream, paper texture, seamless pattern",
}
def post(p, d):
    r = urllib.request.Request(H+p, json.dumps(d).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r))
for i,(k,pos) in enumerate(JOBS.items()):
    g = {"1":{"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":CK}},
     "2":{"class_type":"CLIPTextEncode","inputs":{"text":pos,"clip":["1",1]}},
     "3":{"class_type":"CLIPTextEncode","inputs":{"text":NEG,"clip":["1",1]}},
     "4":{"class_type":"EmptyLatentImage","inputs":{"width":768,"height":768,"batch_size":1}},
     "5":{"class_type":"KSampler","inputs":{"model":["1",0],"positive":["2",0],"negative":["3",0],"latent_image":["4",0],"seed":7+i,"steps":28,"cfg":6.5,"sampler_name":"dpmpp_2m","scheduler":"karras","denoise":1}},
     "6":{"class_type":"VAEDecode","inputs":{"samples":["5",0],"vae":["1",2]}},
     "7":{"class_type":"SaveImage","inputs":{"images":["6",0],"filename_prefix":"npr_"+k}}}
    pid = post("/prompt", {"prompt": g})["prompt_id"]
    while True:
        h = json.load(urllib.request.urlopen(f"{H}/history/{pid}"))
        if pid in h: break
        time.sleep(1)
    f = h[pid]["outputs"]["7"]["images"][0]
    shutil.copy(os.path.join(COMFY_OUT, f.get("subfolder",""), f["filename"]), os.path.join(OUT, k+".png"))
    print(k, "ok")
