"""CEVR 식 독립 심판: 코드/작성자 컨텍스트 없이 이미지만 보고 판정 → 수정 지시 JSON."""
import base64, io, json, sys, time, urllib.request
from pathlib import Path
from PIL import Image

PROMPT = """You are an independent visual QA judge for a 3D Blender render. You have NOT seen the code.
Check ONLY: (1) objects floating above the floor (levitation), (2) shadow direction inconsistent with key light,
(3) overexposed/blown highlights, (4) camera blocked by geometry.
Reply with JSON only: {"verdict":"PASS|FAIL","defects":[{"type":"levitation|shadow|overexposed|camera_blocked","where":"short","severity":1-3,
"fix":{"target":"object/material/light name or kind","code_hint":"which bpy lines to change (approx line count) and how"}}]}"""

def b64(path, w=768):
    im = Image.open(path).convert("RGB"); im.thumbnail((w, w))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=85); return base64.b64encode(buf.getvalue()).decode()

def ask(model, img, turn_note=""):
    body = {"model": model, "stream": False, "format": "json", "options": {"temperature": 0},
            "messages": [{"role": "user", "content": PROMPT + turn_note, "images": [b64(img)]}]}
    req = urllib.request.Request("http://localhost:11434/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        out = json.load(r)["message"]["content"]
    return out, round(time.time() - t, 1)

if __name__ == "__main__":
    img, outp = sys.argv[1], Path(sys.argv[2])
    rep = {"image": img, "attempts": []}
    for model in ("gemma4:12b", "qwen3-vl:8b"):
        try:
            raw, s = ask(model, img)
            parsed = json.loads(raw)
            rep["attempts"].append({"model": model, "ok": True, "sec": s}); rep["judge_model"] = model; rep["report"] = parsed
            break
        except Exception as e:
            rep["attempts"].append({"model": model, "ok": False, "reason": f"{type(e).__name__}: {str(e)[:200]}"})
    outp.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False)[:1500])
