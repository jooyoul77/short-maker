"""이미지 생성 — ComfyUI API로 FLUX.1 schnell (스펙 §5-2).

tools/comfy_i2v.py 와 같은 HTTP 패턴(/upload/image -> /prompt -> /history -> /view)을 표준 라이브러리만으로 쓴다.
워크플로는 ComfyUI에서 'Flux.1 Schnell (FP8)' 템플릿을 열고 Workflow -> Export (API) 로
tools/flux_schnell_t2i_api.json 에 저장한 파일을 쓴다. 이 파일이 없으면 안내 후 종료한다.

# TODO(확인필요): 내보낸 워크플로의 노드 class_type 이름(CLIPTextEncode / KSampler / EmptySD3LatentImage 등)은
#   ComfyUI 버전에 따라 다를 수 있다. 아래 patch_workflow()는 흔한 이름만 찾고, 못 찾으면 명확히 실패한다.
"""
from __future__ import annotations

import copy
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from studio.core import project as proj
from studio.core.paths import TOOLS, KitPaths

COMFY = "http://127.0.0.1:8188"
WORKFLOW = TOOLS / "flux_schnell_t2i_api.json"
W, H = 768, 1344  # 정확히 9:16, 16의 배수 (스펙 §5-2)


class ImageError(RuntimeError):
    pass


def http_json(path: str, data: dict | None = None, timeout: float = 30.0) -> dict:
    req = urllib.request.Request(COMFY + path, method="POST" if data is not None else "GET",
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
    return json.loads(body) if body else {}


def free_models() -> None:
    try:
        http_json("/free", {"unload_models": True, "free_memory": True})
    except Exception:
        pass  # 꺼져 있으면 호출부가 따로 실패한다


def patch_workflow(wf: dict, prompt: str, seed: int, width: int, height: int) -> dict:
    wf = copy.deepcopy(wf)
    found = {"text": False, "sampler": False, "latent": False}
    for node in wf.values():
        ct, inp = node.get("class_type", ""), node.get("inputs", {})
        if ct == "CLIPTextEncode" and not found["text"]:
            inp["text"] = prompt
            found["text"] = True
        elif ct in ("KSampler", "KSamplerAdvanced"):
            for k in ("seed", "noise_seed"):
                if k in inp:
                    inp[k] = seed
            if "steps" in inp:
                inp["steps"] = 4
            if "cfg" in inp:
                inp["cfg"] = 1.0
            if "sampler_name" in inp:
                inp["sampler_name"] = "euler"
            if "scheduler" in inp:
                inp["scheduler"] = "simple"
            if "denoise" in inp:
                inp["denoise"] = 1.0
            found["sampler"] = True
        elif ct in ("EmptyLatentImage", "EmptySD3LatentImage"):
            inp["width"], inp["height"], inp["batch_size"] = width, height, 1
            found["latent"] = True
    missing = [k for k, v in found.items() if not v]
    if missing:
        raise ImageError(f"워크플로에서 노드를 찾지 못했습니다: {missing}. Export (API) 로 다시 저장했는지, "
                         f"노드 이름이 다른지 확인하세요.")
    return wf


def generate(kit: str, scene_id: str, log=print) -> Path:
    t0 = time.time()
    if not WORKFLOW.exists():
        raise ImageError(f"워크플로 파일이 없습니다: {WORKFLOW}\n"
                         f"ComfyUI에서 'Flux.1 Schnell (FP8)' 템플릿을 열고 Workflow -> Export (API) 로 이 경로에 "
                         f"저장하세요 (스펙 §5-2).")
    kp = KitPaths(kit)
    project = proj.load(kit)
    scene = next((s for s in project["scenes"] if s["id"] == scene_id), None)
    if not scene:
        raise ImageError(f"없는 씬: {scene_id}")
    try:
        http_json("/system_stats", timeout=5)
    except Exception as e:
        raise ImageError(f"ComfyUI({COMFY})에 연결할 수 없습니다. run_nvidia_gpu.bat 로 먼저 띄우세요. ({e})") from e

    wf = patch_workflow(json.loads(WORKFLOW.read_text(encoding="utf-8")), scene["prompt_image"], scene["seed"], W, H)
    free_models()
    pid = http_json("/prompt", {"prompt": wf})["prompt_id"]
    log(f"  [image] {scene_id} 큐 등록 {pid}")
    deadline = time.time() + 900
    while time.time() < deadline:
        hist = http_json(f"/history/{pid}")
        if pid in hist and hist[pid].get("outputs"):
            break
        time.sleep(2)
    else:
        raise ImageError("이미지 생성이 15분 안에 끝나지 않았습니다.")
    img = next(i for o in hist[pid]["outputs"].values() for i in o.get("images", []))
    q = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img.get("subfolder", ""),
                                "type": img.get("type", "output")})
    out = kp.scene_image(scene_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(f"{COMFY}/view?{q}", timeout=60) as r:
        out.write_bytes(r.read())
    free_models()
    scene["image"] = KitPaths.rel(out)
    proj.save(kit, project)
    proj.record_report(kit, f"image_{scene_id}", time.time() - t0)
    return out
