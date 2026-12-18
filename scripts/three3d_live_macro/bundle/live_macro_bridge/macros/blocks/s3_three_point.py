"""Stage 3 — three_point: studio key / fill / rim light preset (3 light objects)."""
BLOCK = {
    "id": "s3.three_point",
    "stage": 3,
    "version": "1.0.0",
    "summary": "3점 조명 프리셋(키 4500K·필 7500K 25%·림 8000K 130%) — tp_key/tp_fill/tp_rim 3개 라이트 생성",
    "params_schema": {
        "type": "object",
        "properties": {
            "preset": {"type": "string", "enum": ["studio_warm_cool"], "default": "studio_warm_cool"},
            "look_at": {"type": "array", "items": {"type": "number", "minimum": -100, "maximum": 100},
                        "minItems": 3, "maxItems": 3, "default": [0, 0, 0.9]},
            "key": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": ["AREA", "SPOT", "SUN", "POINT"], "default": "AREA"},
                    "location": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "look_at": {"type": ["array", "null"], "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "energy_w": {"type": "number", "minimum": 0.0, "maximum": 100000.0},
                    "color_temp_k": {"type": "number", "minimum": 1000.0, "maximum": 12000.0},
                    "size": {"type": "number", "minimum": 0.01, "maximum": 20.0},
                    "spot_size_deg": {"type": "number", "minimum": 1.0, "maximum": 179.0},
                    "spot_blend": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                },
                "additionalProperties": False,
            },
            "fill": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": ["AREA", "SPOT", "SUN", "POINT"]},
                    "location": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "look_at": {"type": ["array", "null"], "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "ratio": {"type": "number", "minimum": 0.01, "maximum": 5.0},
                    "energy_w": {"type": "number", "minimum": 0.0, "maximum": 100000.0},
                    "color_temp_k": {"type": "number", "minimum": 1000.0, "maximum": 12000.0},
                    "size": {"type": "number", "minimum": 0.01, "maximum": 20.0},
                },
                "additionalProperties": False,
            },
            "rim": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": ["AREA", "SPOT", "SUN", "POINT"]},
                    "location": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "look_at": {"type": ["array", "null"], "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                    "ratio": {"type": "number", "minimum": 0.01, "maximum": 5.0},
                    "energy_w": {"type": "number", "minimum": 0.0, "maximum": 100000.0},
                    "color_temp_k": {"type": "number", "minimum": 1000.0, "maximum": 12000.0},
                    "size": {"type": "number", "minimum": 0.01, "maximum": 20.0},
                },
                "additionalProperties": False,
            },
            "use_shadow": {"type": "boolean", "default": True},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 30,
}

DEFAULTS = {
    "key": {"type": "AREA", "location": [-2.2, -3.0, 3.2], "energy_w": 500.0, "color_temp_k": 4500.0, "size": 1.6},
    "fill": {"type": "AREA", "location": [2.6, -2.4, 2.2], "ratio": 0.25, "color_temp_k": 7500.0, "size": 2.0},
    "rim": {"type": "AREA", "location": [2.4, 2.6, 2.4], "ratio": 1.3, "color_temp_k": 8000.0, "size": 1.2},
}


def apply(api, params, ctx):
    center = params.get("look_at", [0, 0, 0.9])
    use_shadow = bool(params.get("use_shadow", True))
    key_cfg = dict(DEFAULTS["key"])
    key_cfg.update(params.get("key") or {})
    key_energy = float(key_cfg.get("energy_w", 500.0))
    made = []
    for role in ("key", "fill", "rim"):
        cfg = dict(DEFAULTS[role])
        cfg.update(params.get(role) or {})
        energy = cfg.get("energy_w")
        if energy is None or role != "key" and "energy_w" not in (params.get(role) or {}):
            energy = key_energy if role == "key" else key_energy * float(cfg.get("ratio", DEFAULTS[role].get("ratio", 1.0)))
        light_params = {
            "type": cfg.get("type", "AREA"),
            "location": cfg.get("location", DEFAULTS[role]["location"]),
            "look_at": cfg.get("look_at", center),
            "energy_w": float(energy),
            "color_temp_k": cfg.get("color_temp_k"),
            "size": cfg.get("size", DEFAULTS[role]["size"]),
            "spot_size_deg": cfg.get("spot_size_deg", 50.0),
            "spot_blend": cfg.get("spot_blend", 0.4),
            "use_shadow": use_shadow,
        }
        obj = api.create_light("tp_" + role, light_params, block="s3.three_point", collection="LM_Stage3")
        made.append({"role": role, "name": obj.name, "energy_w": float(obj.data.energy),
                     "color_temp_k": light_params["color_temp_k"], "location": light_params["location"]})
    return {"lights": made, "preset": params.get("preset", "studio_warm_cool"), "key_energy_w": key_energy}
