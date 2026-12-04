"""Phase 41 오픈소스 숏필름 스튜디오 3종(hildegard·opsis·shotforge) 사전 점검표.

    python -m ai_gateway.external_audit             output/bench/external_studios_audit.json 생성
    python -m ai_gateway.external_audit --publish   + 구글 드라이브 shorts-queue/rendered/ 복사

PC 사양(GPU·RAM·디스크·ComfyUI 버전·설치된 모델/노드)은 실행할 때 실제로 조회한다.
레포 분석 내용은 external_studios/ 에 clone 한 커밋 기준(2026-12-04)으로 정리한 값이다. 모델은 받지 않는다.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "external_studios"
OUT = ROOT / "output" / "bench" / "external_studios_audit.json"
COMFY_URL = os.environ.get("AI_GATEWAY_COMFY", "http://127.0.0.1:8188")
COMFY_DIR_CANDIDATES = [os.environ.get("COMFYUI_DIR", ""), r"D:\ComfyUI\ComfyUI_windows_portable\ComfyUI",
                        r"C:\ComfyUI\ComfyUI_windows_portable\ComfyUI"]
GB = 1e9

# 주말 설치 대상: 상업 사용 가능한 12GB 3종 (크기·sha256 은 hildegard presets/models.lock.json 고정값)
WEEKEND_FILES = [
    {"model": "wan-2.2-5b", "folder": "diffusion_models", "name": "wan2.2_ti2v_5B_fp16.safetensors",
     "repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged", "bytes": 9999658848,
     "sha256": "456f901338bd9eadbded3828b819109a9b68e8a525ca5cf8d0049a69fcfeca1e"},
    {"model": "wan-2.2-5b", "folder": "text_encoders", "name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
     "repo": "Comfy-Org/Wan_2.1_ComfyUI_repackaged", "bytes": 6735906897,
     "sha256": "c3355d30191f1f066b26d93fba017ae9809dce6c627dda5f6a66eaa651204f68"},
    {"model": "wan-2.2-5b", "folder": "vae", "name": "wan2.2_vae.safetensors",
     "repo": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged", "bytes": 1409400960,
     "sha256": "e40321bd36b9709991dae2530eb4ac303dd168276980d3e9bc4b6e2b75fed156"},
    {"model": "flux-2-klein-4b", "folder": "diffusion_models", "name": "flux-2-klein-4b.safetensors",
     "repo": "Comfy-Org/Flux-2-Klein-4B", "bytes": 7751105712,
     "sha256": "ec3d4e733a771f61c052fb4856c48b336c55eaf2c65487c2a1faeb9bbda7a343"},
    {"model": "flux-2-klein-4b + z-image-turbo (공용)", "folder": "text_encoders", "name": "qwen_3_4b.safetensors",
     "repo": "Comfy-Org/Flux-2-Klein-4B", "bytes": 8044982048,
     "sha256": "6c671498573ac2f7a5501502ccce8d2b08ea6ca2f661c458e708f36b36edfc5a"},
    {"model": "flux-2-klein-4b", "folder": "vae", "name": "flux2-vae.safetensors",
     "repo": "Comfy-Org/Flux-2-Klein-4B", "bytes": 336211292,
     "sha256": "868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3"},
    {"model": "z-image-turbo", "folder": "diffusion_models", "name": "z_image_turbo_bf16.safetensors",
     "repo": "Comfy-Org/z_image_turbo", "bytes": 12309866400,
     "sha256": "2407613050b809ffdff18a4ac99af83ea6b95443ecebdf80e064a79c825574a6"},
    {"model": "z-image-turbo", "folder": "vae", "name": "ae.safetensors",
     "repo": "Comfy-Org/z_image_turbo", "bytes": 335304388,
     "sha256": "afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38"},
]

STUDIOS = [
    {
        "name": "hildegard",
        "url": "https://github.com/baney75/hildegard",
        "license": "AGPL-3.0 (앱 본체) + Apache-2.0 (presets/·workflows/·packages/presets/·comfy-nodes/·voice-engine/)",
        "reuse_policy": "Apache-2.0 폴더(프리셋·필름룩 노드)만 출처 표기 후 재사용. apps/·packages/comfy/ 등 AGPL 코드는 복사 금지(참고만).",
        "stack": "Node/TypeScript(pnpm) 앱 + 별도 실행 ComfyUI(HTTP) + Python 음성엔진",
        "gpu_12gb": {
            "video": [{"model": "Wan 2.2 TI2V 5B (fp16)", "minVramGb": 12, "disk_gb": 18.1, "license": "Apache-2.0",
                       "commercial_ok": True, "note": "draft 480p/20step, final 704p/30step, 24fps, 최대 5초, 무음"}],
            "image": [{"model": "FLUX.2 [klein] 4B", "minVramGb": 13, "disk_gb": 16.1, "license": "Apache-2.0",
                       "commercial_ok": True, "note": "참조 이미지 4장으로 캐릭터 얼굴·옷 유지. 12GB 는 ComfyUI 자동 오프로딩으로 동작(약간 느림)"},
                      {"model": "Z-Image Turbo (bf16)", "minVramGb": 16, "disk_gb": 12.6, "license": "Apache-2.0",
                       "commercial_ok": True, "note": "qwen_3_4b 텍스트인코더를 klein 과 공유(공유 제외 크기). 12GB 는 오프로딩"}],
            "not_for_12gb": ["LTX-2.5 distilled (24GB, 약 37GB, 연매출 $10M 초과 시 유료)",
                             "LTX-2 distilled + 카메라 LoRA (24GB, 약 41GB)",
                             "Qwen-Image 2512 / Qwen-Image-Edit 2511 (24GB, 약 30GB)"],
        },
        "custom_nodes": {
            "required": [],
            "own_optional": ["comfy-nodes/hildegard_look (필름 룩: grain·halation·vignette·gateWeave 등, Apache-2.0)",
                             "comfy-nodes/hildegard_guard (NSFW 차단, Falconsai/nsfw_image_detection 0.34GB 필요)"],
            "note": "Wan/FLUX.2/Z-Image 그래프는 ComfyUI 기본 노드만 사용(graph.ts 의 GRAPH_NODE_CLASSES 화이트리스트). LTX 는 ComfyUI-LTXVideo·VideoHelperSuite 권장(12GB 에선 불필요).",
        },
        "reusable_files": [
            {"path": "presets/cinema.toml", "license": "Apache-2.0",
             "what": "카메라 바디 7·렌즈 5·초점거리 7·카메라 무빙 22·조명 6·팔레트 4·장르·시대 프리셋 + 필름룩 post 값",
             "target": "ai_gateway/presets/camera_presets.json (Phase 41 반영 완료)"},
            {"path": "comfy-nodes/hildegard_look/look.py", "license": "Apache-2.0",
             "what": "영상 프레임 필름 룩 후처리(numpy/torch) — 우리 후처리 단계 grain·vignette 대체 후보",
             "target": "studio_v2 후처리(검토)"},
            {"path": "presets/models.toml + presets/models.lock.json", "license": "Apache-2.0",
             "what": "모델별 HF 파일 경로·크기·sha256 고정, minVramGb, draft/final 해상도·스텝",
             "target": "ai_gateway/registry.py 의 download/검증 정보 + scripts/download_models.bat"},
            {"path": "packages/comfy/src/graph.ts", "license": "AGPL-3.0 (참고만)",
             "what": "Wan 2.2 5B·FLUX.2 klein·Z-Image ComfyUI 그래프 조립 규칙(노드 이름·파라미터)",
             "target": "ai_gateway/adapters 그래프 검증용 참고(코드 복사 금지)"},
        ],
    },
    {
        "name": "opsis",
        "url": "https://github.com/sanchezrobertodev/opsis",
        "license": "Apache-2.0",
        "reuse_policy": "전체 Apache-2.0. NOTICE 유지·출처 표기 후 워크플로 JSON/매핑 재사용 가능.",
        "stack": "Next.js 16 웹 + Python 3.12(uv) 서버 + ComfyUI(배지 0.34, 우리 0.47 에서 필요한 기본 노드 모두 존재 확인)",
        "gpu_12gb": {
            "video": [{"model": "Wan 2.2 TI2V 5B (fp16, tiled VAE decode)", "disk_gb": 18.1, "license": "Apache-2.0",
                       "commercial_ok": True,
                       "note": "12GB 실측: draft 768x448·73프레임 약 70초, standard 1280x704·121프레임 약 430초. 9:16 지원, 2~5초"}],
            "image": [{"model": "FLUX.2 [klein] base 4B fp8 + 4x NMKD 업스케일", "disk_gb": 12.5, "license": "Apache-2.0",
                       "commercial_ok": True,
                       "note": "hildegard 와 달리 base(비증류) fp8 사용. 업스케일러는 .pth(피클) 파일이라 받을 때 주의"}],
            "not_for_12gb": ["Wan 2.2 14B 계열(fun-camera·uni3c·animate·move·vace)은 RunPod 원격용",
                             "InfiniteTalk(14B 480p fp8 약 30GB, 로컬 가능하나 매우 느림)"],
        },
        "custom_nodes": {
            "required": [],
            "optional": ["ComfyUI-WanVideoWrapper (kijai) — InfiniteTalk 립싱크/더빙",
                         "ComfyUI-Qwen-TTS (flybirdxx) — 로컬 Qwen3 TTS"],
            "note": "wan22_ti2v_5b.json·flux2_klein_4b.json 은 ComfyUI 기본 노드만 사용(Wan22ImageToVideoLatent·VAEDecodeTiled·EmptyFlux2LatentImage·Flux2Scheduler 모두 우리 0.47 에 있음).",
        },
        "setup_local_caution": "scripts/setup_local.py 는 uv·opsis 서버 의존성이 필요하고, 노드팩 pip 패키지를 ComfyUI 파이썬에 직접 설치한다. 우리 ComfyUI 오염을 피하려면 scripts/download_models.bat(파일만 받기)을 기본으로 쓴다.",
        "reusable_files": [
            {"path": "workflows/comfy/wan22_ti2v_5b.json + wan22_ti2v_5b.map.yaml", "license": "Apache-2.0",
             "what": "12GB 검증된 Wan 2.2 5B T2V/I2V API 그래프 + 입력 매핑(prompt·seed·width·height·length·start_image·lora)",
             "target": "ai_gateway/workflows/wan2_2_5b.json (Export API 우선 사용 경로)"},
            {"path": "workflows/comfy/flux2_klein_4b.json + flux2_klein_4b.map.yaml", "license": "Apache-2.0",
             "what": "FLUX.2 klein 4B 그래프 + 매핑", "target": "ai_gateway/workflows/flux2_klein_4b.json"},
            {"path": "registry/models/video/wan-2.2-5b.yaml", "license": "Apache-2.0",
             "what": "12GB ETA 공식 (draft 70s/3s, standard 430s/5s × steps/20), seconds_to_frames(24fps+1)",
             "target": "ai_gateway/router.py video_motion 예상 시간"},
            {"path": "infra/runpod/wan-core/models.yaml", "license": "Apache-2.0",
             "what": "모델 파일 URL·바이트 수 목록", "target": "scripts/download_models.bat"},
            {"path": "registry/presets/social/vertical-hook.yaml, registry/presets/product/*.yaml, registry/presets/camera/*.yaml",
             "license": "Apache-2.0", "what": "세로 훅·제품 팩샷·카메라 무빙 레시피(프롬프트 템플릿)",
             "target": "ai_gateway/presets (다음 단계 후보)"},
        ],
    },
    {
        "name": "shotforge",
        "url": "https://github.com/chengh233/shotforge",
        "license": "없음 (LICENSE 파일 없음 → 기본 저작권 보호, 재사용 권한 없음)",
        "reuse_policy": "코드·프롬프트 복사 금지. 파이프라인 구조(단계 분리) 아이디어만 참고. 작성자에게 라이선스 문의 전까지 참고 전용.",
        "stack": "Python CLI(run.py <stage> <project>) + ComfyUI HTTP, Colab A100/L4 24GB 기준",
        "gpu_12gb": {
            "video": [{"model": "Wan 2.2 I2V A14B fp8 (high+low noise) + lightx2v 4스텝 LoRA", "disk_gb": 37.8,
                       "license": "Apache-2.0", "commercial_ok": True,
                       "note": "레포 기본값은 24GB+ 기준. 12GB 는 오프로딩 시 RAM 64GB 권장(우리 31GB) → 12GB 에선 Wan 2.2 5B 로 교체 권장"}],
            "image": [{"model": "FLUX.1 / Flux Kontext / Qwen-Image(-Edit) / SDXL 중 선택", "disk_gb": None,
                       "license": "모델별 상이(FLUX.1-dev 계열 비상업)", "commercial_ok": False,
                       "note": "상업용이면 FLUX.2 klein 4B·Z-Image Turbo 로 교체"}],
            "not_for_12gb": ["Wan 2.2 A14B 상주(40GB+)", "LatentSync·Sonic 립싱크", "ai-toolkit LoRA 학습"],
        },
        "custom_nodes": {
            "required": [],
            "optional": ["ComfyUI_Sonic (smthemex) — 말하는 얼굴"],
            "note": "wan_i2v_api.json 은 기본 노드(WanImageToVideo·ComfyMathExpression·ComfySwitchNode 등, 우리 0.47 에 존재). CosyVoice·LatentSync 는 ComfyUI 밖 별도 설치.",
        },
        "reusable_files": [
            {"path": "shotforge/pipeline.py, run.py", "license": "없음(참고만)",
             "what": "스토리보드(project.yaml) → 첫 프레임 → I2V → 더빙 → 자막 → 합성 단계 분리 구조",
             "target": "studio_v2 단계 설계 참고"},
            {"path": "shotforge/manifest.py", "license": "없음(참고만)",
             "what": "샷 길이→프레임 수(8 배수), 해상도 32 배수 스냅 규칙", "target": "참고"},
            {"path": "tools/last_frame.py", "license": "없음(참고만)",
             "what": "앞 클립 마지막 프레임을 다음 샷 시작 프레임으로 이어 긴 컷 만들기", "target": "참고(직접 구현)"},
            {"path": "comfyui/wan_i2v_api.json", "license": "없음(참고만)",
             "what": "Wan 2.2 A14B I2V 2단계(high→low noise) + 4스텝 LoRA 그래프", "target": "참고"},
        ],
    },
]


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:
        return ""


def _ram_gb() -> float | None:
    if os.name != "nt":
        return None

    class MS(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                    ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                    ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
    m = MS()
    m.len = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return round(m.total / 2**30, 1)


def _comfy(path: str):
    try:
        with urllib.request.urlopen(COMFY_URL + path, timeout=3) as r:
            return json.loads(r.read())
    except Exception:
        return None


def comfy_dir() -> Path | None:
    return next((Path(p) for p in COMFY_DIR_CANDIDATES if p and (Path(p) / "models").is_dir()), None)


def system_specs() -> dict:
    gpu = _run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"])
    name, vram, driver = ([s.strip() for s in gpu.split(",")] + ["", "", ""])[:3] if gpu else ("", "", "")
    disks = {}
    for d in "CDEFG":
        try:
            u = shutil.disk_usage(f"{d}:\\")
            disks[f"{d}:"] = {"free_gb": round(u.free / GB, 1), "total_gb": round(u.total / GB, 1)}
        except OSError:
            pass
    stats = _comfy("/system_stats") or {}
    cdir = comfy_dir()
    installed = {f: (_comfy(f"/models/{f}") or []) for f in ("diffusion_models", "text_encoders", "vae", "checkpoints")}
    nodes = sorted(p.name for p in (cdir / "custom_nodes").iterdir() if p.is_dir() and not p.name.startswith("__")) \
        if cdir and (cdir / "custom_nodes").is_dir() else []
    return {
        "gpu": name, "vram_gb": round(int(vram) / 1024, 1) if vram.isdigit() else None, "driver": driver,
        "ram_gb": _ram_gb(), "disks": disks,
        "comfyui": {"running": bool(stats), "version": stats.get("system", {}).get("comfyui_version"),
                    "pytorch": stats.get("system", {}).get("pytorch_version"),
                    "python": (stats.get("system", {}).get("python_version") or "").split(" ")[0] or None,
                    "dir": str(cdir) if cdir else None,
                    "installed_models": installed, "custom_nodes": nodes},
    }


def clone_info() -> list[dict]:
    out = []
    for s in STUDIOS:
        d = EXT / s["name"]
        info = {"cloned": d.is_dir(), "path": f"external_studios/{s['name']}"}
        if d.is_dir():
            info["commit"] = _run(["git", "-C", str(d), "log", "-1", "--format=%h %cs"])
        out.append(info)
    return out


def weekend_plan(specs: dict) -> dict:
    have = {n.lower() for lst in specs["comfyui"]["installed_models"].values() for n in lst}
    files = [dict(f, gb=round(f["bytes"] / GB, 2), installed=f["name"].lower() in have) for f in WEEKEND_FILES]
    need = sum(f["bytes"] for f in files if not f["installed"]) / GB
    drive = (specs["comfyui"]["dir"] or "D:")[:2].upper()
    free = specs["disks"].get(drive, {}).get("free_gb")
    per_model = {}
    for f in files:
        for m in f["model"].replace(" (공용)", "").split(" + "):
            per_model[m] = round(per_model.get(m, 0) + f["gb"], 2)
    return {"models": ["Wan 2.2 5B", "FLUX.2 [klein] 4B", "Z-Image Turbo"], "all_apache_2_0": True,
            "files": files, "per_model_gb_including_shared": per_model,
            "total_download_gb": round(need, 1), "target_drive": drive, "drive_free_gb": free,
            "free_after_gb": round(free - need, 1) if free is not None else None,
            "how": r"scripts\download_models.bat 더블클릭 (토큰 0원, 모델 자동 다운로드는 하지 않음)"}


def build() -> dict:
    specs = system_specs()
    studios = [dict(s, clone=c) for s, c in zip(STUDIOS, clone_info())]
    return {
        "schema": "external_studios_audit_v1", "phase": 41,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "system": specs, "studios": studios, "weekend_install": weekend_plan(specs),
        "verdict_ko": [
            "12GB 에서 바로 쓸 조합: 영상 Wan 2.2 5B + 그림 FLUX.2 klein 4B / Z-Image Turbo (모두 Apache-2.0, 추가 노드 불필요).",
            "opsis 의 wan22_ti2v_5b 워크플로(12GB 실측·tiled decode)가 우리 ai_gateway 영상 그래프로 가장 바로 쓸 만하다.",
            "hildegard 는 프리셋·필름룩 노드만 Apache-2.0 → 카메라 프리셋으로 반영. 앱 코드는 AGPL 이라 복사 금지.",
            "shotforge 는 라이선스가 없어 참고 전용이고, 기본 모델(Wan 14B)은 12GB·RAM 31GB 에 무겁다.",
            "LTX-2/2.5·Qwen-Image 는 24GB 필요 → 이 PC 에선 제외.",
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
    s, w = data["system"], data["weekend_install"]
    print(f"[audit] {out}")
    print(f"[audit] GPU {s['gpu']} {s['vram_gb']}GB · RAM {s['ram_gb']}GB · ComfyUI {s['comfyui']['version']} · "
          f"주말 설치 {w['total_download_gb']}GB → {w['target_drive']} 여유 {w['drive_free_gb']}GB")
    if a.publish:
        sys.path.insert(0, str(ROOT))
        from ai_gateway.bench import publish
        print("[audit] 드라이브:", publish([out]) or "업로드 생략")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
