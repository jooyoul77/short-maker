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


# FLUX.1 schnell 정석 설정 (Phase 18): 4 steps · CFG 1 · euler · simple(또는 beta) 스케줄러. karras 계열은 쓰지 않는다.
SCHNELL = {"steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}
SCHEDULERS_OK = ("simple", "beta")


def audit_sampler(wf: dict) -> list[str]:
    """워크플로 JSON 의 샘플러 설정이 schnell 정석에서 벗어난 항목 목록 (비어 있으면 정석)."""
    issues = []
    for nid, node in wf.items():
        ct, inp = node.get("class_type", ""), node.get("inputs", {})
        if "Karras" in ct:
            issues.append(f"{nid}:{ct} (karras 계열 노드)")
        if ct in ("KSampler", "KSamplerAdvanced", "BasicScheduler"):
            if "steps" in inp and inp["steps"] != SCHNELL["steps"]:
                issues.append(f"{nid}:steps={inp['steps']}")
            if "cfg" in inp and inp["cfg"] != SCHNELL["cfg"]:
                issues.append(f"{nid}:cfg={inp['cfg']}")
            if "scheduler" in inp and inp["scheduler"] not in SCHEDULERS_OK:
                issues.append(f"{nid}:scheduler={inp['scheduler']}")
            if "sampler_name" in inp and inp["sampler_name"] != SCHNELL["sampler_name"]:
                issues.append(f"{nid}:sampler={inp['sampler_name']}")
    return issues


def patch_workflow(wf: dict, prompt: str, seed: int, width: int, height: int) -> dict:
    wf = copy.deepcopy(wf)
    bad = audit_sampler(wf)
    if any("karras 계열" in b for b in bad):
        raise ImageError(f"워크플로에 karras 계열 노드가 있습니다(schnell 은 simple/beta): {bad}")
    if bad:
        print(f"  [image] 워크플로 샘플러가 schnell 정석이 아니라 4steps/CFG1/euler/simple 로 고정합니다: {bad}", flush=True)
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
        elif ct == "BasicScheduler":     # SamplerCustom 계열 워크플로
            inp["scheduler"], inp["steps"] = "simple", 4
        elif ct in ("EmptyLatentImage", "EmptySD3LatentImage"):
            inp["width"], inp["height"], inp["batch_size"] = width, height, 1
            found["latent"] = True
    missing = [k for k, v in found.items() if not v]
    if missing:
        raise ImageError(f"워크플로에서 노드를 찾지 못했습니다: {missing}. Export (API) 로 다시 저장했는지, "
                         f"노드 이름이 다른지 확인하세요.")
    return wf


def generate(kit: str, scene_id: str, log=print, variant: str | None = None) -> Path:
    """variant: None | "before" | "after" (Phase 24). before_after 씬은 variant 가 없으면 before 를 만든다
    (img/sXX.png = before = 씬 대표 이미지, img/sXX_after.png = after). 두 장은 같은 seed 로 만들어 구도를 맞춘다."""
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

    from studio.pipeline import before_after as ba
    if variant is None and ba.is_ba(scene):
        variant = "before"
    prompt = scene["prompt_image"]
    if variant in ("before", "after"):
        db, da = ba.draft_prompts(_product_hint(project, scene), scene.get("narration", ""))
        prompt = scene.get(f"prompt_{variant}") or (db if variant == "before" else da)
    wf = patch_workflow(json.loads(WORKFLOW.read_text(encoding="utf-8")), prompt, scene["seed"], W, H)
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
    out = kp.img / f"{scene_id}_after.png" if variant == "after" else kp.scene_image(scene_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(f"{COMFY}/view?{q}", timeout=60) as r:
        out.write_bytes(r.read())
    free_models()
    project = proj.load(kit)                 # 생성 중 다른 단계가 저장했을 수 있으니 다시 읽고 이 씬만 갱신
    scene = next(s for s in project["scenes"] if s["id"] == scene_id)
    rel = KitPaths.rel(out)
    if variant == "after":
        scene["image_after"] = rel
    else:
        scene["image"] = rel
        if variant == "before":
            scene["image_before"] = rel
            for c in project["clips"]:       # 비포애프터 씬은 I2V 를 안 만드므로 클립을 before 정지 이미지로 둔다
                if c["scene_id"] == scene_id and c["kind"] == "still":
                    c["src"] = rel
    proj.save(kit, project)
    proj.record_report(kit, f"image_{scene_id}" + (f"_{variant}" if variant == "after" else ""), time.time() - t0)
    return out


def _product_hint(project: dict, scene: dict) -> str:
    """프롬프트 초안용 제품 영문명: 씬 image 프롬프트의 'of a ...' 부분 (없으면 product)."""
    import re
    m = re.search(r"\b(?:of|using) (?:a|an|the) ([^,(]+)", scene.get("prompt_image", ""))
    return m.group(1).strip() if m else "product"
