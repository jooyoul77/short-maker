"""점묘화 파일럿 (스틸 전용). blender -b -P scripts/dot_pointillism_pilot.py -- <src> <outdir>
Geometry Nodes(Instance on Points) + EEVEE. mp4 없음."""
import sys, time, json, math
import bpy, numpy as np

src, out = sys.argv[sys.argv.index("--") + 1:][:2]
W, H = 720, 1280
rng = np.random.default_rng(7)

img = bpy.data.images.load(src)
img.colorspace_settings.name = "Non-Color"
iw, ih = img.size
px = np.array(img.pixels[:], dtype=np.float32).reshape(ih, iw, 4)[::-1, :, :3]  # top-down, sRGB raw
px = np.clip(px, 0, 1)
# 세로 비율 맞춰 중앙 크롭
tw = int(ih * W / H)
if tw < iw:
    x0 = (iw - tw) // 2; px = px[:, x0:x0 + tw]
elif tw > iw:
    th = int(iw * H / W); y0 = (ih - th) // 2; px = px[y0:y0 + th]
ih, iw = px.shape[:2]
lum = px @ np.array([.299, .587, .114], np.float32)

def blur(a, k=2):
    for _ in range(k):
        a = (a + np.roll(a, 1, 0) + np.roll(a, -1, 0) + np.roll(a, 1, 1) + np.roll(a, -1, 1)) / 5
    return a
gy, gx = np.gradient(blur(lum, 2))
edge = np.hypot(gx, gy); edge = np.clip(edge / np.percentile(edge, 98), 0, 1)

def kmeans(data, k, it=12):
    c = data[rng.choice(len(data), k, replace=False)]
    for _ in range(it):
        d = ((data[:, None] - c[None]) ** 2).sum(-1); l = d.argmin(1)
        for i in range(k):
            m = data[l == i]
            if len(m): c[i] = m.mean(0)
    return c
samp = px.reshape(-1, 3)[::37]
pal = kmeans(samp.copy(), 10)
# 파스텔화: 채도 살짝 낮추고 명도 올림
def pastel(c):
    g = c @ np.array([.299, .587, .114], np.float32)
    return np.clip(g[..., None] + (c - g[..., None]) * 0.9 + 0.06, 0, 1)
pal1 = pastel(pal)

def to_lin(c): return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)

def sample_pts(n_cand, prob_fn):
    u = rng.random(n_cand); v = rng.random(n_cand)
    ix = np.minimum((u * iw).astype(int), iw - 1); iy = np.minimum((v * ih).astype(int), ih - 1)
    keep = rng.random(n_cand) < prob_fn(iy, ix)
    return u[keep], v[keep], iy[keep], ix[keep]

def build(name, u, v, z, rad, col_lin, flat):
    me = bpy.data.meshes.new(name)
    n = len(u)
    asp = iw / ih; hh = 10.0; ww = hh * asp
    co = np.stack([(u - .5) * ww, (.5 - v) * hh, z], 1).astype(np.float32)
    me.vertices.add(n); me.vertices.foreach_set("co", co.ravel())
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    a = me.attributes.new("r", "FLOAT", "POINT"); a.data.foreach_set("value", rad.astype(np.float32))
    c = me.attributes.new("col", "FLOAT_COLOR", "POINT")
    c.data.foreach_set("color", np.concatenate([col_lin, np.ones((n, 1))], 1).astype(np.float32).ravel())
    # GN
    ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nd = ng.nodes
    gi = nd.new("NodeGroupInput"); go = nd.new("NodeGroupOutput")
    ico = nd.new("GeometryNodeMeshIcoSphere"); ico.inputs["Subdivisions"].default_value = 2; ico.inputs["Radius"].default_value = 1
    inst = nd.new("GeometryNodeInstanceOnPoints")
    rr = nd.new("GeometryNodeInputNamedAttribute"); rr.data_type = "FLOAT"; rr.inputs["Name"].default_value = "r"
    vec = nd.new("ShaderNodeCombineXYZ")
    ng.links.new(rr.outputs["Attribute"], vec.inputs["X"]); ng.links.new(rr.outputs["Attribute"], vec.inputs["Y"])
    if flat:
        mul = nd.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 0.35
        ng.links.new(rr.outputs["Attribute"], mul.inputs[0]); ng.links.new(mul.outputs[0], vec.inputs["Z"])
    else:
        ng.links.new(rr.outputs["Attribute"], vec.inputs["Z"])
    sm = nd.new("GeometryNodeSetMaterial")
    mat = bpy.data.materials.new(name + "_m"); mat.use_nodes = True
    mt = mat.node_tree; mt.nodes.clear()
    at = mt.nodes.new("ShaderNodeAttribute"); at.attribute_type = "INSTANCER"; at.attribute_name = "col"
    mo = mt.nodes.new("ShaderNodeOutputMaterial")
    if flat:
        sh = mt.nodes.new("ShaderNodeBsdfPrincipled"); sh.inputs["Roughness"].default_value = .55
        mt.links.new(at.outputs["Color"], sh.inputs["Base Color"])
    else:
        sh = mt.nodes.new("ShaderNodeEmission"); sh.inputs["Strength"].default_value = 1.6
        mt.links.new(at.outputs["Color"], sh.inputs["Color"])
    mt.links.new(sh.outputs[0], mo.inputs["Surface"])
    sm.inputs["Material"].default_value = mat
    ng.links.new(gi.outputs[0], inst.inputs["Points"]); ng.links.new(ico.outputs["Mesh"], inst.inputs["Instance"])
    ng.links.new(vec.outputs[0], inst.inputs["Scale"])
    ng.links.new(inst.outputs["Instances"], sm.inputs["Geometry"]); ng.links.new(sm.outputs[0], go.inputs[0])
    md = ob.modifiers.new("gn", "NODES"); md.node_group = ng
    return ob

