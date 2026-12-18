"""Stage 2 — text_material: emissive / matte material for 3D number labels."""
BLOCK = {
    "id": "s2.text_material",
    "stage": 2,
    "version": "1.0.0",
    "summary": "3D 텍스트 라벨 재질(다크 배경에서 숫자 가독 — 무광 + 약한 발광)",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#FFFFFF"},
            "roughness": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.35},
            "emission_color": {"type": ["string", "null"], "pattern": "^#?[0-9a-fA-F]{3,8}$"},
            "emission_strength": {"type": "number", "minimum": 0.0, "maximum": 50.0, "default": 1.2},
            "metallic": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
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
    api.remove_owned(block="s2.text_material", macro_id=macro_id)
    mat = api.build_principled_material(
        "MAT_" + macro_id,
        base_color=params["color"],
        metallic=float(params["metallic"]),
        roughness=float(params["roughness"]),
        emission_color=params.get("emission_color") or params["color"],
        emission_strength=float(params["emission_strength"]),
        block="s2.text_material", macro_id=macro_id,
    )
    api.assign_material(objects, mat)
    api.update()
    return {"objects": [o.name for o in objects], "materials": [mat.name],
            "color": params["color"], "emission_strength": float(params["emission_strength"])}
