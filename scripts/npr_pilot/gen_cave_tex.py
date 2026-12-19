"""동굴 돌집용 ComfyUI 수채 텍스처 6장 (gen_tex.py 복사본). 사용: python gen_tex.py <outdir>"""
import json, sys, time, urllib.request, shutil, os
H = "http://127.0.0.1:8188"
OUT = sys.argv[1]
COMFY_OUT = "D:/ComfyUI/ComfyUI_windows_portable/ComfyUI/output"
CK = "Realistic_Vision_V5.1_fp16-no-ema.safetensors"
NEG = "photo, realistic, 3d render, text, watermark, people, objects, border, frame, perspective, dark, noisy"
JOBS = {
 "cave_stone": "flat watercolor painting of rough cave stone wall, hand painted rocks, studio ghibli background art, soft gouache brush strokes, warm grey and ochre with lavender shadows, paper texture, seamless pattern",
 "cave_plaster": "flat watercolor wash of old cream plaster wall inside a cottage, studio ghibli background painting, warm cream and pale sand, soft brush strokes, paper grain, seamless pattern",
 "cave_quilt": "flat top-down watercolor painting of a cozy patchwork quilt, soft squares in muted red mustard and teal, studio ghibli style, hand painted, paper texture, seamless pattern",
 "cave_book": "flat watercolor painting of worn leather book cloth texture, hand painted, studio ghibli style, deep red brown, soft brush strokes, paper grain, seamless pattern",
 "cave_ground": "flat top-down watercolor painting of packed earth path with small pebbles, studio ghibli background art, warm ochre and sienna, soft brush strokes, paper texture, seamless pattern",
 "cave_grass": "flat top-down watercolor painting of soft meadow grass, studio ghibli background art, muted sage green and yellow green, gouache brush strokes, paper texture, seamless pattern",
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
