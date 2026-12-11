"""Wan 2.2 TI2V 5B I2V 어댑터 스켈레톤 (Phase 40) — 표준 VideoRequest → VideoResult.

12GB VRAM 용 ComfyUI 기본 노드 그래프(템플릿):
  UNETLoader(wan2.2_ti2v_5B) → ModelSamplingSD3(shift 8) ┐
  CLIPLoader(umt5_xxl, type=wan) → CLIPTextEncode ×2      ├→ KSampler(uni_pc·20스텝·CFG5) → VAEDecode
  VAELoader(wan2.2_vae) + LoadImage → Wan22ImageToVideoLatent┘   → VAEDecodeTiled → CreateVideo(24fps) → SaveVideo
- Phase 46: 12GB 에서 VAE 디코드 OOM 을 막으려고 VAEDecodeTiled(512/64, 시간 64/8)를 쓴다
  (external_studios/opsis workflows/comfy/wan22_ti2v_5b.json 참고, Apache-2.0). workflow.tiled_decode=false 면 일반 VAEDecode.
- 길이(frame)는 duration_sec×fps 를 4n+1 로 맞추고 최대 121(=5초)로 자른다.
- camera_preset 은 프롬프트 꼬리말로 넣는다(5B 에는 별도 카메라 제어 노드가 없다).
- ai_gateway/workflows/wan2_2_5b.json (ComfyUI Export(API)) 를 두면 그 그래프를 우선 쓴다(프롬프트·시드·길이·이미지만 교체).
- 모델 미설치면 아무것도 받지 않고 installed=false + 설치 체크리스트를 돌려준다 (대용량 자동 다운로드 금지).
- Phase 47 기본 가드(작업 지시서 #40): 704x1216 → OOM 이면 576x1024 자동 폴백(RESOLUTION_LADDER),
  2.5초(61프레임)·28스텝, 깜빡임·흔들림·직선 휘어짐 네거티브(GUARD_NEGATIVE)를 항상 붙이고,
  긍정 프롬프트의 깜빡임 유발 단어(twinkling·flicker 등)는 지운다(sanitize_prompt).
폴백: render_kenburns() — ffmpeg zoompan 으로 정적 사진에 카메라 움직임(켄번즈)만 준다.
"""
from __future__ import annotations

