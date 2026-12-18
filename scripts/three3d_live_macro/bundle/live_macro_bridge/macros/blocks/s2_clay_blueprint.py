"""Stage 2 — clay_blueprint: one grey clay material (linear RGB ~0.43, roughness 0.82)
assigned to every target object. Blueprint-pass material for the clay still."""
import bpy

BLOCK = {
    "id": "s2.clay_blueprint",
    "stage": 2,
    "version": "1.0.0",
    "summary": "회색 클레이 청사진 재질 1종(linear RGB 0.43·0.445·0.46, Roughness 0.82, Specular 0.25, Metallic 0) 생성 후 대상 오브젝트에 일괄 할당",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "rgb": {"type": "array", "items": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                    "minItems": 3, "maxItems": 3, "default": [0.43, 0.445, 0.46]},
            "roughness": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.82},
            "metallic": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
            "specular": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.25},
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
    api.remove_owned(block="s2.clay_blueprint", macro_id=macro_id)
    rgb = [float(v) for v in params["rgb"]]
    mat = api.build_principled_material(
        "MAT_" + macro_id, base_color="#CCCCCC", metallic=float(params["metallic"]),
        roughness=float(params["roughness"]), block="s2.clay_blueprint", macro_id=macro_id)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = float(params["specular"])
    try:
        mat.diffuse_color = (rgb[0], rgb[1], rgb[2], 1.0)
    except Exception:
        pass
    api.assign_material(objects, mat)
    api.update()
    return {"objects": len(objects), "object_names": [o.name for o in objects][:60],
            "materials": [mat.name], "rgb_linear": rgb, "roughness": float(params["roughness"]),
            "metallic": float(params["metallic"]), "specular": float(params["specular"])}