def clear():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)

def scene_setup(persp, bg):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "Standard"
    w = bpy.data.worlds.new("w"); w.use_nodes = True; sc.world = w
    bgn = w.node_tree.nodes["Background"]; bgn.inputs["Color"].default_value = (*bg, 1); bgn.inputs["Strength"].default_value = 1.0 if not persp else 1.0
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); bpy.context.collection.objects.link(cam); sc.camera = cam
    if persp:
        cam.data.type = "PERSP"; cam.data.lens = 50
        cam.location = (2.2, -3.0, 17.5); cam.rotation_euler = (math.radians(8), math.radians(7), 0)
    else:
        cam.data.type = "ORTHO"; cam.data.ortho_scale = 10.0; cam.location = (0, 0, 20)
    return sc

res = {}
# ---------- 샘플 1: 수채 점묘화 ----------
clear()
sc = scene_setup(False, (0.93, 0.89, 0.80))
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); bpy.context.collection.objects.link(sun)
sun.data.energy = 2.2; sun.rotation_euler = (math.radians(30), math.radians(-25), 0)
w1 = bpy.context.scene.world.node_tree.nodes["Background"]; w1.inputs["Strength"].default_value = 0.0
# 종이 바닥
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -0.2))
pm = bpy.data.materials.new("paper"); pm.use_nodes = True; pm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.84, 0.78, 0.64, 1)
pm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
bpy.context.object.data.materials.append(pm)
sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
sm_px = np.stack([blur(px[..., i], 1) for i in range(3)], -1)
dark = 1 - lum
u, v, iy, ix = sample_pts(700000, lambda y, x: np.clip(0.10 + 0.55 * edge[y, x] + 0.25 * dark[y, x], 0, 1))
c = sm_px[iy, ix]
d = ((c[:, None] - pal1[None]) ** 2).sum(-1); c = pal1[d.argmin(1)]
c = np.clip(c + rng.normal(0, .015, c.shape), 0, 1)
rad = (0.060 * (1.25 - 0.55 * edge[iy, ix]) * rng.uniform(.8, 1.2, len(u)))
z = rng.uniform(0, 0.06, len(u))
n1 = len(u)
build("s1", u, v, z, rad, to_lin(c), True)
t = time.time(); sc.render.filepath = out + "/dot_sample1_pointillism.png"; bpy.ops.render.render(write_still=True)
res["s1"] = {"dots": int(n1), "sec": round(time.time() - t, 1)}

# ---------- 샘플 2: 3D 발광 도트 ----------
clear()
sc = scene_setup(True, (0.012, 0.025, 0.07))
sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
u, v, iy, ix = sample_pts(300000, lambda y, x: np.clip(0.004 + 0.10 * edge[y, x] + 0.025 * lum[y, x] ** 2, 0, 0.9))
c = sm_px[iy, ix]
g = c @ np.array([.299, .587, .114], np.float32)
c = np.clip(g[:, None] + (c - g[:, None]) * 1.5, 0, 1)
c = np.clip(c * (0.35 + 0.5 * (1 - g[:, None])) + np.array([0.0, 0.10, 0.22]) * (1 - g[:, None]), 0, 1)  # 시안/블루 쪽으로 살짝
z = (lum[iy, ix] - 0.5) * 3.0 + rng.normal(0, .08, len(u))
rad = 0.040 * (0.7 + 0.6 * lum[iy, ix]) * rng.uniform(.8, 1.2, len(u))
n2 = len(u)
build("s2", u, v, z, rad, to_lin(c), False)
t = time.time(); sc.render.filepath = out + "/dot_sample2_glow.png"; bpy.ops.render.render(write_still=True)
res["s2"] = {"dots": int(n2), "sec": round(time.time() - t, 1)}
json.dump(res, open(out + "/blender_result.json", "w"))
print("RESULT", res)
