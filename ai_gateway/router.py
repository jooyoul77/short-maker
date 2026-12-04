"""역할별 모델 믹싱 라우터 (Phase 40) — 작업 성격(task_type)만 주면 설치된 최적 모델을 골라 실행한다.

  from ai_gateway.router import route_and_run
  route_and_run("script_hook", {"prompt": "반도체 훅 3줄"})
  route_and_run("video_motion", {"start_image": "a.png", "camera_preset": "push_in"})   # 미설치 → 켄번즈 폴백

  python -m ai_gateway.router            현재 PC 기준 역할별 배정표 출력
  POST /v1/route {"task_type": "...", "payload": {...}}   (ai_gateway.server)

규칙은 routing_config.json (코드 수정 없이 모델 교체):
  1) upgrade.enabled 이고 upgrade.models 중 설치된 것 → 우선
  2) chain 순서대로 설치된 첫 모델 (실행 실패 시 다음 후보로 넘어감)
  3) 전부 미설치/실패 → fallback (video_motion = kenburns)
  require_commercial=true 면 commercial_ok=false 모델은 건너뛴다.
payload["model"] 을 주면 라우팅 없이 그 모델로 강제 실행한다.
Phase 46: aliases(script_tone·product_short·cozy_scene·econ_cartoon → 표준 task_type),
  route 의 prompt_suffix/negative_suffix 를 이미지 프롬프트 꼬리에 자동으로 붙인다(카툰 흰 테두리 방지).
Phase 48: 이미지 payload["realism"]="film_realism" → presets/realism_presets.json 의 필름·질감 문구를 덧붙인다.
Phase 55: 카툰은 payload["style"]="webtoon_pro"(또는 realism 키) → 상업 웹툰급 선화·명암 프리셋.
Phase 58: tts_voice(별칭 narration·tts) → qwen3_tts(Sohee) 기본, 실패/미설치 시 edge_tts 폴백.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai_gateway import registry  # noqa: E402
from ai_gateway.adapters.base import ImageRequest, TextRequest, TTSRequest, VideoRequest  # noqa: E402

CONFIG_PATH = Path(__file__).resolve().parent / "routing_config.json"
TASK_TYPES = ("script_hook", "structured_json", "image_product", "image_cartoon", "video_motion", "tts_voice")
REQUEST_CLS = {"text": TextRequest, "image": ImageRequest, "video": VideoRequest, "tts": TTSRequest}


class RouteError(ValueError):
    pass


def load_config(path: Path | str | None = None) -> dict:
    return json.loads(Path(path or CONFIG_PATH).read_text(encoding="utf-8"))


def canonical(task_type: str, config: dict | None = None) -> str:
    """별칭(script_tone·product_short·cozy_scene·econ_cartoon 등) → 표준 task_type."""
    config = config or load_config()
    return (config.get("aliases") or {}).get(task_type, task_type)


def apply_suffix(payload: dict, route_cfg: dict) -> dict:
    """route 의 prompt_suffix/negative_suffix 를 (중복 없이) 프롬프트 꼬리에 붙인다."""
    out = dict(payload)
    for key, suf_key in (("prompt", "prompt_suffix"), ("negative", "negative_suffix")):
        suf = (route_cfg.get(suf_key) or "").strip()
        cur = (out.get(key) or "").strip()
        if suf and suf.lower() not in cur.lower():
            out[key] = f"{cur}, {suf}" if cur else suf
    return out


def resolve(task_type: str, models: list[dict] | None = None, config: dict | None = None) -> dict:
    """배정 결과(실행 없음): order = 실제로 시도할 설치 모델 순서, candidates = 판단 근거."""
    config = config or load_config()
    task_type = canonical(task_type, config)
    route = (config.get("routes") or {}).get(task_type)
    if not route:
        raise RouteError(f"모르는 task_type: {task_type} (가능: {', '.join(config.get('routes', {}))})")
    models = models if models is not None else registry.detect_installed()
    by_id = {m["id"]: m for m in models}
    up = route.get("upgrade") or {}
    seq = [(mid, "upgrade") for mid in (up.get("models", []) if up.get("enabled") else [])]
    seq += [(mid, "chain") for mid in route.get("chain", [])]
    cands, order = [], []
    for mid, role in seq:
        m = by_id.get(mid)
        c = {"id": mid, "role": role, "installed": bool(m and m.get("installed")),
             "commercial_ok": bool(m and m.get("commercial_ok")), "skip": None}
        if not m:
            c["skip"] = "등록부에 없음"
        elif m["kind"] != route["kind"]:
            c["skip"] = f"종류 불일치({m['kind']})"
        elif not m.get("installed"):
            c["skip"] = "미설치"
        elif route.get("require_commercial") and not m.get("commercial_ok"):
            c["skip"] = "상업 주의(라이선스 확인 전)"
        elif mid in order:
            c["skip"] = "중복"
        else:
            order.append(mid)
        cands.append(c)
    return {"task_type": task_type, "kind": route["kind"], "model": order[0] if order else None, "order": order,
            "fallback": route.get("fallback"), "why": route.get("why", ""), "candidates": cands}


def build_request(kind: str, model_id: str | None, payload: dict, defaults: dict | None = None):
    data = {**(defaults or {}), **payload, "model": model_id or ""}
    return REQUEST_CLS[kind].from_dict(data)


def _default_runners() -> dict:
    from ai_gateway import generate_image, generate_text, generate_tts, generate_video
    from ai_gateway.adapters.comfyui_video import render_kenburns
    return {"text": generate_text, "image": generate_image, "video": generate_video, "tts": generate_tts,
            "kenburns": render_kenburns}


def route_and_run(task_type: str, payload: dict | None = None, models: list[dict] | None = None,
                  config: dict | None = None, runners: dict | None = None) -> dict:
    """역할 → 모델 배정 → 실행. 반환: {ok, task_type, model, route, attempts, result}."""
    payload = dict(payload or {})
    config = config or load_config()
    task_type = canonical(task_type, config)
    models = models if models is not None else registry.detect_installed()
    run = {**_default_runners(), **(runners or {})}
    route_cfg = (config.get("routes") or {}).get(task_type) or {}
    route = resolve(task_type, models, config)
    forced = payload.pop("model", None)
    order = [forced] if forced else route["order"]
    if forced:
        route = {**route, "forced": forced, "order": order, "model": forced}
    kind, defaults = route["kind"], route_cfg.get("defaults", {})
    realism = payload.pop("realism", None)
    style = payload.pop("style", None)          # Phase 55: "style": "webtoon_pro" 도 같은 프리셋 경로
    realism = realism or style
    if kind == "image":
        if realism:  # Phase 48: "film_realism" → 35mm 필름·직물·종이 질감 + 플라스틱 네거티브
            from ai_gateway.presets import apply_realism
            payload["prompt"], payload["negative"] = apply_realism(payload.get("prompt", ""),
                                                                   payload.get("negative", ""), realism)
        payload = apply_suffix(payload, route_cfg)
    humanize = bool(route_cfg.get("humanizer")) and kind == "text"
    script_kind = payload.pop("script_kind", None)
    if humanize:  # Phase 42: AI 티 빼기 5원칙을 시스템 지시문에 기본 삽입
        from ai_gateway import anti_ai_check
        payload["system"] = anti_ai_check.build_system(script_kind, payload.get("system", ""),
                                                       payload.pop("signature", None))
    attempts, result = [], None
    for mid in order:
        req = build_request(kind, mid, payload, defaults)
        res = run[kind](req, models)
        attempts.append({"model": mid, "ok": res.ok, "error": res.error})
        result = res
        if res.ok:
            out = {"ok": True, "task_type": task_type, "model": mid, "route": route, "attempts": attempts,
                   "result": res.to_dict()}
            if humanize:
                out["anti_ai"] = anti_ai_check.check(res.text)
            return out
    if route.get("fallback") == "kenburns" and kind == "video":
        req = build_request("video", None, payload, defaults)
        plan = {"mode": "kenburns", "start_image": req.start_image, "camera_preset": req.camera_preset,
                "duration_sec": req.duration_sec, "fps": req.fps, "size": f"{req.width}x{req.height}"}
        if req.start_image and payload.get("out_path"):
            res = run["kenburns"](req, payload["out_path"])
            attempts.append({"model": "kenburns", "ok": res.ok, "error": res.error})
            return {"ok": res.ok, "task_type": task_type, "model": None, "fallback": "kenburns", "route": route,
                    "attempts": attempts, "result": {**res.to_dict(), "plan": plan}}
        return {"ok": True, "task_type": task_type, "model": None, "fallback": "kenburns", "route": route,
                "attempts": attempts, "result": {"plan": plan,
                                                 "note": "I2V 모델 미설치 — 켄번즈 계획만 반환 (out_path 를 주면 ffmpeg 로 렌더)"}}
    err = result.error if result is not None else "설치된 후보 모델 없음: " + ", ".join(
        f"{c['id']}({c['skip']})" for c in route["candidates"] if c["skip"])
    return {"ok": False, "task_type": task_type, "model": None, "route": route, "attempts": attempts,
            "result": result.to_dict() if result is not None else None, "error": err}


def table(models: list[dict] | None = None, config: dict | None = None) -> list[dict]:
    config = config or load_config()
    models = models if models is not None else registry.detect_installed()
    return [resolve(t, models, config) for t in config.get("routes", {})]


if __name__ == "__main__":
    for r in table():
        pick = r["model"] or (f"폴백:{r['fallback']}" if r["fallback"] else "없음")
        skips = ", ".join(f"{c['id']}={c['skip']}" for c in r["candidates"] if c["skip"])
        print(f"{r['task_type']:<16} → {pick:<16} {('(건너뜀: ' + skips + ')') if skips else ''}")
