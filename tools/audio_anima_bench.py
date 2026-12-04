"""Phase 57 (작업 지시서 #50): Anima Turbo v1.2 vs FLUX.2 klein(webtoon_pro) · Qwen3-TTS 한국어 · YuE v1 사전 점검.

    studio\\.venv\\Scripts\\python.exe tools\\audio_anima_bench.py              전부 실행 + 드라이브 업로드
    ... --only image|tts|yue                                                  한 부분만 (리포트는 기존 값에 합침)
    ... --no-upload                                                           로컬만

이미지: econ_cartoon 장면·시드 42·768x1344·style=webtoon_pro 를 두 모델에 똑같이 준다(라우트 꼬리말도 동일).
        anima 는 비상업 모델이라 라우터가 건너뛰므로 model 강제 지정. 생성 그림 자체는 상업 OK(모델 카드).
TTS  : Qwen3-TTS 는 tts_venv(별도 가상환경, torch cu128 + qwen-tts)에서 tools/qwen3_tts_worker.py 로 실행.
        비교용 edge-tts(ko-KR-SunHiNeural)는 studio venv 에서 바로 생성 → ffmpeg 로 wav 변환.
YuE  : 무거운 작곡은 돌리지 않고 폴더·패키지 준비 상태만 기록.
결과 : output/bench/audio_anima_bench_report.json + rendered/ + G:\\내 드라이브\\shorts-queue\\rendered\\
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from ai_gateway import registry, router  # noqa: E402
from ai_gateway.bench import DEFAULT_SUITE, ensure_comfy  # noqa: E402

DRIVE_OUT = Path(r"G:\내 드라이브\shorts-queue\rendered")
OUT = ROOT / "output" / "bench"
RENDERED = ROOT / "rendered"
REPORT = OUT / "audio_anima_bench_report.json"
GRID = OUT / "anima_vs_webtoon_pro_grid.png"
TTS_PY = ROOT / "tts_venv" / "Scripts" / "python.exe"
MODELS_AUDIO = ROOT / "models_audio"
LINE = "같은 날 반도체는 3.9퍼센트 오르고, 비트코인은 12퍼센트 빠졌습니다. 대체 무슨 일일까요?"
EDGE_VOICE = "ko-KR-SunHiNeural"


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# --------------------------------------------------------------------------- 1. 이미지
def run_image() -> dict:
    from realism_ab_test import build_ab_grid
    from ai_gateway.adapters import ComfyImageAdapter
    suite = json.loads(DEFAULT_SUITE.read_text(encoding="utf-8"))["image"]
    sc = next(s for s in suite["scenarios"] if s["id"] == "econ_cartoon")
    seed, w, h = 42, suite["width"], suite["height"]
    img = OUT / "img"
    cells = {"A": ("flux2_klein_4b", img / "econ_cartoon__flux2_klein_webtoon_pro_p57.png", "FLUX.2 klein (webtoon_pro)"),
             "B": ("anima", img / "econ_cartoon__anima_turbo_v1_2.png", "Anima Turbo v1.2")}
    rep = {"scene": "econ_cartoon (은행 금고 앞 노란 후드티 캐릭터)", "route": "econ_cartoon",
           "conditions": {"seed": seed, "width": w, "height": h, "style": "webtoon_pro",
                          "prompt": sc["prompt"], "negative": suite["negative"]}}
    comfy = ComfyImageAdapter(registry.COMFY_URL)
    if not ensure_comfy(comfy):
        rep["error"] = "ComfyUI 꺼짐"
        return rep
    models = registry.detect_installed()
    am = registry.get("anima", models)
    rep["anima_install"] = {"installed": am.get("installed"), "missing": am.get("missing"),
                            "resolved_files": am.get("resolved_files"), "workflow": am.get("workflow"),
                            "default_steps": am.get("default_steps"), "prompt_prefix": am.get("prompt_prefix"),
                            "license": am.get("license"), "commercial_ok": am.get("commercial_ok"),
                            "outputs_commercial_ok": True}
    for key, (mid, png, label) in cells.items():
        comfy.free()
        log(f"{key} {mid} 생성")
        t0 = time.time()
        res = router.route_and_run("econ_cartoon", {"model": mid, "prompt": sc["prompt"], "negative": suite["negative"],
                                                    "style": "webtoon_pro", "seed": seed, "width": w, "height": h,
                                                    "out_path": str(png)}, models=models)
        r = res.get("result") or {}
        rep[key] = {"label": label, "model": mid, "image": str(png.relative_to(ROOT)), "ok": bool(res.get("ok")),
                    "elapsed_sec": r.get("elapsed_sec"), "wall_sec": round(time.time() - t0, 2),
                    "peak_vram_mb": r.get("peak_vram_mb"), "steps": (r.get("extra") or {}).get("steps"),
                    "error": r.get("error") or res.get("error")}
        log(f"  → ok={rep[key]['ok']} {rep[key]['elapsed_sec']}s {rep[key]['error'] or ''}")
    comfy.free()
    a, b = rep["A"], rep["B"]
    sub = (f"econ_cartoon · 시드 {seed} · {w}x{h} · 둘 다 webtoon_pro · "
           f"소요 {a.get('elapsed_sec')}s / {b.get('elapsed_sec')}s · 왼쪽 FLUX.2 klein / 오른쪽 Anima")
    build_ab_grid(cells["A"][1], cells["B"][1], GRID, sub, labels=(cells["A"][2], cells["B"][2]),
                  title="카툰 대결 — FLUX.2 klein vs Anima Turbo")
    rep["grid"] = str(GRID.relative_to(ROOT))
    rep["ok"] = a["ok"] and b["ok"]
    return rep


# --------------------------------------------------------------------------- 2. TTS
def run_edge(out_wav: Path) -> dict:
    rep = {"engine": "edge-tts", "voice": EDGE_VOICE, "out": str(out_wav.relative_to(ROOT)), "ok": False}
    try:
        import edge_tts
        mp3 = out_wav.with_suffix(".mp3")
        t0 = time.time()
        asyncio.run(edge_tts.Communicate(LINE, EDGE_VOICE).save(str(mp3)))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-ar", "24000", "-ac", "1", str(out_wav)],
                       check=True)
        mp3.unlink(missing_ok=True)
        rep["generate_sec"] = round(time.time() - t0, 2)
        rep["audio_sec"] = wav_seconds(out_wav)
        rep["ok"] = True
        rep["note"] = "MS 클라우드 TTS(네트워크 필요), GPU 0"
    except Exception as e:  # noqa: BLE001
        rep["error"] = f"{type(e).__name__}: {e}"
    return rep


def wav_seconds(p: Path) -> float | None:
    import wave
    try:
        with wave.open(str(p)) as w:
            return round(w.getnframes() / w.getframerate(), 2)
    except Exception:  # noqa: BLE001
        return None


def run_qwen(out_wav: Path) -> dict:
    rep = {"engine": "qwen3_tts_1_7b_customvoice", "speaker": "Sohee", "out": str(out_wav.relative_to(ROOT)),
           "venv": str(TTS_PY.relative_to(ROOT)), "license": "apache-2.0", "commercial_ok": True, "ok": False}
    if not TTS_PY.is_file():
        rep["error"] = "tts_venv 없음 — py -3.12 -m venv tts_venv 후 torch(cu128)·qwen-tts 설치"
        return rep
    try:   # ComfyUI 가 VRAM 을 잡고 있으면 비운다
        from ai_gateway.adapters import ComfyImageAdapter
        ComfyImageAdapter(registry.COMFY_URL).free()
    except Exception:  # noqa: BLE001
        pass
    t0 = time.time()
    p = subprocess.run([str(TTS_PY), str(ROOT / "tools" / "qwen3_tts_worker.py"), "--text", LINE, "--out", str(out_wav)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    rep["wall_sec"] = round(time.time() - t0, 2)
    line = next((ln for ln in reversed(p.stdout.splitlines()) if ln.startswith("RESULT ")), None)
    if line:
        rep.update(json.loads(line[7:]))
        rep["out"] = str(out_wav.relative_to(ROOT))
    else:
        rep["error"] = f"exit {p.returncode}: {(p.stderr or p.stdout)[-600:]}"
    return rep


def run_tts() -> dict:
    RENDERED.mkdir(parents=True, exist_ok=True)
    log("edge-tts 생성")
    edge = run_edge(RENDERED / "edge_tts_sample.wav")
    log(f"  → ok={edge['ok']} {edge.get('error', '')}")
    log("Qwen3-TTS(Sohee) 생성 — 모델 로드 포함")
    qwen = run_qwen(RENDERED / "qwen3_tts_sample.wav")
    log(f"  → ok={qwen['ok']} {qwen.get('error', '')}")
    return {"text": LINE, "qwen3_tts": qwen, "edge_tts": edge, "ok": qwen["ok"] and edge["ok"]}


# --------------------------------------------------------------------------- 3. YuE v1 사전 점검
def _pip_has(py: Path, names: list[str]) -> dict:
    if not py.is_file():
        return {n: None for n in names}
    code = ("import importlib.util,json,sys;"
            "print(json.dumps({n: importlib.util.find_spec(n) is not None for n in sys.argv[1:]}))")
    try:
        p = subprocess.run([str(py), "-c", code, *names], capture_output=True, text=True, timeout=120)
        return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}


def run_yue() -> dict:
    folders = {"stage1_7b_jp_kr": "m-a-p__YuE-s1-7B-anneal-jp-kr-cot", "stage2_1b": "m-a-p__YuE-s2-1B-general",
               "xcodec_mini_infer": "m-a-p__xcodec_mini_infer"}
    fl = {}
    for k, name in folders.items():
        d = MODELS_AUDIO / name
        files = list(d.rglob("*")) if d.is_dir() else []
        fl[k] = {"path": str(d.relative_to(ROOT)), "exists": d.is_dir(),
                 "size_gb": round(sum(f.stat().st_size for f in files if f.is_file()) / 1e9, 2)}
    s1 = MODELS_AUDIO / folders["stage1_7b_jp_kr"]
    fl["stage1_7b_jp_kr"]["shards_ok"] = all((s1 / f"model-0000{i}-of-00003.safetensors").is_file() for i in (1, 2, 3))
    xc = MODELS_AUDIO / folders["xcodec_mini_infer"]
    fl["xcodec_mini_infer"]["ckpt_ok"] = (xc / "final_ckpt" / "ckpt_00360000.pth").is_file()
    code_dirs = [p for p in (ROOT / "external_studios" / "YuE", ROOT / "external_studios" / "YuEGP",
                             MODELS_AUDIO / "YuE", MODELS_AUDIO / "YuEGP") if p.is_dir()]
    pkgs = ["torch", "transformers", "mmgp", "flash_attn", "einops", "omegaconf", "torchaudio", "sentencepiece"]
    ready_pkgs = _pip_has(TTS_PY, pkgs)
    missing = [k for k, v in ready_pkgs.items() if v is False]
    weights_ok = all(v["exists"] for v in fl.values()) and fl["stage1_7b_jp_kr"]["shards_ok"] and fl["xcodec_mini_infer"]["ckpt_ok"]
    return {"license": "apache-2.0", "commercial_ok": True, "ran_generation": False,
            "weights": fl, "weights_ok": weights_ok,
            "inference_code": {"found": [str(p.relative_to(ROOT)) for p in code_dirs],
                               "ok": bool(code_dirs),
                               "need": "git clone github.com/deepbeepmeep/YuEGP (12GB 용 mmgp 오프로딩 프로필) — 아직 없음"
                                       if not code_dirs else "있음"},
            "packages_in_tts_venv": ready_pkgs, "packages_missing": missing,
            "vram_note": "7B bf16 ≈ 14GB → RTX 4070 SUPER 12GB 는 YuEGP 프로필(mmgp 오프로딩·int8)로만 가능, 느림",
            "ready": weights_ok and bool(code_dirs) and not missing,
            "next_steps": ["YuEGP clone (external_studios/ 아래, 커밋 금지)",
                           "별도 venv 또는 tts_venv 에 mmgp·omegaconf·einops·sentencepiece 설치 (flash-attn 은 윈도 생략 가능)",
                           "짧은 30초 BGM 시험은 다음 턴에 따로"]}


# --------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=("image", "tts", "yue"))
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args(argv)
    report = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.is_file() else {}
    report.update({"phase": 57, "task": "작업 지시서 #50 — Anima Turbo v1.2 vs FLUX.2 klein(webtoon_pro) · "
                                        "Qwen3-TTS 한국어 성우 테스트 · YuE v1 사전 점검"})
    report.setdefault("timings_sec", {})
    for part, fn in (("image", run_image), ("tts", run_tts), ("yue", run_yue)):
        if a.only and a.only != part:
            continue
        t0 = time.time()
        try:
            report[part] = fn()
        except Exception as e:  # noqa: BLE001
            report[part] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        report["timings_sec"][part] = round(time.time() - t0, 2)
        report[part]["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    report["errors"] = {k: report[k].get("error") or (report[k].get("qwen3_tts") or {}).get("error")
                        for k in ("image", "tts") if k in report}
    report["errors"] = {k: v for k, v in report["errors"].items() if v}
    report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    OUT.mkdir(parents=True, exist_ok=True)
    uploads = [REPORT]
    if GRID.is_file():
        uploads.append(GRID)
    for n in ("qwen3_tts_sample.wav", "edge_tts_sample.wav"):
        if (RENDERED / n).is_file():
            uploads.append(RENDERED / n)
    if not a.no_upload:
        report["uploaded_to"] = str(DRIVE_OUT)
        report["uploaded_files"] = [p.name for p in uploads]
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.copy2(REPORT, RENDERED / REPORT.name) if RENDERED.is_dir() else None
    if not a.no_upload:
        try:
            DRIVE_OUT.mkdir(parents=True, exist_ok=True)
            for p in uploads:
                shutil.copy2(p, DRIVE_OUT / p.name)
        except Exception as e:  # noqa: BLE001
            report["upload_error"] = str(e)
            REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2)[:6000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
