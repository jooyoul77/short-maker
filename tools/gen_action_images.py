"""액션 구도 후보 이미지를 FLUX schnell 로 뽑는다 (Phase 22 실험용).
킷 자산(assets/·kits/ project.json)은 건드리지 않고 output/_ab/action_<시각>/ 에만 쓴다.
이미지 게이트(밝기·블러·OCR 글자) 결과도 같이 기록한다. 결과: images.json ([{label,path,gate}…])."""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PRODUCT = "white plastic microwave ramen cooker bowl with a vented lid"
TAIL = "vertical 9:16, photorealistic, stable product shape, no text, no letters, no words, no signage"
CANDIDATES = [
    ("hand_lid", 20261203,
     f"A close-up of a person's hand lifting the vented lid of a {PRODUCT}, steam rising from the hot ramen noodles inside, "
     f"bright modern kitchen counter, soft warm daylight, {TAIL}"),
    ("chopsticks", 20261204,
     f"Wooden chopsticks lifting a bundle of ramen noodles out of a {PRODUCT}, thick steam rising, noodles hanging in mid-air, "
     f"bright modern kitchen, soft warm daylight, shallow depth of field, {TAIL}"),
    ("hand_handle", 20261205,
     f"A hand holding the handle of a {PRODUCT} with the lid slightly open, steam curling up over the ramen noodles, "
     f"kitchen counter, soft warm daylight, {TAIL}"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    os.environ["SHORTS_CK_ATTENTION"] = "0"
    from studio import worker as W
    from studio.pipeline import image as I
    from studio.pipeline import image_gate as G
    out = Path(args.out) if args.out else ROOT / "output" / "_ab" / f"action_{_dt.datetime.now():%Y%m%d_%H%M}"
    out = out if out.is_absolute() else ROOT / out
    out.mkdir(parents=True, exist_ok=True)
    W.ensure_comfy(open(out / "worker_ensure.log", "a", encoding="utf-8"))
    wf0 = json.loads(I.WORKFLOW.read_text(encoding="utf-8"))
    res = []
    for label, seed, prompt in CANDIDATES:
        t0 = time.time()
        try:
            wf = I.patch_workflow(wf0, prompt, seed, I.W, I.H)
            W.comfy_free()
            pid = I.http_json("/prompt", {"prompt": wf})["prompt_id"]
            dl = time.time() + 600
            while time.time() < dl:
                h = I.http_json(f"/history/{pid}")
                if pid in h and h[pid].get("outputs"):
                    break
                time.sleep(2)
            else:
                raise RuntimeError("이미지 생성 타임아웃")
            im = next(i for o in h[pid]["outputs"].values() for i in o.get("images", []))
            q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")})
            dst = out / f"{label}.png"
            dst.write_bytes(urllib.request.urlopen(f"{I.COMFY}/view?{q}", timeout=60).read())
            gate = G.check_image(dst)
            g = {k: gate.get(k) for k in ("ok", "reasons", "mean", "std", "lap_var", "ocr")}
            rel = str(dst.relative_to(ROOT)) if str(dst).startswith(str(ROOT)) else str(dst)
            res.append({"label": label, "path": rel, "seed": seed, "prompt": prompt, "gate": g, "seconds": round(time.time() - t0, 1)})
            print(f"[gen] {label} 저장 {rel} gate_ok={g['ok']} {g['reasons']} {res[-1]['seconds']}s", flush=True)
        except Exception as e:   # noqa: BLE001
            print(f"[gen] {label} 실패: {e}", flush=True)
    W.comfy_free()
    (out / "images.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[gen] images.json: {out / 'images.json'} ({len(res)}장)", flush=True)


if __name__ == "__main__":
    main()
