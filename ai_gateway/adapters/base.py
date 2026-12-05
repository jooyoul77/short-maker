"""표준 요청/응답 데이터클래스 + nvidia-smi 피크 VRAM 측정기 (Phase 39).

모든 어댑터는 같은 요청(ImageRequest/TextRequest)을 받아 같은 결과(ImageResult/TextResult)를 돌려준다.
새 모델이 나오면 registry.py 에 한 줄 + (필요하면) 어댑터만 추가하면 bench·server 는 그대로 쓴다.
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from dataclasses import asdict, dataclass, field


@dataclass
class ImageRequest:
    model: str
    prompt: str
    seed: int = 42
    width: int = 768
    height: int = 1344
    steps: int | None = None          # None 이면 레지스트리 default_steps
    negative: str = ""
    out_path: str | None = None       # None 이면 output/ai_gateway/<model>_<seed>.png
    timeout_sec: float = 900
    # Phase 53: 2차 고해상도 재묘사. True 또는 {"width","height","denoise","steps","upscale_method"}
    #   (기본 1152x2016 · denoise 0.38 · 6스텝 · lanczos). None/False 면 1차 생성만.
    hires_fix: dict | bool | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "ImageRequest":
        keys = cls.__dataclass_fields__.keys()
        return cls(**{"model": "", "prompt": "", **{k: v for k, v in d.items() if k in keys}})


@dataclass
class ImageResult:
    ok: bool
    model: str
    path: str | None = None
    elapsed_sec: float = 0.0
    peak_vram_mb: int | None = None
    commercial_ok: bool = False
    license: str = "unknown"
    error: str | None = None
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TextRequest:
    model: str
    prompt: str
    system: str = ""
    temperature: float = 0.3
    seed: int = 42
    max_tokens: int = 1024
    json_mode: bool = False
    timeout_sec: float = 900
    images: list = field(default_factory=list)   # Phase 67: 비전 입력 (이미지 경로, Ollama 멀티모달 — gemma4:12b)

    @classmethod
    def from_dict(cls, d: dict) -> "TextRequest":
        keys = cls.__dataclass_fields__.keys()
        return cls(**{"model": "", "prompt": "", **{k: v for k, v in d.items() if k in keys}})


@dataclass
class TextResult:
    ok: bool
    model: str
    text: str = ""
    elapsed_sec: float = 0.0
    tokens_per_sec: float | None = None
    peak_vram_mb: int | None = None
    commercial_ok: bool = False
    license: str = "unknown"
    error: str | None = None
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class VideoRequest:
    """I2V 표준 요청 (Phase 40) — 첫 3초 훅 모션용. camera_preset 은 comfyui_video.CAMERA_PRESETS 키."""
    model: str
    start_image: str                  # 시작 프레임 PNG/JPG 경로
    prompt: str = ""
    camera_preset: str = "push_in"
    duration_sec: float = 2.5         # Phase 47: 2.5초(61프레임) — 뒤쪽 직선 일그러짐 방지
    seed: int = 42
    width: int = 704                  # Phase 47: 12GB 고화질 704x1216 (OOM 이면 576x1024 자동 폴백)
    height: int = 1216
    fps: int = 24
    steps: int | None = None
    negative: str = ""
    out_path: str | None = None       # None 이면 output/ai_gateway/<model>_<seed>.mp4
    timeout_sec: float = 1800

    @classmethod
    def from_dict(cls, d: dict) -> "VideoRequest":
        keys = cls.__dataclass_fields__.keys()
        return cls(**{"model": "", "start_image": "", **{k: v for k, v in d.items() if k in keys}})


@dataclass
class VideoResult:
    ok: bool
    model: str | None
    path: str | None = None
    installed: bool = False
    elapsed_sec: float = 0.0
    peak_vram_mb: int | None = None
    commercial_ok: bool = False
    license: str = "unknown"
    error: str | None = None
    checklist: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TTSRequest:
    """내레이션 TTS 표준 요청 (Phase 58). speaker 가 비면 모델 기본 목소리(qwen3_tts=Sohee, edge_tts=SunHi)."""
    model: str
    text: str
    speaker: str = ""
    language: str = "Korean"
    instruct: str = ""                # Qwen3-TTS 말투 지시(예: "차분하고 단호하게"), edge 는 무시
    rate: str = "+0%"                 # edge-tts 속도, qwen 은 무시
    out_path: str | None = None       # None 이면 output/ai_gateway/<model>_<hash>.wav
    timeout_sec: float = 1800

    @classmethod
    def from_dict(cls, d: dict) -> "TTSRequest":
        keys = cls.__dataclass_fields__.keys()
        return cls(**{"model": "", "text": "", **{k: v for k, v in d.items() if k in keys}})


@dataclass
class TTSResult:
    ok: bool
    model: str
    path: str | None = None
    speaker: str = ""
    audio_sec: float | None = None
    sample_rate: int | None = None
    elapsed_sec: float = 0.0
    peak_vram_mb: int | None = None
    commercial_ok: bool = False
    license: str = "unknown"
    error: str | None = None
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------- VRAM
def gpu_used_mb() -> int | None:
    """GPU 0 의 현재 사용 VRAM(MB). nvidia-smi 가 없으면 None."""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=5,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
        return int(r.stdout.strip().splitlines()[0]) if r.returncode == 0 and r.stdout.strip() else None
    except Exception:
        return None


class VramMonitor:
    """with VramMonitor() as m: ...  → m.peak_mb (구간 중 GPU 전체 사용량 최대값, MB). 0.25초 간격 폴링."""

    def __init__(self, interval: float = 0.25, probe=gpu_used_mb):
        self.interval, self.probe = interval, probe
        self.peak_mb: int | None = None
        self.baseline_mb: int | None = None
        self._stop = threading.Event()
        self._t: threading.Thread | None = None

    def _sample(self) -> None:
        v = self.probe()
        if v is not None and (self.peak_mb is None or v > self.peak_mb):
            self.peak_mb = v

    def _run(self) -> None:
        while not self._stop.is_set():
            self._sample()
            self._stop.wait(self.interval)

    def __enter__(self) -> "VramMonitor":
        self.baseline_mb = self.probe()
        self.peak_mb = self.baseline_mb
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        if self._t:
            self._t.join(timeout=5)
        self._sample()


class Stopwatch:
    def __enter__(self) -> "Stopwatch":
        self.t0 = time.perf_counter()
        self.sec = 0.0
        return self

    def __exit__(self, *exc) -> None:
        self.sec = round(time.perf_counter() - self.t0, 2)
