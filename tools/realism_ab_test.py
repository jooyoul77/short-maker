"""Phase 48: z_image_turbo 플라스틱 질감 제거 A/B 시험 (작업 지시서 #41).

  studio\\.venv\\Scripts\\python.exe tools\\realism_ab_test.py               # 생성 + 비교표 + 드라이브 업로드
  studio\\.venv\\Scripts\\python.exe tools\\realism_ab_test.py --grid-only   # 이미 만든 B 로 비교표만
  studio\\.venv\\Scripts\\python.exe tools\\realism_ab_test.py --no-upload

A(왼쪽) = 기존 output/bench/img/<scene>__z_image_turbo.png (bench_suite 시드 42 그대로)
B(오른쪽) = 같은 시드·프롬프트·해상도 + realism="film_realism" → <scene>__z_image_film.png
결과: output/bench/realism_ab_grid.png · realism_ab_report.json → 드라이브 shorts-queue/rendered/
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_gateway import registry, router  # noqa: E402
from ai_gateway.bench import DEFAULT_SUITE, _font, ensure_comfy  # noqa: E402
from ai_gateway.presets import apply_realism, realism_preset  # noqa: E402

DRIVE_OUT = Path(r"G:\내 드라이브\shorts-queue\rendered")
OUT = ROOT / "output" / "bench"
LABEL_A, LABEL_B = "기존 기본값", "필름 그레인 + 직물·종이 질감"


def build_ab_grid(a_png: Path, b_png: Path, out_png: Path, sub: str = "", cell_w: int = 640) -> Path:
    from PIL import Image, ImageDraw
    BG, INK, MUTED, CARD, ACC = (11, 18, 32), (244, 246, 251), (150, 160, 182), (22, 32, 52), (255, 196, 87)
    cell_h = int(cell_w * 1344 / 768)
    PAD, TITLE_H, LAB_H = 28, 120, 84
    W, H = PAD * 3 + cell_w * 2, TITLE_H + LAB_H + cell_h + PAD
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text((PAD, 22), "실사 질감 A/B — z_image_turbo", font=_font(42, "black"), fill=INK)
    d.text((PAD, 80), sub, font=_font(20, "regular"), fill=MUTED)
    for j, (png, lab, col) in enumerate(((a_png, LABEL_A, INK), (b_png, LABEL_B, ACC))):
        x = PAD + j * (cell_w + PAD)
        d.rounded_rectangle((x, TITLE_H, x + cell_w, TITLE_H + LAB_H - 12), 12, fill=CARD)
        f = _font(34, "bold")
        tw = d.textlength(lab, font=f)
        d.text((x + (cell_w - tw) // 2, TITLE_H + 14), lab, font=f, fill=col)
        y0 = TITLE_H + LAB_H
        if png.is_file():
            th = Image.open(png).convert("RGB")
            th.thumbnail((cell_w, cell_h), Image.LANCZOS)
            im.paste(th, (x + (cell_w - th.width) // 2, y0 + (cell_h - th.height) // 2))
        else:
            d.rectangle((x, y0, x + cell_w, y0 + cell_h), fill=(40, 20, 28))
            d.text((x + 20, y0 + 20), f"없음: {png.name}", font=_font(24, "regular"), fill=(255, 120, 120))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_png)
    return out_png


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", default="cozy_scene", choices=("cozy_scene", "product_studio"))
    ap.add_argument("--realism", default="film_realism")
    ap.add_argument("--grid-only", action="store_true")
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args(argv)

    suite = json.loads(DEFAULT_SUITE.read_text(encoding="utf-8"))["image"]
    sc = next(s for s in suite["scenarios"] if s["id"] == a.scene)
    a_png = OUT / "img" / f"{a.scene}__z_image_turbo.png"
    b_png = OUT / "img" / f"{a.scene}__z_image_film.png"
    grid, rep_path = OUT / "realism_ab_grid.png", OUT / "realism_ab_report.json"
    prompt_b, neg_b = apply_realism(sc["prompt"], suite["negative"], a.realism)
    report = {"phase": 48, "task": "작업 지시서 #41 — z_image_turbo 35mm 필름·생활 질감 A/B",
              "started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "model": "z_image_turbo", "scene": a.scene,
              "conditions": {"seed": suite["seed"], "width": suite["width"], "height": suite["height"],
                             "steps": "registry default_steps (A 와 동일)"},
              "A": {"label": LABEL_A, "image": str(a_png.relative_to(ROOT)), "prompt": sc["prompt"],
                    "negative": suite["negative"]},
              "B": {"label": LABEL_B, "image": str(b_png.relative_to(ROOT)), "realism": a.realism,
                    "prompt": prompt_b, "negative": neg_b},
              "realism_preset": realism_preset(a.realism)}
    ok = True
    if not a.grid_only:
        models = registry.detect_installed()
        from ai_gateway.adapters import ComfyImageAdapter
        if not ensure_comfy(ComfyImageAdapter(registry.COMFY_URL)):
            report["error"], ok = "ComfyUI 꺼짐", False
        else:
            res = router.route_and_run("cozy_scene", {
                "model": "z_image_turbo", "prompt": sc["prompt"], "negative": suite["negative"],
                "realism": a.realism, "seed": suite["seed"], "width": suite["width"], "height": suite["height"],
                "out_path": str(b_png)}, models=models)
            r = res.get("result") or {}
            report["B"].update({"ok": res.get("ok"), "elapsed_sec": r.get("elapsed_sec"),
                                "peak_vram_mb": r.get("peak_vram_mb"), "error": r.get("error") or res.get("error")})
            ok = bool(res.get("ok"))
    sub = f"같은 시드 {suite['seed']} · {suite['width']}x{suite['height']} · {a.scene} · 왼쪽 A / 오른쪽 B"
    build_ab_grid(a_png, b_png, grid, sub)
    report["grid"] = str(grid.relative_to(ROOT))
    report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not a.no_upload:
        try:
            DRIVE_OUT.mkdir(parents=True, exist_ok=True)
            report["uploaded_to"] = str(DRIVE_OUT)
            rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            for p in (grid, rep_path):
                shutil.copy2(p, DRIVE_OUT / p.name)
        except Exception as e:  # noqa: BLE001
            report["upload_error"] = str(e)
            rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in report if k not in ("realism_preset",)}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
