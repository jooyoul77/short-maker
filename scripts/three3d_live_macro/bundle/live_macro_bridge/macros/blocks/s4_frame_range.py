"""Stage 4 — frame_range: final render contract (resolution, fps, frames, PNG RGBA)."""
import bpy

BLOCK = {
    "id": "s4.frame_range",
    "stage": 4,
    "version": "1.0.0",
    "summary": "렌더 계약 확정: 해상도·fps·프레임 범위·출력 형식(PNG RGBA, straight alpha, sRGB)",
    "params_schema": {
        "type": "object",
        "properties": {
            "width": {"type": "integer", "minimum": 16, "maximum": 8192, "default": 1080},
            "height": {"type": "integer", "minimum": 16, "maximum": 8192, "default": 1920},
            "fps": {"type": "integer", "minimum": 1, "maximum": 120, "default": 30},
            "frame_start": {"type": "integer", "minimum": 1, "maximum": 100000, "default": 1},
            "frame_end": {"type": "integer", "minimum": 1, "maximum": 100000, "default": 90},
            "film_transparent": {"type": "boolean", "default": True},
            "color_mode": {"type": "string", "enum": ["RGBA", "RGB"], "default": "RGBA"},
            "color_depth": {"type": "string", "enum": ["8", "16"], "default": "8"},
            "resolution_percentage": {"type": "integer", "minimum": 1, "maximum": 100, "default": 100},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 15,
}


def apply(api, params, ctx):
    scene = bpy.context.scene
    r = scene.render
    if int(params["frame_end"]) < int(params["frame_start"]):
        raise api.error("E_PARAMS", "frame_end must be >= frame_start", path="frame_end")
    r.resolution_x = int(params["width"])
    r.resolution_y = int(params["height"])
    r.resolution_percentage = int(params["resolution_percentage"])
    r.fps = int(params["fps"])
    r.fps_base = 1.0
    scene.frame_start = int(params["frame_start"])
    scene.frame_end = int(params["frame_end"])
    r.film_transparent = bool(params["film_transparent"])
    im = r.image_settings
    try:
        im.media_type = "IMAGE"
    except Exception:
        pass
    im.file_format = "PNG"
    im.color_mode = params["color_mode"]
    try:
        im.color_depth = params["color_depth"]
        im.compression = 15
    except Exception:
        pass
    r.use_file_extension = True
    return {
        "width": r.resolution_x, "height": r.resolution_y,
        "fps": r.fps, "frames": [scene.frame_start, scene.frame_end],
        "film_transparent": bool(r.film_transparent),
        "format": im.file_format, "color_mode": im.color_mode, "color_depth": im.color_depth,
    }
