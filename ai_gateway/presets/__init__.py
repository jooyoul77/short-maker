"""Phase 41 카메라·조명·렌즈 프리셋 (Hildegard cinema.toml Apache-2.0 참고, 9:16 쇼츠용).

    from ai_gateway.presets import camera_preset, compose_prompt
    compose_prompt("macro_product", "a stainless steel kettle on a marble counter")
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

CAMERA_PRESETS = Path(__file__).resolve().parent / "camera_presets.json"


@lru_cache(maxsize=None)
def load_camera_presets(path: str | None = None) -> dict:
    return json.loads(Path(path or CAMERA_PRESETS).read_text(encoding="utf-8"))


def camera_preset(preset_id: str) -> dict:
    for p in load_camera_presets()["presets"]:
        if p["id"] == preset_id:
            return p
    raise KeyError(f"카메라 프리셋 없음: {preset_id}")


def compose_prompt(preset_id: str, subject: str, *, video: bool = False) -> str:
    """피사체 + 프리셋 문구. video=True 면 I2V 용 짧은 무빙 문구를 쓴다."""
    p = camera_preset(preset_id)
    tail = p["wan_motion_en"] if video else p["prompt_en"]
    return f"{subject.strip().rstrip(',')}, {tail}" if subject.strip() else tail


def negative_prompt() -> str:
    return load_camera_presets()["negative_en"]


# --------------------------------------------------------------------------- Phase 48 실사 질감 보정
REALISM_PRESETS = Path(__file__).resolve().parent / "realism_presets.json"


@lru_cache(maxsize=None)
def load_realism_presets(path: str | None = None) -> dict:
    return json.loads(Path(path or REALISM_PRESETS).read_text(encoding="utf-8"))


def realism_preset(preset_id: str) -> dict:
    for p in load_realism_presets()["presets"]:
        if p["id"] == preset_id:
            return p
    raise KeyError(f"실사 질감 프리셋 없음: {preset_id}")


def _append(base: str, tail: str) -> str:
    base, tail = (base or "").strip().rstrip(","), (tail or "").strip()
    if not tail or tail.lower() in base.lower():
        return base
    return f"{base}, {tail}" if base else tail


def _strip(prompt: str, terms) -> str:
    """Phase 49: 쉼표로 나뉜 프롬프트 조각 중 strip_terms 와 같은 조각(예: 'soft bokeh')을 뺀다.
    Phase 51: 조각 안에 섞인 단어도 지운다 — 'with blurred warm city lights outside' → 'warm city lights outside'
    (긴 문구 먼저, 단어 경계 기준, 대소문자 무시)."""
    import re
    drop = sorted({t.strip().lower() for t in terms or () if t and t.strip()}, key=len, reverse=True)
    if not drop:
        return prompt
    pats = [re.compile(r"(?<![\w-])" + re.escape(t).replace(r"\ ", r"\s+") + r"(?![\w-])", re.I) for t in drop]
    out = []
    for s in (prompt or "").split(","):
        s = s.strip()
        if not s or s.lower() in drop:
            continue
        for pat in pats:
            s = pat.sub(" ", s)
        s = re.sub(r"\s+", " ", s).strip()
        if s:
            out.append(s)
    return ", ".join(out)


def apply_realism(prompt: str, negative: str = "", preset_id: str | None = "film_realism") -> tuple[str, str]:
    """프롬프트·네거티브 꼬리에 실사 질감 보정 문구를 (중복 없이) 붙인다. preset_id 가 비면 그대로.
    Phase 49: "extends" 로 부모 프리셋을 먼저 적용하고, "strip_terms" 조각은 프롬프트에서 지운다."""
    if not preset_id:
        return prompt, negative
    p = realism_preset(preset_id)
    if p.get("extends"):
        prompt, negative = apply_realism(prompt, negative, p["extends"])
    prompt = _strip(prompt, p.get("strip_terms"))
    return _append(prompt, p["prompt_en"]), _append(negative, p["negative_en"])
