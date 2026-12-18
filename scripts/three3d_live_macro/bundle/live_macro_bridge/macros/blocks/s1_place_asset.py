"""Stage 1 — place_asset: append a catalog prop asset (.blend) into the scene."""
import bpy
from mathutils import Vector

BLOCK = {
    "id": "s1.place_asset",
    "stage": 1,
    "version": "1.0.0",
    "summary": "에셋 카탈로그의 소품(.blend)을 append해 지정 위치에 배치(같은 macro_id면 교체). 카탈로그에 prop이 없으면 E_ASSET",
    "params_schema": {
        "type": "object",
        "properties": {
            "asset_id": {"type": "string", "minLength": 3, "maxLength": 80},
            "collection": {"type": "string", "default": "LM_Stage1", "maxLength": 64},
            "location": {"type": "array", "items": {"type": "number", "minimum": -1000, "maximum": 1000},
                         "minItems": 3, "maxItems": 3, "default": [0, 0, 0]},
            "rotation_deg": {"type": "array", "items": {"type": "number", "minimum": -3600, "maximum": 3600},
                             "minItems": 3, "maxItems": 3, "default": [0, 0, 0]},
            "scale": {"type": ["number", "array"]},
            "snap_to_floor": {"type": "boolean", "default": True},
            "parent": {"type": ["string", "null"], "maxLength": 200},
            "hide_render": {"type": "boolean", "default": False},
        },
        "required": ["asset_id"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 30,
}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    asset = api.resolve_asset(params["asset_id"], kinds=("prop", "primitive"))
    path = asset["_abs"]
    if not str(path).lower().endswith(".blend"):
        raise api.error("E_ASSET", "place_asset supports .blend prop assets only: %s" % params["asset_id"])
    api.remove_owned(block="s1.place_asset", macro_id=macro_id)

    with bpy.data.libraries.load(path, link=False) as (data_from, data_to):
        data_to.objects = list(data_from.objects)
    objs = [o for o in data_to.objects if o is not None]
    if not objs:
        raise api.error("E_ASSET", "asset %s contains no objects" % params["asset_id"])

    col = api.ensure_collection(params.get("collection", "LM_Stage1"))
    for o in objs:
        try:
            if o.name not in col.objects:
                col.objects.link(o)
        except Exception:
            try:
                col.objects.link(o)
            except Exception:
                pass
    roots = [o for o in objs if o.parent is None]
    loc = Vector([float(v) for v in params.get("location", [0, 0, 0])])
    for r in roots:
        r.location = r.location + loc
        if params.get("rotation_deg") is not None:
            import math
            r.rotation_euler = tuple(math.radians(float(v)) for v in params["rotation_deg"])
        if params.get("scale") is not None:
            sc = params["scale"]
            r.scale = (float(sc),) * 3 if isinstance(sc, (int, float)) else tuple(float(v) for v in sc)
    api.update()
    if params.get("snap_to_floor", True) and roots:
        zmin = min(api.world_bbox(o)["min"][2] for o in roots)
        if abs(zmin) > 1e-9:
            for r in roots:
                r.location.z -= zmin
            api.update()
    parent_name = params.get("parent")
    if parent_name:
        parent_obj = api.find(parent_name)
        for r in roots:
            mw = r.matrix_world.copy()
            r.parent = parent_obj
            r.matrix_parent_inverse = parent_obj.matrix_world.inverted()
            r.matrix_world = mw
        api.update()
    for o in objs:
        api.tag_new_object(o, macro_id=macro_id)
        if params.get("hide_render"):
            o.hide_render = True
    box = api.world_bbox(roots[0]) if len(roots) == 1 else None
    return {"objects": [o.name for o in objs], "asset_id": asset["asset_id"], "bbox_m": box}
