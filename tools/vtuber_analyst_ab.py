"""Phase 58 (작업 지시서 #51): `숫자로 읽는 세상` 주인공 후보 — 도도한 안경 미녀 애널리스트(버튜버) A/B
+ Qwen3-TTS 게이트웨이 1줄 스모크.

    studio\\.venv\\Scripts\\python.exe tools\\vtuber_analyst_ab.py            이미지 A/B + TTS 스모크 + 드라이브 업로드
    ... --only image|tts                                                     한 부분만
    ... --no-upload                                                          로컬만

이미지: 같은 프롬프트·시드 42·768x1344·style=webtoon_pro 를 왼쪽 FLUX.2 klein 4B / 오른쪽 Anima Turbo v1.2 에 준다.
        anima 는 모델 비상업이라 라우터가 건너뛰므로 model 강제(생성 그림은 상업 OK). 그림에 글자 없음.
TTS  : ai_gateway.speak() → tts_voice 라우트(qwen3_tts Sohee → 실패 시 edge_tts) + edge_tts 강제 1회(폴백 경로 확인).
결과 : output/bench/vtuber_analyst_ab_grid.png · vtuber_analyst_report.json → rendered/ + G:\\내 드라이브\\shorts-queue\\rendered\\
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
sys.path.insert(0, str(ROOT / "tools"))

from ai_gateway import registry, router  # noqa: E402
from ai_gateway.bench import ensure_comfy  # noqa: E402

DRIVE_OUT = Path(r"G:\내 드라이브\shorts-queue\rendered")
OUT = ROOT / "output" / "bench"
RENDERED = ROOT / "rendered"
REPORT = OUT / "vtuber_analyst_report.json"
GRID = OUT / "vtuber_analyst_ab_grid.png"
SEED, W, H = 42, 768, 1344
PROMPT = ("upper body vtuber-style portrait of an aloof, intelligent Korean woman financial analyst in her mid-20s, "
          "long straight glossy black hair, thin silver metal-frame glasses, sharp tailored dark navy blazer over a "
          "crisp white blouse, arms crossed, chin slightly raised, cool composed confident expression, "
          "looking down at the viewer, beautiful detailed face and eyes, clean modern broadcast studio background "
          "with large screens showing abstract glowing stock chart lines and candlesticks, soft key light with "
          "rim light, centered upper-body framing, no text, no letters, no numbers")
NEGATIVE = ("text, letters, numbers, words, watermark, logo, signature, caption, deformed hands, extra fingers, "
            "extra arms, bad anatomy, cross-eyed, lowres, blurry face, nsfw")
TTS_LINE = "안녕하세요, 숫자로 읽는 세상입니다. 오늘 숫자는 차갑게 읽어 드릴게요."


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def run_image() -> dict:
    from realism_ab_test import build_ab_grid
    from ai_gateway.adapters import ComfyImageAdapter
    img = OUT / "img"
    cells = {"A": ("flux2_klein_4b", img / "vtuber_analyst__flux2_klein_webtoon_pro.png", "FLUX.2 klein (webtoon_pro)"),
             "B": ("anima", img / "vtuber_analyst__anima_turbo_v1_2.png", "Anima Turbo v1.2")}
    rep = {"scene": "도도한 안경 미녀 애널리스트(20대 중반·긴 생머리·네이비 블레이저·메탈 안경·팔짱·턱 살짝 듦·금융 차트 스튜디오)",
           "route": "econ_cartoon",
           "conditions": {"seed": SEED, "width": W, "height": H, "style": "webtoon_pro", "prompt": PROMPT,
                          "negative": NEGATIVE, "note": "두 모델 같은 프롬프트·시드·꼬리말, 글자 없음(한글은 나중에 Pillow/ASS 합성)"}}
    comfy = ComfyImageAdapter(registry.COMFY_URL)
    if not ensure_comfy(comfy):
        rep["error"] = "ComfyUI 꺼짐"
        return rep
    models = registry.detect_installed()
    for key, (mid, png, label) in cells.items():
        comfy.free()
        log(f"{key} {mid} 생성")
        t0 = time.time()
        res = router.route_and_run("econ_cartoon", {"model": mid, "prompt": PROMPT, "negative": NEGATIVE,
                                                    "style": "webtoon_pro", "seed": SEED, "width": W, "height": H,
                                                    "out_path": str(png)}, models=models)
        r = res.get("result") or {}
        m = registry.get(mid, models)
        rep[key] = {"label": label, "model": mid, "image": str(png.relative_to(ROOT)), "ok": bool(res.get("ok")),
                    "elapsed_sec": r.get("elapsed_sec"), "wall_sec": round(time.time() - t0, 2),
                    "peak_vram_mb": r.get("peak_vram_mb"), "steps": (r.get("extra") or {}).get("steps"),
                    "license": m["license"], "model_commercial_ok": m["commercial_ok"],
                    "outputs_commercial_ok": True, "error": r.get("error") or res.get("error")}
        log(f"  → ok={rep[key]['ok']} {rep[key]['elapsed_sec']}s {rep[key]['error'] or ''}")
    comfy.free()
    a, b = rep["A"], rep["B"]
    sub = (f"버튜버 애널리스트 · 시드 {SEED} · {W}x{H} · 둘 다 webtoon_pro · "
           f"소요 {a.get('elapsed_sec')}s / {b.get('elapsed_sec')}s")
    if a["ok"] and b["ok"]:
        build_ab_grid(cells["A"][1], cells["B"][1], GRID, sub, labels=(cells["A"][2], cells["B"][2]),
                      title="주인공 후보 — 도도한 안경 애널리스트")
        rep["grid"] = str(GRID.relative_to(ROOT))
    rep["ok"] = a["ok"] and b["ok"]
    return rep


def run_tts() -> dict:
    from ai_gateway import TTSRequest, generate_tts, speak
    RENDERED.mkdir(parents=True, exist_ok=True)
    log("speak() → tts_voice 라우트 (qwen3_tts Sohee 기본)")
    main = speak(TTS_LINE, str(RENDERED / "vtuber_analyst_voice_sohee.wav"))
    r = main.get("result") or {}
    log(f"  → ok={main['ok']} model={main.get('model')} {r.get('audio_sec')}s {main.get('error') or ''}")
    log("edge_tts 강제 (폴백 경로 확인)")
    edge = generate_tts(TTSRequest(model="edge_tts", text=TTS_LINE,
                                   out_path=str(RENDERED / "vtuber_analyst_voice_edge.wav"))).to_dict()
    log(f"  → ok={edge['ok']} {edge.get('error') or ''}")
    return {"text": TTS_LINE, "route": "tts_voice", "picked_model": main.get("model"),
            "attempts": main.get("attempts"), "primary": r, "edge_fallback_check": edge,
            "ok": bool(main["ok"] and main.get("model") == "qwen3_tts"),
            "how_to_call": ["from ai_gateway import speak; speak('대사', 'out.wav', instruct='차분하고 단호하게')",
                            "POST /v1/tts/generate {\"text\": \"대사\", \"out_path\": \"out.wav\"}",
                            "router.route_and_run('narration', {...})"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=("image", "tts"))
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args(argv)
    report = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.is_file() else {}
    report.update({"phase": 58, "task": "작업 지시서 #51 — 도도한 안경 미녀 애널리스트(버튜버) A/B · Qwen3-TTS 게이트웨이 연동"})
    report.setdefault("timings_sec", {})
    for part, fn in (("image", run_image), ("tts", run_tts)):
        if a.only and a.only != part:
            continue
        t0 = time.time()
        try:
            report[part] = fn()
        except Exception as e:  # noqa: BLE001
            report[part] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        report["timings_sec"][part] = round(time.time() - t0, 2)
        report[part]["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    OUT.mkdir(parents=True, exist_ok=True)
    uploads = [REPORT] + [p for p in (GRID, RENDERED / "vtuber_analyst_voice_sohee.wav") if p.is_file()]
    if not a.no_upload:
        report["uploaded_to"] = str(DRIVE_OUT)
        report["uploaded_files"] = [p.name for p in uploads]
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    RENDERED.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPORT, RENDERED / REPORT.name)
    if GRID.is_file():
        shutil.copy2(GRID, RENDERED / GRID.name)
    if not a.no_upload:
        try:
            DRIVE_OUT.mkdir(parents=True, exist_ok=True)
            for p in uploads:
                shutil.copy2(p, DRIVE_OUT / p.name)
        except Exception as e:  # noqa: BLE001
            report["upload_error"] = str(e)
            REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2)[:5000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
