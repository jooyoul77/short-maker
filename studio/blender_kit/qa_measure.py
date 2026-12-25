"""1단 QA 수치 측정 — Blender(bpy) 안에서 실행(1초 컷). 결과는 JSON 으로 쓴다.

실행: blender -b 파일.blend --python studio/blender_kit/qa_measure.py -- out.json
또는 씬 스크립트 안에서 `from studio.blender_kit.qa_measure import measure; m = measure()`.

피사체 지정: 오브젝트 커스텀 속성 `qa_role` = "furniture"|"character" (없으면 Ground/Rug/Wall/Floor/Camera/Light 제외 메시 전부).
지지면: 이름에 ground/floor/rug/carpet 가 들어간 메시 또는 `qa_role`="support".
"""
from __future__ import annotations
import json, sys

SUPPORT_KEYS = ("ground", "floor", "rug", "carpet")
SKIP_KEYS = SUPPORT_KEYS + ("wall", "ceiling", "sky", "backdrop")
LEG_KEYS = ("leg", "thigh", "shin", "calf", "foot", "knee", "ankle", "toe", "upleg")


def _role(o) -> str:
    r = o.get("qa_role")
    if r:
        return str(r)
    n = o.name.lower()
    if any(k in n for k in SUPPORT_KEYS):
        return "support"
    if any(k in n for k in SKIP_KEYS):
        return "skip"
    return "furniture"


def _bbox(o):
    from mathutils import Vector
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
    return (min(xs), max(xs)), (min(ys), max(ys)), (min(zs), max(zs))


def measure(scene=None, tol_mm: float = 10.0, eps: float = 0.05) -> dict:
    import bpy
    from mathutils import Vector
    scene = scene or bpy.context.scene
    unit = scene.unit_settings.scale_length or 1.0
    meshes = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
    supports = [o for o in meshes if _role(o) == "support"]
    subjects = [o for o in meshes if _role(o) in ("furniture", "character")]
    m: dict = {"subjects": [o.name for o in subjects], "supports": [o.name for o in supports]}

    # 공중 부양: 피사체 min_z 와 그 XY 아래 가장 높은 지지면 top 의 간격
    lev = []
    for o in subjects:
        (x0, x1), (y0, y1), (z0, _z1) = _bbox(o)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        tops = []
        for s in supports:
            (sx0, sx1), (sy0, sy1), (_a, sz1) = _bbox(s)
            if sx0 <= cx <= sx1 and sy0 <= cy <= sy1 and sz1 <= z0 + tol_mm / 1000 / unit + 1.0:
                tops.append(sz1)
        if not tops:
            lev.append({"name": o.name, "gap_mm": None})   # 지지면 없음 → 판정 불가(별도 FAIL 사유)
            continue
        lev.append({"name": o.name, "gap_mm": round((z0 - max(tops)) * unit * 1000, 2)})
    m["levitation"] = lev
    gaps = [e["gap_mm"] for e in lev if e["gap_mm"] is not None]
    m["levitation_mm"] = max(gaps) if gaps else 0.0
    m["no_support"] = [e["name"] for e in lev if e["gap_mm"] is None]

    # 다리·본 누락
    rigs = []
    for a in (o for o in scene.objects if o.type == "ARMATURE"):
        bones = [b.name.lower() for b in a.data.bones]
        legs = [b for b in bones if any(k in b for k in LEG_KEYS)]
        skinned = [c for c in a.children if c.type == "MESH"]
        vg_ok = any(any(any(k in vg.name.lower() for k in LEG_KEYS) for vg in c.vertex_groups) for c in skinned) if skinned else False
        rigs.append({"armature": a.name, "bones": len(bones), "leg_bones": len(legs),
                     "meshes": [c.name for c in skinned], "leg_weights": vg_ok})
    m["rigs"] = rigs
    chars = [o for o in subjects if _role(o) == "character"]
    m["characters_without_rig"] = [o.name for o in subjects if _role(o) == "character"] if not rigs else []

    # 카메라 → 피사체 중심 raycast
    cam = scene.camera
    blocked = []
    if cam is None:
        m["camera"] = None
    else:
        dg = bpy.context.evaluated_depsgraph_get()
        origin = cam.matrix_world.translation
        for o in subjects:
            (x0, x1), (y0, y1), (z0, z1) = _bbox(o)
            target = Vector(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
            vec = target - origin
            dist = vec.length
            if dist < 1e-6:
                continue
            ok, loc, _n, _i, hit, _mw = scene.ray_cast(dg, origin, vec.normalized(), distance=dist)
            if ok and hit is not None and hit.name != o.name and (loc - origin).length < dist - eps:
                # 피사체 자식(부품) 이면 막힘이 아님
                p = hit
                while p is not None and p.name != o.name:
                    p = p.parent
                if p is None:
                    blocked.append({"subject": o.name, "blocker": hit.name, "at_m": round((loc - origin).length, 3)})
        m["camera"] = cam.name
    m["camera_blocked"] = blocked
    # no_substitution 근거: 켜진 애드온/확장 이름, PIL 후처리 선언(씬 커스텀 속성 pil_post)
    try:
        m["addons"] = sorted(bpy.context.preferences.addons.keys())
    except Exception:
        m["addons"] = []
    m["pil_post"] = bool(scene.get("pil_post", False))
    return m


if __name__ == "__main__":
    out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "qa_measure.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(measure(), f, ensure_ascii=False, indent=2)
