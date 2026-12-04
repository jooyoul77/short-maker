"""모델 등록부 (Phase 39) — 모델별 메타데이터 + 집 PC 설치 여부 자동 탐지.

새 모델 추가 = MODELS 에 dict 1개. 필드:
  id · kind(image|text|bgm|video|tts) · adapter(comfyui|comfyui_video|ollama|cmd|qwen3_tts|edge_tts|qwen4_api) · license · commercial_ok · default_steps · notes
  tts    : venv_python + model_dir (qwen3_tts) 또는 detect_python_modules (edge_tts), default_voice (Phase 58)
  comfyui: files {models 하위폴더: [glob, ...]} (전부 있어야 installed) + workflow(그래프 조립 규칙)
           ai_gateway/workflows/<id>.json (ComfyUI Export(API)) 이 있으면 그 그래프를 우선 쓴다.
  ollama : ollama_name (ollama list 이름)
  cmd    : detect_env(설치 폴더 환경변수) / detect_cmd(실행 파일)
  download: 미설치 시 사람이 직접 받는 안내 (자동 대용량 다운로드는 하지 않는다)
라이선스 판단은 '모델 가중치' 기준이며, 배포 전 모델 카드를 한 번 더 확인한다(license_checked 날짜).
"""
from __future__ import annotations

import copy
import fnmatch
import json
import os
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMFY_URL = os.environ.get("AI_GATEWAY_COMFY", "http://127.0.0.1:8188")
OLLAMA_URL = os.environ.get("AI_GATEWAY_OLLAMA", "http://127.0.0.1:11434")
WORKFLOW_DIR = Path(__file__).resolve().parent / "workflows"

# ComfyUI models 하위 폴더 별칭 (옛 이름 ↔ 새 이름)
DIR_ALIASES = {"diffusion_models": ("diffusion_models", "unet"), "text_encoders": ("text_encoders", "clip"),
               "checkpoints": ("checkpoints",), "vae": ("vae",)}

