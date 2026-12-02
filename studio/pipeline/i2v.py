"""이미지 -> 영상 (I2V). tools/comfy_i2v.py 를 subprocess로 호출만 한다 (스펙 §5-3).

이 스크립트는 comfy_i2v.py 를 수정·복사하지 않는다. 래퍼가 하는 일은 셋뿐이다:
  1) project.json 에서 씬의 프롬프트·이미지 읽기  2) 명령 조립·실행  3) 결과 검증 후 clip 갱신
"""
from __future__ import annotations

import subprocess
import sys
import time

from studio.core import project as proj
from studio.core import timeline
from studio.core.paths import ROOT, TOOLS, KitPaths
from studio.pipeline import ffmpeg as ff
from studio.pipeline.image import COMFY, free_models, http_json

SCRIPT = TOOLS / "comfy_i2v.py"
WORKFLOW = TOOLS / "ltxv_i2v_api.json"


class I2VError(RuntimeError):
    pass


def generate(kit: str, scene_id: str, width: int = 704, height: int = 1248, length: int | None = None,
             strength: float = 1.0, log=print, image: str | None = None) -> str:
    image_override = image
    t0 = time.time()
    for f in (SCRIPT, WORKFLOW):
        if not f.exists():
            raise I2VError(f"{f} 가 없습니다. COMFYUI_LOCAL_GUIDE.md §6·§7 대로 먼저 만드세요.")
    kp = KitPaths(kit)
    project = proj.load(kit)
    scene = next((s for s in project["scenes"] if s["id"] == scene_id), None)
    if not scene:
        raise I2VError(f"없는 씬: {scene_id}")
    image = scene.get("image")
    if not image:
        clip = next((c for c in project["clips"] if c["scene_id"] == scene_id and c["kind"] == "still"), None)
        image = clip["src"] if clip else None
    if image_override:      # 컷 연속성(chain): 앞 컷의 마지막 프레임을 입력으로. scene["image"](FLUX 원본)는 건드리지 않는다
        image = image_override
    if not image or not (ROOT / image).exists():
        # 이미 I2V 로 바뀐 씬(클립이 video)은 정지 이미지가 클립에 없다 -> 씬 이미지(FLUX 결과)를 마지막 수단으로 쓴다
        alt = kp.scene_image(scene_id)
        image = KitPaths.rel(alt) if alt.exists() else image
    if not image or not (ROOT / image).exists():
        raise I2VError(f"{scene_id}: 입력 이미지가 없습니다. 먼저 `image --kit {kit} --scene {scene_id}` 를 실행하세요.")
    try:
        http_json("/system_stats", timeout=5)
    except Exception as e:
        raise I2VError(f"ComfyUI({COMFY})에 연결할 수 없습니다: {e}") from e

    if length is None:
        # 씬 길이에 맞춰 8n+1 프레임(24fps)을 계산한다. 모자라서 마지막 프레임을 얼리는 일을 없앤다 (상한 8.04s).
        cl = next((c for c in project["clips"] if c["scene_id"] == scene_id), None)
        want = timeline.clip_duration(cl) if cl else 5.0
        length = min(193, 8 * -(-int(want * 24 + 0.999) // 8) + 1)
    out = kp.scene_clip(scene_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, KitPaths.rel(SCRIPT), "--image", image, "--workflow", KitPaths.rel(WORKFLOW),
           "--prompt", scene["prompt_i2v"], "--width", str(width), "--height", str(height),
           "--length", str(length), "--strength", str(strength), "--out", KitPaths.rel(out)]
    free_models()
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    free_models()
    if r.returncode != 0:
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-20:])
        raise I2VError(f"comfy_i2v.py 실패 (코드 {r.returncode}):\n{tail}")
    if not out.exists():
        raise I2VError(f"결과 파일이 없습니다: {out}")
    length_s = ff.probe_duration(out)
    if length_s < 1.0:
        raise I2VError(f"결과가 너무 짧습니다: {length_s:.2f}s")

    project = proj.load(kit)
    clip = next((c for c in project["clips"] if c["scene_id"] == scene_id), None)
    if clip:
        if clip["kind"] == "still" and not scene.get("image"):
            # 원본 정지 이미지를 기억해 둔다: 클립이 video 로 바뀐 뒤에도 같은 사진으로 다시 생성할 수 있게
            for sc in project["scenes"]:
                if sc["id"] == scene_id:
                    sc["image"] = clip["src"]
        want = timeline.clip_duration(clip)
        clip.update({"kind": "video", "src": KitPaths.rel(out), "in": 0.0, "speed": 1.0})
        clip["out"] = round(min(want, length_s), 4)
        clip["freeze_tail"] = round(min(timeline.MAX_FREEZE, max(0.0, want - clip["out"])), 4)
    project["meta"]["duration"] = round(timeline.total_duration(project), 4)
    proj.save(kit, project)
    proj.record_report(kit, f"clip_{scene_id}", time.time() - t0, length=round(length_s, 2))
    return KitPaths.rel(out)
