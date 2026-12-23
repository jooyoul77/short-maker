"""지브리 2D 툰 셰이딩 로컬 연습(업로드 금지). blender -b -P 이 파일 -- <out_dir>
산출: front/side/angle45 png, main_still.png, sheet(별도 합성)"""
import bpy, bmesh, math, sys, os
from mathutils import Vector

OUT = sys.argv[sys.argv.index("--") + 1]; os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
def N(nt, t, **kw):
    n = nt.nodes.new(t)
    for k, v in kw.items(): setattr(n, k, v)
    return n

# --- 1. 모델링: Cube+Subdiv2 → 절반삭제+Mirror → 팔다리귀 Extrude(원형화) ---
me = bpy.data.meshes.new("body"); ob = bpy.data.objects.new("Mong", me); sc.collection.objects.link(ob)
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=2.0)
bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)  # ≈Subdiv2 해상도
for v in bm.verts: v.co = v.co.normalized() * 1.0; v.co.z *= 0.92   # 둥글게
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().x < -1e-4], context="FACES")
bm.verts.ensure_lookup_table()
for v in bm.verts:
    if abs(v.co.x) < 1e-4: v.co.x = 0
def limb(center, direction, length, radius, taper=0.55, segs=2):
    f = min(bm.faces, key=lambda f: (f.calc_center_median() - Vector(center)).length)
    r = bmesh.ops.inset_region(bm, faces=[f], thickness=radius * 0.35, depth=0)
    f = r.get("faces", [f])[0] if r.get("faces") else f
    cur = f
    for i in range(segs):
        e = bmesh.ops.extrude_face_region(bm, geom=[cur])
        vs = [x for x in e["geom"] if isinstance(x, bmesh.types.BMVert)]
        nf = [x for x in e["geom"] if isinstance(x, bmesh.types.BMFace)][0]
        bmesh.ops.translate(bm, vec=Vector(direction).normalized() * (length / segs), verts=vs)
        c = sum((v.co for v in vs), Vector()) / len(vs)
        for v in vs: v.co = c + (v.co - c) * (taper if i == segs - 1 else 0.9)
        cur = nf
    return cur
limb((0.45, 0.0, 0.95), (0.25, 0, 1), 0.55, 0.28, 0.75)       # 귀
limb((0.95, 0, 0.2), (1, 0, -0.35), 0.45, 0.25, 0.9)          # 팔
limb((0.45, 0.1, -0.95), (0.1, 0, -1), 0.4, 0.3, 0.95)        # 다리
bm.to_mesh(me); bm.free()
mir = ob.modifiers.new("Mirror", "MIRROR"); mir.use_axis[0] = True; mir.use_clip = True; mir.use_mirror_merge = True
sub = ob.modifiers.new("Subsurf", "SUBSURF"); sub.levels = 2; sub.render_levels = 2
for p in me.polygons: p.use_smooth = True
# 배 무늬 흑백 마스크(절차 텍스처 → 이미지로 구움 대신 노드)
# --- 2. 툰 셰이딩 ---
def toon(name, col, belly=False):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    out = N(nt, "ShaderNodeOutputMaterial"); df = N(nt, "ShaderNodeBsdfDiffuse")
    s2 = N(nt, "ShaderNodeShaderToRGB"); cr = N(nt, "ShaderNodeValToRGB")
    cr.color_ramp.interpolation = "CONSTANT"
    cr.color_ramp.elements[0].position = 0.0; cr.color_ramp.elements[0].color = (0.62, 0.66, 0.85, 1)
    cr.color_ramp.elements[1].position = 0.5; cr.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(df.outputs[0], s2.inputs[0])
    bw = N(nt, "ShaderNodeRGB"); bw.outputs[0].default_value = (*col, 1)
    base = bw.outputs[0]
    if belly:   # 흑백 마스크: 배 쪽(앞,아래) 타원 = 1
        tc = N(nt, "ShaderNodeTexCoord"); sp = N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Object"], sp.inputs[0])
        vm = N(nt, "ShaderNodeVectorMath", operation="DISTANCE"); vm.inputs[1].default_value = (0, -0.95, -0.25)
        nt.links.new(tc.outputs["Object"], vm.inputs[0])
        mk = N(nt, "ShaderNodeMapRange"); mk.inputs[1].default_value = 0.62; mk.inputs[2].default_value = 0.66
        mk.inputs[3].default_value = 1; mk.inputs[4].default_value = 0; nt.links.new(vm.outputs["Value"], mk.inputs[0])
        cream = N(nt, "ShaderNodeRGB"); cream.outputs[0].default_value = (0.97, 0.90, 0.72, 1)
        mx = N(nt, "ShaderNodeMix", data_type="RGBA"); nt.links.new(mk.outputs[0], mx.inputs[0])
        nt.links.new(bw.outputs[0], mx.inputs[6]); nt.links.new(cream.outputs[0], mx.inputs[7]); base = mx.outputs[2]
    mul = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); mul.inputs[0].default_value = 1
    nt.links.new(base, mul.inputs[6]); nt.links.new(cr.outputs[0], mul.inputs[7])
    nt.links.new(s2.outputs[0], cr.inputs[0]); nt.links.new(mul.outputs[2], out.inputs[0])
    return m
def flat(name, col):   # 단색 RGB 노드(코/수염/동공)
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    out = N(nt, "ShaderNodeOutputMaterial"); em = N(nt, "ShaderNodeEmission"); rgb = N(nt, "ShaderNodeRGB")
    rgb.outputs[0].default_value = (*col, 1); nt.links.new(rgb.outputs[0], em.inputs[0]); nt.links.new(em.outputs[0], out.inputs[0]); return m
