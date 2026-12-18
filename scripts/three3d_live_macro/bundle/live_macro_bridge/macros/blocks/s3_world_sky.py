"""Stage 3 — world_sky: procedural daytime sky (Blender Sky Texture, multiple scattering)
with camera-ray background separation — no night HDRI (replaces ph_shanghai_bund)."""
import math

import bpy

BLOCK = {
    "id": "s3.world_sky",
    "stage": 3,
    "version": "1.0.0",
    "summary": "절차적 맑은 낮 하늘(Blender Sky Texture · multiple scattering): 태양 고도·방위, 대기 밀도, 배경/조명 강도 분리",
    "params_schema": {
        "type": "object",
        "properties": {
            "sky_type": {"type": "string", "enum": ["MULTIPLE_SCATTERING", "SINGLE_SCATTERING", "HOSEK_WILKIE", "PREETHAM"],
                         "default": "MULTIPLE_SCATTERING"},
            "sun_elevation_deg": {"type": "number", "minimum": 0.0, "maximum": 90.0, "default": 30.0},
            "sun_rotation_deg": {"type": "number", "minimum": -360.0, "maximum": 360.0, "default": 0.0},
            "sun_disc": {"type": "boolean", "default": False},
            "sun_intensity": {"type": "number", "minimum": 0.0, "maximum": 10.0, "default": 1.0},
            "strength": {"type": "number", "minimum": 0.0, "maximum": 20.0, "default": 0.35},
            "background_strength": {"type": ["number", "null"], "minimum": 0.0, "maximum": 20.0},
            "air_density": {"type": "number", "minimum": 0.1, "maximum": 5.0, "default": 1.0},
            "aerosol_density": {"type": "number", "minimum": 0.1, "maximum": 5.0, "default": 1.0},
            "ozone_density": {"type": "number", "minimum": 0.1, "maximum": 5.0, "default": 1.0},
            "altitude": {"type": "number", "minimum": 0.0, "maximum": 5000.0, "default": 80.0},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 20,
}


def apply(api, params, ctx):
    macro_id = api.macro_id or "world_sky"
    api.remove_owned(block="s3.world_sky", macro_id=macro_id, include_objects=False,
                     include_materials=False, include_worlds=True)
    world = bpy.data.worlds.new("LM_SKY_World")
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (520, 0)
    bg_light = nt.nodes.new("ShaderNodeBackground")
    bg_light.location = (60, 120)
    bg_light.inputs["Strength"].default_value = float(params["strength"])
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.location = (60, -80)
    cam_strength = params.get("background_strength")
    if cam_strength is None:
        cam_strength = float(params["strength"])
    bg_cam.inputs["Strength"].default_value = float(cam_strength)
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.location = (-420, 0)
    applied = {}
    for attr, val in (("sky_type", params["sky_type"]), ("sun_disc", bool(params["sun_disc"])),
                      ("sun_elevation", math.radians(float(params["sun_elevation_deg"]))),
                      ("sun_rotation", math.radians(float(params["sun_rotation_deg"]))),
                      ("sun_intensity", float(params["sun_intensity"])),
                      ("air_density", float(params["air_density"])),
                      ("aerosol_density", float(params["aerosol_density"])),
                      ("ozone_density", float(params["ozone_density"])),
                      ("altitude", float(params["altitude"]))):
        try:
            setattr(sky, attr, val)
            applied[attr] = getattr(sky, attr)
        except Exception as e:  # noqa: BLE001
            api.warn("sky %s not set: %r" % (attr, e))
    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (-200, 320)
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.location = (300, 0)
    nt.links.new(sky.outputs["Color"], bg_light.inputs["Color"])
    nt.links.new(sky.outputs["Color"], bg_cam.inputs["Color"])
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(bg_light.outputs[0], mix.inputs[1])
    nt.links.new(bg_cam.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    world["lm_kind"] = "world"
    api.tag(world, kind="world", macro_id=macro_id, block="s3.world_sky")
    bpy.context.scene.world = world
    return {"world": world.name, "sky_type": str(getattr(sky, "sky_type", "")),
            "strength": float(params["strength"]), "camera_strength": float(cam_strength),
            "sun_elevation_deg": float(params["sun_elevation_deg"]),
            "sun_rotation_deg": float(params["sun_rotation_deg"]), "applied": sorted(applied.keys())}
