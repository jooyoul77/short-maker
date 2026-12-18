"""Stage 3 - canyon_day_eevee: EEVEE Next realism set (raytracing + Fast GI global illumination,
128 samples, shadow rays). Separate from s3.eevee so older recipes are unaffected."""
import bpy

BLOCK = {
    "id": "s3.canyon_day_eevee",
    "stage": 3,
    "version": "1.0.0",
    "summary": "EEVEE 실사 세팅: Raytracing ON + Fast GI(Global Illumination, ray/step count), TAA 128 samples, Shadow Rays/Steps 상향, 스크린트레이스 품질",
    "params_schema": {
        "type": "object",
        "properties": {
            "taa_samples": {"type": "integer", "minimum": 1, "maximum": 1024, "default": 128},
            "use_raytracing": {"type": "boolean", "default": True},
            "fast_gi": {"type": "boolean", "default": True},
            "fast_gi_ray_count": {"type": "integer", "minimum": 1, "maximum": 16, "default": 4},
            "fast_gi_step_count": {"type": "integer", "minimum": 1, "maximum": 64, "default": 12},
            "fast_gi_quality": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.75},
            "shadow_ray_count": {"type": "integer", "minimum": 1, "maximum": 16, "default": 2},
            "shadow_step_count": {"type": "integer", "minimum": 1, "maximum": 64, "default": 8},
            "screen_trace_quality": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.9},
            "screen_trace_thickness": {"type": "number", "minimum": 0.0, "maximum": 100.0, "default": 4.0},
            "trace_max_roughness": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.6},
            "ray_resolution": {"type": "string", "enum": ["1", "2", "4", "8", "16"], "default": "1"},
            "use_shadows": {"type": "boolean", "default": True},
            "motion_blur": {"type": "boolean", "default": False},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 15,
}


def _set(api, obj, attr, value, applied, key=None):
    if not hasattr(obj, attr):
        api.warn("attribute missing: %s" % attr)
        return
    try:
        setattr(obj, attr, value)
        applied[key or attr] = getattr(obj, attr)
    except Exception as e:  # noqa: BLE001
        api.warn("set %s failed: %r" % (attr, e))


def apply(api, params, ctx):
    scene = bpy.context.scene
    ee = scene.eevee
    applied = {}
    try:
        scene.render.engine = "BLENDER_EEVEE"
        applied["engine"] = scene.render.engine
    except Exception as e:  # noqa: BLE001
        api.warn("engine: %r" % (e,))
    n = int(params["taa_samples"])
    _set(api, ee, "taa_render_samples", n, applied)
    _set(api, ee, "taa_samples", min(n, 32), applied)
    _set(api, ee, "use_raytracing", bool(params["use_raytracing"]), applied)
    _set(api, ee, "use_fast_gi", bool(params["fast_gi"]), applied)
    _set(api, ee, "fast_gi_method", "GLOBAL_ILLUMINATION", applied)
    _set(api, ee, "fast_gi_ray_count", int(params["fast_gi_ray_count"]), applied)
    _set(api, ee, "fast_gi_step_count", int(params["fast_gi_step_count"]), applied)
    _set(api, ee, "fast_gi_quality", float(params["fast_gi_quality"]), applied)
    _set(api, ee, "use_shadows", bool(params["use_shadows"]), applied)
    _set(api, ee, "shadow_ray_count", int(params["shadow_ray_count"]), applied)
    _set(api, ee, "shadow_step_count", int(params["shadow_step_count"]), applied)
    ro = getattr(ee, "ray_tracing_options", None)
    if ro is not None:
        _set(api, ro, "screen_trace_quality", float(params["screen_trace_quality"]), applied, "screen_trace_quality")
        _set(api, ro, "screen_trace_thickness", float(params["screen_trace_thickness"]), applied)
        _set(api, ro, "use_backface_hit", True, applied)
        _set(api, ro, "trace_max_roughness", float(params["trace_max_roughness"]), applied, "trace_max_roughness")
        _set(api, ro, "resolution_scale", str(params["ray_resolution"]), applied, "ray_resolution_scale")
        _set(api, ro, "use_denoise", True, applied, "rt_denoise")
    try:
        scene.render.use_motion_blur = bool(params["motion_blur"])
        applied["use_motion_blur"] = scene.render.use_motion_blur
    except Exception as e:  # noqa: BLE001
        api.warn("motion_blur: %r" % (e,))
    return {"applied": applied}
