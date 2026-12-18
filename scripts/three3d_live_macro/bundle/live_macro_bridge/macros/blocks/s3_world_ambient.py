"""Stage 3 — world_ambient: flat cool-grey world background (ambient fill for the
clay blueprint pass; no sky texture, no HDRI)."""
import bpy

BLOCK = {
    "id": "s3.world_ambient",
    "stage": 3,
    "version": "1.0.0",
    "summary": "클레이 청사진용 단색 월드 환경광(Background 색·강도): 차가운 회색 하늘 대용, 텍스처·HDRI 없음",
    "params_schema": {
        "type": "object",
        "properties": {
            "color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{6}$", "default": "#818690"},
            "strength": {"type": "number", "minimum": 0.0, "maximum": 20.0, "default": 0.30},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 15,
}


def apply(api, params, ctx):
    macro_id = api.macro_id or "world_ambient"
    api.remove_owned(block="s3.world_ambient", macro_id=macro_id, include_objects=False,
                     include_materials=False, include_worlds=True)
    world = bpy.data.worlds.new("LM_AMB_World")
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = api.hex_rgba(params["color"])
    bg.inputs["Strength"].default_value = float(params["strength"])
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    world["lm_kind"] = "world"
    api.tag(world, kind="world", macro_id=macro_id, block="s3.world_ambient")
    bpy.context.scene.world = world
    return {"world": world.name, "color": params["color"], "strength": float(params["strength"])}
