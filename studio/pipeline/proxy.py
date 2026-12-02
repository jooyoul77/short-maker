"""미리보기 프록시와 썸네일 (스펙 §5-6). 내보내기는 프록시를 절대 쓰지 않는다."""
from __future__ import annotations

import hashlib
import json
import time

from studio.core import project as proj
from studio.core.paths import ROOT, KitPaths
from studio.pipeline import ffmpeg as ff
from studio.pipeline.render import load_cache, save_cache


def run(kit: str, log=print) -> dict:
    t0 = time.time()
    ff.ensure_tools()
    kp = KitPaths(kit)
    kp.proxy.mkdir(parents=True, exist_ok=True)
    project = proj.load(kit)
    cache = load_cache()
    pc = cache.setdefault(kit, {}).setdefault("proxy", {})
    made = reused = skipped = 0
    used: set[str] = set()
    for clip in project["clips"]:
        name = clip["scene_id"] if clip["scene_id"] not in used else clip["id"]
        used.add(name)
        src = ROOT / clip["src"]
        if not src.exists():
            log(f"  [proxy] 건너뜀 {name}: 소스 없음 ({clip['src']})")
            skipped += 1
            continue
        out = kp.proxy / f"{name}.mp4"
        jpg = kp.proxy / f"{name}.jpg"
        key = hashlib.sha1(json.dumps([clip["src"], src.stat().st_mtime_ns, clip["kind"], clip["in"], clip["out"],
                                       clip.get("speed", 1.0), clip.get("freeze_tail", 0.0)]).encode()).hexdigest()
        if pc.get(name) == key and out.exists() and jpg.exists():
            reused += 1
            continue
        ff.run_ffmpeg(ff.proxy_args(clip, KitPaths.rel(out)), cwd=ROOT)
        ff.run_ffmpeg(["-i", KitPaths.rel(out), "-frames:v", "1", "-q:v", "4", KitPaths.rel(jpg)], cwd=ROOT)
        pc[name] = key
        made += 1
        log(f"  [proxy] {name}.mp4 / {name}.jpg")
    save_cache(cache)
    secs = time.time() - t0
    proj.record_report(kit, "proxy", secs, made=made, reused=reused, skipped=skipped)
    return {"made": made, "reused": reused, "skipped": skipped, "seconds": secs}
