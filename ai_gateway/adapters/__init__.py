"""표준 어댑터 모음 — adapter 이름(registry 의 "adapter") → 실행 객체."""
from __future__ import annotations

from .base import ImageRequest, ImageResult, TextRequest, TextResult, VramMonitor  # noqa: F401
from .comfyui_image import ComfyImageAdapter
from .comfyui_video import ComfyVideoAdapter
from .ollama_text import OllamaTextAdapter


def make(adapter: str, **kw):
    if adapter == "comfyui":
        return ComfyImageAdapter(**kw)
    if adapter == "comfyui_video":
        return ComfyVideoAdapter(**kw)
    if adapter == "ollama":
        return OllamaTextAdapter(**kw)
    raise NotImplementedError(f"어댑터 미구현: {adapter} (cmd 어댑터는 설치 확인 전용)")