import copy
import dataclasses
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from .. import vram_guard
from .base import Stopwatch, VideoRequest, VideoResult, VramMonitor

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "output" / "ai_gateway"
MAX_FRAMES = 121
# 12GB 안전 타일 디코드 (opsis wan22_ti2v_5b.json 과 같은 값)
TILED_DECODE = {"tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 8}

# Phase 47: 12GB 고화질 기본값 + 일그러짐 억제 가드
HQ_DEFAULTS = {"width": 704, "height": 1216, "duration_sec": 2.5, "fps": 24, "steps": 28}
RESOLUTION_LADDER = [(704, 1216), (576, 1024)]          # OOM 이면 다음 칸으로 (세로 9:16 근사, 32 배수)
GUARD_NEGATIVE = ("flicker, flashing, strobe, camera shake, handheld jitter, distortion, warping, morphing, "
                  "bending straight lines, blurry")
BASE_NEGATIVE = "deformed, text, watermark, static frame"
FLICKER_WORDS = re.compile(r"\b(?:(?:softly|gently|slowly) )?(?:twinkl\w*|flicker\w*|flash(?:ing|es|y)?|strob\w*|"
                           r"blink(?:ing|s|y)?)\b", re.IGNORECASE)
OOM_MARKERS = ("out of memory", "outofmemory", "allocation on device", "cuda error: out")

CAMERA_PRESETS = {
    "static": "static camera, subtle natural motion",
    "locked_off": "locked-off tripod camera, no camera movement",
    "push_in": "slow smooth camera push in toward the subject",
    "pull_out": "slow smooth camera pull back revealing the scene",
    "pan_left": "smooth camera pan to the left",
    "pan_right": "smooth camera pan to the right",
    "tilt_up": "smooth camera tilt up",
    "orbit": "slow camera orbit around the subject",
    "handheld": "handheld camera, slight natural shake",
}
# 켄번즈 폴백: (시작 줌, 끝 줌, x 이동 비율, y 이동 비율)
KENBURNS = {"static": (1.0, 1.03, 0, 0), "push_in": (1.0, 1.18, 0, 0), "pull_out": (1.18, 1.0, 0, 0),
            "pan_left": (1.12, 1.12, 1, 0), "pan_right": (1.12, 1.12, -1, 0), "tilt_up": (1.12, 1.12, 0, 1),
            "orbit": (1.05, 1.15, -1, 0), "handheld": (1.06, 1.08, 0, 0), "locked_off": (1.0, 1.0, 0, 0)}

INSTALL_CHECKLIST = [
    "ComfyUI 최신 버전(Wan22ImageToVideoLatent·CreateVideo·SaveVideo 노드 포함)으로 업데이트",
    "huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged 에서 수동 다운로드:",
    "  models/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors (약 10GB)",
    "  models/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors (약 6.7GB)",
    "  models/vae/wan2.2_vae.safetensors (약 1.4GB)",
    "12GB VRAM: ComfyUI 를 --lowvram 또는 기본 오프로딩으로 실행, 704x1280·49~73프레임부터 시험",
    "라이선스 재확인: Apache-2.0 (상업 가능)",
    "설치 후: python -m ai_gateway.bench --list 로 wan2_2_5b installed=true 확인",
]


class VideoWorkflowError(RuntimeError):
    pass


def frames_for(duration_sec: float, fps: int) -> int:
    """duration×fps 를 4n+1 로 맞춘 프레임 수 (5..121)."""
    n = max(1, round(float(duration_sec) * int(fps) / 4))
    return min(MAX_FRAMES, 4 * n + 1)


def sanitize_prompt(prompt: str) -> str:
    """깜빡임을 부르는 단어(twinkling·flicker·flashing·strobe·blinking)를 긍정 프롬프트에서 뺀다."""
    s = FLICKER_WORDS.sub("", prompt or "")
    s = re.sub(r"\s{2,}", " ", s)
    s = re.sub(r"\s+,", ",", s)
    s = re.sub(r"(,\s*){2,}", ", ", s)
    return s.strip(" ,")


def guard_negative(negative: str = "") -> str:
    """사용자 네거티브(없으면 기본) + 깜빡임·흔들림·일그러짐 가드 (중복 단어 제거)."""
    parts = [p.strip() for p in f"{negative or BASE_NEGATIVE}, {GUARD_NEGATIVE}".split(",") if p.strip()]
    seen, out = set(), []
    for p in parts:
        if p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return ", ".join(out)


def camera_prompt(prompt: str, preset: str) -> str:
    tail = CAMERA_PRESETS.get(preset, CAMERA_PRESETS["static"])
    body = sanitize_prompt(prompt)
    return f"{body}, {tail}" if body else tail


def _exec_error(messages: list) -> str:
    """ComfyUI history 메시지에서 execution_error 의 예외 종류·내용만 뽑는다 (OOM 판별용)."""
    for m in messages or []:
        if isinstance(m, (list, tuple)) and len(m) == 2 and m[0] == "execution_error" and isinstance(m[1], dict):
            d = m[1]
            return f"{d.get('node_type', '')}: {d.get('exception_type', '')}: {str(d.get('exception_message', ''))[:300]}"
    return json.dumps(messages, ensure_ascii=False)[:400]


def is_oom(error: str | None) -> bool:
    e = (error or "").lower()
    return any(m in e for m in OOM_MARKERS)


def _resolve(model: dict, pattern: str) -> str:
    return (model.get("resolved_files") or {}).get(pattern) or pattern.replace("*", "")


def build_workflow(model: dict, req: VideoRequest, image_name: str) -> dict:
    spec = model.get("workflow") or {}
    steps = int(req.steps or model.get("default_steps") or 20)
    length = frames_for(req.duration_sec, req.fps)
    text = camera_prompt(req.prompt, req.camera_preset)
    override = Path(__file__).resolve().parents[1] / "workflows" / f"{model['id']}.json"
    if override.is_file():
        return patch_api_graph(json.loads(override.read_text(encoding="utf-8")), req, steps, length, text, image_name)
    if spec.get("type") != "wan22_ti2v":
        raise VideoWorkflowError(f"{model['id']}: workflow.type 이 wan22_ti2v 가 아닙니다")
    neg = guard_negative(req.negative)
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": _resolve(model, spec["unet"]), "weight_dtype": "default"}},
        "2": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": float(spec.get("shift", 8.0))}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": _resolve(model, spec["clip"]), "type": spec.get("clip_type", "wan")}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": _resolve(model, spec["vae"])}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": text, "clip": ["3", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["3", 0]}},
        "7": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "8": {"class_type": "Wan22ImageToVideoLatent", "inputs": {"vae": ["4", 0], "width": req.width, "height": req.height,
                                                                    "length": length, "batch_size": 1, "start_image": ["7", 0]}},
        "9": {"class_type": "KSampler", "inputs": {"model": ["2", 0], "seed": int(req.seed), "steps": steps,
                                                    "cfg": float(spec.get("cfg", 5.0)), "sampler_name": spec.get("sampler", "uni_pc"),
                                                    "scheduler": spec.get("scheduler", "simple"), "positive": ["5", 0],
                                                    "negative": ["6", 0], "latent_image": ["8", 0], "denoise": 1.0}},
        "10": ({"class_type": "VAEDecodeTiled", "inputs": {"samples": ["9", 0], "vae": ["4", 0], **TILED_DECODE}}
               if spec.get("tiled_decode", True) else
               {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["4", 0]}}),
        "11": {"class_type": "CreateVideo", "inputs": {"images": ["10", 0], "fps": float(req.fps)}},
        "12": {"class_type": "SaveVideo", "inputs": {"video": ["11", 0], "filename_prefix": f"ai_gateway/{model['id']}",
                                                      "format": "mp4", "codec": "h264"}},
    }


