"""프레임 보간 (RIFE): I2V 24fps 클립 -> 부드러운 60fps.

엔진
  rife         ComfyUI 내장 RIFE(rife426.pth). 24fps x5 = 120fps 로 만든 뒤 ffmpeg 가 정확히 1/2(60) 또는 1/4(30)로 뽑는다.
  minterpolate ffmpeg 내장 모션 보간 (ComfyUI 없이도 동작하지만 움직임이 큰 곳에서 잔상이 생길 수 있음)
  none         보간 안 함

설정: project.json export.interp = {"enabled": true, "engine": "rife", "model": "rife426.pth", "clip_fps": 60}
      최종 출력 fps 는 meta.fps (30 또는 60) — 프리셋 export_smooth_30fps / export_smooth_60fps 로 바꾼다.
원본 24fps 클립은 sXX.raw.mp4 로 보관한다(이미 보간된 클립은 건너뜀).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path
from typing import Callable

from studio.core import project as proj
from studio.core.paths import ROOT, TOOLS, KitPaths
from studio.pipeline import ffmpeg as ff
from studio.pipeline.image import COMFY, http_json

DEFAULTS = {"enabled": False, "engine": "rife", "model": "rife426.pth", "clip_fps": 60}
MAX_CREATEVIDEO_FPS = 120


class InterpError(RuntimeError):
    pass


def settings(project: dict) -> dict:
    s = dict(DEFAULTS)
    s.update((project.get("export") or {}).get("interp") or {})
    return s


def parse_fps(r: str) -> float:
    try:
        return float(Fraction(r))
    except (ValueError, ZeroDivisionError):
        return 0.0


def pick_multiplier(src_fps: float, target_fps: float) -> int:
    """target 의 정수배(120fps 이하)가 되는 가장 작은 배수. 24->60 은 x5(120fps) 후 1/2."""
    for m in range(2, 17):
        f = src_fps * m
        if f > MAX_CREATEVIDEO_FPS + 1e-6:
            break
        q = f / target_fps
        if f >= target_fps - 1e-6 and abs(q - round(q)) < 1e-6:
            return m
    return max(2, int(-(-target_fps // src_fps)))


def _encode_fps(src: Path, dst: Path, fps: int, log) -> None:
    vf = f"fps={fps}"
    args = ["-y", "-i", ff_rel(src), "-vf", vf, "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "14",
            "-pix_fmt", "yuv420p", ff_rel(dst)]
    ff.run_ffmpeg(args, ROOT)


def ff_rel(p: Path) -> str:
    try:
        return KitPaths.rel(p)
    except Exception:
        return str(p)


def rife_available(model: str) -> str | None:
    """None 이면 사용 가능, 아니면 이유 문자열."""
    try:
        http_json("/system_stats", timeout=5)
    except Exception as e:
        return f"ComfyUI({COMFY})에 연결할 수 없습니다: {e}"
    try:
        info = http_json("/object_info/FrameInterpolationModelLoader", timeout=10)
        spec = info["FrameInterpolationModelLoader"]["input"]["required"]["model_name"]
        opts = spec[0] if isinstance(spec[0], list) else (spec[1] or {}).get("options", [])   # 신형: ["COMBO", {"options": [...]}]
        if model not in opts:
            return f"RIFE 모델 {model} 이 ComfyUI/models/frame_interpolation 에 없습니다 (있는 것: {opts})"
    except KeyError:
        return "이 ComfyUI 에는 FrameInterpolate 노드가 없습니다 (ComfyUI 업데이트 필요)"
    except Exception as e:
        return f"노드 확인 실패: {e}"
    return None


def interpolate_file(src: Path, dst: Path, target_fps: int = 60, engine: str = "rife",
                     model: str = "rife426.pth", log=print, strict: bool = False) -> str:
    """src -> dst(target_fps). 실제 사용한 엔진 이름을 돌려준다 (rife 실패 시 minterpolate 로 폴백)."""
    vinfo = ff.probe_video(src)
    src_fps = parse_fps(vinfo["r_frame_rate"])
    tmp = dst.with_name(dst.stem + ".interp.mp4")
    if engine == "rife":
        why = rife_available(model)
        if why is None:
            mult = pick_multiplier(src_fps, target_fps)
            cmd = [sys.executable, str(TOOLS / "comfy_rife.py"), "--in", ff_rel(src), "--out", ff_rel(tmp),
                   "--model", model, "--multiplier", str(mult), "--src-fps", f"{src_fps:g}"]
            r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode == 0 and tmp.exists():
                try:
                    _encode_fps(tmp, dst, target_fps, log)
                finally:
                    tmp.unlink(missing_ok=True)
                return "rife"
            detail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-40:])
            if strict:
                raise InterpError("RIFE 실패 (strict: 대체 엔진을 쓰지 않음):\n" + detail)
            log("  [경고] RIFE 실패 -> ffmpeg minterpolate 로 대체:\n" + detail)
        else:
            if strict:
                raise InterpError(f"RIFE 사용 불가 (strict): {why}")
            log(f"  [경고] RIFE 사용 불가 -> ffmpeg minterpolate 로 대체: {why}")
    # ffmpeg 모션 보간 폴백
    vf = (f"minterpolate=fps={target_fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=fdiff")
    ff.run_ffmpeg(["-y", "-i", ff_rel(src), "-vf", vf, "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "14",
                   "-pix_fmt", "yuv420p", ff_rel(dst)], ROOT)
    return "minterpolate"


def run(kit: str, scene_ids: list[str] | None = None, target_fps: int | None = None, engine: str | None = None,
        force: bool = False, include_inputs: bool = False, log=print, strict: bool = False) -> dict:
    """프로젝트의 I2V 클립(output/<kit>/i2v/*.mp4)을 보간한다. input/ 의 실제 촬영 영상은 건드리지 않는다
    (include_inputs=True 일 때만 보간해 sXX.interp 로 만든다 — 지금은 지원하지 않고 건너뛴다)."""
    kp = KitPaths(kit)
    p = proj.load(kit)
    st = settings(p)
    engine = engine or st["engine"]
    target_fps = int(target_fps or st["clip_fps"])
    done, skipped, engines = [], [], {}
    t0 = time.time()
    for c in p["clips"]:
        if c["kind"] != "video" or (scene_ids and c["scene_id"] not in scene_ids):
            continue
        src = ROOT / c["src"]
        if not src.exists() or kp.i2v.resolve() not in src.resolve().parents:
            skipped.append((c["scene_id"], "I2V 결과가 아님"))
            continue
        cur = parse_fps(ff.probe_video(src)["r_frame_rate"])
        raw = src.with_name(src.stem + ".raw.mp4")
        tag = src.with_name(src.stem + ".interp.json")      # 어떤 엔진으로 보간했는지 기록
        done_engine = None
        if tag.exists():
            try:
                done_engine = json.loads(tag.read_text(encoding="utf-8")).get("engine")
            except (ValueError, OSError):
                pass
        if cur >= target_fps - 0.5 and not force and (done_engine == engine or (not raw.exists())):
            skipped.append((c["scene_id"], f"이미 {cur:g}fps ({done_engine or '엔진 미상'})"))
            continue
        if cur < target_fps - 0.5:
            shutil.copy2(src, raw)           # 새로(재)생성된 원본 -> raw 로 보관(덮어쓰기)
        elif not raw.exists():
            skipped.append((c["scene_id"], "원본(raw)이 없어 --force 로 다시 보간할 수 없음"))
            continue
        log(f"  [interp] {c['scene_id']}: {cur:g}fps -> {target_fps}fps ({engine})")
        out = src.with_name(src.stem + ".new.mp4")
        used = interpolate_file(raw, out, target_fps, engine, st["model"], log, strict)
        out.replace(src)
        tag.write_text(json.dumps({"engine": used, "fps": target_fps, "at": time.strftime("%Y-%m-%d %H:%M:%S")}), encoding="utf-8")
        engines[c["scene_id"]] = used
        done.append(c["scene_id"])
    proj.record_report(kit, "interp", time.time() - t0, done=done, engines=engines, target_fps=target_fps)
    return {"done": done, "skipped": skipped, "engines": engines, "seconds": time.time() - t0}
