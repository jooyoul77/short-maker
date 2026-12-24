"""OmniParser 1회 실행 CLI (omniparser 전용 venv 에서 실행). 사용: omni_cli.py <png> <out.json>"""
import sys, os, json, base64, io, types, time
from pathlib import Path
REPO = Path(__file__).resolve().parents[1] / "deskdive" / "omniparser" / "repo"
sys.path.insert(0, str(REPO)); os.chdir(REPO)
from PIL import Image
m = types.ModuleType("paddleocr"); m.PaddleOCR = lambda *a, **k: None; sys.modules["paddleocr"] = m
from util.omniparser import Omniparser

png, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
img = Image.open(png); W, H = img.size
op = Omniparser({"som_model_path": str(REPO / "weights/icon_detect_v3/model.pt"),
                 "caption_model_name": "florence2",
                 "caption_model_path": str(REPO / "weights/icon_caption_florence"),
                 "BOX_TRESHOLD": 0.05})
buf = io.BytesIO(); img.save(buf, format="PNG")
t = time.time()
_, elems = op.parse(base64.b64encode(buf.getvalue()).decode())
els = []
for i, e in enumerate(elems):
    x1, y1, x2, y2 = e["bbox"]
    els.append({"id": i, "type": e["type"], "interactivity": e["interactivity"], "content": e["content"],
                "bbox_px": [round(x1 * W), round(y1 * H), round(x2 * W), round(y2 * H)]})
out.write_text(json.dumps({"screen": [W, H], "parse_s": round(time.time() - t, 1), "elements": els},
                          ensure_ascii=False), encoding="utf-8")
