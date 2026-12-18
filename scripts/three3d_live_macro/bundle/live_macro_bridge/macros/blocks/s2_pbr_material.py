"""Stage 2 — pbr_material: CC0 PBR texture set from catalog.json wired to Principled BSDF."""
BLOCK = {
    "id": "s2.pbr_material",
    "stage": 2,
    "version": "1.0.0",
    "summary": "catalog.json의 CC0 PBR 재질(ambientCG 2K / Poly Haven 2K)을 Principled BSDF에 배선하고 대상 오브젝트에 할당",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "material_id": {"type": "string", "minLength": 3, "maxLength": 80},
            "uv_scale": {"type": "number", "minimum": 0.01, "maximum": 100.0, "default": 1.0},
            "projection": {"type": "string", "enum": ["box", "uv"], "default": "box"},
            "ao_strength": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.5},
            "default_metallic": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
            "default_roughness": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.5},
            "fallback": {"type": "string", "enum": ["none", "procedural_gold", "procedural_clay", "procedural_silver"],
                         "default": "none"},
        },
        "required": ["target", "material_id"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 45,
}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    objects = api.resolve_objects(params["target"])
    api.remove_owned(block="s2.pbr_material", macro_id=macro_id)

    fallback = params.get("fallback", "none")
    used_asset = None
    fallback_used = False
    try:
        asset = api.resolve_asset(params["material_id"], kinds=("material",))
        name = "MAT_" + asset["asset_id"]
        res = api.build_pbr_material(
            asset, name,
            uv_scale=float(params["uv_scale"]),
            projection=params["projection"],
            ao_strength=float(params["ao_strength"]),
            default_metallic=float(params["default_metallic"]),
            default_roughness=float(params["default_roughness"]),
            block="s2.pbr_material", macro_id=macro_id,
        )
        api.note_asset_used(asset["asset_id"])
        used_asset = asset["asset_id"]
    except Exception as e:  # noqa: BLE001
        code = getattr(e, "code", None)
        if code in ("E_ASSET", "E_LICENSE") and fallback != "none":
            api.warn("%s: %s -> fallback %s" % (code, getattr(e, "message", str(e)), fallback))
            res = api.build_procedural_material(fallback, "MAT_" + macro_id + "_fallback",
                                                block="s2.pbr_material", macro_id=macro_id)
            fallback_used = True
        else:
            raise
    mat = res["mat"]
    api.assign_material(objects, mat)
    api.update()
    return {
        "objects": [o.name for o in objects],
        "materials": [mat.name],
        "asset_id": used_asset,
        "maps_used": res.get("maps_used"),
        "opacity_used": bool(res.get("maps_used") and "opacity" in res["maps_used"]),
        "projection": res.get("projection"),
        "fallback_used": fallback_used,
        "material_id_requested": params["material_id"],
    }
