"""Install this file as a Blender add-on, or use it from Blender in background mode."""
bl_info = {
    "name": "TreeGen Studio", "author": "SamG-Coder and contributors",
    "version": (1, 0, 0), "blender": (4, 3, 0), "category": "Import-Export",
    "location": "File > Import and 3D View > Sidebar > TreeGen",
}
import json
import struct
import sys
import zlib
from io import BytesIO
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler

import bpy
import numpy as np
from bpy_extras.io_utils import ImportHelper

STUDIO = "http://127.0.0.1:47831/blender"


def call_studio(name, **args):
    request = Request(STUDIO+"/call", json.dumps(dict(name=name, args=args)).encode(),
                      {"X-TreeGen": "1", "Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(request, timeout=65) as response:
        data = response.read()
    return data if name in ("treegen_pack", "treegen_nanite") else json.loads(data)


def texture(name, channel, pixels):
    height, width, _ = pixels.shape
    image = bpy.data.images.new(name, width, height, alpha=True)
    image.colorspace_settings.name = "sRGB" if channel == 0 else "Non-Color"
    # Internal byte image data starts on the bottom row. Preserve straight alpha.
    image.alpha_mode = "STRAIGHT" if channel == 0 else "CHANNEL_PACKED"
    image.pixels.foreach_set((pixels.astype(np.float32)/255).ravel())
    image.pack()
    return image


def surface(name, images, opacity):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, connect = mat.node_tree.nodes, mat.node_tree.links.new
    bsdf = next((node for node in nodes if node.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        output = next((node for node in nodes if node.type == "OUTPUT_MATERIAL"), None)
        if output is None:
            output = nodes.new("ShaderNodeOutputMaterial")
        connect(bsdf.outputs["BSDF"], output.inputs["Surface"])

    def add(kind, x, y):
        node = nodes.new("ShaderNode"+kind)
        node.location = (x,y)
        return node
    tint = add("VertexColor",-790,700)
    tint.layer_name = "Tree tint"
    product = add("MixRGB",-420,500)
    product.blend_type = "MULTIPLY"
    product.inputs[0].default_value = 1
    textures = []
    for index, key in enumerate(["albedo","normal","ORM"]):
        sample = add("TexImage",-840,400-320*index)
        sample.image = texture(name+" "+key, index, images[index])
        textures.append(sample)
    connect(textures[0].outputs["Color"], product.inputs[1])
    connect(tint.outputs["Color"], product.inputs[2])
    connect(product.outputs[0], bsdf.inputs["Base Color"])
    normal = add("NormalMap",-410,-100)
    connect(textures[1].outputs["Color"], normal.inputs[1])
    connect(normal.outputs[0], bsdf.inputs["Normal"])
    channels = add("SeparateColor",-445,-410)
    connect(textures[2].outputs["Color"], channels.inputs[0])
    connect(channels.outputs[1], bsdf.inputs["Roughness"])
    connect(channels.outputs[2], bsdf.inputs["Metallic"])
    if name=="leaf":
        cut = add("Math",-450,250)
        cut.operation = "GREATER_THAN"
        cut.inputs[1].default_value = .43
        connect(textures[0].outputs["Alpha"], cut.inputs[0])
        coverage = add("Math",-220,230)
        coverage.operation = "MULTIPLY"
        coverage.inputs[1].default_value = opacity
        connect(cut.outputs[0],coverage.inputs[0])
        connect(coverage.outputs[0],bsdf.inputs["Alpha"])
    return mat


def read_tree(data):
    magic, size = struct.unpack_from("<4sI", data)
    if magic not in (b"TGE1",b"PTT1") or size>1048576:
        raise ValueError("Invalid tree header")
    info = json.loads(data[8:8+size])
    engine = magic == b"TGE1"
    body = data[8+size:]
    if not engine:
        decoder = zlib.decompressobj()
        body = decoder.decompress(body, 512*1024*1024)
        if not decoder.eof or decoder.unused_data:
            raise ValueError("Invalid compressed PTT1 data")
    stream = BytesIO(body)

    def block(n, components, dtype="<f4"):
        length = n * components * np.dtype(dtype).itemsize
        if not (0 < length <= len(body)-stream.tell()):
            raise ValueError("Invalid tree array length")
        return np.frombuffer(stream.read(length), dtype).reshape(n,components)

    def images(maps):
        for item in maps:
            w,h = (item["width"],item["height"]) if engine else item
            if not (0 < w <=4096 and 0 < h <=4096):
                raise ValueError("Invalid map size")
            yield block(w*h,4,"u1").reshape(h,w,4)
    materials = {}
    for m in info.get("materials",[]):
        materials[m["name"]] = (list(images(m["maps"])),m["opacity"])
    parts = []
    for level, lod in enumerate(info["levels"] if engine else [info]):
        for p in lod["parts"]:
            n, name = p["n"], p["name"]
            pos,norm,tint,uv = [block(n,k) for k in (3,3,3,2)]
            wind = block(n,4,"u1") if engine else None
            indices = block(p["i"]//3,3,"<i4")
            if indices.min()<0 or indices.max()>=n:
                raise ValueError("Bad triangle indices")
            if not engine:
                materials[name] = (list(images(p["maps"])),info["recipe"].get("leafOpacity",1))
            parts.append((level,name,pos,norm,tint,uv,wind,indices))
    if stream.read(1):
        raise ValueError("Trailing tree data")
    return info,materials,parts


def grow(data):
    info,maps,parts = read_tree(data)
    spec = info["recipe"]
    collection = bpy.context.collection
    root = bpy.data.objects.new(spec["species"],None)
    root["ProcThreeTree"] = json.dumps(spec)
    root["profile"] = info["profile"]
    collection.objects.link(root)
    materials = {name:surface(name,*values) for name,values in maps.items()}

    def up(a):
        return (a[:,[0,2,1]] * np.array([1,-1,1], dtype=np.float32)).copy(order="C")
    for level,name,p,n,c,uv,wind,faces in parts:
        me = bpy.data.meshes.new(f"{name}_LOD{level}")
        me.from_pydata(up(p).tolist(),[],faces.tolist(),shade_flat=False)
        me.update()
        me.uv_layers.new(name="Tree UV").data.foreach_set("uv",uv[faces.ravel()].ravel())
        tint = me.color_attributes.new("Tree tint","FLOAT_COLOR","POINT")
        rgba = np.ones((len(c),4),np.float32)
        rgba[:,:3] = c
        tint.data.foreach_set("color",rgba.ravel())
        if wind is not None:
            attr = me.attributes.new("Tree wind","FLOAT_COLOR","POINT")
            attr.data.foreach_set("color",(wind.astype(np.float32)/255).ravel())
        me.normals_split_custom_set_from_vertices(up(n))
        me.materials.append(materials[name])
        child = bpy.data.objects.new(me.name,me)
        child.parent = root
        child["ptt_part"] = name
        child.hide_render = child.hide_viewport = level>0
        collection.objects.link(child)
    return root


class TreeGenImport(bpy.types.Operator, ImportHelper):
    bl_label = "TreeGen (.treegen, .ptt)"
    bl_idname = "import_scene.treegen"
    bl_options = {"UNDO"}
    filter_glob: bpy.props.StringProperty(default="*.treegen;*.ptt",options={"HIDDEN"})

    def execute(self, context):
        grow(Path(self.filepath).read_bytes())
        return {"FINISHED"}


class TreeGenFetch(bpy.types.Operator):
    bl_label = "Import current tree"
    bl_idname = "mesh.treegen_fetch"
    bl_options = {"UNDO"}

    def execute(self, context):
        try:
            grow(call_studio("treegen_pack"))
            return {"FINISHED"}
        except Exception as error:
            self.report({"ERROR"},str(error))
            return {"CANCELLED"}


class TreeGenPanel(bpy.types.Panel):
    bl_idname = "TREEGEN_PT_bridge"
    bl_label = "TreeGen Studio"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "TreeGen"

    def draw(self, context):
        self.layout.operator("wm.url_open",text="Open Studio").url=STUDIO
        self.layout.operator(TreeGenFetch.bl_idname)


def menu(self, context):
    self.layout.operator(TreeGenImport.bl_idname)


classes = [TreeGenImport,TreeGenFetch,TreeGenPanel]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_file_import.append(menu)


def unregister():
    bpy.types.TOPBAR_MT_file_import.remove(menu)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__=="__main__":
    if "--" in sys.argv:
        src,dst = sys.argv[sys.argv.index("--")+1:]
        bpy.ops.wm.read_factory_settings(use_empty=True)
        grow(Path(src).read_bytes())
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(dst).resolve()),compress=True)
    else:
        register()
