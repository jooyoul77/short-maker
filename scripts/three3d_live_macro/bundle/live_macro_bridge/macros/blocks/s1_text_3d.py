"""Stage 1 — text_3d: 3D number/label text (Blender bundled Bfont)."""
import bpy

BLOCK = {
    "id": "s1.text_3d",
    "stage": 1,
    "version": "1.0.0",
    "summary": "3D 텍스트 라벨(예: 4.25%, 1.50%) 생성 — Bfont, extrude/bevel, 정렬",
    "params_schema": {
        "type": "object",
        "properties": {
            "body": {"type": "string", "minLength": 1, "maxLength": 40},
            "size": {"type": "number", "minimum": 0.01, "maximum": 20.0, "default": 0.3},
            "extrude": {"type": "number", "minimum": 0.0, "maximum": 5.0, "default": 0.02},
            "bevel_depth": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
            "align_x": {"type": "string", "enum": ["LEFT", "CENTER", "RIGHT"], "default": "CENTER"},
            "align_y": {"type": "string", "enum": ["TOP", "CENTER", "BOTTOM"], "default": "CENTER"},
            "font_weight": {"type": "string", "enum": ["normal", "bold"], "default": "bold"},
            "spacing": {"type": "number", "minimum": 0.5, "maximum": 3.0, "default": 1.0},
            "location": {"type": "array", "items": {"type": "number", "minimum": -1000, "maximum": 1000},
                         "minItems": 3, "maxItems": 3, "default": [0, 0, 0]},
            "rotation_deg": {"type": "array", "items": {"type": "number", "minimum": -3600, "maximum": 3600},
                             "minItems": 3, "maxItems": 3, "default": [90, 0, 0]},
            "collection": {"type": "string", "default": "LM_Stage1", "maxLength": 64},
        },
        "required": ["body"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 15,
}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.text_3d", macro_id=macro_id)
    curve = bpy.data.curves.new(macro_id + "_font", "FONT")
    curve.body = params["body"]
    curve.size = float(params["size"])
    curve.extrude = float(params.get("extrude", 0.02))
    curve.bevel_depth = float(params.get("bevel_depth", 0.0))
    curve.align_x = params.get("align_x", "CENTER")
    curve.align_y = params.get("align_y", "CENTER")
    curve.space_character = float(params.get("spacing", 1.0))
    if params.get("font_weight", "bold") == "bold":
        try:
            curve.offset = 0.003
        except Exception:
            pass
    obj = bpy.data.objects.new(macro_id, curve)
    col = api.ensure_collection(params.get("collection", "LM_Stage1"))
    api.link_object(obj, col)
    api.place(obj, location=params.get("location", [0, 0, 0]),
              rotation_deg=params.get("rotation_deg", [90, 0, 0]))
    api.tag_new_object(obj, macro_id=macro_id)
    api.update()
    return {"objects": [obj.name], "body": curve.body, "size": curve.size, "bbox_m": api.bbox(obj)}
