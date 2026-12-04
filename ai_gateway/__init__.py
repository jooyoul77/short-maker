"""ai_gateway (Phase 39) — 로컬 AI 표준 게이트웨이 & 동일 조건 벤치마크.

  registry.py   모델 등록부 + 설치 자동 탐지 (python -m ai_gateway.registry)
  adapters/     표준 요청/응답 + ComfyUI 이미지 · Ollama 텍스트 어댑터
  server.py     로컬 HTTP 게이트웨이 (GET /v1/models, POST /v1/image/generate·/v1/text/generate·/v1/bench/run·/v1/route)
  router.py     역할별 모델 믹싱 라우터 (Phase 40) — routing_config.json 규칙으로 작업 성격별 모델 자동 배정
  bench.py      같은 시드·프롬프트로 설치 모델 비교 → output/bench/bench_report.json + bench_grid.png
기존 econ_cartoon·product_short·cozy_lofi 파이프라인과는 독립.
"""
from __future__ import annotations

from .adapters.base import (ImageRequest, ImageResult, TextRequest, TextResult,  # noqa: F401
                            VideoRequest, VideoResult)

__all__ = ["ImageRequest", "ImageResult", "TextRequest", "TextResult", "VideoRequest", "VideoResult",
           "generate_image", "generate_text", "generate_video", "route_and_run"]


def route_and_run(task_type: str, payload: dict, **kw) -> dict:
    from .router import route_and_run as _rr
    return _rr(task_type, payload, **kw)


def generate_image(req: ImageRequest, models: list[dict] | None = None) -> ImageResult:
    from . import adapters, registry
    m = registry.get(req.model, models)
    if m["kind"] != "image":
        return ImageResult(ok=False, model=m["id"], error=f"이미지 모델 아님: {m['kind']}")
    if not m.get("installed"):
        return ImageResult(ok=False, model=m["id"], commercial_ok=m["commercial_ok"], license=m["license"],
                           error="미설치: " + ", ".join(m.get("missing", [])))
    return adapters.make(m["adapter"]).generate(m, req)


def generate_video(req: VideoRequest, models: list[dict] | None = None) -> VideoResult:
    from . import adapters, registry
    from .adapters.comfyui_video import not_installed_result
    m = registry.get(req.model, models)
    if m["kind"] != "video":
        return VideoResult(ok=False, model=m["id"], error=f"영상 모델 아님: {m['kind']}")
    if not m.get("installed"):
        return not_installed_result(m)
    return adapters.make(m["adapter"]).generate(m, req)


def generate_text(req: TextRequest, models: list[dict] | None = None) -> TextResult:
    from . import adapters, registry
    m = registry.get(req.model, models)
    if m["kind"] != "text":
        return TextResult(ok=False, model=m["id"], error=f"텍스트 모델 아님: {m['kind']}")
    if not m.get("installed"):
        return TextResult(ok=False, model=m["id"], commercial_ok=m["commercial_ok"], license=m["license"],
                          error="미설치: " + ", ".join(m.get("missing", [])))
    return adapters.make(m["adapter"]).generate(m, req)
