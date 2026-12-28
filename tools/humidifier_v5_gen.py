"""가습기 v5 정적 사진 생성(ComfyUI flux-schnell). python tools/humidifier_v5_gen.py [키...] [--seed-add N]"""
import json, sys, time, urllib.request, urllib.parse
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs/blog_drafts/assets/v5"
C = "http://127.0.0.1:8188"
REAL = ("candid smartphone photo, shot on iPhone, natural window light, slightly uneven white balance, mild noise, "
        "everyday lived-in home, no people, no hands, no glass, no cup, no pouring water, no text, no letters, no logo")
P = {
 "s2": "a clean white humidifier with a large clear water tank standing alone on an otherwise empty plain wooden desk in a child's room, only the humidifier on the desk, plain wall behind, soft daylight, " + REAL,
 "s3": "a white humidifier water tank and a small plain wooden cleaning brush with a smooth blank handle lying on the stainless steel sink edge, nothing else, " + REAL,
 "s4": "extreme close-up filling the whole frame with the matte white plastic front of a humidifier, one round dial knob and one tiny indicator light, blank unmarked surface, blurred plain background, " + REAL,
}
def run(key, seed, w=1152, h=864):
    wf = json.load(open(ROOT/"tools/flux_schnell_t2i_api.json", encoding="utf8"))
    wf["2"]["inputs"]["text"] = P[key]; wf["4"]["inputs"].update(width=w, height=h)
    wf["5"]["inputs"]["seed"] = seed; wf["7"]["inputs"]["filename_prefix"] = f"shorts/hv5_{key}"
    r = urllib.request.urlopen(urllib.request.Request(C+"/prompt", json.dumps({"prompt": wf}).encode(), {"Content-Type":"application/json"}), timeout=20)
    pid = json.load(r)["prompt_id"]
    for _ in range(240):
        h_ = json.load(urllib.request.urlopen(f"{C}/history/{pid}", timeout=10))
        if pid in h_:
            im = h_[pid]["outputs"]["7"]["images"][0]
            q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im["subfolder"], "type": im["type"]})
            data = urllib.request.urlopen(f"{C}/view?{q}", timeout=30).read()
            OUT.mkdir(parents=True, exist_ok=True)
            p = OUT / f"{key}_{seed}.png"; p.write_bytes(data); return p
        time.sleep(2)
    raise TimeoutError(key)
if __name__ == "__main__":
    a = sys.argv[1:]; add = 0
    if "--seed-add" in a: i = a.index("--seed-add"); add = int(a[i+1]); a = a[:i]+a[i+2:]
    for k in (a or P):
        print(run(k, 5100 + add + int(k[1:])))
