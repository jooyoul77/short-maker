"""Stage 3 — world_hdri: HDRI environment texture world with camera-ray separation."""
import math

import bpy

BLOCK = {
    "id": "s3.world_hdri",
    "stage": 3,
    "version": "1.0.0",
    "summary": "월드 Environment Texture(HDRI) + Background(strength·rotation) — 카메라 레이 배경 노출 분리",
    "params_schema": {
        "type": "object",
        "properties": {
            "hdri_id": {"type": "string", "minLength": 3, "maxLength": 80},
            "strength": {"type": "number", "minimum": 0.0, "maximum": 20.0, "default": 0.8},
            "rotation_deg": {"type": "number", "minimum": -360.0, "maximum": 360.0, "default": 0.0},
            "visible_to_camera": {"type": "boolean", "default": True},
            "background_strength": {"type": ["number", "null"], "minimum": 0.0, "maximum": 20.0},
        },
        "required": ["hdri_id"],
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 45,
}


def apply(api, params, ctx):
    asset = api.resolve_asset(params["hdri_id"], kinds=("hdri",))
    macro_id = api.macro_id or "world_hdri"
    api.remove_owned(block="s3.world_hdri", macro_id=macro_id, include_objects=False,
                     include_materials=False, include_worlds=True)

    img = api.load_image(asset["_abs"], colorspace=None, block="s3.world_hdri", macro_id=macro_id)
    world = bpy.data.worlds.new("LM_HDRI_World")
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (500, 0)
    bg_light = nt.nodes.new("ShaderNodeBackground")
    bg_light.location = (50, 120)
    bg_light.inputs["Strength"].default_value = float(params["strength"])
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.location = (50, -80)
    if params.get("background_strength") is not None:
        cam_strength = float(params["background_strength"])
    else:
        cam_strength = float(params["strength"]) if params.get("visible_to_camera", True) else 0.0
    bg_cam.inputs["Strength"].default_value = cam_strength
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-900, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-700, 0)
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(float(params["rotation_deg"])))
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.location = (-450, 0)
    env.image = img
    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (-200, 300)
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.location = (280, 0)
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg_light.inputs["Color"])
    nt.links.new(env.outputs["Color"], bg_cam.inputs["Color"])
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(bg_light.outputs[0], mix.inputs[1])
    nt.links.new(bg_cam.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])

    world["lm_kind"] = "world"
    api.tag(world, kind="world", macro_id=macro_id, block="s3.world_hdri")
    bpy.context.scene.world = world
    api.note_asset_used(asset["asset_id"])
    return {
        "world": world.name,
        "hdri_id": asset["asset_id"],
        "image": img.name,
        "strength": float(params["strength"]),
        "camera_strength": cam_strength,
        "rotation_deg": float(params["rotation_deg"]),
        "nodes": len(nt.nodes),
    }
