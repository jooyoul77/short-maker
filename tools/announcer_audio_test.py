"""Phase 61 (작업 지시서 #54): 아나운서 방송 EQ 마스터링 + CosyVoice2-0.5B 음색 복제 점검.

  studio\\.venv\\Scripts\\python.exe tools\\announcer_audio_test.py [--no-upload]

결과: rendered/sohee_announcer_mastered.wav · announcer_audio_report.json
      (+ cosyvoice2_clone_sample.wav, 환경이 될 때만) → G:\\내 드라이브\\shorts-queue\\rendered\\
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_gateway.audio_mastering import master_announcer_voice, measure_loudness  # noqa: E402

DRIVE_OUT = Path(r"G:\내 드라이브\shorts-queue\rendered")
RENDERED = ROOT / "rendered"
SRC = RENDERED / "vtuber_analyst_voice_sohee.wav"
COSY_DIR = ROOT / "models_audio" / "FunAudioLLM__CosyVoice2-0.5B"
TTS_PY = ROOT / "tts_venv" / "Scripts" / "python.exe"
COSY_FILES = ["cosyvoice2.yaml", "llm.pt", "flow.pt", "hift.pt", "campplus.onnx",
              "speech_tokenizer_v2.onnx", "CosyVoice-BlankEN/model.safetensors"]
COSY_DEPS = ["cosyvoice", "hyperpyyaml", "modelscope", "onnxruntime", "conformer", "diffusers",
             "matcha", "wetext", "lightning", "torchaudio", "transformers"]
CLONE_TEXT = "오늘 코스피는 외국인 매수세에 힘입어 소폭 올랐습니다"


def run_mastering() -> dict:
    out = RENDERED / "sohee_announcer_mastered.wav"
    info = master_announcer_voice(SRC, out)
    info["before"] = measure_loudness(SRC)
    info["after"] = measure_loudness(out)
    info["under_0_5s"] = info["seconds"] <= 0.5
    return info


def probe_cosyvoice() -> dict:
    rep: dict = {"model_dir": str(COSY_DIR), "files": {}}
    for f in COSY_FILES:
        p = COSY_DIR / f
        rep["files"][f] = round(p.stat().st_size / 1e6, 1) if p.exists() else None
    rep["weights_ok"] = all(v for v in rep["files"].values())
    code = ("import importlib.util,json;print(json.dumps({m: importlib.util.find_spec(m) is not None for m in %r}))"
            % COSY_DEPS)
    for name, py in [("tts_venv", TTS_PY), ("studio_venv", Path(sys.executable))]:
        if not py.exists():
            rep[name] = "venv 없음"
            continue
        r = subprocess.run([str(py), "-c", code], capture_output=True, text=True)
        rep[name] = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-300:]
    repo = list((ROOT / "external_studios").glob("CosyVoice*")) + list(ROOT.glob("CosyVoice*"))
    rep["code_repo"] = str(repo[0]) if repo else None
    ready = rep["code_repo"] and isinstance(rep.get("tts_venv"), dict) and rep["tts_venv"].get("hyperpyyaml")
    rep["status"] = "ready" if ready else "env_missing"
    if not ready:
        rep["error"] = ("가중치(llm.pt·flow.pt·hift.pt·campplus·speech_tokenizer)는 다 있지만, 이를 돌리는 "
                        "CosyVoice 코드(cosyvoice 패키지 = GitHub FunAudioLLM/CosyVoice + third_party/Matcha-TTS)와 "
                        "hyperpyyaml·modelscope·conformer·diffusers·lightning·wetext 가 어느 venv 에도 없음. "
                        "cosyvoice2.yaml 이 !new:cosyvoice.llm.llm.Qwen2LM 처럼 코드 클래스를 직접 불러서 코드 없이는 로딩 불가.")
        rep["conflict"] = ("공식 requirements 는 torch 2.3.1·transformers 4.51.3·pynini(윈도우 빌드 실패 잦음)를 고정 → "
                           "tts_venv(torch 2.11 cu128·transformers 4.57.3, Qwen3-TTS 용)에 넣으면 Qwen3-TTS 가 깨질 위험.")
        rep["solution"] = [
            "external_studios\\CosyVoice 에 git clone --recursive https://github.com/FunAudioLLM/CosyVoice (커밋 금지)",
            "별도 cosy_venv(Python 3.10) 생성 → torch 2.3.1 cu121 + requirements.txt (pynini 는 빼고 wetext 사용)",
            "tools\\cosyvoice2_worker.py 를 qwen3_tts_worker.py 처럼 분리 실행: "
            "CosyVoice2(models_audio\\FunAudioLLM__CosyVoice2-0.5B).inference_zero_shot(문장, 레퍼런스 대본, 16k 레퍼런스 wav)",
            "레퍼런스 wav 는 3~10초·대본 텍스트를 정확히 같이 넣어야 음색 복제 품질이 나옴",
        ]
    rep["clone_text"] = CLONE_TEXT
    return rep


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args()
    report: dict = {"phase": 61, "task": "작업 지시서 #54", "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "source": str(SRC)}
    try:
        report["mastering"] = run_mastering()
    except Exception as e:  # noqa: BLE001
        report["mastering"] = {"error": str(e)}
    report["cosyvoice2"] = probe_cosyvoice()
    files = [RENDERED / "sohee_announcer_mastered.wav"]
    clone = RENDERED / "cosyvoice2_clone_sample.wav"
    if clone.exists():
        files.append(clone)
    rp = RENDERED / "announcer_audio_report.json"
    if not a.no_upload:
        report["uploaded_to"] = str(DRIVE_OUT)
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    files.append(rp)
    if not a.no_upload:
        try:
            DRIVE_OUT.mkdir(parents=True, exist_ok=True)
            for p in files:
                if p.exists():
                    shutil.copy2(p, DRIVE_OUT / p.name)
            print("업로드:", DRIVE_OUT)
        except Exception as e:  # noqa: BLE001
            print("업로드 실패:", e)
            return 1
    print(json.dumps({"mastering": report["mastering"].get("seconds", report["mastering"]),
                      "after": report["mastering"].get("after"),
                      "cosyvoice2": report["cosyvoice2"]["status"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