def patch_api_graph(wf: dict, req: VideoRequest, steps: int, length: int, text: str, image_name: str) -> dict:
    wf = copy.deepcopy(wf)
    text_done = False
    for node in wf.values():
        ct, inp = node.get("class_type", ""), node.get("inputs", {})
        if ct == "CLIPTextEncode" and isinstance(inp.get("text"), str):
            if not text_done:
                inp["text"], text_done = text, True
            else:                                   # 두 번째 텍스트 인코더 = 네거티브 → 가드 덧붙임
                inp["text"] = guard_negative(req.negative or inp["text"])
        if ct == "LoadImage":
            inp["image"] = image_name
        for k in ("seed", "noise_seed"):
            if k in inp and not isinstance(inp[k], list):
                inp[k] = int(req.seed)
        if ct in ("KSampler", "KSamplerAdvanced", "BasicScheduler") and "steps" in inp:
            inp["steps"] = steps
        if "length" in inp and not isinstance(inp["length"], list):
            inp["length"] = length
        if ct.endswith("ImageToVideoLatent") or ct.endswith("ImageToVideo"):
            inp["width"], inp["height"] = req.width, req.height
    if not text_done:
        raise VideoWorkflowError("Export(API) 그래프에서 CLIPTextEncode 를 찾지 못했습니다")
    return wf


def not_installed_result(model: dict | None, model_id: str | None = None) -> VideoResult:
    m = model or {}
    return VideoResult(ok=False, model=m.get("id", model_id), installed=False, commercial_ok=bool(m.get("commercial_ok")),
                       license=m.get("license", "unknown"),
                       error="미설치: " + ", ".join(m.get("missing", []) or ["모델 파일 없음"]),
                       checklist=list(INSTALL_CHECKLIST))


