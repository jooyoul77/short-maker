"""Stage 2 — assign: assign or clear a material on objects."""
import bpy

BLOCK = {
    "id": "s2.assign",
    "stage": 2,
    "version": "1.0.0",
    "summary": "이미 존재하는 재질을 여러 오브젝트에 할당/제거",
    "params_schema": {
        "type": "object",
        "properties": {
            "objects": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "material": {"type": ["string", "null"], "maxLength": 100},
            "mode": {"type": "string", "enum": ["assign", "clear"], "default": "assign"},
        },
        "required": ["objects"],
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 15,
}


def apply(api, params, ctx):
    objects = api.resolve_objects(params["objects"])
    if params.get("mode", "assign") == "clear":
        n = api.assign_material(objects, None, mode="clear")
        return {"objects": [o.name for o in objects], "cleared": n}
    name = params.get("material")
    if not name:
        raise api.error("E_PARAMS", "material is required for assign mode", path="material")
    mat = bpy.data.materials.get(name)
    if mat is None:
        raise api.error("E_TARGET", "material not found: %s" % name, path="material")
    n = api.assign_material(objects, mat, mode="assign")
    return {"objects": [o.name for o in objects], "material": mat.name, "assigned": n}
