"""씬 전환 효과음 (v4). assets/sfx/ 의 파일을 우선 쓰고, 없으면 ffmpeg 로 짧은 합성음을 만든다."""
from __future__ import annotations

from pathlib import Path

from studio.core.paths import ROOT
from studio.pipeline import ffmpeg as ff

SFX_DIR = ROOT / "assets" / "sfx"
DEFAULTS = {"enabled": False, "kind": "whoosh", "gain_db": -14.0, "lead": 0.12}

# 합성 레시피 (lavfi). 둘 다 0.35~0.45s 로 짧고 깔끔하게.
RECIPES = {
    "whoosh": ("anoisesrc=d=0.45:c=pink:r=48000:a=0.9,highpass=f=350,lowpass=f=7000,"
               "afade=t=in:st=0:d=0.2,afade=t=out:st=0.2:d=0.25,alimiter=limit=0.9"),
    "pop": ("sine=f=880:d=0.12:r=48000,aeval='val(0)*exp(-28*t)':c=same,"
            "afade=t=in:st=0:d=0.004,alimiter=limit=0.9"),
}


def settings(project: dict) -> dict:
    return {**DEFAULTS, **((project.get("export") or {}).get("sfx") or {})}


def ensure_sfx(kind: str = "whoosh") -> Path:
    """assets/sfx/<kind>.wav 가 있으면 그것을, 없으면 합성해서 저장한다."""
    f = SFX_DIR / f"{kind}.wav"
    if f.exists():
        return f
    if kind not in RECIPES:
        raise ValueError(f"알 수 없는 효과음: {kind} (whoosh|pop 또는 assets/sfx/{kind}.wav 를 넣으세요)")
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    ff.run_ffmpeg(["-f", "lavfi", "-i", RECIPES[kind], "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                   f.relative_to(ROOT).as_posix()], ROOT)
    return f


def plan(project: dict) -> dict | None:
    """렌더에 넘길 {src, gain_db, times}. 꺼져 있거나 전환이 없으면 None. 시각 = 씬 전환 경계 - lead."""
    from studio.core import timeline
    st = settings(project)
    if not st["enabled"]:
        return None
    starts = timeline.clip_starts(project)
    times, last_scene = [], None
    for c, t in zip(project["clips"], starts):
        if last_scene is not None and c["scene_id"] != last_scene:
            times.append(round(max(0.0, t - float(st["lead"])), 3))
        last_scene = c["scene_id"]
    if not times:
        return None
    return {"src": ensure_sfx(st["kind"]).relative_to(ROOT).as_posix(), "gain_db": float(st["gain_db"]), "times": times}