class ComfyVideoAdapter:
    def __init__(self, base_url: str = "http://127.0.0.1:8188", vram_probe=None, poll_sec: float = 2.0):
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

    def _http_bytes(self, path: str, timeout: float = 120) -> bytes:
        with urllib.request.urlopen(self.base + path, timeout=timeout) as r:
            return r.read()

    def _upload_image(self, path: Path) -> str:
        """ComfyUI /upload/image (multipart) → 서버 쪽 파일명."""
        boundary = uuid.uuid4().hex
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{path.name}\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n").encode() + path.read_bytes() + \
            f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(self.base + "/upload/image", data=body, method="POST",
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            j = json.loads(r.read())
        return (j.get("subfolder") + "/" if j.get("subfolder") else "") + j["name"]

    def generate(self, model: dict, req: VideoRequest) -> VideoResult:
        if not model.get("installed"):
            return not_installed_result(model)
        res = VideoResult(ok=False, model=model["id"], installed=True, commercial_ok=bool(model.get("commercial_ok")),
                          license=model.get("license", "unknown"))
        start = Path(req.start_image)
        if not start.is_file():
            res.error = f"start_image 없음: {start}"
            return res
        out = Path(req.out_path) if req.out_path else DEFAULT_OUT / f"{model['id']}_{req.seed}.mp4"
        try:
            image_name = self._upload_image(start)
        except Exception as e:  # noqa: BLE001
            res.error = f"{type(e).__name__}: {e}"
            return res
        vram = vram_guard.free_gpu(comfy=False)                 # Ollama 만 내린다 (#196)
        tries = []
        sizes = [(req.width, req.height)] + [s for s in RESOLUTION_LADDER if s[0] * s[1] < req.width * req.height]
        for i, (w, h) in enumerate(sizes):
            res = self._run_once(model, dataclasses.replace(req, width=w, height=h), image_name, out, res)
            tries.append({"size": f"{w}x{h}", "ok": res.ok, "elapsed_sec": res.elapsed_sec,
                          "peak_vram_mb": res.peak_vram_mb, "error": res.error})
            if res.ok or not is_oom(res.error) or i == len(sizes) - 1:
                break
            self._free_vram()                                  # OOM → 메모리 비우고 한 칸 낮은 해상도로
        res.extra = {**(res.extra or {}), "tries": tries, "oom_fallback": len(tries) > 1, "vram_unload": vram}
        res.peak_vram_mb = max(t["peak_vram_mb"] or 0 for t in tries) or None
        return res

    def _free_vram(self) -> None:
        try:
            self._http_json("/free", {"unload_models": True, "free_memory": True})
        except Exception:  # noqa: BLE001
            pass

    def _run_once(self, model: dict, req: VideoRequest, image_name: str, out: Path, res: VideoResult) -> VideoResult:
        res = copy.copy(res)
        res.ok, res.error, res.path = False, None, None
        mon = VramMonitor(probe=self.vram_probe) if self.vram_probe else VramMonitor()
        try:
            graph = build_workflow(model, req, image_name)
            with Stopwatch() as sw, mon:
                r = self._http_json("/prompt", {"prompt": graph, "client_id": uuid.uuid4().hex})
                if r.get("node_errors"):
                    raise VideoWorkflowError(f"node_errors: {json.dumps(r['node_errors'], ensure_ascii=False)[:400]}")
                pid = r["prompt_id"]
                deadline = time.time() + req.timeout_sec
                while True:
                    h = self._http_json(f"/history/{pid}").get(pid)
                    if h:
                        st = h.get("status") or {}
                        if st.get("status_str") == "error":
                            raise VideoWorkflowError("실행 오류: " + _exec_error(st.get("messages", [])))
                        if h.get("outputs"):
                            break
                    if time.time() > deadline:
                        raise TimeoutError(f"{req.timeout_sec:.0f}s 안에 끝나지 않음")
                    time.sleep(self.poll_sec)
                files = [f for o in h["outputs"].values() for key in ("videos", "gifs", "images") for f in o.get(key, [])]
                vid = next((f for f in files if str(f.get("filename", "")).lower().endswith((".mp4", ".webm", ".mov"))), None)
                if not vid:
                    raise VideoWorkflowError(f"출력 영상 없음: {list(h['outputs'])}")
                q = urllib.parse.urlencode({"filename": vid["filename"], "subfolder": vid.get("subfolder", ""),
                                            "type": vid.get("type", "output")})
                data = self._http_bytes(f"/view?{q}")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            res.ok, res.path, res.elapsed_sec = True, str(out), sw.sec
            res.extra = {"frames": frames_for(req.duration_sec, req.fps), "fps": req.fps,
                         "size": f"{req.width}x{req.height}", "camera_preset": req.camera_preset, "seed": req.seed,
                         "prompt": graph.get("5", {}).get("inputs", {}).get("text"),
                         "negative": graph.get("6", {}).get("inputs", {}).get("text")}
        except Exception as e:  # noqa: BLE001
            res.error = f"{type(e).__name__}: {e}"
        res.peak_vram_mb = mon.peak_mb
        return res


# --------------------------------------------------------------------------- 폴백: 정적 켄번즈
def kenburns_filter(preset: str, duration_sec: float, fps: int, width: int, height: int) -> str:
    z0, z1, dx, dy = KENBURNS.get(preset, KENBURNS["static"])
    n = max(1, int(round(duration_sec * fps)))
    z = f"({z0}+({z1}-{z0})*on/{n})"
    # 중앙 기준 + 이동(남는 폭의 절반 범위에서 진행률만큼)
    x = f"(iw-iw/zoom)/2+({dx})*(iw-iw/zoom)/2*(2*on/{n}-1)"
    y = f"(ih-ih/zoom)/2+({dy})*(ih-ih/zoom)/2*(1-2*on/{n})"
    return (f"scale={width * 3}:{height * 3}:force_original_aspect_ratio=increase:flags=lanczos,crop={width * 3}:{height * 3},"
            f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={width}x{height}:fps={fps},format=yuv420p")


def render_kenburns(req: VideoRequest, out_path: str | Path, ffmpeg: str = "ffmpeg") -> VideoResult:
    """I2V 모델이 없을 때 쓰는 2D 모션 폴백 (CPU, ffmpeg 만 필요)."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = kenburns_filter(req.camera_preset, req.duration_sec, req.fps, req.width, req.height)
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-loop", "1", "-i", str(req.start_image), "-vf", vf,
           "-t", f"{req.duration_sec:.3f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)]
    with Stopwatch() as sw:
        p = subprocess.run(cmd, capture_output=True, text=True)
    ok = p.returncode == 0 and out.is_file()
    return VideoResult(ok=ok, model=None, path=str(out) if ok else None, installed=False, elapsed_sec=sw.sec,
                       commercial_ok=True, license="n/a (ffmpeg)", error=None if ok else p.stderr[-400:],
                       extra={"fallback": "kenburns", "camera_preset": req.camera_preset})
