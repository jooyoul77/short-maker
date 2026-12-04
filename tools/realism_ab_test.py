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

Phase 50 (작업 지시서 #43): --v3
  A(왼쪽) = <scene>__z_image_deep.png (Phase 49 B, f/5.6)
  B(오른쪽) = 같은 시드 + deep_focus_realism(f/11 팬포커스) → <scene>__z_image_f11.png
             → 4x-UltraSharp 4배 업스케일(ComfyUI) → 1080x1920 다운샘플 → <scene>__z_image_f11_sharp.png
             (UltraSharp 없거나 ComfyUI 실패 시 PIL 언샤프 마스크 폴백, 리포트 sharpen.method 에 기록)
  결과: realism_ab_grid_v3.png · realism_ab_v3_report.json

Phase 51 (작업 지시서 #44): --v4
  A(왼쪽) = <scene>__z_image_f11_sharp.png (Phase 50 B, 프롬프트에 'with blurred' 남아 있음)
  B(오른쪽) = 같은 시드 + deep_focus_realism('blurred' 자동 제거) + f/11 + UltraSharp → <scene>__z_image_f11_noblur_sharp.png
  결과: realism_ab_grid_v4.png · realism_ab_v4_report.json

Phase 52 (작업 지시서 #45): --v5  (GPU·ComfyUI 불필요, 로컬 후보정만)
  A(왼쪽) = 최신 v4 출력 <scene>__z_image_f11_noblur_sharp.png (없으면 <scene>__z_image_f11_sharp.png)
  B(오른쪽) = ai_gateway.postprocess.apply_film_finish(strength=0.6) → <scene>__film_finished.png
             (할레이션 + S-커브·블랙 리프트·코닥 웜 톤 + 미세 그레인)
  결과: realism_ab_grid_v5.png · realism_ab_v5_report.json (소요 시간 ms 포함)

Phase 53 (작업 지시서 #46): --v6  [--denoise 0.38]
  A = <scene>__z_image_f11_noblur_sharp.png (기존 z_image_turbo + UltraSharp, 재사용)
  B = z_image_turbo + Hires.fix (768x1344 → 1152x2016 → VAEEncode → KSampler denoise 0.38·6스텝) → <scene>__z_image_hiresfix.png
  C = flux2_klein_4b 768x1344, 같은 프롬프트(deep_focus_realism)·시드 42 → <scene>__flux2_klein_deep.png
  결과: realism_ab_grid_v6.png · realism_ab_v6_report.json (각 소요 시간 포함)

Phase 54 (작업 지시서 #47): --v7
  flux2_klein_4b 768x1344·시드 42, deep_focus_realism(50mm 표준 화각·광각 왜곡 네거티브) 1장
  결과: realism_50mm_check.png · realism_50mm_report.json

Phase 55 (작업 지시서 #48): --webtoon
  flux2_klein_4b 768x1344·시드 42, econ_cartoon 장면 — A 기존 카툰 프롬프트 / B style="webtoon_pro"
  결과: webtoon_pro_ab_grid.png · webtoon_pro_report.json
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import urllib.parse
import urllib.request
import uuid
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
    "v3": {"phase": 50, "task": "작업 지시서 #43 — f/11 팬포커스 + 4x-UltraSharp 선명화 A/B",
           "a": "z_image_deep", "a_realism": "deep_focus_realism", "a_report": "realism_ab_v2_report.json",
           "b": "z_image_f11", "realism": "deep_focus_realism", "sharpen": True,
           "labels": ("f/5.6 깊은 심도", "f/11 + 선명화"), "grid": "realism_ab_grid_v3.png",
           "report": "realism_ab_v3_report.json", "title": "배경 끝까지 선명 A/B — z_image_turbo"},
    "v4": {"phase": 51, "task": "작업 지시서 #44 — deep_focus_realism 'blurred' 단어 자동 제거 검증",
           "a": "z_image_f11_sharp", "a_realism": "deep_focus_realism", "a_report": "realism_ab_v3_report.json",
           "b": "z_image_f11_noblur", "realism": "deep_focus_realism", "sharpen": True,
           "labels": ("blurred 포함", "blurred 완전 제거"), "grid": "realism_ab_grid_v4.png",
           "report": "realism_ab_v4_report.json", "title": "blurred 단어 제거 A/B — z_image_turbo"},
}
UPSCALE_MODEL = "4x-UltraSharp.pth"
SHARP_SIZE = (1080, 1920)


# --------------------------------------------------------------------------- Phase 50 선명화
def find_upscale_model(name: str = UPSCALE_MODEL) -> Path | None:
    d = registry.comfy_models_dir()
    for sub in ("upscale_models", "ESRGAN"):
        p = d / sub / name if d else None
        if p and p.is_file():
            return p
    return None


def fit_size(im, size=SHARP_SIZE):
    """비율이 조금 달라도(768x1344→1080x1920) 가운데 기준으로 맞춰 LANCZOS 다운샘플."""
    from PIL import Image, ImageOps
    return ImageOps.fit(im.convert("RGB"), size, Image.LANCZOS, centering=(0.5, 0.5))


def unsharp_fallback(src: Path, dst: Path, size=SHARP_SIZE) -> dict:
    """UltraSharp 없을 때: LANCZOS 확대 + 언샤프 마스크(경량)."""
    from PIL import Image, ImageFilter
    im = fit_size(Image.open(src), size).filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=2))
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst)
    return {"method": "pil_unsharp_mask", "params": {"radius": 2, "percent": 120, "threshold": 2},
            "size": f"{size[0]}x{size[1]}"}


def ultrasharp_comfy(src: Path, dst: Path, base: str = registry.COMFY_URL, size=SHARP_SIZE,
                     model_name: str = UPSCALE_MODEL, timeout: float = 600) -> dict:
    """ComfyUI: LoadImage → UpscaleModelLoader(4x-UltraSharp) → ImageUpscaleWithModel → SaveImage,
    받아온 4배 이미지를 size 로 LANCZOS 다운샘플(슈퍼샘플링)."""
    import io
    from PIL import Image
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{src.name}\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n").encode() + src.read_bytes() + \
        f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(base + "/upload/image", data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        up = json.loads(r.read())
    name = (up.get("subfolder") + "/" if up.get("subfolder") else "") + up["name"]
    graph = {"1": {"class_type": "LoadImage", "inputs": {"image": name}},
             "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model_name}},
             "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
             "4": {"class_type": "SaveImage", "inputs": {"images": ["3", 0], "filename_prefix": "phase50_ultrasharp"}}}

    def _json(path, data=None):
        rq = urllib.request.Request(base + path, method="POST" if data is not None else "GET",
                                    data=json.dumps(data).encode() if data is not None else None,
                                    headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(rq, timeout=30) as r:
            b = r.read()
        return json.loads(b) if b else {}

    t0 = time.time()
    r = _json("/prompt", {"prompt": graph, "client_id": uuid.uuid4().hex})
    if r.get("node_errors"):
        raise RuntimeError(f"node_errors: {json.dumps(r['node_errors'], ensure_ascii=False)[:300]}")
    pid = r["prompt_id"]
    while True:
        h = _json(f"/history/{pid}").get(pid)
        if h:
            if (h.get("status") or {}).get("status_str") == "error":
                raise RuntimeError("UltraSharp 실행 오류")
            if h.get("outputs"):
                break
        if time.time() - t0 > timeout:
            raise TimeoutError("UltraSharp 시간 초과")
        time.sleep(1.0)
    f = next(i for o in h["outputs"].values() for i in o.get("images", []))
    q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": f.get("type", "output")})
    with urllib.request.urlopen(base + "/view?" + q, timeout=120) as r:
        big = Image.open(io.BytesIO(r.read()))
        big.load()
    dst.parent.mkdir(parents=True, exist_ok=True)
    fit_size(big, size).save(dst)
    return {"method": "comfyui_4x_ultrasharp", "model": model_name, "upscaled_size": f"{big.width}x{big.height}",
            "size": f"{size[0]}x{size[1]}", "downsample": "LANCZOS (ImageOps.fit, 가운데 기준)",
            "elapsed_sec": round(time.time() - t0, 2)}


def sharpen(src: Path, dst: Path) -> dict:
    model = find_upscale_model()
    if model:
        try:
            return {**ultrasharp_comfy(src, dst), "model_path": str(model)}
        except Exception as e:  # noqa: BLE001
            return {**unsharp_fallback(src, dst), "fallback_reason": f"{type(e).__name__}: {e}"}
    return {**unsharp_fallback(src, dst), "fallback_reason": f"{UPSCALE_MODEL} 미설치"}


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


def run_v5(scene: str, strength: float, upload: bool) -> int:
    from ai_gateway.postprocess import apply_film_finish, get_ffmpeg_film_filter
    img = OUT / "img"
    a_png = next((p for p in (img / f"{scene}__z_image_f11_noblur_sharp.png", img / f"{scene}__z_image_f11_sharp.png")
                  if p.is_file()), None)
    b_png = img / f"{scene}__film_finished.png"
    grid, rep_path = OUT / "realism_ab_grid_v5.png", OUT / "realism_ab_v5_report.json"
    report = {"phase": 52, "task": "작업 지시서 #45 — 필름 할레이션·톤커브·그레인 로컬 후보정 A/B",
              "started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "scene": scene}
    if a_png is None:
        report["error"] = "v4/v3 선명화 출력 없음 — 먼저 --v4 실행"
        rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1
    fin = apply_film_finish(a_png, b_png, strength=strength)
    report.update({"A": {"label": "후보정 전", "image": str(a_png.relative_to(ROOT))},
                   "B": {"label": "필름 후보정 후", "image": str(b_png.relative_to(ROOT))},
                   "film_finish": {**fin, "input": str(a_png.relative_to(ROOT)), "output": str(b_png.relative_to(ROOT))},
                   "elapsed_ms": fin["elapsed_ms"], "process_ms": fin["process_ms"],
                   "ffmpeg_filter": get_ffmpeg_film_filter(strength)})
    sub = (f"{scene} · {fin['size']} · strength {strength} · 보정 {fin['process_ms']:.0f}ms"
           f" (저장 포함 {fin['elapsed_ms']:.0f}ms) · 왼쪽 A / 오른쪽 B")
    build_ab_grid(a_png, b_png, grid, sub, labels=("후보정 전", "필름 후보정 후"),
                  title="필름 후보정 A/B — 할레이션+톤커브+그레인")
    report["grid"] = str(grid.relative_to(ROOT))
    report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if upload:
        try:
            DRIVE_OUT.mkdir(parents=True, exist_ok=True)
            report["uploaded_to"] = str(DRIVE_OUT)
            rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            for p in (grid, rep_path):
                shutil.copy2(p, DRIVE_OUT / p.name)
        except Exception as e:  # noqa: BLE001
            report["upload_error"] = str(e)
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def build_grid_n(cells: list[tuple[Path, str]], out_png: Path, title: str, sub: str = "",
                 cell_w: int = 600) -> Path:
    """N장 가로 비교표 (Phase 53: 3장). cells = [(png, 라벨), ...] — 첫 칸 흰 라벨, 다음 칸부터 강조색."""
    from PIL import Image, ImageDraw
    BG, INK, MUTED, CARD = (11, 18, 32), (244, 246, 251), (150, 160, 182), (22, 32, 52)
    COLS = (INK, (255, 196, 87), (120, 200, 255), (160, 230, 160))
    cell_h = int(cell_w * 1344 / 768)
    PAD, TITLE_H, LAB_H = 28, 120, 84
    W, H = PAD * (len(cells) + 1) + cell_w * len(cells), TITLE_H + LAB_H + cell_h + PAD
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text((PAD, 22), title, font=_font(42, "black"), fill=INK)
    d.text((PAD, 80), sub, font=_font(20, "regular"), fill=MUTED)
    for j, (png, lab) in enumerate(cells):
        x = PAD + j * (cell_w + PAD)
        d.rounded_rectangle((x, TITLE_H, x + cell_w, TITLE_H + LAB_H - 12), 12, fill=CARD)
        f = _font(30, "bold")
        tw = d.textlength(lab, font=f)
        d.text((x + (cell_w - tw) // 2, TITLE_H + 16), lab, font=f, fill=COLS[j % len(COLS)])
        y0 = TITLE_H + LAB_H
        if png and png.is_file():
            th = fit_size(Image.open(png), (cell_w, cell_h))
            im.paste(th, (x, y0))
        else:
            d.rectangle((x, y0, x + cell_w, y0 + cell_h), fill=(40, 20, 28))
            d.text((x + 20, y0 + 20), f"없음: {png.name if png else '-'}", font=_font(24, "regular"), fill=(255, 120, 120))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_png)
    return out_png


def run_v6(scene: str, denoise: float, upload: bool, grid_only: bool = False) -> int:
    """Phase 53: A=z_image+UltraSharp(기존 v4) / B=z_image+Hires.fix / C=flux2_klein_4b, 같은 프롬프트·시드."""
    suite = json.loads(DEFAULT_SUITE.read_text(encoding="utf-8"))["image"]
    sc = next(s for s in suite["scenarios"] if s["id"] == scene)
    img = OUT / "img"
    a_png, b_png, c_png = (img / f"{scene}__z_image_f11_noblur_sharp.png", img / f"{scene}__z_image_hiresfix.png",
                           img / f"{scene}__flux2_klein_deep.png")
    grid, rep_path = OUT / "realism_ab_grid_v6.png", OUT / "realism_ab_v6_report.json"
    prompt, neg = apply_realism(sc["prompt"], suite["negative"], "deep_focus_realism")
    hires = {"width": 1152, "height": 2016, "denoise": denoise, "steps": 6, "upscale_method": "lanczos"}
    report = {"phase": 53, "task": "작업 지시서 #46 — Hires.fix 2차 재묘사 vs FLUX.2 klein 4B 모서리 디테일 비교",
              "started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "scene": scene,
              "conditions": {"seed": suite["seed"], "width": suite["width"], "height": suite["height"],
                             "realism": "deep_focus_realism", "blurred_in_prompt": "blurred" in prompt.lower(),
                             "prompt": prompt, "negative": neg}}
    a_info = {"label": "A 기존: UltraSharp", "model": "z_image_turbo", "image": str(a_png.relative_to(ROOT)),
              "method": "1차 768x1344 → 4x-UltraSharp → 1080x1920"}
    v4 = OUT / "realism_ab_v4_report.json"
    if v4.is_file():   # A 는 Phase 51 에서 만든 그대로 재사용 — 그때 잰 시간 합산
        r4 = json.loads(v4.read_text(encoding="utf-8"))
        gen, sh = (r4.get("B") or {}).get("elapsed_sec") or 0, (r4.get("sharpen") or {}).get("elapsed_sec") or 0
        a_info.update({"elapsed_sec": round(gen + sh, 2), "elapsed_breakdown": {"generate": gen, "ultrasharp": sh},
                       "elapsed_note": "Phase 51 실행 기록(재사용)"})
    report["A"] = a_info
    report["B"] = {"label": f"B Hires.fix {denoise}", "model": "z_image_turbo", "image": str(b_png.relative_to(ROOT)),
                   "method": f"1차 768x1344 → lanczos {hires['width']}x{hires['height']} → VAEEncode → "
                             f"KSampler(denoise={denoise}, steps={hires['steps']})", "hires_fix": hires}
    report["C"] = {"label": "C FLUX.2 klein 4B", "model": "flux2_klein_4b", "image": str(c_png.relative_to(ROOT)),
                   "method": f"{suite['width']}x{suite['height']} 1회 생성 (registry default_steps)"}
    ok = True
    if not grid_only:
        from ai_gateway.adapters import ComfyImageAdapter
        models = registry.detect_installed()
        if not ensure_comfy(ComfyImageAdapter(registry.COMFY_URL)):
            report["error"], ok = "ComfyUI 꺼짐", False
        else:
            for key, model, out, extra in (("B", "z_image_turbo", b_png, {"hires_fix": hires}),
                                           ("C", "flux2_klein_4b", c_png, {})):
                t0 = time.time()
                res = router.route_and_run("cozy_scene", {
                    "model": model, "prompt": sc["prompt"], "negative": suite["negative"],
                    "realism": "deep_focus_realism", "seed": suite["seed"], "width": suite["width"],
                    "height": suite["height"], "out_path": str(out), **extra}, models=models)
                r = res.get("result") or {}
                report[key].update({"ok": res.get("ok"), "elapsed_sec": r.get("elapsed_sec"),
                                    "wall_sec": round(time.time() - t0, 2), "peak_vram_mb": r.get("peak_vram_mb"),
                                    "output_size": (r.get("extra") or {}).get("hires_fix", {}).get("size")
                                    or (r.get("extra") or {}).get("size"),
                                    "error": r.get("error") or res.get("error")})
                ok = ok and bool(res.get("ok"))
    t = {k: report[k].get("elapsed_sec") for k in ("A", "B", "C")}
    sub = (f"{scene} · deep_focus_realism · 시드 {suite['seed']} · 소요 A {t['A']}s / B {t['B']}s / C {t['C']}s"
           f" · 왼쪽부터 A·B·C")
    build_grid_n([(a_png, report["A"]["label"]), (b_png, report["B"]["label"]), (c_png, report["C"]["label"])],
                 grid, "모서리 디테일 비교 — UltraSharp vs Hires.fix vs FLUX.2 klein", sub)
    report["grid"] = str(grid.relative_to(ROOT))
    report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if upload:
        try:
            DRIVE_OUT.mkdir(parents=True, exist_ok=True)
            report["uploaded_to"] = str(DRIVE_OUT)
            rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            for p in (grid, rep_path):
                shutil.copy2(p, DRIVE_OUT / p.name)
        except Exception as e:  # noqa: BLE001
            report["upload_error"] = str(e)
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "conditions"}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def run_v7(scene: str, upload: bool) -> int:
    """Phase 54: flux2_klein_4b + deep_focus_realism(50mm 표준 화각) 1장 빠른 검증."""
    suite = json.loads(DEFAULT_SUITE.read_text(encoding="utf-8"))["image"]
    sc = next(s for s in suite["scenarios"] if s["id"] == scene)
    png, rep_path = OUT / "realism_50mm_check.png", OUT / "realism_50mm_report.json"
    seed, w, h = 42, 768, 1344
    prompt, neg = apply_realism(sc["prompt"], suite["negative"], "deep_focus_realism")
    report = {"phase": 54, "task": "작업 지시서 #47 — deep_focus_realism 50mm 표준 화각·원근 왜곡 방지 검증",
              "started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "scene": scene, "model": "flux2_klein_4b",
              "image": str(png.relative_to(ROOT)),
              "conditions": {"seed": seed, "width": w, "height": h, "realism": "deep_focus_realism",
                             "has_50mm": "50mm standard lens" in prompt, "has_fisheye_negative": "fisheye" in neg,
                             "prompt": prompt, "negative": neg}}
    from ai_gateway.adapters import ComfyImageAdapter
    ok = False
    if not ensure_comfy(ComfyImageAdapter(registry.COMFY_URL)):
        report["error"] = "ComfyUI 꺼짐"
    else:
        t0 = time.time()
        res = router.route_and_run("cozy_scene", {
            "model": "flux2_klein_4b", "prompt": sc["prompt"], "negative": suite["negative"],
            "realism": "deep_focus_realism", "seed": seed, "width": w, "height": h, "out_path": str(png)},
            models=registry.detect_installed())
        r = res.get("result") or {}
        ok = bool(res.get("ok")) and png.is_file()
        report.update({"ok": ok, "elapsed_sec": r.get("elapsed_sec"), "wall_sec": round(time.time() - t0, 2),
                       "peak_vram_mb": r.get("peak_vram_mb"), "output_size": (r.get("extra") or {}).get("size"),
                       "error": r.get("error") or res.get("error")})
    report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if upload and ok:
        try:
            DRIVE_OUT.mkdir(parents=True, exist_ok=True)
            report["uploaded_to"] = str(DRIVE_OUT)
            rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            for p in (png, rep_path):
                shutil.copy2(p, DRIVE_OUT / p.name)
        except Exception as e:  # noqa: BLE001
            report["upload_error"] = str(e)
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "conditions"}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def run_webtoon(upload: bool, grid_only: bool = False) -> int:
    """Phase 55: flux2_klein_4b 시드 42 — A 기존 카툰 프롬프트 / B webtoon_pro. 둘 다 econ_cartoon 라우트(흰 테두리 꼬리말 동일)."""
    suite = json.loads(DEFAULT_SUITE.read_text(encoding="utf-8"))["image"]
    sc = next(s for s in suite["scenarios"] if s["id"] == "econ_cartoon")
    img = OUT / "img"
    a_png, b_png = img / "econ_cartoon__flux2_klein_base_s42.png", img / "econ_cartoon__flux2_klein_webtoon_pro.png"
    grid, rep_path = OUT / "webtoon_pro_ab_grid.png", OUT / "webtoon_pro_report.json"
    seed, w, h = 42, suite["width"], suite["height"]
    pb, nb = apply_realism(sc["prompt"], suite["negative"], "webtoon_pro")
    report = {"phase": 55, "task": "작업 지시서 #48 — webtoon_pro 상위 카툰 프리셋 A/B (flux2_klein_4b)",
              "started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "model": "flux2_klein_4b", "route": "econ_cartoon",
              "conditions": {"seed": seed, "width": w, "height": h, "steps": "registry default_steps (A·B 동일)",
                             "route_suffix": "routing_config image_cartoon prompt_suffix/negative_suffix (A·B 동일)"},
              "A": {"label": "기존 카툰", "image": str(a_png.relative_to(ROOT)), "style": None,
                    "prompt": sc["prompt"], "negative": suite["negative"]},
              "B": {"label": "webtoon_pro", "image": str(b_png.relative_to(ROOT)), "style": "webtoon_pro",
                    "prompt": pb, "negative": nb, "flat_removed": "flat cel shading" not in pb.lower()},
              "preset": realism_preset("webtoon_pro")}
    ok = True
    if not grid_only:
        from ai_gateway.adapters import ComfyImageAdapter
        if not ensure_comfy(ComfyImageAdapter(registry.COMFY_URL)):
            report["error"], ok = "ComfyUI 꺼짐", False
        else:
            models = registry.detect_installed()
            for key, png, style in (("A", a_png, None), ("B", b_png, "webtoon_pro")):
                t0 = time.time()
                payload = {"model": "flux2_klein_4b", "prompt": sc["prompt"], "negative": suite["negative"],
                           "seed": seed, "width": w, "height": h, "out_path": str(png)}
                if style:
                    payload["style"] = style
                res = router.route_and_run("econ_cartoon", payload, models=models)
                r = res.get("result") or {}
                report[key].update({"ok": res.get("ok"), "elapsed_sec": r.get("elapsed_sec"),
                                    "wall_sec": round(time.time() - t0, 2), "peak_vram_mb": r.get("peak_vram_mb"),
                                    "error": r.get("error") or res.get("error")})
                ok = ok and bool(res.get("ok")) and png.is_file()
    sub = f"flux2_klein_4b · 시드 {seed} · {w}x{h} · 같은 장면·라우트 · 왼쪽 기존 / 오른쪽 webtoon_pro"
    build_ab_grid(a_png, b_png, grid, sub, labels=("기존 카툰", "webtoon_pro"),
                  title="상위 카툰 프리셋 A/B — webtoon_pro")
    report["grid"] = str(grid.relative_to(ROOT))
    report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if upload and ok:
        try:
            DRIVE_OUT.mkdir(parents=True, exist_ok=True)
            report["uploaded_to"] = str(DRIVE_OUT)
            rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            for p in (grid, rep_path):
                shutil.copy2(p, DRIVE_OUT / p.name)
        except Exception as e:  # noqa: BLE001
            report["upload_error"] = str(e)
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("preset", "conditions")}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", default="cozy_scene", choices=("cozy_scene", "product_studio"))
    ap.add_argument("--realism", default=None, help="B 프리셋 (기본: v1=film_realism, v2=deep_focus_realism)")
    ap.add_argument("--v2", action="store_true", help="Phase 49: film(A) vs deep_focus(B)")
    ap.add_argument("--v3", action="store_true", help="Phase 50: f/5.6(A) vs f/11 + UltraSharp(B)")
    ap.add_argument("--v4", action="store_true", help="Phase 51: blurred 포함(A) vs blurred 제거(B), 둘 다 f/11 + UltraSharp")
    ap.add_argument("--v5", action="store_true", help="Phase 52: v4 출력(A) vs 로컬 필름 후보정(B)")
    ap.add_argument("--strength", type=float, default=0.6, help="--v5 필름 후보정 세기 (0~1)")
    ap.add_argument("--v6", action="store_true", help="Phase 53: UltraSharp(A) vs Hires.fix(B) vs FLUX.2 klein 4B(C)")
    ap.add_argument("--denoise", type=float, default=0.38, help="--v6 Hires.fix 2차 재묘사 세기")
    ap.add_argument("--grid-only", action="store_true")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--v7", action="store_true", help="Phase 54: flux2_klein_4b 50mm 표준 화각 1장 검증")
    ap.add_argument("--webtoon", action="store_true", help="Phase 55: flux2_klein_4b 기존 카툰(A) vs webtoon_pro(B)")
    a = ap.parse_args(argv)
    if a.webtoon:
        return run_webtoon(not a.no_upload, a.grid_only)
    if a.v7:
        return run_v7(a.scene, not a.no_upload)
    if a.v6:
        return run_v6(a.scene, a.denoise, not a.no_upload, a.grid_only)
    if a.v5:
        return run_v5(a.scene, a.strength, not a.no_upload)
    v = VARIANTS["v4" if a.v4 else "v3" if a.v3 else "v2" if a.v2 else "v1"]
    a.realism = a.realism or v["realism"]

    suite = json.loads(DEFAULT_SUITE.read_text(encoding="utf-8"))["image"]
    sc = next(s for s in suite["scenarios"] if s["id"] == a.scene)
    a_png = OUT / "img" / f"{a.scene}__{v['a']}.png"
    b_png = OUT / "img" / f"{a.scene}__{v['b']}.png"
    grid, rep_path = OUT / v["grid"], OUT / v["report"]
    prompt_a, neg_a = apply_realism(sc["prompt"], suite["negative"], v["a_realism"])
    if v.get("a_report") and (OUT / v["a_report"]).is_file():   # 프리셋이 바뀌었으니 A 는 그때 쓴 문구 그대로
        prev = json.loads((OUT / v["a_report"]).read_text(encoding="utf-8")).get("B", {})
        prompt_a, neg_a = prev.get("prompt", prompt_a), prev.get("negative", neg_a)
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
    if v.get("sharpen") and b_png.is_file():
        sharp_png = OUT / "img" / f"{a.scene}__{v['b']}_sharp.png"
        report["B"]["raw_image"] = report["B"]["image"]
        report["sharpen"] = sharpen(b_png, sharp_png)
        report["B"]["image"] = str(sharp_png.relative_to(ROOT))
        b_png = sharp_png
    sub = f"같은 시드 {suite['seed']} · {suite['width']}x{suite['height']} · {a.scene} · 왼쪽 A / 오른쪽 B"
    if report.get("sharpen"):
        sub += f" · B 선명화: {report['sharpen']['method']} → {report['sharpen']['size']}"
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
