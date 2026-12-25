"""gemma4 비전 심판(0원, 로컬 ollama). 과노출·명백 결함 1차 판정 훅."""
from __future__ import annotations
import base64, io, json, time, urllib.request
from pathlib import Path

MODELS = ("gemma4:12b", "qwen3-vl:8b")
PROMPT = """You are an independent visual QA judge for a 3D Blender render. You have NOT seen the code.
Check ONLY: (1) objects floating above the floor (levitation), (2) shadow direction inconsistent with key light,
(3) overexposed/blown highlights, (4) camera blocked by geometry.
Reply with JSON only: {"verdict":"PASS|FAIL","defects":[{"type":"levitation|shadow|overexposed|camera_blocked","where":"short","severity":1-3,
"fix":{"target":"object/material/light name or kind","code_hint":"which bpy lines to change (approx line count) and how"}}]}"""

def overexposed_ratio(img, thr: int = 250) -> float:
    """255 근처 픽셀 비율(acceptance.overexposed_ratio 측정값)."""
    from PIL import Image
    im = Image.open(img).convert("L"); h = im.histogram()
    return sum(h[thr:]) / max(1, im.width * im.height)

def _b64(path, w=768) -> str:
    from PIL import Image
    im = Image.open(path).convert("RGB"); im.thumbnail((w, w))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()

def ask(model: str, img, host: str = "http://localhost:11434", prompt: str | None = None):
    body = {"model": model, "stream": False, "format": "json", "options": {"temperature": 0},
            "messages": [{"role": "user", "content": prompt or PROMPT, "images": [_b64(img)]}]}
    req = urllib.request.Request(host + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        out = json.load(r)["message"]["content"]
    return out, round(time.time() - t, 1)

def judge_image(img, out: Path | None = None, models=MODELS, ask_fn=ask, prompt: str | None = None) -> dict:
    """이미지 1장 판정. 모델 폴백, 실패 시 verdict=ERROR(통과로 속이지 않음)."""
    rep = {"image": str(img), "overexposed_ratio": round(overexposed_ratio(img), 5), "attempts": [], "verdict": "ERROR"}
    for model in models:
        try:
            raw, s = ask_fn(model, img) if prompt is None else ask_fn(model, img, prompt=prompt)
            parsed = json.loads(raw)
            rep["attempts"].append({"model": model, "ok": True, "sec": s})
            rep["judge_model"] = model; rep["report"] = parsed
            rep["verdict"] = parsed.get("verdict", "ERROR")
            break
        except Exception as e:
            rep["attempts"].append({"model": model, "ok": False, "reason": f"{type(e).__name__}: {str(e)[:200]}"})
    if out:
        Path(out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep

if __name__ == "__main__":
    import sys
    print(json.dumps(judge_image(sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 else None), ensure_ascii=False)[:1500])