MODELS: list[dict] = [
    # ------------------------------------------------------------------ 이미지
    {"id": "flux1_schnell", "kind": "image", "adapter": "comfyui", "license": "apache-2.0", "commercial_ok": True,
     "default_steps": 4, "notes": "현재 econ_cartoon·product_short 기본 모델. 4스텝·CFG1.",
     "files": {"checkpoints": ["flux1-schnell-fp8*.safetensors"]},
     "workflow": {"type": "checkpoint", "ckpt": "flux1-schnell-fp8*.safetensors", "latent": "EmptySD3LatentImage",
                  "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
     "download": "huggingface.co/Comfy-Org/flux1-schnell → checkpoints/flux1-schnell-fp8.safetensors",
     "license_checked": "2026-12-04"},
    {"id": "z_image_turbo", "kind": "image", "adapter": "comfyui", "license": "apache-2.0", "commercial_ok": True,
     "default_steps": 8, "notes": "Tongyi Z-Image Turbo 6B. 8스텝·CFG1, 실사·한글 프롬프트 이해 강점. 12GB VRAM bf16 가능.",
     "files": {"diffusion_models": ["z_image_turbo*.safetensors"], "text_encoders": ["qwen_3_4b*.safetensors"],
               "vae": ["ae.safetensors"]},
     "workflow": {"type": "unet", "unet": "z_image_turbo*.safetensors", "clip": "qwen_3_4b*.safetensors",
                  "clip_type": "lumina2", "vae": "ae.safetensors", "shift": 3.0, "latent": "EmptySD3LatentImage",
                  "cfg": 1.0, "sampler": "res_multistep", "scheduler": "simple"},
     "download": ("huggingface.co/Comfy-Org/z_image_turbo → diffusion_models/z_image_turbo_bf16.safetensors, "
                  "text_encoders/qwen_3_4b.safetensors, vae/ae.safetensors"),
     "license_checked": "2026-12-04"},
    {"id": "flux2_klein_4b", "kind": "image", "adapter": "comfyui", "license": "apache-2.0", "commercial_ok": True,
     "default_steps": 4, "notes": "FLUX.2 [klein] 4B (4B 만 Apache-2.0, 9B 는 비상업). 4스텝 증류.",
     "files": {"diffusion_models": ["flux-2-klein-4b*.safetensors"], "text_encoders": ["qwen_3_4b*.safetensors"],
               "vae": ["flux2-vae*.safetensors"]},
     "workflow": {"type": "unet", "unet": "flux-2-klein-4b*.safetensors", "clip": "qwen_3_4b*.safetensors",
                  "clip_type": "flux2", "vae": "flux2-vae*.safetensors", "latent": "EmptyFlux2LatentImage",
                  "cfg": 1.0, "sampler": "euler", "scheduler": "simple"},
     "download": ("huggingface.co/Comfy-Org/flux2-klein → diffusion_models/flux-2-klein-4b(-fp8).safetensors, "
                  "text_encoders/qwen_3_4b.safetensors, vae/flux2-vae.safetensors (9B 는 받지 말 것: 비상업)"),
     "license_checked": "2026-12-04"},
    {"id": "anima", "kind": "image", "adapter": "comfyui", "license": "circlestone-nc", "commercial_ok": False,
     "default_steps": 10, "notes": ("애니/웹툰 그림체 후보(Cosmos 기반 2B). Phase 55 모델 카드 확인: 모델은 비상업 라이선스, "
                                    "생성 이미지는 상업 사용 가능. 라우터는 모델 기준이라 건너뜀(쓰려면 model 강제). "
                                    "Phase 57: anima-turbo-v1.2 기준 CFG 1·10스텝·er_sde(ComfyUI 공식 Anima 블루프린트 샘플러). "
                                    "CLIPLoader 는 stable_diffusion 타입이어도 qwen_3_06b 가중치로 Anima 인코더 자동 인식. "
                                    "프롬프트 앞에 prompt_prefix(품질 태그)를 붙인다."),
     "prompt_prefix": "masterpiece, best quality, score_7, safe, ",
     "files": {"diffusion_models": ["anima*.safetensors"], "text_encoders": ["qwen_3_06b*.safetensors"],
               "vae": ["qwen_image_vae*.safetensors"]},
     "workflow": {"type": "unet", "unet": "anima*.safetensors", "clip": "qwen_3_06b*.safetensors",
                  "clip_type": "stable_diffusion", "vae": "qwen_image_vae*.safetensors", "latent": "EmptyLatentImage",
                  "cfg": 1.0, "sampler": "er_sde", "scheduler": "simple"},
     "download": "huggingface.co/circlestone-labs/Anima → split_files 의 diffusion_models·text_encoders·vae",
     "license_checked": "2026-12-04"},
    {"id": "illustrious_xl", "kind": "image", "adapter": "comfyui", "license": "creativeml-openrail-m", "commercial_ok": True,
     "default_steps": 24, "notes": ("Illustrious-XL v2.0 (SDXL 기반 2D·웹툰·버튜버 캐릭터 작화, 단일 체크포인트 6.94GB·VAE 포함). "
                                    "Phase 59 HfApi 확인: OnomaAIResearch/Illustrious-XL-v2.0 = CreativeML OpenRAIL-M → "
                                    "생성 이미지 상업 사용 가능(사용 제한 조항만 지킴). v0.1(early-release-v0)은 FAIPL-1.0-SD 로 "
                                    "수익화 비권장이라 기본값에서 제외. 권장 크기 768x1344(9:16) 또는 1024x1536, "
                                    "CFG 5·24스텝·dpmpp_2m+karras, Danbooru 태그식 프롬프트."),
     "prompt_prefix": "masterpiece, best quality, very aesthetic, absurdres, ",
     "default_negative": ("lowres, worst quality, low quality, bad anatomy, bad hands, extra fingers, missing fingers, "
                          "text, watermark, signature, username, jpeg artifacts, blurry"),
     "files": {"checkpoints": ["illustrious-xl-v2.0*.safetensors"]},
     "workflow": {"type": "checkpoint", "ckpt": "illustrious-xl-v2.0*.safetensors", "latent": "EmptyLatentImage",
                  "cfg": 5.0, "sampler": "dpmpp_2m", "scheduler": "karras"},
     "download": ("scripts\\download_audio_anima.bat 7번 (huggingface.co/OnomaAIResearch/Illustrious-XL-v2.0 → "
                  "checkpoints/Illustrious-XL-v2.0.safetensors, 6.94GB, sha256 검사)"),
     "license_checked": "2026-12-05"},
    # ------------------------------------------------------------------ 영상 (I2V, Phase 40 — 자리 예약)
    {"id": "wan2_2_5b", "kind": "video", "adapter": "comfyui_video", "license": "apache-2.0", "commercial_ok": True,
     "default_steps": 28, "notes": ("Wan 2.2 TI2V 5B. 첫 3초 훅 모션 I2V. 24fps·704x1216·2.5초(OOM 시 576x1024), "
                                    "깜빡임·흔들림·일그러짐 네거티브 가드 기본. 12GB VRAM 은 fp8/오프로딩 권장. "
                                    "미설치면 라우터가 정적 켄번즈로 폴백."),
     "files": {"diffusion_models": ["wan2.2_ti2v_5b*.safetensors"], "text_encoders": ["umt5_xxl*.safetensors"],
               "vae": ["wan2.2_vae*.safetensors"]},
     "workflow": {"type": "wan22_ti2v", "unet": "wan2.2_ti2v_5b*.safetensors", "clip": "umt5_xxl*.safetensors",
                  "clip_type": "wan", "vae": "wan2.2_vae*.safetensors", "shift": 8.0, "cfg": 5.0,
                  "sampler": "uni_pc", "scheduler": "simple"},
     "download": ("huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged → diffusion_models/wan2.2_ti2v_5B_fp16.safetensors, "
                  "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors, vae/wan2.2_vae.safetensors (주말 수동 설치)"),
     "license_checked": "2026-12-04"},
    # ------------------------------------------------------------------ 텍스트 (Ollama)
    {"id": "qwen3_5_9b", "kind": "text", "adapter": "ollama", "ollama_name": "qwen3.5:9b", "license": "apache-2.0",
     "commercial_ok": True, "default_steps": None, "notes": "Qwen3.5 9B Q4_K_M. 한국어 대본·JSON 구조화 기본 후보.",
     "download": "ollama pull qwen3.5:9b", "license_checked": "2026-12-04"},
    {"id": "gemma4_12b", "kind": "text", "adapter": "ollama", "ollama_name": "gemma4:12b", "license": "apache-2.0",
     "commercial_ok": True, "default_steps": None, "notes": "Gemma 4 12B Q4_K_M (Gemma 4 는 Apache-2.0 공개).",
     "download": "ollama pull gemma4:12b", "license_checked": "2026-12-04"},
    # ------------------------------------------------------------------ 텍스트 (Qwen4 API, Phase 64 — DASHSCOPE_API_KEY 있을 때만 installed)
    {"id": "qwen4_api_plus", "kind": "text", "adapter": "qwen4_api", "api_model": "qwen3.5-plus",
     "license": "alibaba-cloud-api", "commercial_ok": True, "default_steps": None, "requires_env": "DASHSCOPE_API_KEY",
     "notes": "DashScope OpenAI 호환 API qwen3.5-plus — 대본·프롬프트 대량 생성(초저가). 키 없으면 Ollama 폴백.",
     "download": "API 키 발급 후 환경변수 DASHSCOPE_API_KEY 설정 (코드에 하드코딩 금지)", "license_checked": "2026-12-05"},
    {"id": "qwen4_api_35b", "kind": "text", "adapter": "qwen4_api", "api_model": "qwen4-35b-a3b",
     "license": "alibaba-cloud-api", "commercial_ok": True, "default_steps": None, "requires_env": "DASHSCOPE_API_KEY",
     "notes": "DashScope API qwen4-35b-a3b (MoE 3B 활성) — 가장 싼 대량 생성용.",
     "download": "환경변수 DASHSCOPE_API_KEY", "license_checked": "2026-12-05"},
    {"id": "qwen4_api_max", "kind": "text", "adapter": "qwen4_api", "api_model": "qwen-max",
     "license": "alibaba-cloud-api", "commercial_ok": True, "default_steps": None, "requires_env": "DASHSCOPE_API_KEY",
     "notes": "DashScope API qwen-max — 고품질(상대적으로 비쌈), payload model 로 강제할 때만.",
     "download": "환경변수 DASHSCOPE_API_KEY", "license_checked": "2026-12-05"},
    # ------------------------------------------------------------------ TTS (Phase 58)
    {"id": "qwen3_tts", "kind": "tts", "adapter": "qwen3_tts", "license": "apache-2.0", "commercial_ok": True,
     "default_steps": None, "default_voice": "Sohee",
     "notes": ("Qwen3-TTS 12Hz 1.7B CustomVoice — 기본 성우 Sohee(Phase 57 사용자 호평). tts_venv(torch cu128 + qwen-tts, "
               "sdpa)에서 tools/qwen3_tts_worker.py 하위 프로세스로 실행, 호출마다 모델 로드(약 10~20초). "
               "실행 전 ComfyUI VRAM 비움. instruct 로 말투 지시 가능."),
     "model_dir": "models_audio/Qwen__Qwen3-TTS-12Hz-1.7B-CustomVoice",
     "venv_python": "tts_venv/Scripts/python.exe" if os.name == "nt" else "tts_venv/bin/python",
     "detect_python_modules": ["qwen_tts"],
     "download": ("scripts\\download_audio_anima.bat (models_audio/ 에 Qwen3-TTS-12Hz-1.7B-CustomVoice) + "
                  "py -3.12 -m venv tts_venv → torch(cu128)·qwen-tts 설치"),
     "license_checked": "2026-12-05"},
    {"id": "edge_tts", "kind": "tts", "adapter": "edge_tts", "license": "ms-edge-read-aloud", "commercial_ok": True,
     "default_steps": None, "default_voice": "ko-KR-SunHiNeural",
     "notes": ("기존 파이프라인 내레이션 엔진 — 빠른 폴백(GPU 0, 네트워크 필요). MS Edge 읽어주기 서비스라 "
               "공식 상업 라이선스 문서는 없음 → 주력은 qwen3_tts."),
     "detect_python_modules": ["edge_tts"],
     "download": "studio venv: pip install edge-tts", "license_checked": "2026-12-05"},
    # ------------------------------------------------------------------ BGM
    {"id": "yue2", "kind": "bgm", "adapter": "cmd", "license": "cc-by-nc-4.0", "commercial_ok": False,
     "default_steps": None, "notes": ("YuE 계열 가사·BGM 생성. 현재는 수동 생성 wav 를 audio_kit 이 덮어쓰기로 사용. "
                                    "Phase 55: YuE2-3B 가중치는 CC-BY-NC-4.0(비상업)·리눅스·24GB 권장으로 확인 → "
                                    "상업용은 YuE v1(Apache-2.0, s1-7B-anneal-jp-kr-cot) 사용."),
     "detect_env": "YUE_DIR", "detect_cmd": "yue",
     "download": "github.com/multimodal-art-projection/YuE (설치 후 환경변수 YUE_DIR=설치폴더)",
     "license_checked": "2026-12-04"},
]


# --------------------------------------------------------------------------- 탐지 도우미
def comfy_models_dir() -> Path | None:
    if os.environ.get("COMFYUI_MODELS"):
        p = Path(os.environ["COMFYUI_MODELS"])
        return p if p.is_dir() else None
    try:
        sys.path.insert(0, str(ROOT))
        from studio.worker import comfy_portable_dir
        d = comfy_portable_dir()
        if d and (d / "ComfyUI" / "models").is_dir():
            return d / "ComfyUI" / "models"
    except Exception:
        pass
    return None


def scan_comfy_files(models_dir: Path | None) -> dict[str, list[str]]:
    """{하위폴더(정규명): [파일명...]} — 별칭 폴더(unet·clip)는 정규명으로 합친다."""
    out: dict[str, list[str]] = {k: [] for k in DIR_ALIASES}
    if not models_dir:
        return out
    for canon, aliases in DIR_ALIASES.items():
        for a in aliases:
            d = models_dir / a
            if d.is_dir():
                out[canon] += [p.name for p in d.rglob("*") if p.is_file() and p.suffix in (".safetensors", ".gguf", ".ckpt", ".pt", ".sft")]
    return out


def scan_comfy_api(url: str = COMFY_URL) -> dict[str, list[str]] | None:
    """ComfyUI 가 켜져 있으면 로더 노드 선택지로 파일 목록을 얻는다 (폴더를 못 찾을 때 보조)."""
    def opts(node: str, key: str) -> list[str]:
        with urllib.request.urlopen(f"{url}/object_info/{node}", timeout=5) as r:
            j = json.loads(r.read())
        v = j[node]["input"]["required"][key][0]
        return [x.split("/")[-1].split("\\")[-1] for x in v] if isinstance(v, list) else []
    try:
        return {"checkpoints": opts("CheckpointLoaderSimple", "ckpt_name"), "diffusion_models": opts("UNETLoader", "unet_name"),
                "text_encoders": opts("CLIPLoader", "clip_name"), "vae": opts("VAELoader", "vae_name")}
    except Exception:
        return None


def ollama_tags(url: str = OLLAMA_URL) -> list[str] | None:
    try:
        with urllib.request.urlopen(f"{url}/api/tags", timeout=5) as r:
            return [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception:
        return None


def match_file(files: list[str], pattern: str) -> str | None:
    hits = sorted(f for f in files if fnmatch.fnmatch(f.lower(), pattern.lower()))
    return hits[0] if hits else None


def _comfy_status(m: dict, files: dict[str, list[str]]) -> tuple[bool, dict, list[str]]:
    found, missing = {}, []
    for sub, pats in m.get("files", {}).items():
        for pat in pats:
            hit = match_file(files.get(sub, []), pat)
            if hit:
                found[pat] = hit
            else:
                missing.append(f"{sub}/{pat}")
    return not missing, found, missing


def _ollama_installed(name: str, tags: list[str]) -> bool:
    n = name if ":" in name else name + ":latest"
    return n in tags or name in tags


_AUTO = object()


def tts_status(m: dict) -> tuple[bool, list[str]]:
    """TTS 설치 확인 (Phase 58): qwen3_tts = tts_venv 파이썬 + 모델 폴더(config.json), edge_tts = studio venv 모듈."""
    import importlib.util
    missing = []
    if m.get("venv_python"):
        if not (ROOT / m["venv_python"]).is_file():
            missing.append(f"가상환경 {m['venv_python']}")
        md = ROOT / m.get("model_dir", "")
        if m.get("model_dir") and not (md / "config.json").is_file():
            missing.append(f"모델 폴더 {m['model_dir']}")
    else:
        missing += [f"pip {n}" for n in m.get("detect_python_modules", []) if importlib.util.find_spec(n) is None]
    return not missing, missing


def detect_installed(comfy_files=_AUTO, tags=_AUTO,
                     cmd_lookup=shutil.which, environ=None, include_unknown: bool = True,
                     tts_check=tts_status) -> list[dict]:
    """MODELS 복사본에 installed(true/false)·resolved_files·missing·checklist 를 채워 돌려준다.

    comfy_files/tags 를 넘기면(테스트) 실제 PC 를 보지 않는다(tags=None = Ollama 꺼짐). Ollama 에만 있고 등록부에 없는 모델은
    license=unknown·commercial_ok=False 로 자동 추가한다(include_unknown).
    """
    environ = os.environ if environ is None else environ
    if comfy_files is _AUTO:
        comfy_files = scan_comfy_files(comfy_models_dir())
        if not any(comfy_files.values()):
            comfy_files = scan_comfy_api() or comfy_files
    if tags is _AUTO:
        tags = ollama_tags()
    ollama_up = tags is not None
    tags = tags or []
    out = []
    for m in MODELS:
        e = copy.deepcopy(m)
        if m["adapter"] in ("comfyui", "comfyui_video"):
            ok, found, missing = _comfy_status(m, comfy_files)
            e.update(installed=ok, resolved_files=found, missing=missing)
        elif m["adapter"] == "ollama":
            ok = _ollama_installed(m["ollama_name"], tags)
            e.update(installed=ok, missing=[] if ok else [f"ollama:{m['ollama_name']}"])
            if not ollama_up:
                e["missing"].append("Ollama 서버 꺼짐(11434)")
        elif m["adapter"] == "qwen4_api":   # Phase 64: 키 환경변수가 있으면 "설치"로 본다 (키 값은 저장 안 함)
            ok = bool(str(environ.get(m.get("requires_env", "DASHSCOPE_API_KEY"), "")).strip())
            e.update(installed=ok, missing=[] if ok else [f"env {m.get('requires_env', 'DASHSCOPE_API_KEY')}"])
            if not ok:
                from ai_gateway.adapters.qwen4_api import warn_missing_key
                warn_missing_key(environ)
        elif m["kind"] == "tts":
            ok, missing = tts_check(m)
            e.update(installed=ok, missing=missing)
        else:
            d = environ.get(m.get("detect_env", ""), "")
            ok = bool(d and Path(d).is_dir()) or bool(m.get("detect_cmd") and cmd_lookup(m["detect_cmd"]))
            e.update(installed=ok, missing=[] if ok else [f"env {m.get('detect_env')} 또는 명령 {m.get('detect_cmd')}"])
        e["checklist"] = [] if e["installed"] else [
            f"다운로드(수동): {m.get('download', '-')}",
            f"라이선스 재확인: {m['license']} (상업 {'가능' if m['commercial_ok'] else '주의'})",
            "설치 후: python -m ai_gateway.bench --list 로 installed=true 확인"]
        out.append(e)
    if include_unknown:
        known = {m.get("ollama_name") for m in MODELS}
        for t in tags:
            if t in known or t.replace(":latest", "") in known:
                continue
            out.append({"id": "ollama_" + t.replace(":", "_").replace(".", "_").replace("/", "_"), "kind": "text",
                        "adapter": "ollama", "ollama_name": t, "license": "unknown", "commercial_ok": False,
                        "default_steps": None, "notes": "자동 탐지(등록부 미등록) — 라이선스 확인 전 상업 주의",
                        "installed": True, "missing": [], "checklist": ["registry.py 에 라이선스 등록"]})
    return out


def get(model_id: str, models: list[dict] | None = None) -> dict:
    for m in (models if models is not None else detect_installed()):
        if m["id"] == model_id or m.get("ollama_name") == model_id:
            return m
    raise KeyError(f"등록되지 않은 모델: {model_id}")


def public_view(models: list[dict]) -> list[dict]:
    """/v1/models 응답용 (내부 그래프 규칙 제외)."""
    keys = ("id", "kind", "adapter", "license", "commercial_ok", "default_steps", "notes", "installed",
            "missing", "checklist", "ollama_name", "license_checked")
    return [{k: m[k] for k in keys if k in m} for m in models]


if __name__ == "__main__":
    for m in detect_installed():
        print(f"{'O' if m['installed'] else '-'} {m['id']:<16} {m['kind']:<5} {m['license']:<15} "
              f"상업{'OK' if m['commercial_ok'] else '주의'}  {'' if m['installed'] else '누락: ' + ', '.join(m['missing'])}")
