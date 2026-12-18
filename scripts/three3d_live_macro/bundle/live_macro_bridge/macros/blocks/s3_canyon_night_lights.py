"""Stage 3 — canyon_night_lights: batch of warm POINT lights (street-lamp
pools / city bounce accents) placed from a recipe list in one command."""
import bpy
from mathutils import Vector

BLOCK = {
    "id": "s3.canyon_night_lights",
    "stage": 3,
    "version": "1.0.0",
    "summary": "가로등 따뜻한 주황 포인트 라이트 배치 목록(위치·W·색·크기·도달거리·그림자): 일반 가로등 풀 + 도시 반사 보조 라이트를 한 명령으로 생성",
    "params_schema": {
        "type": "object",
        "properties": {
            "lights": {
                "type": "array", "minItems": 1, "maxItems": 80,
                "items": {
                    "type": "object",
                    "properties": {
                        "location": {"type": "array", "items": {"type": "number", "minimum": -2000.0, "maximum": 2000.0},
                                     "minItems": 3, "maxItems": 3},
                        "energy_w": {"type": "number", "minimum": 0.0, "maximum": 100000.0, "default": 400.0},
                        "color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{6}$", "default": "#FFB066"},
                        "radius": {"type": "number", "minimum": 0.05, "maximum": 50.0, "default": 0.6},
                        "cutoff_m": {"type": "number", "minimum": 2.0, "maximum": 300.0, "default": 28.0},
                        "use_shadow": {"type": "boolean", "default": False},
                    },
                    "required": ["location"],
                    "additionalProperties": False,
                },
            },
            "collection": {"type": "string", "default": "LM_Stage3", "maxLength": 64},
        },
        "required": ["lights"],
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 30,
}


def apply(api, params, ctx):
    macro_id = api.macro_id or "night_lights"
    api.remove_owned(block="s3.canyon_night_lights", macro_id=macro_id,
                     include_materials=False)
    col = api.ensure_collection(params.get("collection", "LM_Stage3"))
    created = []
    total_w = 0.0
    for i, spec in enumerate(params["lights"]):
        name = "%s_%02d" % (macro_id, i + 1)
        data = bpy.data.lights.new(name, "POINT")
        data.energy = float(spec.get("energy_w", 400.0))
        rgba = api.hex_rgba(spec.get("color") or "#FFB066")
        data.color = (rgba[0], rgba[1], rgba[2])
        data.shadow_soft_size = float(spec.get("radius", 0.6))
        try:
            data.use_shadow = bool(spec.get("use_shadow", False))
        except Exception:
            pass
        try:
            data.use_custom_distance = True
            data.cutoff_distance = float(spec.get("cutoff_m", 28.0))
        except Exception:
            pass
        obj = bpy.data.objects.new(name, data)
        api.link_object(obj, col)
        obj.location = Vector([float(v) for v in spec["location"]])
        api.tag_new_object(obj, macro_id=macro_id, block=api.block_id)
        created.append(obj.name)
        total_w += data.energy
    api.update()
    return {"objects": created, "count": len(created), "total_energy_w": round(total_w, 1),
            "collection": col.name}
