"""Phase 48: z_image_turbo 플라스틱 질감 제거 A/B 시험 (작업 지시서 #41).

  studio\\.venv\\Scripts\\python.exe tools\\realism_ab_test.py               # 생성 + 비교표 + 드라이브 업로드
  studio\\.venv\\Scripts\\python.exe tools\\realism_ab_test.py --grid-only   # 이미 만든 B 로 비교표만
  studio\\.venv\\Scripts\\python.exe tools\\realism_ab_test.py --no-upload

A(왼쪽) = 기존 output/bench/img/<scene>__z_image_turbo.png (bench_suite 시드 42 그대로)
B(오른쪽) = 같은 시드·프롬프트·해상도 + realism="film_realism" → <scene>__z_image_film.png
결과: output/bench/realism_ab_grid.png · realism_ab_report.json → 드라이브 shorts-queue/rendered/

Phase 49 (작업 지시서 #42): --v2
  A(왼쪽) = <scene>__z_image_film.png (Phase 48 B)
  B(오른쪽) = 같은 시드·해상도 + realism="deep_focus_realism" (soft bokeh 제거 + f/5.6) → <scene>__z_image_deep.png
  결과: realism_ab_grid_v2.png · realism_ab_v2_report.json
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
VARIANTS = {
    "v1": {"phase": 48, "task": "작업 지시서 #41 — z_image_turbo 35mm 필름·생활 질감 A/B",
           "a": "z_image_turbo", "a_realism": None, "b": "z_image_film", "realism": "film_realism",
           "labels": (LABEL_A, LABEL_B), "grid": "realism_ab_grid.png", "report": "realism_ab_report.json",
           "title": "실사 질감 A/B — z_image_turbo"},
    "v2": {"phase": 49, "task": "작업 지시서 #42 — soft bokeh 제거 + f/5.6 깊은 심도 A/B",
           "a": "z_image_film", "a_realism": "film_realism", "b": "z_image_deep", "realism": "deep_focus_realism",
           "labels": ("필름 질감 (soft bokeh)", "f/5.6 깊은 심도"), "grid": "realism_ab_grid_v2.png",
           "report": "realism_ab_v2_report.json", "title": "배경 선명도 A/B — z_image_turbo"},
}


def build_ab_grid(a_png: Path, b_png: Path, out_png: Path, sub: str = "", cell_w: int = 640,
                  labels: tuple[str, str] = (LABEL_A, LABEL_B), title: str = "실사 질감 A/B — z_image_turbo") -> Path:
    from PIL import Image, ImageDraw
    BG, INK, MUTED, CARD, ACC = (11, 18, 32), (244, 246, 251), (150, 160, 182), (22, 32, 52), (255, 196, 87)
    cell_h = int(cell_w * 1344 / 768)
    PAD, TITLE_H, LAB_H = 28, 120, 84
    W, H = PAD * 3 + cell_w * 2, TITLE_H + LAB_H + cell_h + PAD
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text((PAD, 22), title, font=_font(42, "black"), fill=INK)
    d.text((PAD, 80), sub, font=_font(20, "regular"), fill=MUTED)
    for j, (png, lab, col) in enumerate(((a_png, labels[0], INK), (b_png, labels[1], ACC))):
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
    ap.add_argument("--realism", default=None, help="B 프리셋 (기본: v1=film_realism, v2=deep_focus_realism)")
    ap.add_argument("--v2", action="store_true", help="Phase 49: film(A) vs deep_focus(B)")
    ap.add_argument("--grid-only", action="store_true")
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args(argv)
    v = VARIANTS["v2" if a.v2 else "v1"]
    a.realism = a.realism or v["realism"]

    suite = json.loads(DEFAULT_SUITE.read_text(encoding="utf-8"))["image"]
    sc = next(s for s in suite["scenarios"] if s["id"] == a.scene)
    a_png = OUT / "img" / f"{a.scene}__{v['a']}.png"
    b_png = OUT / "img" / f"{a.scene}__{v['b']}.png"
    grid, rep_path = OUT / v["grid"], OUT / v["report"]
    prompt_a, neg_a = apply_realism(sc["prompt"], suite["negative"], v["a_realism"])
    prompt_b, neg_b = apply_realism(sc["prompt"], suite["negative"], a.realism)
    report = {"phase": v["phase"], "task": v["task"],
              "started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "model": "z_image_turbo", "scene": a.scene,
              "conditions": {"seed": suite["seed"], "width": suite["width"], "height": suite["height"],
                             "steps": "registry default_steps (A 와 동일)"},
              "A": {"label": v["labels"][0], "image": str(a_png.relative_to(ROOT)), "realism": v["a_realism"],
                    "prompt": prompt_a, "negative": neg_a},
              "B": {"label": v["labels"][1], "image": str(b_png.relative_to(ROOT)), "realism": a.realism,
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
    build_ab_grid(a_png, b_png, grid, sub, labels=v["labels"], title=v["title"])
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
