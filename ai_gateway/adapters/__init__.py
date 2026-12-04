"""표준 어댑터 모음 — adapter 이름(registry 의 "adapter") → 실행 객체."""
from __future__ import annotations

from .base import ImageRequest, ImageResult, TextRequest, TextResult, VramMonitor  # noqa: F401
from .comfyui_image import ComfyImageAdapter
from .comfyui_video import ComfyVideoAdapter
from .ollama_text import OllamaTextAdapter
from .qwen4_api import Qwen4APIAdapter
from .tts import EdgeTTSAdapter, Qwen3TTSAdapter


def make(adapter: str, **kw):
    if adapter == "qwen3_tts":
        return Qwen3TTSAdapter(**kw)
    if adapter == "edge_tts":
        return EdgeTTSAdapter(**kw)
    if adapter == "comfyui":
        return ComfyImageAdapter(**kw)
    if adapter == "comfyui_video":
        return ComfyVideoAdapter(**kw)
    if adapter == "ollama":
        return OllamaTextAdapter(**kw)
    if adapter == "qwen4_api":
        return Qwen4APIAdapter(**kw)
    raise NotImplementedError(f"어댑터 미구현: {adapter} (cmd 어댑터는 설치 확인 전용)")
