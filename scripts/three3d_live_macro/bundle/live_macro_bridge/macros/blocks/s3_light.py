"""Stage 3 — light: one light object (AREA/SPOT/SUN/POINT) with look_at aim."""
BLOCK = {
    "id": "s3.light",
    "stage": 3,
    "version": "1.0.0",
    "summary": "라이트 1개 생성: AREA/SPOT/SUN/POINT, 위치·조준(look_at), W, 색온도(K)/hex, 크기, 그림자",
    "params_schema": {
        "type": "object",
        "properties": {
            "type": {"type": "string", "enum": ["AREA", "SPOT", "SUN", "POINT"], "default": "AREA"},
            "location": {"type": "array", "items": {"type": "number", "minimum": -100, "maximum": 100},
                         "minItems": 3, "maxItems": 3, "default": [0, 0, 2]},
            "look_at": {"type": ["array", "null"], "items": {"type": "number", "minimum": -100, "maximum": 100},
                        "minItems": 3, "maxItems": 3},
            "energy_w": {"type": "number", "minimum": 0.0, "maximum": 100000.0, "default": 100.0},
            "color_temp_k": {"type": ["number", "null"], "minimum": 1000.0, "maximum": 12000.0},
            "color": {"type": ["string", "null"], "pattern": "^#?[0-9a-fA-F]{3,8}$"},
            "size": {"type": "number", "minimum": 0.01, "maximum": 20.0, "default": 1.0},
            "shape": {"type": "string", "enum": ["SQUARE", "RECTANGLE", "DISK", "ELLIPSE"], "default": "SQUARE"},
            "spot_size_deg": {"type": "number", "minimum": 1.0, "maximum": 179.0, "default": 45.0},
            "spot_blend": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.4},
            "angle_deg": {"type": "number", "minimum": 0.1, "maximum": 45.0, "default": 1.0},
            "use_shadow": {"type": "boolean", "default": True},
        },
        "required": ["type"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 15,
}


def apply(api, params, ctx):
    obj = api.create_light(ctx["macro_id"], params, block="s3.light", collection="LM_Stage3")
    return {
        "objects": [obj.name],
        "type": obj.data.type,
        "energy_w": float(obj.data.energy),
        "location": [round(v, 4) for v in obj.location],
        "color_temp_k": params.get("color_temp_k"),
        "use_shadow": bool(obj.data.use_shadow),
    }
