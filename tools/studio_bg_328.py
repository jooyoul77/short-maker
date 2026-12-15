"""studio_bg_328 — '경제 뉴스룸 스튜디오' 배경 시안 6장(모델 2종 x 콘셉트 3종).

  python tools/studio_bg_328.py --all | --model flux1_schnell|z_image_turbo [--concept a|b|c]
                                [--dry-run] [--force] [--selftest]
종료 코드: 0 6장 확보 / 3 일부만 / 4 생성 실패 / 2 인자·모델 없음
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

OUT_DIR = ROOT / "rendered" / "studio_328"
DRIVE_DIR = Path(r"G:\내 드라이브") / "shorts-queue" / "studio_328"
COMFY = "http://127.0.0.1:8188"
MODELS = ("flux1_schnell", "z_image_turbo")
W, H = 1344, 768

STYLE = ("photorealistic architectural interior photograph of an empty television news studio, 35mm lens, f/5.6, "
         "deep navy and bronze-gold palette, soft cinematic lighting, gentle film grain, wide 16:9 composition, "
         "the middle band of the frame stays calm and evenly toned so graphics can sit on top, "
         "no people, no person, no hands, no faces, no text, no letters, no numbers, no logos, no watermark")
NEG = ("people, person, man, woman, anchor, presenter, reporter, hands, fingers, faces, human silhouette, "
       "text, letters, numbers, korean text, japanese text, chinese text, english text, signage, on-screen graphics, "
       "watermark, logo, caption, subtitle, blurry, low quality, distorted, warped, cluttered, messy cables, "
       "bright white wall, busy pattern, oversaturated, cartoon, illustration, 3d render")
CONCEPTS = {
    "a": "skyscraper window studio: a floor-to-ceiling glass wall across the left and back of the set shows a distant Asian "
         "financial district skyline at night with warm scattered window lights, a sleek dark navy anchor desk with a thin "
         "brushed-gold edge sits low in the frame, empty immaculately tidy desk, cool blue ambient light with soft gold "
         "accents, polished dark floor with a faint reflection",
    "b": "led wall briefing studio: a large gently curved LED video wall behind the desk glows with soft abstract financial "
         "chart bands and thin rising lines that blur into smooth gradients, no readable characters on the wall, a slim dark "
         "lectern at the right edge, matte charcoal floor with a faint reflection, even softbox lighting from above, "
         "restrained trustworthy public-broadcaster mood, cool white and deep navy with a faint gold rim light",
    "c": "economy studio interior: deep navy acoustic wall panels with vertical bronze slats, soft indirect cove lighting "
         "along the ceiling, a low dark wood console along the bottom edge, an out-of-focus window with city lights at the "
         "far right, warm bronze rim light, very low contrast and eye-friendly, most of the middle of the frame is a plain "
         "dark gradient with nothing distracting",
}
SEEDS = {"a": 3281, "b": 3282, "c": 3283}  # 두 모델에 같은 seed = 동일 조건 비교


def build_prompt(k: str) -> str:
    return f"{CONCEPTS[k]}, {STYLE}"


def final_name(concept: str, model: str, seed: int) -> str:
    return f"studio328_{concept}_{model}_{seed}_1920x1080.png"


def cover_fit(im, tw: int = 1920, th: int = 1080):
    from PIL import Image
    im = im.convert("RGB")
    r = max(tw / im.width, th / im.height)
    im = im.resize((max(tw, round(im.width * r)), max(th, round(im.height * r))), Image.LANCZOS)
    x, y = (im.width - tw) // 2, (im.height - th) // 2
    return im.crop((x, y, x + tw, y + th))


def comfy_free() -> None:
    try:
        req = urllib.request.Request(COMFY + "/free", data=json.dumps(
            {"unload_models": True, "free_memory": True}).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10).read()
    except Exception:
        pass


def ensure_comfy() -> bool:
    from ai_gateway.adapters.comfyui_image import ComfyImageAdapter
    ad = ComfyImageAdapter(base_url=COMFY)
    if ad.is_up():
        return True
    subprocess.Popen(["cmd", "/c", "start", "", "/min", r"D:\shorts-maker\5_start_comfyui.bat"])
    for _ in range(24):
        time.sleep(5)
        if ad.is_up():
            return True
    return False


def _is_oom(msg: str) -> bool:
    m = (msg or "").lower()
    return "out of memory" in m or "oom" in m or "allocation" in m


def measure(p: Path) -> dict:
    from PIL import Image
    d: dict = {}
    try:
        from studio.pipeline.image_gate import pixel_check, ocr_texts
        pc = pixel_check(str(p))
        d.update({"mean": pc.get("mean"), "lap_var": pc.get("lap_var"), "std": pc.get("std")})
        try:
            d["ocr"] = [t for t in (ocr_texts(str(p)) or [])]
        except Exception as e:  # 엔진 없음
            d["ocr"] = []
            d["ocr_error"] = str(e)[:80]
    except Exception as e:
        d["measure_error"] = str(e)[:120]
    im = Image.open(p).convert("L")
    band = im.crop((0, 200, im.width, 900))
    px = list(band.getdata())
    d["center_mean"] = round(sum(px) / len(px), 1)
    d["size"] = list(Image.open(p).size)
    d["mode"] = Image.open(p).mode
    return d


def needs_regen(m: dict) -> bool:
    ocr_chars = sum(len(str(t).strip()) for t in m.get("ocr", []))
    lap = m.get("lap_var")
    return ocr_chars >= 2 or (lap is not None and lap < 10)


def gen_one(concept: str, model: str, models: dict, seed: int, force: bool) -> dict:
    from PIL import Image
    from ai_gateway.router import route_and_run
    final = OUT_DIR / final_name(concept, model, seed)
    raw = OUT_DIR / f"{concept}_{model}_{seed}_raw.png"
    item = {"concept": concept, "model": model, "seed": seed, "file": final.name,
            "steps": models.get(model, {}).get("default_steps"), "status": "failed"}
    if final.exists() and not force:
        item.update(status="skipped_exists", **measure(final))
        item["bytes"] = final.stat().st_size
        return item
    w, h = W, H
    res = None
    for attempt in range(2):
        res = route_and_run("image_product", {"model": model, "prompt": build_prompt(concept), "negative": NEG,
                                              "seed": seed, "width": w, "height": h, "out_path": str(raw)}, models=list(models.values()))
        if res.get("ok"):
            break
        err = str((res.get("attempts") or [{}])[-1].get("error", ""))
        item["error"] = err[:200]
        if attempt == 0 and _is_oom(err):
            comfy_free()
            w, h = 1216, 704
            item["retry_res"] = f"{w}x{h}"
            continue
        break
    if not res or not res.get("ok"):
        return item
    r = res["result"]
    cover_fit(Image.open(raw)).save(final)
    item.update(status="ok", elapsed_sec=r.get("elapsed_sec"), peak_vram_mb=r.get("peak_vram_mb"),
                bytes=final.stat().st_size, gen_size=[w, h], **measure(final))
    item.pop("error", None)
    return item


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--model", choices=MODELS)
    ap.add_argument("--concept", choices=sorted(CONCEPTS))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        from PIL import Image
        for sz in ((500, 500), (4000, 800)):
            assert cover_fit(Image.new("RGB", sz)).size == (1920, 1080)
        assert all("no people" in build_prompt(k) for k in CONCEPTS)
        print("selftest OK")
        return 0
    if not (a.all or a.model or a.concept or a.dry_run):
        ap.print_usage()
        return 2
    models_sel = [a.model] if a.model else list(MODELS)
    concepts = [a.concept] if a.concept else sorted(CONCEPTS)

    from ai_gateway import registry
    models = {m["id"]: m for m in registry.detect_installed()}
    missing = [m for m in models_sel if not models.get(m, {}).get("installed")]
    if missing:
        print(f"[ALERT:blocked] 미설치 모델: {missing}")
        return 2
    total = len(models_sel) * len(concepts)
    if a.dry_run:
        print("models:", {m: (models[m].get("installed"), models[m].get("license"), models[m].get("default_steps")) for m in models_sel})
        for k in concepts:
            print(f"[{k}] seed={SEEDS[k]} {W}x{H}\n  {build_prompt(k)}")
        print(f"expected generations: {total} (실행 0회)")
        return 0
    if not ensure_comfy():
        print("[ALERT:blocked] ComfyUI 무응답")
        return 4
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    mpath = OUT_DIR / "manifest.json"
    prev = {}
    if mpath.exists():
        try:
            prev = {(i["concept"], i["model"]): i for i in json.loads(mpath.read_text(encoding="utf-8")).get("items", [])}
        except Exception:
            prev = {}
    items = dict(prev)
    for mid in models_sel:
        comfy_free()
        for k in concepts:
            it = gen_one(k, mid, models, SEEDS[k], a.force)
            if it["status"] == "skipped_exists" and (k, mid) in prev:
                it = prev[(k, mid)]
            elif it["status"] == "ok" and needs_regen(it):  # seed 교체 1회
                alt = SEEDS[k] + 100
                it2 = gen_one(k, mid, models, alt, True)
                it2["regen_of_seed"] = SEEDS[k]
                it2["regen_reason"] = {"ocr": it.get("ocr"), "lap_var": it.get("lap_var")}
                if it2["status"] == "ok":
                    it = it2
            items[(k, mid)] = it
            print(f"[{k}/{mid}] {it['status']} {it.get('elapsed_sec')}s vram={it.get('peak_vram_mb')}")
    ok = [i for i in items.values() if i.get("status") in ("ok", "skipped_exists")]
    drive = "skipped:no G:"
    try:
        DRIVE_DIR.mkdir(parents=True, exist_ok=True)
        drive = "copied"
    except Exception as e:
        drive = f"skipped:{str(e)[:60]}"
    manifest = {"schema": "studio328_v1", "created_at": datetime.now().isoformat(timespec="seconds"),
                "comfy": {"url": COMFY, "gen_size": [W, H], "upscale": "LANCZOS 1920x1080 center-crop"},
                "models": {m: {k: models[m].get(k) for k in ("license", "commercial_ok", "default_steps")} for m in MODELS if m in models},
                "drive": drive, "items": [items[k] for k in sorted(items)]}
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if drive == "copied":
        try:
            for f in list(OUT_DIR.glob("studio328_*_1920x1080.png")) + [mpath]:
                shutil.copy2(f, DRIVE_DIR / f.name)
        except Exception as e:
            manifest["drive"] = f"skipped:{str(e)[:60]}"
            mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    n = len(ok)
    print(f"done {n}/6 drive={manifest['drive']}")
    return 0 if n >= 6 else (3 if n else 4)


if __name__ == "__main__":
    sys.exit(main())
