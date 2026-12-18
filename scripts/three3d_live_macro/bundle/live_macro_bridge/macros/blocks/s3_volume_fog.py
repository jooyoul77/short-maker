"""Stage 3 — volume_fog: distant volume cube (Principled Volume) for atmosphere."""
import bmesh
import bpy
from mathutils import Vector

BLOCK = {
    "id": "s3.volume_fog",
    "stage": 3,
    "version": "1.0.0",
    "summary": "원경 안개 Volume Cube(Principled Volume): Density 0.015~0.035, Anisotropy, 컬러",
    "params_schema": {
        "type": "object",
        "properties": {
            "center": {"type": "array", "items": {"type": "number", "minimum": -100, "maximum": 100},
                       "minItems": 3, "maxItems": 3, "default": [0, 2.5, 1.4]},
            "size": {"type": "array", "items": {"type": "number", "minimum": 0.1, "maximum": 200},
                     "minItems": 3, "maxItems": 3, "default": [8, 5, 4]},
            "density": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.02},
            "anisotropy": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.4},
            "color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#1A2330"},
            "emission_strength": {"type": "number", "minimum": 0.0, "maximum": 5.0, "default": 0.0},
            "collection": {"type": "string", "default": "LM_Stage3", "maxLength": 64},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 20,
}


def apply(api, params, ctx):
    macro_id = api.macro_id or "fog"
    api.remove_owned(block="s3.volume_fog", macro_id=macro_id, include_materials=True)
    size = [float(v) for v in params["size"]]
    center = Vector([float(v) for v in params["center"]])

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    mesh = bpy.data.meshes.new("VOL_fog_mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("VOL_fog", mesh)
    col = api.ensure_collection(params.get("collection", "LM_Stage3"))
    api.link_object(obj, col)
    obj.location = center
    obj.display_type = "WIRE"

    mat = api.new_material("MAT_volume_fog", block="s3.volume_fog", macro_id=macro_id)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (300, 0)
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.location = (0, 0)
    pv.inputs["Density"].default_value = float(params["density"])
    pv.inputs["Anisotropy"].default_value = float(params["anisotropy"])
    rgba = api.hex_rgba(params["color"])
    pv.inputs["Color"].default_value = (rgba[0], rgba[1], rgba[2], 1.0)
    pv.inputs["Emission Strength"].default_value = float(params["emission_strength"])
    nt.links.new(pv.outputs[0], out.inputs["Volume"])
    mesh.materials.append(mat)

    api.tag_new_object(obj, macro_id=macro_id, block="s3.volume_fog")
    try:
        ee = bpy.context.scene.eevee
        dist = (center - Vector((0.0, 0.0, 0.95))).length + max(size) * 0.6
        if hasattr(ee, "volumetric_end") and float(ee.volumetric_end) < dist:
            ee.volumetric_end = float(dist + 2.0)
        if hasattr(ee, "use_volume_custom_range"):
            ee.use_volume_custom_range = True
    except Exception as e:  # noqa: BLE001
        api.warn("volumetric range setup: %r" % (e,))

    api.update()
    return {"objects": [obj.name], "material": mat.name, "density": float(params["density"]),
            "anisotropy": float(params["anisotropy"]), "center": list(center), "size": size,
            "bbox_m": api.bbox(obj)}
