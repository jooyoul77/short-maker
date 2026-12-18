"""Stage 2 — glass_acrylic: transmissive glass / acrylic material."""
BLOCK = {
    "id": "s2.glass_acrylic",
    "stage": 2,
    "version": "1.0.0",
    "summary": "유리/아크릴: Transmission + IOR 1.45, 낮은 조도(EEVEE raytracing 필요)",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "roughness": {"type": "number", "minimum": 0.0, "maximum": 0.5, "default": 0.05},
            "ior": {"type": "number", "minimum": 1.3, "maximum": 1.6, "default": 1.45},
            "base_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#EAF2FF"},
            "thickness_hint": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.1},
        },
        "required": ["target"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 20,
}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    objects = api.resolve_objects(params["target"])
    api.remove_owned(block="s2.glass_acrylic", macro_id=macro_id)
    mat = api.build_principled_material(
        "MAT_" + macro_id,
        base_color=params["base_color"],
        metallic=0.0,
        roughness=float(params["roughness"]),
        transmission=1.0,
        ior=float(params["ior"]),
        coat_weight=0.15,
        block="s2.glass_acrylic", macro_id=macro_id,
    )
    api.assign_material(objects, mat)
    api.update()
    return {"objects": [o.name for o in objects], "materials": [mat.name], "ior": float(params["ior"])}
