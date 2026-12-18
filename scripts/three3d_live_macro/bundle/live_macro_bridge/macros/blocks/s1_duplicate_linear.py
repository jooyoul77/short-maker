"""Stage 1 — duplicate_linear: linked duplicates along an offset (coin stacks)."""
import math

import bpy
from mathutils import Vector

BLOCK = {
    "id": "s1.duplicate_linear",
    "stage": 1,
    "version": "1.0.0",
    "summary": "같은 소품을 축 방향으로 count개 링크 복제(동전 더미 등). 각 복제에 소유 태그",
    "params_schema": {
        "type": "object",
        "properties": {
            "source": {"type": "string", "minLength": 1, "maxLength": 200},
            "count": {"type": "integer", "minimum": 1, "maximum": 64},
            "offset": {"type": "array", "items": {"type": "number", "minimum": -100, "maximum": 100},
                       "minItems": 3, "maxItems": 3, "default": [0, 0, 0.05]},
            "rot_step_deg": {"type": "array", "items": {"type": "number", "minimum": -360, "maximum": 360},
                             "minItems": 3, "maxItems": 3, "default": [0, 0, 0]},
            "scale_step": {"type": "number", "minimum": 0.5, "maximum": 2.0, "default": 1.0},
            "prefix": {"type": "string", "pattern": "^[a-z0-9_]{1,30}$", "default": "dup"},
            "collection": {"type": ["string", "null"], "maxLength": 64},
        },
        "required": ["source"],
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 20,
}


def apply(api, params, ctx):
    src = api.find(params["source"])
    count = int(params["count"])
    prefix = params["prefix"]
    offset = Vector(params.get("offset", [0, 0, 0.05]))
    rot_step = params.get("rot_step_deg", [0, 0, 0])
    scale_step = float(params.get("scale_step", 1.0))

    api.remove_owned(block="s1.duplicate_linear", macro_id=None, macro_prefix=prefix + "_")

    api.update()
    col = api.ensure_collection(params.get("collection") or (src.users_collection[0].name if src.users_collection else "LM_Stage1"))
    base_loc = src.matrix_world.translation.copy()
    base_rot = src.rotation_euler.copy()
    base_scale = src.scale.copy()

    made = []
    for i in range(1, count + 1):
        dup = src.copy()
        dup.data = src.data  # linked duplicate (shared mesh)
        dup.name = "%s_%02d" % (prefix, i)
        dup.parent = None
        dup.matrix_parent_inverse.identity()
        api.link_object(dup, col)
        dup.location = base_loc + offset * i
        dup.rotation_euler = (base_rot[0] + math.radians(rot_step[0] * i),
                              base_rot[1] + math.radians(rot_step[1] * i),
                              base_rot[2] + math.radians(rot_step[2] * i))
        s = scale_step ** i
        dup.scale = (base_scale[0] * s, base_scale[1] * s, base_scale[2] * s)
        api.tag(dup, kind="object", macro_id=dup.name, block="s1.duplicate_linear")
        made.append(dup.name)
    api.update()
    return {"source": src.name, "objects": made, "count": len(made), "macro_ids": made}
