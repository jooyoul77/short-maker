"""Phase 55 로컬 TTS(Qwen3-TTS·CosyVoice2) · 작곡(YuE2/YuE v1) · 애니 그림(Anima) 설치 전 점검표.

    python -m ai_gateway.audio_anima_audit             output/bench/audio_anima_audit.json 생성
    python -m ai_gateway.audio_anima_audit --publish   + 구글 드라이브 shorts-queue/rendered/ 복사

저장소·라이선스·용량·sha256 은 HuggingFace 공개 API(2026-12-04, revision 고정)에서 확인한 값,
VRAM 은 모델 카드 수치(YuE2 = 카드 실측표) 또는 파라미터 수 기준 추정치(estimate 로 표시)다.
PC 사양과 설치 여부는 실행할 때 실제로 조회한다. 모델은 받지 않는다 → scripts\\download_audio_anima.bat
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai_gateway.external_audit import comfy_dir, system_specs  # noqa: E402

OUT = ROOT / "output" / "bench" / "audio_anima_audit.json"
MODEL_DIR = ROOT / "models_audio"
CHECKED = "2026-12-04"

CANDIDATES = [
    {"id": "qwen3_tts_1_7b", "role": "TTS (성우급 한국어 내레이션)", "pick": True,
     "repo": "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice", "revision": "0c0e3051f131929182e2c023b9537f8b1c68adfe",
     "github": "github.com/QwenLM/Qwen3-TTS", "license": "apache-2.0", "commercial_ok": True,
     "download_gb": 4.52, "params": "1.7B", "korean": "지원 (한국어 전용 화자 'Sohee' 포함, 10개 언어)",
     "vram_gb": 6, "vram_note": "estimate: 1.7B bf16 ≈ 3.8GB 가중치 + 토크나이저 0.7GB + 여유 (FlashAttention2 권장, 윈도는 sdpa)",
     "fits_rtx4070_12gb": "yes",
     "files": [{"path": "model.safetensors", "bytes": 3833402552,
                "sha256": "38b1d5971bdbd982b561cccec982669a53b0537c3cf5e9bd4778ed07bb2f5137"},
               {"path": "speech_tokenizer/model.safetensors", "bytes": 682293092,
                "sha256": "836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258"}],
     "install": "pip install -U qwen-tts (별도 venv 권장)",
     "note": "가벼운 대안: Qwen3-TTS-12Hz-0.6B-Base 2.5GB (목소리 복제 전용)"},
    {"id": "cosyvoice2_0_5b", "role": "TTS (3초 목소리 복제·대안)", "pick": False,
     "repo": "FunAudioLLM/CosyVoice2-0.5B", "revision": "eec1ae6c79877dbd9379285cf8789c9e0879293d",
     "github": "github.com/FunAudioLLM/CosyVoice", "license": "apache-2.0", "commercial_ok": True,
     "download_gb": 4.86, "params": "0.5B", "korean": "지원 (중·영·일·한 + 중국 방언)",
     "vram_gb": 4, "vram_note": "estimate: LLM 0.5B + flow·hift, 실사용 3~5GB",
     "fits_rtx4070_12gb": "yes",
     "files": [{"path": "llm.pt", "bytes": 2023316821,
                "sha256": "b144ef55b51ce8cfb79a73c90dbba0bdaba4e451c0ebcfab20f769264f84a608"},
               {"path": "flow.pt", "bytes": 450575567,
                "sha256": "ff4c2f867674411e0a08cee702996df13fa67c1cd864c06108da88d16d088541"}],
     "install": "git clone --recursive github.com/FunAudioLLM/CosyVoice + conda(python 3.10) — 리눅스/WSL2 가 수월",
     "note": "후속 Fun-CosyVoice3-0.5B-2512 (9.75GB, Apache-2.0) 도 있음. 기본 화자는 Qwen3-TTS 가 한국어에 유리"},
    {"id": "yue2_3b", "role": "작곡 (가사+스타일 → 보컬 포함 곡)", "pick": False,
     "repo": "m-a-p/YuE2-3B (+ m-a-p/YuE2-Vae)", "revision": "8f24312f187763b9854adeec87e437e2b03bbff1",
     "github": "github.com/multimodal-art-projection/YuE", "license": "cc-by-nc-4.0", "commercial_ok": False,
     "download_gb": 7.79, "params": "3B", "korean": "모델 카드 언어 표기는 zh·en (한국어 미표기)",
     "vram_gb": 11.2, "vram_note": "모델 카드 실측: RTX 4090 피크 11.0~11.2GiB, 최대 문맥 14.1GiB. 권장 24GB GPU + 호스트 RAM 24GB, 리눅스 전용",
     "fits_rtx4070_12gb": "borderline — 12GB 는 짧은 곡도 OOM 위험, 윈도 미지원(WSL2 필요)",
     "files": [{"path": "YuE2-3B/model.safetensors", "bytes": 7261441640,
                "sha256": "1d55c42c1a9875c34f5d736e15078449992b044e807ce2a138e6cf289a1e59e9"},
               {"path": "YuE2-Vae/model.safetensors", "bytes": 530512720,
                "sha256": "807ce9d5149fa27c5ad3e6582058469852e908f6c5acc8c8aa338e7ab7751346"}],
     "install": "Linux · Python 3.10+ · pip install yue2_infer-*.whl (GitHub 릴리스)",
     "note": "비상업(CC-BY-NC-4.0) → 수익 채널 BGM 사용 불가. 다운로드 스크립트 6번(확인 질문 후)으로만 받음"},
    {"id": "yue_v1_kr", "role": "작곡 대안 (상업 가능, 한국어 가사)", "pick": True,
     "repo": "m-a-p/YuE-s1-7B-anneal-jp-kr-cot + YuE-s2-1B-general + xcodec_mini_infer",
     "revision": "9dd546b94b2316c0b994176c98c831d74f66a425",
     "github": "github.com/multimodal-art-projection/YuE", "license": "apache-2.0", "commercial_ok": True,
     "download_gb": 18.29, "params": "7B + 1B", "korean": "지원 (jp-kr 전용 stage1)",
     "vram_gb": 14, "vram_note": "estimate: 7B bf16 ≈ 14GB → 12GB 는 YuEGP(mmgp 오프로딩)·int8 로 느리게 가능",
     "fits_rtx4070_12gb": "with_offload",
     "files": [{"path": "s1/model-00001-of-00003.safetensors", "bytes": 4915933984,
                "sha256": "af535590740c9c2bdacf07256534264ed1a171aa665e6ae6d41412aca309c41f"},
               {"path": "s1/model-00002-of-00003.safetensors", "bytes": 4934842808,
                "sha256": "b593d798686bd09008095ffc9ec67f6531a547bdcec9248ff9c9aa90a2af9ed2"},
               {"path": "s1/model-00003-of-00003.safetensors", "bytes": 2598483736,
                "sha256": "7324837379edd2fa9a6aa44eccf8ea7e3c36cf614cbad4112cac465f4dcb6fe7"},
               {"path": "s2/model.safetensors", "bytes": 3925119920,
                "sha256": "87839fa9693a15d84c6bc96df2ac270063d4d87598b0fd0555996fe934fdf42f"}],
     "install": "git clone github.com/multimodal-art-projection/YuE → infer.py (12GB 는 YuEGP 프로필 권장)",
     "note": "현재 registry 'yue2'(수동 wav 덮어쓰기) 자리에 들어갈 상업 안전 후보"},
    {"id": "anima_turbo", "role": "애니/카툰 그림 (ComfyUI 기본 지원)", "pick": False,
     "repo": "circlestone-labs/Anima (split_files: anima-turbo-v1.2 + qwen_3_06b_base + qwen_image_vae)",
     "revision": "1bb9a04f43992ebb2ad28bcdb79bf14fc6ddf101",
     "github": "huggingface.co/circlestone-labs/Anima", "license": "circlestone-labs-non-commercial (+ NVIDIA Open Model)",
     "commercial_ok": False, "outputs_commercial_ok": True,
     "download_gb": 5.63, "params": "2B (Cosmos-Predict2 기반)", "korean": "-(그림 모델, 한글은 Pillow 합성 규칙 그대로)",
     "vram_gb": 8, "vram_note": "estimate: 2B 가중치 4.2GB + TE 1.2GB, 1024px 기준 6~8GB",
     "fits_rtx4070_12gb": "yes",
     "files": [{"path": "diffusion_models/anima-turbo-v1.2.safetensors", "bytes": 4182230656,
                "sha256": "61399914175858db09b03f329a93193277a8e682077695b5ee006c12fb22be21"},
               {"path": "text_encoders/qwen_3_06b_base.safetensors", "bytes": 1192135096,
                "sha256": "cd2a512003e2f9f3cd3c32a9c3573f820bb28c940f73c57b1ddaa983d9223eba"},
               {"path": "vae/qwen_image_vae.safetensors", "bytes": 253806246,
                "sha256": "a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f"}],
     "install": "ComfyUI 네이티브 지원 — 파일 3개만 models 폴더에. Turbo: CFG 1·8~12스텝, 일반: 30~50스텝 CFG 4~5",
     "note": ("모델 카드: 모델·파생물은 비상업이지만 '생성 이미지는 상업 사용 가능'(이미지 판매·유료 제품 에셋 허용). "
              "API 유료 호스팅·제품 내장은 금지. 우리 쓰임(로컬 생성 → 쇼츠 그림)은 출력물 사용이라 허용 범위. "
              "라우터 require_commercial 은 모델 라이선스 기준이라 그대로 건너뜀(쓰려면 payload model 강제 지정). "
              "Danbooru 태그 학습 → 프롬프트 앞 'masterpiece, best quality, score_7, safe,' 권장")},
]


def installed(c: dict, comfy: Path | None) -> dict:
    if c["id"] == "anima_turbo":
        base = comfy / "models" if comfy else None
        have = [f["path"] for f in c["files"] if base and (base / f["path"]).is_file()
                and (base / f["path"]).stat().st_size == f["bytes"]]
    else:
        # models_audio/<org>__<repo>/... 아래에서 파일 이름 + 바이트 크기가 같은 것을 찾는다
        have = [f["path"] for f in c["files"] if MODEL_DIR.is_dir()
                and any(p.is_file() and p.stat().st_size == f["bytes"] for p in MODEL_DIR.rglob(Path(f["path"]).name))]
    return {"installed": len(have) == len(c["files"]), "files_present": len(have), "files_total": len(c["files"])}


def build() -> dict:
    specs = system_specs()
    comfy = comfy_dir()
    vram = specs.get("vram_gb") or 12
    rows = []
    for c in CANDIDATES:
        rows.append({**c, **installed(c, comfy), "vram_headroom_gb": round(vram - c["vram_gb"], 1)})
    picks = [r for r in rows if r["pick"]]
    return {
        "phase": 55, "task": "작업 지시서 #48 — Qwen3-TTS/CosyVoice2 · YuE2 · Anima RTX 4070 12GB 호환성·용량 점검",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "facts_checked": CHECKED,
        "source": "HuggingFace 공개 API (api/models/<repo>, revision 고정) + 모델 카드 README",
        "system": specs, "model_dir": str(MODEL_DIR), "comfy_dir": str(comfy) if comfy else None,
        "candidates": rows,
        "recommendation": {
            "tts": "Qwen3-TTS 1.7B CustomVoice (한국어 화자 Sohee, Apache-2.0, 12GB 여유)",
            "tts_backup": "CosyVoice2 0.5B (목소리 복제, Apache-2.0)",
            "music": "YuE v1 jp-kr (Apache-2.0) — 12GB 는 오프로딩 필요. YuE2 는 비상업+24GB 권장이라 시험용만",
            "cartoon": "기본은 flux2_klein_4b + webtoon_pro 유지. Anima Turbo 는 그림 상업 OK 라 2차 A/B 후보",
            "download_gb_safe_bundle": round(sum(r["download_gb"] for r in rows if r["id"] != "yue2_3b"), 2),
            "download_gb_picks": round(sum(r["download_gb"] for r in picks), 2),
        },
        "download_script": r"scripts\download_audio_anima.bat (5 = 상업 안전 전부, 6 = YuE2 비상업 시험용, -DryRun 시험)",
        "license_flags": [
            "YuE2-3B·YuE2-Vae: CC-BY-NC-4.0 → registry yue2 의 apache-2.0 표기를 정정 (Phase 55)",
            "Anima: 모델 비상업 / 생성 이미지 상업 OK",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--publish", action="store_true", help="드라이브 shorts-queue/rendered/ 에 복사")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    data = build()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    s = data["system"]
    print(f"[audit] {out}")
    print(f"[audit] GPU {s.get('gpu')} {s.get('vram_gb')}GB")
    for r in data["candidates"]:
        print(f"  {r['id']:<16} {r['download_gb']:>6.2f}GB  VRAM~{r['vram_gb']}GB  12GB:{r['fits_rtx4070_12gb'][:14]:<14} "
              f"{r['license']:<14.14} 설치:{'O' if r['installed'] else 'X'}")
    if a.publish:
        from ai_gateway.bench import publish
        print("[audit] 드라이브:", publish([out]) or "업로드 생략")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
