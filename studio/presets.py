"""프리셋 (스펙 §10-3): presets/*.json 은 project.json 의 일부(subtitle_styles / export / audio)를 덮어쓴다.

파일명 규칙: subtitle_*.json, export_*.json, bgm_*.json  (사람이 고칠 수 있는 JSON, 주석 대신 "_comment")
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from studio.core.paths import PRESETS, ROOT, KitPaths

KINDS = {"subtitle": "subtitle_", "export": "export_", "bgm": "bgm_"}
NAMES = {"subtitle_shorts": "기본 자막", "subtitle_big_bold": "박스형 볼드 자막", "subtitle_viral": "바이럴 쇼츠 자막(흰 글씨·검정 외곽선)",
         "export_1080x1920": "1080×1920 쇼츠(30fps)", "export_smooth_30fps": "부드러운 모션 RIFE · 30fps", "export_smooth_60fps": "부드러운 모션 RIFE · 60fps", "export_v4_smooth_30fps": "v4 풀옵션(RIFE·훅·컷·효과음) · 30fps", "export_v4_smooth_60fps": "v4 풀옵션(RIFE·훅·컷·효과음) · 60fps",
         "export_quality_30fps": "화질 업스케일(4x-UltraSharp) + RIFE · 30fps",
         "export_viral_30fps": "바이럴 풀옵션(훅 1.5s·자막 강조·나레이션 +15%) · 30fps", "bgm_calm": "잔잔한 배경음"}


class PresetError(ValueError):
    pass


def _file(kind: str, name: str) -> Path:
    if kind not in KINDS:
        raise PresetError(f"알 수 없는 프리셋 종류: {kind}")
    stem = name if name.startswith(KINDS[kind]) else KINDS[kind] + name
    f = PRESETS / f"{stem}.json"
    if not f.is_file():
        raise PresetError(f"프리셋이 없습니다: {f.name} (presets/ 폴더 확인)")
    return f


def load(kind: str, name: str) -> dict:
    f = _file(kind, name)
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise PresetError(f"{f.name} JSON 오류: {e}") from e


def list_presets() -> dict:
    out = {k: [] for k in KINDS}
    for kind, pre in KINDS.items():
        for f in sorted(PRESETS.glob(f"{pre}*.json")):
            try:
                c = json.loads(f.read_text(encoding="utf-8")).get("_comment", "")
            except Exception:
                c = "(JSON 오류)"
            out[kind].append({"id": f.stem, "name": NAMES.get(f.stem, f.stem), "comment": c})
    return out


def apply(project: dict, kind: str, name: str) -> tuple[dict, list[str]]:
    """프리셋을 project 에 적용한 새 dict 와 경고 목록을 돌려준다 (원본은 건드리지 않는다)."""
    p, warns = copy.deepcopy(project), []
    data = load(kind, name)
    if kind == "subtitle":
        styles = data.get("subtitle_styles") or {}
        if not styles:
            raise PresetError("subtitle_styles 가 없는 프리셋입니다.")
        p["subtitle_styles"].update(styles)
        for s in p["subtitles"]:  # 프리셋이 정의하지 않은 스타일을 쓰는 자막이 없도록
            if s["style"] not in p["subtitle_styles"]:
                s["style"] = next(iter(styles))
    elif kind == "export":
        ex = dict(data.get("export") or {})
        if "interp" in ex:                      # 부분 덮어쓰기: interp 안의 키만 바꾼다
            ex["interp"] = {**(p["export"].get("interp") or {}), **ex["interp"]}
        # 부분 덮어쓰기: 안의 키만 바꾼다 (Phase 23: tempo/sfx/overlay/narration/hook 도 — 킷에 따로 넣은 값 보존)
        for k in ("upscale", "chain", "tempo", "sfx", "overlay", "narration", "hook"):
            if k in ex:
                ex[k] = {**(p["export"].get(k) or {}), **ex[k]}
        p["export"].update(ex)
        fps = (data.get("meta") or {}).get("fps")
        if fps and int(fps) != p["meta"]["fps"]:   # 최종 출력 fps (30/60). 프레임 격자가 바뀌므로 길이를 다시 맞춘다
            from studio.core import timeline
            p["meta"]["fps"] = int(fps)
            for c in p["clips"]:
                c["out"] = round(c["in"] + timeline.snap((c["out"] - c["in"]), int(fps)), 4) if c["kind"] != "still" else timeline.snap(c["out"], int(fps))
            timeline.normalize(p)
    else:  # bgm
        spec = dict(data.get("audio", {}).get("bgm") or {})
        if not spec:
            raise PresetError("audio.bgm 이 없는 프리셋입니다.")
        spec.pop("role", None)
        dur = p["meta"]["duration"]
        a = next((x for x in p["audio"] if x["role"] == "bgm"), None)
        if a is None:
            from studio.pipeline.scenes import _pick_bgm
            f = _pick_bgm(KitPaths(p["meta"]["kit"]))
            if f is None:
                raise PresetError("BGM 파일이 없습니다. bgm/ 폴더에 mp3 를 넣은 뒤 다시 적용하세요.")
            n = sum(1 for x in p["audio"] if x["role"] == "bgm") + 1
            a = {"id": f"a_bgm_{n:02d}", "role": "bgm", "src": KitPaths.rel(f), "start": 0.0, "in": 0.0, "out": dur,
                 "gain_db": -20.0, "fade_in": 1.2, "fade_out": 1.8}
            p["audio"].append(a)
        a.update(spec)
        a["out"] = max(a.get("out", 0.0), 0.0) or dur
    return p, warns


def apply_many(project: dict, subtitle=None, export=None, bgm=None) -> tuple[dict, list[str]]:
    warns: list[str] = []
    for kind, name in (("subtitle", subtitle), ("export", export), ("bgm", bgm)):
        if name:
            project, w = apply(project, kind, name)
            warns += w
    return project, warns
