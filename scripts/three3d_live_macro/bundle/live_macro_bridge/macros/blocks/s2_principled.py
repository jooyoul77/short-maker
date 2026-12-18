"""Stage 2 — principled: direct Principled BSDF material parameters."""
BLOCK = {
    "id": "s2.principled",
    "stage": 2,
    "version": "1.0.0",
    "summary": "Principled BSDF 파라미터 직접 지정(금속도·조도·투과·IOR·Emission·Coat) 후 대상에 할당",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "base_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#CCCCCC"},
            "metallic": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
            "roughness": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.4},
            "transmission": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
            "ior": {"type": "number", "minimum": 1.0, "maximum": 3.0, "default": 1.45},
            "emission_color": {"type": ["string", "null"], "pattern": "^#?[0-9a-fA-F]{3,8}$"},
            "emission_strength": {"type": "number", "minimum": 0.0, "maximum": 100.0, "default": 0.0},
            "coat_weight": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
            "alpha": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 1.0},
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
    api.remove_owned(block="s2.principled", macro_id=macro_id)
    mat = api.build_principled_material(
        "MAT_" + macro_id,
        base_color=params["base_color"],
        metallic=float(params["metallic"]),
        roughness=float(params["roughness"]),
        transmission=float(params["transmission"]),
        ior=float(params["ior"]),
        emission_color=params.get("emission_color"),
        emission_strength=float(params["emission_strength"]),
        coat_weight=float(params["coat_weight"]),
        alpha=float(params.get("alpha", 1.0)),
        block="s2.principled", macro_id=macro_id,
    )
    api.assign_material(objects, mat)
    api.update()
    return {"objects": [o.name for o in objects], "materials": [mat.name],
            "base_color": params["base_color"], "metallic": float(params["metallic"]),
            "roughness": float(params["roughness"])}
