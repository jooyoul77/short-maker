"""지브리풍 카드+EEVEE NPR 스틸. blender -b -P 이 파일 -- <out_dir> [preview]
산출: <out>/raw_final.png, raw_3d_only.png, raw_layout.png (후처리·시트는 ghibli_card_sheet.py)"""
import bpy, bmesh, math, sys, os
from mathutils import Vector, Euler

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]; PREVIEW = "preview" in argv
CARDS = os.path.join(OUT, "cards")
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
CAM_LOC = Vector((0.5, -9.0, 1.55))


def smooth(a, b, x):
    t = min(1, max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t)


def rx(y): return 0.9 * max(0, (y - 8) / 20) ** 2


def gz(x, y):
    v = smooth(1.8, 9, abs(x - rx(y)))
    far = smooth(10, 28, y)
    return v * (0.2 + 0.15 * math.sin(0.35 * x + 0.2 * y) + 2.0 * far ** 1.5) + 0.04 * max(y - 10, 0) * (1 - v)


# ---------- 재질 ----------
def N(nt, t, **kw):
    n = nt.nodes.new(t)
    for k, v in kw.items(): setattr(n, k, v)
    return n


def haze_mix(nt, col_out, strength=0.75, start=10, end=75):
    g = N(nt, "ShaderNodeNewGeometry"); vm = N(nt, "ShaderNodeVectorMath", operation="DISTANCE")
    vm.inputs[1].default_value = CAM_LOC; nt.links.new(g.outputs["Position"], vm.inputs[0])
    mr = N(nt, "ShaderNodeMapRange"); mr.inputs[1].default_value = start; mr.inputs[2].default_value = end
    mr.inputs[4].default_value = 0.0; mr.inputs[3].default_value = 0.0; mr.inputs[4].default_value = strength
    nt.links.new(vm.outputs["Value"], mr.inputs[0])
    mix = N(nt, "ShaderNodeMix", data_type="RGBA"); mix.inputs[7].default_value = (0.80, 0.88, 0.97, 1)
    nt.links.new(mr.outputs[0], mix.inputs[0]); nt.links.new(col_out, mix.inputs[6])
    return mix.outputs[2]


_mats = {}


def npr(name, color=(0.7, 0.7, 0.7), image=None, wash=0.14, haze=True, emit=0.0):
    if name in _mats: return _mats[name]
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    out = N(nt, "ShaderNodeOutputMaterial")
    if image:
        tx = N(nt, "ShaderNodeTexImage", image=bpy.data.images.load(os.path.join(CARDS, image)), interpolation="Linear")
        base = tx.outputs["Color"]
    else:
        rgb = N(nt, "ShaderNodeRGB"); rgb.outputs[0].default_value = (*color, 1)
        nz = N(nt, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 9; nz.inputs["Detail"].default_value = 4
        tc = N(nt, "ShaderNodeTexCoord"); nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        mx = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); mx.inputs[0].default_value = wash * 2
        w2 = N(nt, "ShaderNodeMapRange"); w2.inputs[3].default_value = 0.8; w2.inputs[4].default_value = 1.05
        nt.links.new(nz.outputs["Fac"], w2.inputs[0])
        wc = N(nt, "ShaderNodeCombineColor"); [nt.links.new(w2.outputs[0], wc.inputs[i]) for i in range(3)]
        nt.links.new(rgb.outputs[0], mx.inputs[6]); nt.links.new(wc.outputs[0], mx.inputs[7]); base = mx.outputs[2]
    df = N(nt, "ShaderNodeBsdfDiffuse"); df.inputs["Color"].default_value = (1, 1, 1, 1)
    s2 = N(nt, "ShaderNodeShaderToRGB"); nt.links.new(df.outputs[0], s2.inputs[0])
    cr = N(nt, "ShaderNodeValToRGB"); cr.color_ramp.interpolation = "LINEAR"
    el = cr.color_ramp.elements; el[0].position = 0.0; el[0].color = (0.60, 0.64, 0.88, 1)
    el[1].position = 0.70; el[1].color = (1.12, 1.04, 0.88, 1)
    a = el.new(0.26); a.color = (0.66, 0.69, 0.90, 1)
    b = el.new(0.34); b.color = (0.93, 0.92, 0.92, 1)
    nt.links.new(s2.outputs[0], cr.inputs[0])
    mul = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); mul.inputs[0].default_value = 1
    nt.links.new(base, mul.inputs[6]); nt.links.new(cr.outputs[0], mul.inputs[7])
    col = haze_mix(nt, mul.outputs[2]) if haze else mul.outputs[2]
    em = N(nt, "ShaderNodeEmission"); nt.links.new(col, em.inputs[0])
    if emit:
        em.inputs[0].default_value = (1, .2, .1, 1); nt.links.new(col, em.inputs[0]); em.inputs[1].default_value = 1
    nt.links.new(em.outputs[0], out.inputs[0]); _mats[name] = m; return m


