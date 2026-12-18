"""Stage 3 — canyon_night_compositor: compositor bloom / glare for the night
canyon (Blender 5.x CompositorNodeTree via Scene.compositing_node_group, with
a legacy scene.node_tree fallback)."""
import bpy

BLOCK = {
    "id": "s3.canyon_night_compositor",
    "stage": 3,
    "version": "1.0.0",
    "summary": "야경 컴포지터 Glare/Bloom: 임계값 이상의 발광(헤드라이트·테일램프·가로등·창문·간판)에 블룸 번짐(Blender 5.x compositing_node_group)",
    "params_schema": {
        "type": "object",
        "properties": {
            "glare_type": {"type": "string", "enum": ["Bloom", "Fog Glow", "Streaks", "Ghosts", "Simple Star"], "default": "Bloom"},
            "quality": {"type": "string", "enum": ["Low", "Medium", "High"], "default": "High"},
            "threshold": {"type": "number", "minimum": 0.0, "maximum": 10.0, "default": 0.9},
            "smoothness": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.2},
            "strength": {"type": "number", "minimum": 0.0, "maximum": 5.0, "default": 0.6},
            "size": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.55},
            "saturation": {"type": "number", "minimum": 0.0, "maximum": 2.0, "default": 1.1},
            "tint": {"type": "string", "pattern": "^#?[0-9a-fA-F]{6}$", "default": "#FFF2DC"},
            "group_name": {"type": "string", "minLength": 1, "maxLength": 60, "default": "LM_NIGHT_COMP"},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 15,
}


def _set_menu(sock, value, api):
    try:
        sock.default_value = value
    except Exception as e:  # noqa: BLE001
        api.warn("glare %s=%r not accepted: %r" % (sock.name, value, e))


def apply(api, params, ctx):
    scene = bpy.context.scene
    name = params.get("group_name") or "LM_NIGHT_COMP"
    old = bpy.data.node_groups.get(name)
    if old is not None:
        try:
            bpy.data.node_groups.remove(old)
        except Exception:
            pass
    ng = bpy.data.node_groups.new(name, "CompositorNodeTree")
    ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers")
    rl.location = (-400, 0)
    gl = ng.nodes.new("CompositorNodeGlare")
    gl.location = (-100, 0)
    out = ng.nodes.new("NodeGroupOutput")
    out.location = (260, 0)
    _set_menu(gl.inputs["Type"], params["glare_type"], api)
    _set_menu(gl.inputs["Quality"], params["quality"], api)
    gl.inputs["Threshold"].default_value = float(params["threshold"])
    gl.inputs["Smoothness"].default_value = float(params["smoothness"])
    gl.inputs["Strength"].default_value = float(params["strength"])
    gl.inputs["Size"].default_value = float(params["size"])
    gl.inputs["Saturation"].default_value = float(params["saturation"])
    tint = api.hex_rgba(params["tint"])
    try:
        gl.inputs["Tint"].default_value = (tint[0], tint[1], tint[2], 1.0)
    except Exception:
        pass
    ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
    ng.links.new(gl.outputs["Image"], out.inputs[0])
    api.tag(ng, kind="nodegroup", macro_id=api.macro_id or name, block=api.block_id)
    mode = "node_group"
    try:
        scene.compositing_node_group = ng
    except Exception:
        mode = "legacy"
        try:
            scene.use_nodes = True
            nt = scene.node_tree
            nt.nodes.clear()
            rl2 = nt.nodes.new("CompositorNodeRLayers")
            gl2 = nt.nodes.new("CompositorNodeGlare")
            co = nt.nodes.new("CompositorNodeComposite")
            _set_menu(gl2.inputs["Type"], params["glare_type"], api)
            _set_menu(gl2.inputs["Quality"], params["quality"], api)
            gl2.inputs["Threshold"].default_value = float(params["threshold"])
            gl2.inputs["Strength"].default_value = float(params["strength"])
            gl2.inputs["Size"].default_value = float(params["size"])
            nt.links.new(rl2.outputs["Image"], gl2.inputs["Image"])
            nt.links.new(gl2.outputs["Image"], co.inputs["Image"])
        except Exception as e:  # noqa: BLE001
            raise api.error("E_BLOCK", "compositor setup failed: %r" % (e,))
    scene.render.use_compositing = True
    return {"mode": mode, "group": ng.name, "glare_type": params["glare_type"],
            "quality": params["quality"], "threshold": float(params["threshold"]),
            "strength": float(params["strength"]), "size": float(params["size"]),
            "compositing": bool(scene.render.use_compositing)}
