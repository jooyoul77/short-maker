"""Stage 2 — city_window_emissive: procedural window emission for distant / generic
OSM buildings (UV grid in meters + per-building hash), optionally in parallel with
acg_Facade* PBR colour + emission maps. Strength 1.5~4, lit ratio 25~35 %.
"""
BLOCK = {
    "id": "s2.city_window_emissive",
    "stage": 2,
    "version": "1.0.0",
    "summary": "원거리·일반 빌딩용 절차적 창문 발광 재질(UV 격자, 점등 비율 25~35%, Strength 1.5~4)을 대상에 할당. acg_Facade* 발광 맵과 병행 가능",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "lit_ratio": {"type": "number", "minimum": 0.0, "maximum": 0.35, "default": 0.28},
            "emission_strength": {"type": "number", "minimum": 0.0, "maximum": 4.0, "default": 2.5},
            "window_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#FFD9A0"},
            "frame_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#0A1018"},
            "roof_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#0B0E13"},
            "window_width_m": {"type": "number", "minimum": 0.4, "maximum": 6.0, "default": 1.6},
            "floor_height_m": {"type": "number", "minimum": 1.5, "maximum": 8.0, "default": 3.3},
            "margin_x": {"type": "number", "minimum": 0.0, "maximum": 0.45, "default": 0.14},
            "margin_y": {"type": "number", "minimum": 0.0, "maximum": 0.45, "default": 0.22},
            "seed_uv_map": {"type": "string", "minLength": 1, "maxLength": 64, "default": "lm_bid"},
            "facade_asset_id": {"type": ["string", "null"], "maxLength": 80},
            "facade_fallback": {"type": "boolean", "default": True},
            "facade_uv_scale": {"type": "number", "minimum": 0.005, "maximum": 1.0, "default": 0.08},
            "facade_emission_strength": {"type": "number", "minimum": 0.0, "maximum": 10.0, "default": 2.0},
            "facade_normal_strength": {"type": "number", "minimum": 0.0, "maximum": 2.0, "default": 0.6},
            "facade_color_tint": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#6E7C90"},
            "facade_brightness": {"type": "number", "minimum": 0.1, "maximum": 4.0, "default": 1.0},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 4102},
        },
        "required": ["target"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 45,
}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    objects = api.resolve_objects(params["target"])
    api.remove_owned(block="s2.city_window_emissive", macro_id=macro_id)
    res = api.build_city_window_material("MAT_city_windows_" + macro_id, params,
                                         block="s2.city_window_emissive", macro_id=macro_id)
    mat = res["mat"]
    assigned = api.assign_material(objects, mat)
    api.update()
    return {"objects": [o.name for o in objects], "material": mat.name,
            "assigned_count": int(assigned), "maps_used": res.get("maps_used"),
            "facade_asset_id": res.get("facade_asset_id"),
            "lit_ratio": res.get("lit_ratio"), "emission_strength": res.get("emission_strength"),
            "window_color": params["window_color"], "seed": int(params["seed"])}
