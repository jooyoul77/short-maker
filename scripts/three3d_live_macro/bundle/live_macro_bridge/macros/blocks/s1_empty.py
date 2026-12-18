"""Stage 1 — empty: pivot / axis helper Empty object."""
import bpy

BLOCK = {
    "id": "s1.empty",
    "stage": 1,
    "version": "1.0.0",
    "summary": "피벗·회전축용 Empty 생성(저울 중심축 등, 같은 macro_id면 교체)",
    "params_schema": {
        "type": "object",
        "properties": {
            "location": {"type": "array", "items": {"type": "number", "minimum": -1000, "maximum": 1000},
                         "minItems": 3, "maxItems": 3, "default": [0, 0, 0]},
            "rotation_deg": {"type": "array", "items": {"type": "number", "minimum": -3600, "maximum": 3600},
                             "minItems": 3, "maxItems": 3, "default": [0, 0, 0]},
            "display_type": {"type": "string",
                             "enum": ["PLAIN_AXES", "CUBE", "SPHERE", "CIRCLE", "SINGLE_ARROW", "ARROWS"],
                             "default": "PLAIN_AXES"},
            "empty_display_size": {"type": "number", "minimum": 0.01, "maximum": 10.0, "default": 0.2},
            "collection": {"type": "string", "default": "LM_Stage1", "maxLength": 64},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 10,
}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.empty", macro_id=macro_id)
    obj = bpy.data.objects.new(macro_id, None)
    obj.empty_display_type = params.get("display_type", "PLAIN_AXES")
    obj.empty_display_size = float(params.get("empty_display_size", 0.2))
    col = api.ensure_collection(params.get("collection", "LM_Stage1"))
    api.link_object(obj, col)
    api.place(obj, location=params.get("location", [0, 0, 0]),
              rotation_deg=params.get("rotation_deg", [0, 0, 0]))
    api.tag_new_object(obj, macro_id=macro_id)
    api.update()
    return {"objects": [obj.name], "location": list(obj.location)}