def glow(name, color):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    em = N(nt, "ShaderNodeEmission"); em.inputs[0].default_value = (*color, 1); em.inputs[1].default_value = 2.0
    out = N(nt, "ShaderNodeOutputMaterial"); nt.links.new(em.outputs[0], out.inputs[0]); return m


# 소녀·나무·덤불 공통 파스텔 햇빛 ColorRamp (card_cards.py TONE_* 와 같은 색온도)
SUN_RAMP = [(0.0, (0.80, 0.86, 0.92, 1)), (0.45, (0.98, 1.0, 0.95, 1)), (0.8, (1.06, 1.04, 0.90, 1))]
SUN_DIR = Vector((0.45, 0.25, 0.85)).normalized()   # 하늘·햇빛이 오는 쪽(+X, 위)


def card_mat(name, image, tint=(1, 1, 1), haze=None, shade=0.0, tone=False):
    key = f"card_{name}_{int(tone)}"
    if key in _mats: return _mats[key]
    m = bpy.data.materials.new(key); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    tx = N(nt, "ShaderNodeTexImage", image=bpy.data.images.load(os.path.join(CARDS, image)), interpolation="Linear")
    tx.extension = "CLIP"
    mx = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); mx.inputs[0].default_value = 1
    mx.inputs[7].default_value = (*tint, 1); nt.links.new(tx.outputs["Color"], mx.inputs[6])
    col = mx.outputs[2]
    if tone:   # 법선(Data Transfer 로 돔 법선 전이) · 햇빛 방향 내적 → 3단 Constant ColorRamp → 곱하기
        gn = N(nt, "ShaderNodeNewGeometry"); dp = N(nt, "ShaderNodeVectorMath", operation="DOT_PRODUCT")
        dp.inputs[1].default_value = SUN_DIR; nt.links.new(gn.outputs["Normal"], dp.inputs[0])
        cr = N(nt, "ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"
        els = cr.color_ramp.elements
        els[0].position, els[0].color = SUN_RAMP[0]; els[1].position, els[1].color = SUN_RAMP[1]
        e3 = els.new(0.8); e3.color = SUN_RAMP[2][1]
        mp = N(nt, "ShaderNodeMapRange"); mp.inputs[1].default_value = -0.4; mp.inputs[2].default_value = 0.9
        nt.links.new(dp.outputs["Value"], mp.inputs[0]); nt.links.new(mp.outputs[0], cr.inputs[0])
        tm = N(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); tm.inputs[0].default_value = 0.55
        nt.links.new(col, tm.inputs[6]); nt.links.new(cr.outputs["Color"], tm.inputs[7]); col = tm.outputs[2]
    if haze: col = haze_mix(nt, col, strength=haze, start=8, end=70)
    em = N(nt, "ShaderNodeEmission"); nt.links.new(col, em.inputs[0])
    tr = N(nt, "ShaderNodeBsdfTransparent"); ms = N(nt, "ShaderNodeMixShader")
    nt.links.new(tx.outputs["Alpha"], ms.inputs[0]); nt.links.new(tr.outputs[0], ms.inputs[1]); nt.links.new(em.outputs[0], ms.inputs[2])
    out = N(nt, "ShaderNodeOutputMaterial"); nt.links.new(ms.outputs[0], out.inputs[0]); _mats[key] = m; return m


# ---------- 컬렉션 ----------
def coll(name):
    c = bpy.data.collections.new(name); sc.collection.children.link(c); return c


C3D, CCARD = coll("props3d"), coll("cards2d")


def link(o, c):
    for u in o.users_collection: u.objects.unlink(o)
    c.objects.link(o); return o


def box(name, loc, size, mat, rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); o.location = loc; o.scale = size; o.rotation_euler = rot; o.data.materials.append(mat)
    C3D.objects.link(o); return o


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), verts=14):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r, depth=h); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); o.location = loc; o.rotation_euler = rot; o.data.materials.append(mat)
    C3D.objects.link(o); return o


