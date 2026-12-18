"""Stage 3 — eevee: EEVEE quality settings (samples, raytracing, volumetrics, shadows)."""
import bpy

BLOCK = {
    "id": "s3.eevee",
    "stage": 3,
    "version": "1.0.0",
    "summary": "EEVEE 품질: TAA samples, raytracing, shadow, volumetric samples/tile_size, motion blur(기본 off)",
    "params_schema": {
        "type": "object",
        "properties": {
            "taa_samples": {"type": "integer", "minimum": 1, "maximum": 256, "default": 32},
            "use_raytracing": {"type": "boolean", "default": True},
            "volumetric_samples": {"type": "integer", "minimum": 1, "maximum": 256, "default": 32},
            "volumetric_tile_size": {"type": "string", "enum": ["2", "4", "8", "16"], "default": "8"},
            "use_shadows": {"type": "boolean", "default": True},
            "use_volumetric_shadows": {"type": "boolean", "default": False},
            "motion_blur": {"type": "boolean", "default": False},
            "volumetric_start": {"type": "number", "minimum": 0.0, "maximum": 100.0},
            "volumetric_end": {"type": "number", "minimum": 1.0, "maximum": 500.0},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 15,
}


def _set(api, obj, attr, value, applied):
    if not hasattr(obj, attr):
        api.warn("attribute missing: %s" % attr)
        return
    try:
        setattr(obj, attr, value)
        applied[attr] = getattr(obj, attr)
    except Exception as e:  # noqa: BLE001
        api.warn("set %s failed: %r" % (attr, e))


def apply(api, params, ctx):
    scene = bpy.context.scene
    ee = scene.eevee
    applied = {}
    _set(api, ee, "taa_render_samples", int(params["taa_samples"]), applied)
    _set(api, ee, "taa_samples", min(int(params["taa_samples"]), 16), applied)
    _set(api, ee, "use_raytracing", bool(params["use_raytracing"]), applied)
    _set(api, ee, "volumetric_samples", int(params["volumetric_samples"]), applied)
    _set(api, ee, "volumetric_tile_size", str(params["volumetric_tile_size"]), applied)
    _set(api, ee, "use_shadows", bool(params["use_shadows"]), applied)
    _set(api, ee, "use_volumetric_shadows", bool(params["use_volumetric_shadows"]), applied)
    if params.get("volumetric_start") is not None:
        _set(api, ee, "volumetric_start", float(params["volumetric_start"]), applied)
    if params.get("volumetric_end") is not None:
        _set(api, ee, "volumetric_end", float(params["volumetric_end"]), applied)
    try:
        scene.render.use_motion_blur = bool(params["motion_blur"])
        applied["use_motion_blur"] = scene.render.use_motion_blur
    except Exception as e:  # noqa: BLE001
        api.warn("motion_blur: %r" % (e,))
    try:
        scene.render.engine = "BLENDER_EEVEE"
        applied["engine"] = scene.render.engine
    except Exception as e:  # noqa: BLE001
        api.warn("engine: %r" % (e,))
    return {"applied": applied}