ob.data.materials.append(toon("fur", (0.52, 0.62, 0.45), belly=True))
dark = flat("dark", (0.05, 0.04, 0.05)); white = flat("white", (1, 1, 1)); nose = flat("nose", (0.35, 0.18, 0.15))
def prim(kind, loc, scale, mat, parent=ob, **kw):
    getattr(bpy.ops.mesh, kind)(location=loc, **kw); o = bpy.context.object; o.scale = scale
    o.data.materials.append(mat); bpy.ops.object.shade_smooth(); return o
for sx in (-1, 1):
    prim("primitive_uv_sphere_add", (sx * 0.38, -0.88, 0.28), (0.11, 0.07, 0.14), white, radius=1)
    prim("primitive_uv_sphere_add", (sx * 0.38, -0.93, 0.27), (0.06, 0.05, 0.09), dark, radius=1)
prim("primitive_uv_sphere_add", (0, -0.99, 0.05), (0.09, 0.06, 0.06), nose, radius=1)
# 수염: Curve depth 0.02 + fill caps
for sx in (-1, 1):
    for i, dz in enumerate((0.0, -0.07, -0.14)):
        cu = bpy.data.curves.new("wh", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.02; cu.use_fill_caps = True
        sp = cu.splines.new("BEZIER"); sp.bezier_points.add(1)
        pts = [(sx * 0.22, -0.97, 0.02 + dz), (sx * 0.72, -0.9, 0.08 + dz * 1.6 + 0.05)]
        for bp, p in zip(sp.bezier_points, pts): bp.co = p; bp.handle_left_type = bp.handle_right_type = "AUTO"
        w = bpy.data.objects.new("wh", cu); sc.collection.objects.link(w); cu.materials.append(dark)
# 바닥
bpy.ops.mesh.primitive_plane_add(size=14, location=(0, 0, -1.45)); gnd = bpy.context.object
gnd.data.materials.append(toon("ground", (0.62, 0.72, 0.42)))

# --- 4. 월드: Is Camera Ray → Mix, 조명 Radius 0 ---
w = bpy.data.worlds.new("w"); w.use_nodes = True; nt = w.node_tree; nt.nodes.clear(); sc.world = w
out = N(nt, "ShaderNodeOutputWorld"); lp = N(nt, "ShaderNodeLightPath")
bgc = N(nt, "ShaderNodeBackground"); bgc.inputs[0].default_value = (0.78, 0.90, 0.96, 1); bgc.inputs[1].default_value = 1
bgl = N(nt, "ShaderNodeBackground"); bgl.inputs[0].default_value = (1, 1, 1, 1); bgl.inputs[1].default_value = 0.12
mx = N(nt, "ShaderNodeMixShader")
nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0]); nt.links.new(bgl.outputs[0], mx.inputs[1]); nt.links.new(bgc.outputs[0], mx.inputs[2])
nt.links.new(mx.outputs[0], out.inputs[0])
ld = bpy.data.lights.new("sun", "SUN"); ld.energy = 3.2; ld.angle = 0   # Radius 0
lo = bpy.data.objects.new("sun", ld); sc.collection.objects.link(lo)
lo.rotation_euler = Vector((-0.6, 0.9, -1.0)).to_track_quat("-Z", "Y").to_euler()
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 60
r = sc.render; r.engine = "BLENDER_EEVEE"; r.resolution_x = r.resolution_y = 1080
sc.eevee.taa_render_samples = 32
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"   # Color Management Standard
r.image_settings.file_format = "PNG"

# --- 3. 외곽선: Grease Pencil Scene Line Art + Material Borders ---
lineart_ok = False
try:
    bpy.ops.object.grease_pencil_add(type="LINEART_SCENE", location=(0, 0, 0))
    gp = bpy.context.object
    mod = [m for m in gp.modifiers if m.type.startswith("GREASE_PENCIL_LINEART") or "LINEART" in m.type.upper()][0]
    mod.use_material = True          # Material Borders
    mod.use_contour = True; mod.use_crease = True; mod.use_intersection = False
    mod.source_type = "SCENE"; mod.target_layer = gp.data.layers[0].name
    mod.target_material = gp.data.materials[0] if len(gp.data.materials) else None
    for a in ("thickness","line_thickness","radius","use_overlap_edge_type_support"):
        pass
    print([a for a in dir(mod) if "thick" in a or "radius" in a or "opacity" in a]);
    try:
        tm = gp.modifiers.new('thick', 'GREASE_PENCIL_THICKNESS'); tm.use_uniform_thickness = False; tm.thickness_factor = 3.0
    except Exception as e2: print('THICK FAIL', e2)
    lineart_ok = True
    print("LINEART modifier:", mod.type, "mat_borders=", mod.use_material)
except Exception as e:
    print("LINEART FAIL", repr(e))

def shot(name, loc, tgt=(0, 0, 0)):
    cam.location = loc; cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    r.filepath = os.path.join(OUT, name); bpy.ops.render.render(write_still=True)
shot("front.png", (0, -8.5, 0.3)); shot("side.png", (8.5, 0, 0.3)); shot("angle45.png", (6, -6, 1.2)); shot("main_still.png", (3.6, -7.4, 1.4))
print("DONE lineart_ok=", lineart_ok)
