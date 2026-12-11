"""ComfyUI(127.0.0.1:8188) 이미지 어댑터 — 표준 ImageRequest → ImageResult (+ nvidia-smi 피크 VRAM).

그래프는 레지스트리 workflow 규칙으로 조립한다:
  checkpoint: CheckpointLoaderSimple 1개 (FLUX schnell fp8 등)
  unet      : UNETLoader + CLIPLoader(type) + VAELoader (+ shift 가 있으면 ModelSamplingAuraFlow)
ai_gateway/workflows/<id>.json (ComfyUI Workflow → Export (API)) 이 있으면 그 그래프의 프롬프트·시드·크기·스텝만 바꿔 쓴다.
"""
from __future__ import annotations

import copy
import json
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from .. import vram_guard
from .base import ImageRequest, ImageResult, Stopwatch, VramMonitor

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "output" / "ai_gateway"


class WorkflowError(RuntimeError):
    pass


def _resolve(model: dict, pattern: str) -> str:
    """glob 패턴 → 실제 파일명 (탐지 결과 resolved_files 사용, 없으면 패턴의 * 제거)."""
    return (model.get("resolved_files") or {}).get(pattern) or pattern.replace("*", "")


def build_workflow(model: dict, req: ImageRequest) -> dict:
    wf_spec = model.get("workflow") or {}
    steps = int(req.steps or model.get("default_steps") or 20)
    override = Path(__file__).resolve().parents[1] / "workflows" / f"{model['id']}.json"
    if override.is_file():
        return patch_api_graph(json.loads(override.read_text(encoding="utf-8")), req, steps)
    cfg = float(wf_spec.get("cfg", 1.0))
    g: dict = {}
    if wf_spec.get("type") == "checkpoint":
        g["1"] = {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": _resolve(model, wf_spec["ckpt"])}}
        mdl, clip, vae = ["1", 0], ["1", 1], ["1", 2]
    elif wf_spec.get("type") == "unet":
        g["1"] = {"class_type": "UNETLoader", "inputs": {"unet_name": _resolve(model, wf_spec["unet"]), "weight_dtype": "default"}}
        g["11"] = {"class_type": "CLIPLoader", "inputs": {"clip_name": _resolve(model, wf_spec["clip"]),
                                                           "type": wf_spec.get("clip_type", "stable_diffusion")}}
        g["12"] = {"class_type": "VAELoader", "inputs": {"vae_name": _resolve(model, wf_spec["vae"])}}
        mdl, clip, vae = ["1", 0], ["11", 0], ["12", 0]
        if wf_spec.get("shift") is not None:
            g["13"] = {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": mdl, "shift": float(wf_spec["shift"])}}
            mdl = ["13", 0]
    else:
        raise WorkflowError(f"{model['id']}: workflow.type 이 없습니다 (workflows/{model['id']}.json 을 두거나 registry 수정)")
    prefix = model.get("prompt_prefix") or ""   # Phase 57: Anima 품질 태그 등 모델 전용 머리말
    text = req.prompt if not prefix or req.prompt.startswith(prefix) else prefix + req.prompt
    g["2"] = {"class_type": "CLIPTextEncode", "inputs": {"text": text, "clip": clip}}
    negative = req.negative or model.get("default_negative") or ""   # Phase 59: SDXL(CFG 5) 기본 네거티브
    if cfg <= 1.0 or not negative:          # CFG 1 = 네거티브 무시 → 0 조건
        g["3"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["2", 0]}}
    else:
        g["3"] = {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": clip}}
    g["4"] = {"class_type": wf_spec.get("latent", "EmptySD3LatentImage"),
              "inputs": {"width": req.width, "height": req.height, "batch_size": 1}}
    g["5"] = {"class_type": "KSampler", "inputs": {
        "model": mdl, "seed": int(req.seed), "steps": steps, "cfg": cfg,
        "sampler_name": wf_spec.get("sampler", "euler"), "scheduler": wf_spec.get("scheduler", "simple"),
        "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0], "denoise": 1.0}}
    g["6"] = {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": vae}}
    image = ["6", 0]
    hf = hires_params(req.hires_fix)
    if hf:   # Phase 53: 1차 이미지 → 고해상도 확대 → VAEEncode → KSampler(낮은 denoise) 2차 재묘사
        g["20"] = {"class_type": "ImageScale", "inputs": {"image": image, "upscale_method": hf["upscale_method"],
                                                          "width": hf["width"], "height": hf["height"], "crop": "disabled"}}
        g["21"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["20", 0], "vae": vae}}
        g["22"] = {"class_type": "KSampler", "inputs": {
            "model": mdl, "seed": int(req.seed), "steps": hf["steps"], "cfg": cfg,
            "sampler_name": wf_spec.get("sampler", "euler"), "scheduler": wf_spec.get("scheduler", "simple"),
            "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["21", 0], "denoise": hf["denoise"]}}
        g["23"] = {"class_type": "VAEDecode", "inputs": {"samples": ["22", 0], "vae": vae}}
        image = ["23", 0]
    g["7"] = {"class_type": "SaveImage", "inputs": {"images": image, "filename_prefix": f"ai_gateway/{model['id']}"}}
    return g


HIRES_DEFAULT = {"width": 1152, "height": 2016, "denoise": 0.38, "steps": 6, "upscale_method": "lanczos"}


def hires_params(opt) -> dict | None:
    """hires_fix 옵션 정규화: True → 기본값(1152x2016·denoise 0.38·6스텝), dict → 기본값 위에 덮어쓰기."""
    if not opt:
        return None
    hf = {**HIRES_DEFAULT, **(opt if isinstance(opt, dict) else {})}
    hf["width"], hf["height"] = int(hf["width"]) // 16 * 16, int(hf["height"]) // 16 * 16
    hf["denoise"], hf["steps"] = max(0.05, min(1.0, float(hf["denoise"]))), max(1, int(hf["steps"]))
    return hf


def patch_api_graph(wf: dict, req: ImageRequest, steps: int) -> dict:
    """Export(API) 그래프의 첫 CLIPTextEncode·샘플러 시드/스텝·latent 크기만 바꾼다."""
    wf = copy.deepcopy(wf)
    text_done = False
    for node in wf.values():
        ct, inp = node.get("class_type", ""), node.get("inputs", {})
        if ct == "CLIPTextEncode" and not text_done and isinstance(inp.get("text"), str):
            inp["text"], text_done = req.prompt, True
        for k in ("seed", "noise_seed"):
            if k in inp and not isinstance(inp[k], list):
                inp[k] = int(req.seed)
        if ct in ("KSampler", "KSamplerAdvanced", "BasicScheduler", "Flux2Scheduler") and "steps" in inp:
            inp["steps"] = steps
        if ct.startswith("Empty") and "Latent" in ct:
            inp["width"], inp["height"] = req.width, req.height
        if ct == "Flux2Scheduler":
            inp["width"], inp["height"] = req.width, req.height
    if not text_done:
        raise WorkflowError("Export(API) 그래프에서 CLIPTextEncode 를 찾지 못했습니다")
    return wf


class ComfyImageAdapter:
    def __init__(self, base_url: str = "http://127.0.0.1:8188", vram_probe=None, poll_sec: float = 1.0):
        self.base = base_url.rstrip("/")
        self.vram_probe = vram_probe
        self.poll_sec = poll_sec

    # 네트워크 (테스트에서 바꿔 끼운다)
    def _http_json(self, path: str, data: dict | None = None, timeout: float = 30) -> dict:
        req = urllib.request.Request(self.base + path, method="POST" if data is not None else "GET",
                                     data=json.dumps(data).encode() if data is not None else None,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
        return json.loads(body) if body else {}

    def _http_bytes(self, path: str, timeout: float = 60) -> bytes:
        with urllib.request.urlopen(self.base + path, timeout=timeout) as r:
            return r.read()

    def is_up(self) -> bool:
        try:
            self._http_json("/system_stats", timeout=4)
            return True
        except Exception:
            return False

    def free(self) -> None:
        try:
            self._http_json("/free", {"unload_models": True, "free_memory": True})
        except Exception:
            pass

    def generate(self, model: dict, req: ImageRequest) -> ImageResult:
        res = ImageResult(ok=False, model=model["id"], commercial_ok=bool(model.get("commercial_ok")),
                          license=model.get("license", "unknown"))
        out = Path(req.out_path) if req.out_path else DEFAULT_OUT / f"{model['id']}_{req.seed}.png"
        mon = VramMonitor(probe=self.vram_probe) if self.vram_probe else VramMonitor()
        try:
            graph = build_workflow(model, req)
            vram = vram_guard.free_gpu(comfy=False)             # Ollama 만 내린다 (#196)
            with Stopwatch() as sw, mon:
                r = self._http_json("/prompt", {"prompt": graph, "client_id": uuid.uuid4().hex})
                if r.get("node_errors"):
                    raise WorkflowError(f"node_errors: {json.dumps(r['node_errors'], ensure_ascii=False)[:400]}")
                pid = r["prompt_id"]
                deadline = time.time() + req.timeout_sec
                while True:
                    hist = self._http_json(f"/history/{pid}")
                    h = hist.get(pid)
                    if h:
                        st = h.get("status") or {}
                        if st.get("status_str") == "error":
                            msgs = [m for m in st.get("messages", []) if m and m[0] == "execution_error"]
                            raise WorkflowError(f"실행 오류: {json.dumps(msgs, ensure_ascii=False)[:400]}")
                        if h.get("outputs"):
                            break
                    if time.time() > deadline:
                        raise TimeoutError(f"{req.timeout_sec:.0f}s 안에 끝나지 않음")
                    time.sleep(self.poll_sec)
                im = next(i for o in h["outputs"].values() for i in o.get("images", []))
                q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im.get("subfolder", ""),
                                            "type": im.get("type", "output")})
                data = self._http_bytes(f"/view?{q}")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            res.ok, res.path, res.elapsed_sec = True, str(out), sw.sec
            res.extra = {"steps": graph.get("5", {}).get("inputs", {}).get("steps"), "seed": req.seed,
                         "size": f"{req.width}x{req.height}", "baseline_vram_mb": mon.baseline_mb}
            if "22" in graph:
                hi = graph["20"]["inputs"]
                res.extra["hires_fix"] = {"size": f"{hi['width']}x{hi['height']}",
                                          "denoise": graph["22"]["inputs"]["denoise"],
                                          "steps": graph["22"]["inputs"]["steps"]}
        except Exception as e:  # noqa: BLE001 — 실패도 표준 결과로 돌려준다
            res.error = f"{type(e).__name__}: {e}"
            res.elapsed_sec = getattr(locals().get("sw"), "sec", 0.0) or 0.0
        if "vram" in locals():
            res.extra = {**(res.extra or {}), "vram_unload": vram}
        res.peak_vram_mb = mon.peak_mb
        return res