def beam(name, p0, p1, th, mat):
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0
    o = box(name, (p0 + p1) / 2, (d.length, th, th), mat); o.rotation_euler = d.to_track_quat("X", "Z").to_euler(); return o


def dome_normals(o, squash=0.55):
    """⑤ Data Transfer: 숨긴 타원체(돔) 법선을 잎 카드에 전이 → 납작한 카드가 덩어리처럼 3단 톤을 받는다."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=1.0)
    pr = bpy.context.active_object; pr.name = o.name + "_domeproxy"
    pr.scale = (o.dimensions.x / 2, o.dimensions.x * squash, max(o.dimensions.z, 0.1) / 2)
    pr.location = o.location + Vector((0, 0.0, o.dimensions.z / 2)); pr.rotation_euler = o.rotation_euler
    pr.hide_render = True; pr.hide_viewport = True
    mod = o.modifiers.new("dome_nrm", "DATA_TRANSFER"); mod.object = pr
    mod.use_loop_data = True; mod.data_types_loops = {"CUSTOM_NORMAL"}; mod.loop_mapping = "POLYINTERP_NEAREST"
    for u in pr.users_collection: u.objects.unlink(pr)
    C3D.objects.link(pr)


def card(name, image, center_bottom, width, tint=(1, 1, 1), yaw=0.0, haze=0.6, flip=False, c=None, tone=False):
    im = bpy.data.images.load(os.path.join(CARDS, image)); aw, ah = im.size
    w, h = width, width * ah / aw
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    v = [bm.verts.new(p) for p in [(-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, 0, h), (-w / 2, 0, h)]]
    f = bm.faces.new(v); uv = bm.loops.layers.uv.new()
    us = [(1, 0), (0, 0), (0, 1), (1, 1)] if flip else [(0, 0), (1, 0), (1, 1), (0, 1)]
    for l, u in zip(f.loops, us): l[uv].uv = u
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); o.location = center_bottom; o.rotation_euler = (0, 0, yaw)
    o.data.materials.append(card_mat(f"{image}_{tint}", image, tint, haze, tone=tone)); o.visible_shadow = False
    (c or CCARD).objects.link(o)
    if tone and image in ("card_bush.png", "card_branch_a.png", "card_branch_b.png"):
        try: dome_normals(o)
        except Exception as e: print("dome_normals skip", name, e)   # 실패해도 평면 법선으로 진행
    return o


# ---------- 땅 ----------
def ground():
    W, L, nx, ny = 30.0, 45.0, 100, 150
    me = bpy.data.meshes.new("ground"); bm = bmesh.new(); uvl = bm.loops.layers.uv.new()
    vs = [[bm.verts.new(((i / nx - .5) * W, (j / ny) * L - 15, gz((i / nx - .5) * W, (j / ny) * L - 15))) for i in range(nx + 1)] for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            f = bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))
            for l in f.loops:
                p = l.vert.co; l[uvl].uv = (p.x / W + .5, (p.y + 15) / L)
    bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new("ground", me); o.data.materials.append(npr("ground", image="card_ground.png", haze=True)); C3D.objects.link(o)


ground()
M = lambda n, c, **k: npr(n, c, **k)
wood, wood2, dark = M("wood", (0.62, 0.46, 0.32)), M("wood2", (0.55, 0.42, 0.34)), M("dark", (0.22, 0.22, 0.28))
yel, blk, wht = M("yellow", (0.98, 0.80, 0.18)), M("black", (0.14, 0.14, 0.18)), M("white", (0.95, 0.94, 0.9))
steel = M("steel", (0.58, 0.60, 0.68)); red = glow("redlamp", (1.0, 0.22, 0.12))
ins = M("insul", (0.55, 0.7, 0.62))

# 철길
for dy in (-0.72, 0.72): box("rail", (0, 8 + dy, 0.12), (30, 0.07, 0.12), steel)
x = -14.8
while x < 14.8:
    if abs(x - rx(8)) > 1.55: box("sleeper", (x, 8, 0.05), (0.26, 2.0, 0.09), wood2)
    x += 0.62

# 건널목 차단기
def barrier(px, direction):
    py = 6.6
    box("bpost", (px, py, 0.65), (0.2, 0.2, 1.3), wht)
    box("blamp", (px, py, 1.45), (0.6, 0.22, 0.4), blk)
    for dx in (-0.14, 0.14):
        cyl("lamp", (px + dx, py - 0.13, 1.45), 0.085, 0.05, red, rot=(math.radians(90), 0, 0))
    seg = 8; L = 2.05
    for i in range(seg):
        x0 = px + direction * (0.15 + L * i / seg); x1 = px + direction * (0.15 + L * (i + 1) / seg)
        box("arm", ((x0 + x1) / 2, py, 1.0), (abs(x1 - x0), 0.09, 0.13), yel if i % 2 == 0 else blk)
barrier(-1.85, 1); barrier(1.95, -1)
# 크로스벅 표지 (건널목 앞)
box("xpole", (2.9, 6.0, 1.3), (0.12, 0.12, 2.6), wood)
for a in (math.radians(35), math.radians(-35)):
    box("xbuck", (2.9, 5.92, 2.45), (1.15, 0.06, 0.2), wht, rot=(0, a, 0))
# 전봇대·전선
POLES = [(4.4, -4.0), (3.9, 5.5), (3.9, 15.0), (3.9, 25.0)]
tops = []
for (px, py) in POLES:
    z0 = gz(px, py); H = 7.0
    cyl("pole", (px, py, z0 + H / 2), 0.13, H, wood, verts=10)
    for k, (zz, ln) in enumerate([(H - 0.45, 1.6), (H - 1.35, 1.2)]):
        box("arm", (px, py, z0 + zz), (ln, 0.1, 0.1), wood)
    pts = []
    for sx in (-0.7, 0.0, 0.7):
        pts.append((px + sx, py, z0 + H - 0.37))
        cyl("ins", (px + sx, py, z0 + H - 0.3), 0.04, 0.14, ins, verts=8)
    tops.append(pts)
for a, b in zip(tops, tops[1:]):
    for p0, p1 in zip(a, b):
        cu = bpy.data.curves.new("w", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.014; cu.bevel_resolution = 1
        sp = cu.splines.new("POLY"); sp.points.add(14)
        for i, pt in enumerate(sp.points):
            t = i / 15; P = Vector(p0).lerp(Vector(p1), t); P.z -= 0.9 * 4 * t * (1 - t) * (1 + (p1[1] - p0[1]) / 30)
            pt.co = (*P, 1)
        o = bpy.data.objects.new("wire", cu); o.data.materials.append(dark); C3D.objects.link(o)
# 가지 따라 첫 전봇대 → 화면 밖으로 이어지는 전선 (카메라 쪽)
# 울타리
fx = lambda y: rx(y) - 3.5
ys = [(-2.5 + i * 1.35) for i in range(21)]
prev = None
for i, y in enumerate(ys):
    x = fx(y) + math.sin(i * 1.7) * 0.08; z = gz(x, y)
    o = box("fpost", (x, y, z + 0.5), (0.13, 0.13, 1.0 + 0.06 * math.sin(i * 2.3)), wood, rot=(0, math.sin(i * 3.1) * 0.05, 0))
    if prev:
        for dz in (0.35, 0.75): beam("frail", (prev[0], prev[1], prev[2] + dz), (x, y, z + dz), 0.06, wood2)
    prev = (x, y, z)

# ---------- 2D 카드 배치 ----------
# 하늘판(뒤)
sky_h = 130 * 2560 / 1440
sky = card("sky", "card_sky.png", (0, 45, 0.0), 130, haze=None, c=CCARD)
sky.location.z = 3.0 - sky_h * 0.38   # 지평선(62%) 을 z≈4 근처에
for ob in (sky,): ob.visible_camera = True
# 풀·덤불 (원경~근경)
for i, (x, y, w, t, fl) in enumerate([(-6.5, 22, 5, (0.9, 1.0, 0.95), 0), (5.5, 20, 6, (1, 1.05, 0.9), 1), (-3.0, 13, 2.6, (1, 1, 0.9), 0), (2.6, 10.5, 2.2, (0.95, 1.05, 0.9), 1),
                                 (5.5, 6.5, 3.0, (1.0, 1.0, 0.92), 0), (-5.5, 7, 3.4, (0.95, 1.0, 1.0), 1), (3.3, 2, 2.4, (1, 1.05, .95), 0), (-4.8, -1, 3.0, (.95, 1, .95), 1),
                                 (-0.5, 24, 6, (.9, .98, .98), 0), (9, 12, 6, (.95, 1, .95), 1), (-9, 14, 6, (.9, 1, .95), 0)]):
    card(f"bush{i}", "card_bush.png", (x, y, gz(x, y) - 0.08), w, tint=t, flip=bool(fl), tone=True)
card("bush_fgR", "card_bush.png", (2.4, -4.2, -0.15), 3.2, tint=(1.05, 1.1, 0.95), haze=0.0, tone=True)
card("bush_fgL", "card_bush.png", (-2.7, -3.4, -0.15), 2.6, tint=(0.95, 1.05, 0.95), haze=0.0, flip=True, tone=True)
# 가지 (근경, 화면 위 모서리)
card("branchA", "card_branch_a.png", (-0.9, -5.1, 3.35), 4.0, haze=0.0, tone=True)
card("branchB", "card_branch_b.png", (1.55, -5.3, 3.0), 2.9, haze=0.0, tone=True)
# 표지판 (3D 기둥 + 알파 카드)
def post_sign(img, x, y, wd, zc, yaw, h_post):
    z0 = gz(x, y); box("spost", (x, y, z0 + h_post / 2), (0.1, 0.1, h_post), wood)
    card("sign_" + img, img, (x, y - 0.1, z0 + zc), wd, yaw=yaw, haze=0.5)
post_sign("card_sign_cross.png", 2.0, 4.6, 1.15, 1.05, math.radians(-14), 1.7)
post_sign("card_sign_mill.png", -3.0 + rx(14), 13, 1.5, 1.45, math.radians(16), 2.0)
card("sign_slow", "card_sign_slow.png", (fx(2.0) + 0.05, 1.9, gz(fx(2.0), 2) + 0.45), 0.85, yaw=math.radians(10), haze=0.3)
# 원경 인물
person = card("person", "card_person.png", (-0.5, 12.5, gz(-0.5, 12.5)), 0.62, haze=0.4, tone=True)


def rig_person_sway(o, nx=8, nz=40):
    """2D 카드를 격자로 재분할 + 정점그룹 가중치(w) + 셰이프키 2개(sin/cos 성분). 발·다리(z<0.38h) 가중치 0."""
    me = o.data; w = max(v.co.x for v in me.vertices) * 2; h = max(v.co.z for v in me.vertices)
    mat = me.materials[0]; nm = me.name
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new()
    g = [[bm.verts.new((((i / nx) - .5) * w, 0, h * j / nz)) for i in range(nx + 1)] for j in range(nz + 1)]
    for j in range(nz):
        for i in range(nx):
            f = bm.faces.new((g[j][i], g[j][i + 1], g[j + 1][i + 1], g[j + 1][i]))
            for l in f.loops: l[uvl].uv = (l.vert.co.x / w + .5, l.vert.co.z / h)
    me2 = bpy.data.meshes.new(nm + "_g"); bm.to_mesh(me2); bm.free(); me2.materials.append(mat); o.data = me2
    vg = o.vertex_groups.new(name="sway")
    o.shape_key_add(name="Basis")
    ka, kb = o.shape_key_add(name="wa", from_mix=False), o.shape_key_add(name="wb", from_mix=False)
    ka.slider_max = kb.slider_max = 1.0; ka.slider_min = kb.slider_min = -1.0
    for v in me2.vertices:
        t = v.co.z / h
        wt = smooth(0.38, 0.55, t) * 0.0 if t < 0.38 else 0.0
        if t >= 0.38 and t < 0.62: wt = 0.55 * smooth(0.38, 0.62, t)      # 치마·옷자락(중하단) 은은히
        elif t >= 0.62 and t < 0.78: wt = 0.15                              # 몸통/어깨 거의 고정
        elif t >= 0.78: wt = 0.15 + 0.85 * smooth(0.78, 1.0, t)            # 머리카락 끝
        if t < 0.38: wt = 0.0
        vg.add([v.index], wt, "REPLACE")
        # 가지·덤불과 같은 +X/-X 바람 방향, 높이에 따라 위상 지연
        k = 9.0; a = 0.035 * w * wt * (1 if v.co.x >= 0 else 1)
        ka.data[v.index].co.x += a * math.sin(k * t) ; kb.data[v.index].co.x += -a * math.cos(k * t)
    return o


rig_person_sway(person)

# ---------- 빛·카메라·렌더 ----------
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sun.data.energy = 3.4; sun.data.angle = math.radians(2.5)
sun.data.color = (1.0, 0.93, 0.80); sc.collection.objects.link(sun)
d = Vector((-5, -2.5, -6)); sun.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
w = bpy.data.worlds.new("w"); w.use_nodes = True; bg = w.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.62, 0.70, 0.95, 1); bg.inputs[1].default_value = 0.5; sc.world = w
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); cam.location = CAM_LOC; cam.rotation_euler = (math.radians(91.2), 0, 0)
cam.data.lens = 28; cam.data.sensor_fit = "HORIZONTAL"; cam.data.shift_y = 0.08; sc.collection.objects.link(cam); sc.camera = cam
r = sc.render; r.engine = "BLENDER_EEVEE"; r.resolution_x, r.resolution_y = (540, 960) if PREVIEW else (1080, 1920); r.film_transparent = False
sc.eevee.taa_render_samples = 16 if PREVIEW else 96
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"
r.image_settings.file_format = "PNG"


def render(name, cams=None):
    sc.render.filepath = os.path.join(OUT, name); bpy.ops.render.render(write_still=True)



def animate_breeze():
    """6초(180f·30fps) 산들바람: 잎 카드 위상별 사인 흔들림 + 구름판 느린 수평 드리프트."""
    sc.frame_start, sc.frame_end = 1, 180; sc.render.fps = 30
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    sky0 = sky.location.x
    for k, o in enumerate(o for o in CCARD.objects if o.name.startswith(("bush", "branch"))):
        base = o.rotation_euler.copy(); ph = k * 1.37
        amp = math.radians(3.5 if o.name.startswith("branch") else 1.5 + (k % 3) * 0.5)
        per = (90, 60, 180)[k % 3]                      # 180 의 약수 -> 끝·처음 이음새 없음
        for f in range(1, 181, 3):
            t = 2 * math.pi * (f - 1) / per + ph
            o.rotation_euler = (base.x + 0.25 * amp * math.sin(t * 0.5 + 1), base.y + amp * math.sin(t), base.z + 0.3 * amp * math.sin(t + .8))
            o.keyframe_insert("rotation_euler", frame=f)
    sa, sb = person.data.shape_keys.key_blocks["wa"], person.data.shape_keys.key_blocks["wb"]
    for f in range(1, 181, 3):                       # 주기 90프레임 = 잎 카드와 같은 박자, 이음새 없음
        t = 2 * math.pi * (f - 1) / 90
        sa.value, sb.value = math.cos(t), math.sin(t)
        sa.keyframe_insert("value", frame=f); sb.keyframe_insert("value", frame=f)
    for f, x in ((1, sky0), (180, sky0 + 130 * 0.03)):   # 폭의 3% 천천히
        sky.location.x = x; sky.keyframe_insert("location", index=0, frame=f)
    os.makedirs(os.path.join(OUT, "breeze_frames"), exist_ok=True)   # 이 빌드엔 FFMPEG 없음 -> PNG 후 ffmpeg 인코딩
    sc.render.filepath = os.path.join(OUT, "breeze_frames", "f_")
    bpy.ops.render.render(animation=True)


if "anim" in argv:
    sc.eevee.taa_render_samples = 16
    animate_breeze(); print("BLENDER_DONE"); sys.exit(0)
render("raw_final.png")
CCARD.hide_render = True; render("raw_3d_only.png"); CCARD.hide_render = False
# 뷰포트식 배치도 (3/4 높은 시점)
lc = bpy.data.objects.new("lcam", bpy.data.cameras.new("lcam")); lc.data.lens = 34
lc.location = (17, -17, 11); lc.rotation_euler = (Vector((0, 7, 2)) - lc.location).to_track_quat("-Z", "Y").to_euler()
sc.collection.objects.link(lc); sc.camera = lc; r.resolution_x, r.resolution_y = (640, 480) if PREVIEW else (1280, 960)
sky.hide_render = True; render("raw_layout.png")
print("BLENDER_DONE")
