"""Stage 1 — primitive: box/cylinder/cone/sphere/plane/circle with optional bevel."""
import math

import bmesh
import bpy
from mathutils import Vector

BLOCK = {
    "id": "s1.primitive",
    "stage": 1,
    "version": "1.0.0",
    "summary": "프리미티브 생성(box/cylinder/cone/sphere/plane/circle) + 치수·베벨 모디파이어(같은 macro_id면 교체)",
    "params_schema": {
        "type": "object",
        "properties": {
            "shape": {"type": "string", "enum": ["box", "cube", "cylinder", "cone", "uv_sphere", "ico_sphere", "plane", "circle"]},
            "dimensions": {"type": "array", "items": {"type": "number", "minimum": 0.0001, "maximum": 1000},
                           "minItems": 3, "maxItems": 3},
            "radius": {"type": "number", "minimum": 0.0001, "maximum": 500},
            "depth": {"type": "number", "minimum": 0.0001, "maximum": 500},
            "height": {"type": "number", "minimum": 0.0001, "maximum": 500},
            "segments": {"type": "integer", "minimum": 3, "maximum": 256, "default": 48},
            "bevel": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
            "bevel_segments": {"type": "integer", "minimum": 1, "maximum": 8, "default": 2},
            "location": {"type": "array", "items": {"type": "number", "minimum": -1000, "maximum": 1000},
                         "minItems": 3, "maxItems": 3, "default": [0, 0, 0]},
            "rotation_deg": {"type": "array", "items": {"type": "number", "minimum": -3600, "maximum": 3600},
                             "minItems": 3, "maxItems": 3, "default": [0, 0, 0]},
            "scale": {"type": ["number", "array"]},
            "collection": {"type": "string", "default": "LM_Stage1", "maxLength": 64},
            "smooth": {"type": "boolean", "default": True},
        },
        "required": ["shape"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 20,
}


def _fit_dims(bm, dims):
    if len(bm.verts) == 0:
        return
    mn = [min(v.co[i] for v in bm.verts) for i in range(3)]
    mx = [max(v.co[i] for v in bm.verts) for i in range(3)]
    ext = [mx[i] - mn[i] for i in range(3)]
    cen = [(mx[i] + mn[i]) / 2.0 for i in range(3)]
    for v in bm.verts:
        for i in range(3):
            if ext[i] > 1e-12:
                v.co[i] = (v.co[i] - cen[i]) * (dims[i] / ext[i])
            else:
                v.co[i] = v.co[i] - cen[i]


def _build_mesh(api, name, shape, params):
    seg = int(params.get("segments", 48))
    dims = params.get("dimensions")
    r = params.get("radius")
    d = params.get("depth", params.get("height"))
    bm = bmesh.new()
    round_shape = False
    if shape in ("box", "cube"):
        if not dims:
            bm.free()
            raise api.error("E_PARAMS", "dimensions is required for box", path="dimensions")
        bmesh.ops.create_cube(bm, size=1.0)
        _fit_dims(bm, dims)
    elif shape == "cylinder":
        if r is None or d is None:
            bm.free()
            raise api.error("E_PARAMS", "radius and depth are required for cylinder", path="radius")
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg,
                              radius1=float(r), radius2=float(r), depth=float(d))
        round_shape = True
    elif shape == "cone":
        if r is None or d is None:
            bm.free()
            raise api.error("E_PARAMS", "radius and depth are required for cone", path="radius")
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg,
                              radius1=float(r), radius2=0.0, depth=float(d))
        round_shape = True
    elif shape == "uv_sphere":
        rr = float(r if r is not None else 0.5)
        bmesh.ops.create_uvsphere(bm, u_segments=max(6, seg), v_segments=max(4, seg // 2), radius=rr)
        if dims:
            _fit_dims(bm, dims)
        round_shape = True
    elif shape == "ico_sphere":
        rr = float(r if r is not None else 0.5)
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=rr)
        if dims:
            _fit_dims(bm, dims)
        round_shape = True
    elif shape == "plane":
        dx, dy = (dims[0], dims[1]) if dims else (2.0, 2.0)
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
        _fit_dims(bm, [dx, dy, 0.0])
    elif shape == "circle":
        rr = float(r if r is not None else 0.5)
        bmesh.ops.create_circle(bm, cap_ends=True, cap_tris=False, segments=seg, radius=rr)
    else:
        bm.free()
        raise api.error("E_PARAMS", "unsupported shape %r" % (shape,), path="shape")
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm.to_mesh(mesh)
    bm.free()
    if round_shape and params.get("smooth", True):
        for p in mesh.polygons:
            p.use_smooth = abs(p.normal.z) < 0.99
    mesh.update()
    return mesh


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.primitive", macro_id=macro_id)
    shape = params["shape"]
    mesh = _build_mesh(api, macro_id, shape, params)
    obj = bpy.data.objects.new(macro_id, mesh)
    col = api.ensure_collection(params.get("collection", "LM_Stage1"))
    api.link_object(obj, col)
    api.place(obj, location=params.get("location", [0, 0, 0]),
              rotation_deg=params.get("rotation_deg", [0, 0, 0]),
              scale=params.get("scale"))
    bevel = float(params.get("bevel", 0.0))
    if bevel > 0.0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = int(params.get("bevel_segments", 2))
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(30.0)
    api.tag_new_object(obj, macro_id=macro_id)
    api.update()
    return {"objects": [obj.name], "shape": shape, "bbox_m": api.bbox(obj),
            "vertices": len(mesh.vertices), "bevel": bevel}
