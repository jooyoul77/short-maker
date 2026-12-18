"""Stage 3 — color_management: AgX view transform / look / exposure / gamma."""
import bpy

_AGX_LOOKS = [
    "None", "AgX - Punchy", "AgX - Greyscale", "AgX - Very High Contrast", "AgX - High Contrast",
    "AgX - Medium High Contrast", "AgX - Base Contrast", "AgX - Medium Low Contrast",
    "AgX - Low Contrast", "AgX - Very Low Contrast",
]

BLOCK = {
    "id": "s3.color_management",
    "stage": 3,
    "version": "1.0.0",
    "summary": "컬러 매니지먼트: view_transform=AgX, look(예: AgX - Medium High Contrast), exposure/gamma",
    "params_schema": {
        "type": "object",
        "properties": {
            "view_transform": {"type": "string", "enum": ["AgX", "Standard", "Filmic", "Khronos PBR Neutral"],
                               "default": "AgX"},
            "look": {"type": "string", "minLength": 1, "maxLength": 80, "default": "AgX - Medium High Contrast"},
            "exposure": {"type": "number", "minimum": -10.0, "maximum": 10.0, "default": 0.0},
            "gamma": {"type": "number", "minimum": 0.1, "maximum": 5.0, "default": 1.0},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 10,
}


def apply(api, params, ctx):
    vs = bpy.context.scene.view_settings
    vt = params["view_transform"]
    try:
        vs.view_transform = vt
    except Exception as e:  # noqa: BLE001
        raise api.error("E_PARAMS", "view_transform %r not valid: %r" % (vt, e), path="view_transform")
    look = params["look"]
    try:
        vs.look = look
    except Exception:
        valid = []
        for cand in _AGX_LOOKS:
            try:
                vs.look = cand
                valid.append(cand)
            except Exception:
                pass
        raise api.error("E_PARAMS", "look %r not valid for %s; valid: %s" % (look, vt, valid), path="look")
    vs.exposure = float(params["exposure"])
    vs.gamma = float(params["gamma"])
    return {"view_transform": vs.view_transform, "look": vs.look,
            "exposure": float(vs.exposure), "gamma": float(vs.gamma)}
