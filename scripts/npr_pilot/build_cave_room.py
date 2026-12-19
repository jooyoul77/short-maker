# 참조: docs/reports/blender_npr_study_pT-AhzMNo-w.md (영상 단계), docs/reports/blender_5_2_node_recipes.md (5.2.6 노드·소켓)
"""동굴 속 아늑한 돌집 — 영상 「블렌더로 지브리 감성 만들기 [NPR]」 제작 순서를 그대로 따라 처음부터 만든다.
사용: blender -b --python build_cave_room.py -- <out.png> <stage> [samples] [res%]
stage(누적): clay | 2a | 2b | 2c | 2d | 2e | 2f | 2g | final
  clay  = 단계1 모델링(0:00~9:09) 무채색 클레이
  2a 툰 3단(10:40) / 2b Voronoi+Noise 경계 깨기·돌 얼룩(10:47) / 2c AO(12:09)
  2d 흰 엣지(11:07)+갈색 외곽선(11:13) / 2e 잎 빌보드·꽃(9:53~10:07) / 2f AI 텍스처(11:44~12:06)
  2g 불꽃 Displace+Noise 흰→노랑·연기(13:36) / final 햇빛 안개+Bloom(14:08)"""
import bpy, bmesh, math, random, sys, os, time
from mathutils import Vector, Matrix
argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]; STAGE = argv[1] if len(argv) > 1 else "final"
SAMPLES = int(argv[2]) if len(argv) > 2 else 48
RES = int(argv[3]) if len(argv) > 3 else 100
ORDER = ["clay", "2a", "2b", "2c", "2d", "2e", "2f", "2g", "final"]
LV = ORDER.index(STAGE)
def on(st): return LV >= ORDER.index(st)
print("STAGE", STAGE, "LV", LV)
TEX = "D:/shared_assets/blender_renders/npr_tex"
SRC = "D:/shared_assets/blender_sources/models"
random.seed(11)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
sc.render.resolution_percentage = RES
sc.eevee.taa_render_samples = SAMPLES
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"

def col(name):
    c = bpy.data.collections.new(name); sc.collection.children.link(c); return c
COL_MAIN = col("scene"); COL_NOLINE = col("no_line")   # no_line: 잔디·바닥·잎·불꽃(외곽선 제외)

def put(o, c=None):
    for uc in list(o.users_collection): uc.objects.unlink(o)
    (c or COL_MAIN).objects.link(o); return o

def mesh_obj(name, bm, c=None):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); put(o, c); return o

def active(o):
    for s in bpy.context.selected_objects: s.select_set(False)
    bpy.context.view_layer.objects.active = o; o.select_set(True)

def apply_scale(o):
    active(o); bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

def smooth(o):
    for p in o.data.polygons: p.use_smooth = True

def box(bm, center, size):
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.LocRotScale(Vector(center), None, Vector(size)))

def rock_tex(name, kind="CLOUDS", scale=0.5):
    t = bpy.data.textures.new(name, kind); t.noise_scale = scale; return t

# =====================================================================
# 머티리얼 (단계2 a~g 가 누적으로 켜진다)
# =====================================================================
MATS = []
def _mix(nt, a, b, blend="MULTIPLY", fac=1.0):
    m = nt.nodes.new("ShaderNodeMix"); m.data_type = "RGBA"; m.blend_type = blend; m.inputs[0].default_value = fac
    for i, s in ((6, a), (7, b)):
        if isinstance(s, tuple): m.inputs[i].default_value = s
        else: nt.links.new(s, m.inputs[i])
    return m

def toon(name, color, tex=None, tile=1.0, stone=False, hue=0.5, sat=1.1):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = nt.nodes.new; L = nt.links.new
    out = N("ShaderNodeOutputMaterial")
    if not on("2a"):                       # 단계1: 무채색 클레이
        d = N("ShaderNodeBsdfDiffuse"); d.inputs[0].default_value = (0.62, 0.62, 0.62, 1)
        L(d.outputs[0], out.inputs[0]); return m
    # (a) [10:40] Diffuse → Shader to RGB → ColorRamp(CONSTANT) 3단
    d = N("ShaderNodeBsdfDiffuse"); s2r = N("ShaderNodeShaderToRGB"); bw = N("ShaderNodeRGBToBW")
    L(d.outputs[0], s2r.inputs[0]); L(s2r.outputs[0], bw.inputs[0])
    fac = bw.outputs[0]
    tc = N("ShaderNodeTexCoord")
    if on("2b"):                           # (b) [10:47] Voronoi+Noise 를 램프 입력에 더해 경계를 붓처럼 흔든다
        nz = N("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 9; nz.inputs["Detail"].default_value = 5
        vo = N("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 7
        L(tc.outputs["Object"], nz.inputs["Vector"]); L(tc.outputs["Object"], vo.inputs["Vector"])
        a1 = N("ShaderNodeMath"); a1.operation = "MULTIPLY_ADD"; L(nz.outputs["Fac"], a1.inputs[0]); a1.inputs[1].default_value = 0.45; L(fac, a1.inputs[2])
        a2 = N("ShaderNodeMath"); a2.operation = "MULTIPLY_ADD"; L(vo.outputs["Distance"], a2.inputs[0]); a2.inputs[1].default_value = -0.25; L(a1.outputs[0], a2.inputs[2])
        a3 = N("ShaderNodeMath"); a3.operation = "SUBTRACT"; L(a2.outputs[0], a3.inputs[0]); a3.inputs[1].default_value = 0.12
        fac = a3.outputs[0]
    ramp = N("ShaderNodeValToRGB"); ramp.color_ramp.interpolation = "CONSTANT"; el = ramp.color_ramp.elements
    el[0].position = 0.0; el[0].color = (0.50, 0.42, 0.72, 1)     # 그림자: 보라
    el[1].position = 0.28; el[1].color = (0.93, 0.86, 0.80, 1)    # 중간
    e3 = el.new(0.62); e3.color = (1.0, 0.97, 0.88, 1)             # 하이라이트: 크림
    L(fac, ramp.inputs[0])
    # 바탕색: (f) AI 텍스처 / 그 전엔 단색
    if on("2f") and tex:
        mp = N("ShaderNodeMapping"); mp.inputs[3].default_value = (tile, tile, tile); L(tc.outputs["Object"], mp.inputs[0])
        im = N("ShaderNodeTexImage"); im.image = bpy.data.images.load(f"{TEX}/{tex}.png", check_existing=True)
        im.projection = "BOX"; im.projection_blend = 0.3; im.extension = "MIRROR"; L(mp.outputs[0], im.inputs[0])
        hs = N("ShaderNodeHueSaturation"); hs.inputs["Hue"].default_value = hue; hs.inputs["Saturation"].default_value = sat
        L(im.outputs[0], hs.inputs["Color"])
        base = _mix(nt, hs.outputs[0], color, "MIX", 0.25).outputs[2]
    else:
        base = color
    if stone and on("2b"):                 # (b) 돌·아궁이 얼룩: Voronoi 셀 색을 두 톤으로
        vs = N("ShaderNodeTexVoronoi"); vs.inputs["Scale"].default_value = 3.5; L(tc.outputs["Object"], vs.inputs["Vector"])
        r2 = N("ShaderNodeValToRGB"); r2.color_ramp.interpolation = "CONSTANT"
        r2.color_ramp.elements[0].color = (0.80, 0.76, 0.86, 1); r2.color_ramp.elements[1].position = 0.45; r2.color_ramp.elements[1].color = (1, 1, 1, 1)
        L(vs.outputs["Distance"], r2.inputs[0])
        base = _mix(nt, base, r2.outputs[0], "MULTIPLY", 1.0).outputs[2]
    col_ = _mix(nt, ramp.outputs[0], base, "MULTIPLY", 1.0).outputs[2]
    if on("2c"):                           # (c) [12:09] AO 를 곱한다
        ao = N("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.6
        g = N("ShaderNodeGamma"); g.inputs[1].default_value = 1.8; L(ao.outputs["Color"], g.inputs[0])
        tint = _mix(nt, g.outputs[0], (0.62, 0.52, 0.80, 1), "SCREEN", 0.35)   # AO 그림자를 회색 대신 보라 쪽으로
        col_ = _mix(nt, col_, tint.outputs[2], "MULTIPLY", 1.0).outputs[2]
    em = N("ShaderNodeEmission"); L(col_, em.inputs[0]); L(em.outputs[0], out.inputs[0])
    return m

def emit(name, color, strength):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    if not on("2a"):
        d = nt.nodes.new("ShaderNodeBsdfDiffuse"); d.inputs[0].default_value = (0.62, 0.62, 0.62, 1); nt.links.new(d.outputs[0], o.inputs[0]); return m
    e = nt.nodes.new("ShaderNodeEmission"); e.inputs[0].default_value = color; e.inputs[1].default_value = strength
    nt.links.new(e.outputs[0], o.inputs[0]); return m

def paint(o, m):
    o.data.materials.clear(); o.data.materials.append(m)

M = dict(
    stone=toon("stone", (0.78, 0.70, 0.62, 1), "cave_stone", 0.45, stone=True),
    wall=toon("wall", (0.86, 0.78, 0.66, 1), "cave_stone", 0.6, stone=True, sat=0.9),
    oven=toon("oven", (0.92, 0.80, 0.64, 1), "cave_plaster", 1.2, stone=True),
    ground=toon("ground", (0.80, 0.64, 0.44, 1), "cave_ground", 0.35),
    floor=toon("floor", (0.74, 0.52, 0.36, 1), "wood", 0.6),
    wood=toon("wood", (0.70, 0.48, 0.32, 1), "wood", 1.0),
    grass=toon("grass", (0.55, 0.68, 0.36, 1), "cave_grass", 1.5, sat=0.8),
    quilt=toon("quilt", (0.90, 0.55, 0.42, 1), "cave_quilt", 0.9, sat=1.0),
    linen=toon("linen", (0.96, 0.92, 0.84, 1), "fabric", 1.5, sat=0.5),
    rope=toon("rope", (0.72, 0.58, 0.40, 1)),
    straw=toon("straw", (0.92, 0.76, 0.42, 1), "cave_grass", 2.0, hue=0.42, sat=0.5),
    paper=toon("paper", (0.97, 0.91, 0.78, 1), "cave_plaster", 3.0),
    feather_w=toon("feather_w", (0.97, 0.95, 0.90, 1)), feather_t=toon("feather_t", (0.55, 0.72, 0.74, 1)),
    feather_o=toon("feather_o", (0.92, 0.62, 0.38, 1)),
)
BOOK_M = [toon(f"book{i}", c, "cave_book", 3.0, hue=h) for i, (c, h) in enumerate([
    ((0.70, 0.30, 0.26, 1), 0.5), ((0.30, 0.46, 0.52, 1), 0.0), ((0.80, 0.62, 0.30, 1), 0.62),
    ((0.42, 0.52, 0.34, 1), 0.82), ((0.55, 0.36, 0.52, 1), 0.2)])]
POT_M = [toon(f"potion{i}", c) for i, c in enumerate([(0.55, 0.78, 0.70, 1), (0.86, 0.50, 0.58, 1), (0.62, 0.58, 0.88, 1), (0.95, 0.78, 0.40, 1)])]

# =====================================================================
# 단계1 모델링 (영상 0:00~9:09)
# =====================================================================
def stage1_blockout():
    """[0:18] 바닥 + 큐브 돌벽, [Bridge Edge Loops] 아치 입구, [Wireframe] 아치 테두리, 앞마당."""
    # 바닥(앞마당) — 잔디 밀도용으로 촘촘한 그리드
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=90, y_subdivisions=90, size=1, location=(0, -3.0, 0))
    g = bpy.context.object; g.name = "yard"; g.scale = (16, 14, 1); apply_scale(g); put(g, COL_NOLINE); paint(g, M["ground"])
    # [vertex paint 대용] Color Attribute 'grass_density': 동굴 안·입구 길은 0, 마당 가장자리일수록 1
    ca = g.data.color_attributes.new("grass_density", "FLOAT_COLOR", "POINT")
    for i, v in enumerate(g.data.vertices):
        x, y = v.co.x, v.co.y - 3.0
        if y > -0.35: d = 0.0                                  # 동굴 안/벽 밑
        else:
            path = max(0.0, 1.0 - abs(x + 0.12 * math.sin(y * 1.3)) / 0.85)   # 입구에서 뻗은 흙길
            d = max(0.0, 1.0 - path * 1.6) * min(1.0, (-0.35 - y) / 0.6)
            d *= 0.65 + 0.35 * math.sin(x * 2.1 + y * 1.7)
        ca.data[i].color = (d, d, d, 1)
    # 동굴 안 나무 바닥
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 1.7, 0.01)); fl = bpy.context.object; fl.name = "room_floor"
    fl.scale = (4.4, 3.4, 1); apply_scale(fl); put(fl, COL_NOLINE); paint(fl, M["floor"])

    # ---- 정면 돌벽: 바깥 U 와 아치 U 두 엣지 체인을 Bridge Edge Loops 로 잇는다 ----
    def u_chain(pts_fn, n):
        return [pts_fn(i / n) for i in range(n + 1)]
    R, SPR = 0.8, 1.6                      # 아치 반지름·기둥 높이 (163cm 더미가 여유 있게 들어가는 2.4m)
    def inner(t):
        Ls = [SPR, math.pi * R, SPR]; tot = sum(Ls); s = t * tot
        if s < Ls[0]: return Vector((-R, 0, s))
        s -= Ls[0]
        if s < Ls[1]: a = math.pi - s / R; return Vector((R * math.cos(a), 0, SPR + R * math.sin(a)))
        s -= Ls[1]; return Vector((R, 0, SPR - s))
    W2, HT = 3.2, 4.4
    def outer(t):
        Ls = [HT, 2 * W2, HT]; tot = sum(Ls); s = t * tot
        if s < Ls[0]: return Vector((-W2, 0, s))
        s -= Ls[0]
        if s < Ls[1]: return Vector((-W2 + s, 0, HT))
        s -= Ls[1]; return Vector((W2, 0, HT - s))
    NSEG = 56
    bm = bmesh.new()
    for fn in (inner, outer):
        vs = [bm.verts.new(p) for p in u_chain(fn, NSEG)]
        for a, b in zip(vs, vs[1:]): bm.edges.new((a, b))
    fac = mesh_obj("facade", bm)
    active(fac); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    try:
        bpy.ops.mesh.bridge_edge_loops(number_cuts=12, interpolation="LINEAR"); print("bridge_edge_loops ok")
    except Exception as e:
        print("bridge fail", e)
    bpy.ops.object.mode_set(mode="OBJECT"); print("facade faces", len(fac.data.polygons))
    s = fac.modifiers.new("solid", "SOLIDIFY"); s.thickness = 0.5; s.offset = 0.0
    fac.modifiers.new("sub", "SUBSURF").levels = 2
    dp = fac.modifiers.new("rock", "DISPLACE"); dp.texture = rock_tex("facade_t", "CLOUDS", 0.45); dp.strength = 0.16; dp.texture_coords = "GLOBAL"
    smooth(fac); paint(fac, M["stone"])

    # ---- 아치 테두리: 아치 U 를 바깥으로 0.2 띄운 띠 → Wireframe 모디로 돌 테두리 ----
    bm = bmesh.new(); n = 26
    a_in = [inner(i / n) for i in range(n + 1)]
    def off(p):
        if p.z <= SPR: return Vector((p.x + math.copysign(0.22, p.x), 0, p.z))
        d = Vector((p.x, 0, p.z - SPR)).normalized(); return p + d * 0.22
    v1 = [bm.verts.new(p) for p in a_in]; v2 = [bm.verts.new(off(p)) for p in a_in]
    for i in range(n): bm.faces.new((v1[i], v1[i + 1], v2[i + 1], v2[i]))
    trim = mesh_obj("arch_trim", bm); trim.location.y = -0.36
    w = trim.modifiers.new("wire", "WIREFRAME"); w.thickness = 0.07; w.use_even_offset = True
    bv = trim.modifiers.new("bev", "BEVEL"); bv.width = 0.015; bv.segments = 2
    paint(trim, M["wood"])

    # ---- 언덕(동굴 바위 덩어리): 변형 구 + Boolean 으로 방 자리 파내기 ----
    bpy.ops.mesh.primitive_uv_sphere_add(segments=72, radius=1, ring_count=36, location=(0, 2.6, -0.6))
    hill = bpy.context.object; hill.name = "hill"; hill.scale = (6.0, 3.2, 6.0); apply_scale(hill)
    hill.modifiers.new("sub", "SUBSURF").levels = 1
    d2 = hill.modifiers.new("rock", "DISPLACE"); d2.texture = rock_tex("hill_t", "CLOUDS", 0.9); d2.strength = 0.6; d2.texture_coords = "GLOBAL"
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.6, 1.0)); cut = bpy.context.object; cut.scale = (4.7, 7.2, 4.2); cut.hide_render = True; cut.hide_viewport = True
    b = hill.modifiers.new("cave", "BOOLEAN"); b.operation = "DIFFERENCE"; b.object = cut; b.solver = "EXACT"
    smooth(hill); paint(hill, M["stone"])

    # ---- 방 안쪽 벽(큐브를 뒤집어 안쪽 면만, 앞면 삭제) ----
    bm = bmesh.new(); box(bm, (0, 1.75, 1.5), (4.4, 3.5, 3.0))
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().y < 0.1], context="FACES")
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=14, use_grid_fill=True)
    room = mesh_obj("room", bm)
    d3 = room.modifiers.new("rock", "DISPLACE"); d3.texture = rock_tex("room_t", "CLOUDS", 0.6); d3.strength = 0.10; d3.texture_coords = "GLOBAL"
    smooth(room); paint(room, M["wall"])

def stage1_dummy():
    """[2:00] 163cm 더미로 스케일 기준 (클레이 단계에서만 보인다)."""
    bpy.ops.mesh.primitive_cylinder_add(radius=0.17, depth=1.38, location=(-1.45, -1.2, 0.69)); b = bpy.context.object
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.125, location=(-1.45, -1.2, 1.505)); h = bpy.context.object
    for o in (b, h):
        o.name = "dummy_163cm"; smooth(o); paint(o, M["linen"]); o.hide_render = on("2a")

def stage1_grass():
    """[1:20] 잎 한 장(잔디 카드) → Scatter. Geometry Nodes 로 Color Attribute 밀도에 따라 뿌린다."""
    bm = bmesh.new()
    for k in range(7):
        a = k / 7 * math.tau + random.uniform(-0.3, 0.3); h = random.uniform(0.14, 0.26); lean = random.uniform(0.04, 0.10); w = 0.016
        dx, dy = math.cos(a), math.sin(a); px, py = -dy * w, dx * w
        v = [bm.verts.new((px, py, 0)), bm.verts.new((-px, -py, 0)), bm.verts.new((dx * lean, dy * lean, h))]
        bm.faces.new(v)
    tuft = mesh_obj("grass_card", bm, COL_NOLINE); paint(tuft, M["grass"]); tuft.hide_render = True; tuft.location = (0, 0, -5)
    yard = bpy.data.objects["yard"]
    ng = bpy.data.node_groups.new("grass_scatter", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes.new; L = ng.links.new
    gi = N("NodeGroupInput"); go = N("NodeGroupOutput")
    dist = N("GeometryNodeDistributePointsOnFaces")
    att = N("GeometryNodeInputNamedAttribute"); att.data_type = "FLOAT"; att.inputs["Name"].default_value = "grass_density"
    mul = N("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 55.0
    def out_of(node, typ):
        return [s for s in node.outputs if s.enabled and s.type == typ][0]
    L(out_of(att, "VALUE"), mul.inputs[0]); L(gi.outputs[0], dist.inputs["Mesh"]); L(mul.outputs[0], dist.inputs["Density"])
    inst = N("GeometryNodeInstanceOnPoints"); oi = N("GeometryNodeObjectInfo"); oi.inputs["Object"].default_value = tuft
    rv = N("FunctionNodeRandomValue"); rv.data_type = "FLOAT_VECTOR"
    vin = [s for s in rv.inputs if s.type == "VECTOR"]; vin[0].default_value = (0, 0, 0); vin[1].default_value = (0.25, 0.25, math.tau)
    rs = N("FunctionNodeRandomValue"); rs.data_type = "FLOAT"
    fin = [s for s in rs.inputs if s.type == "VALUE" and s.enabled]; fin[0].default_value = 0.55; fin[1].default_value = 1.35
    L(dist.outputs["Points"], inst.inputs["Points"]); L(oi.outputs["Geometry"], inst.inputs["Instance"])
    L(out_of(rv, "VECTOR"), inst.inputs["Rotation"]); L(out_of(rs, "VALUE"), inst.inputs["Scale"])
    j = N("GeometryNodeJoinGeometry"); L(gi.outputs[0], j.inputs[0]); L(inst.outputs[0], j.inputs[0]); L(j.outputs[0], go.inputs[0])
    md = yard.modifiers.new("scatter", "NODES"); md.node_group = ng

def stage1_rocks():
    """[3:30] 돌: Subsurf + Displace 로 변형한 구를 무더기로 배치."""
    piles = [((-2.0, -1.4), 7, 0.35), ((2.15, -0.9), 6, 0.42), ((-0.95, -0.55), 3, 0.22), ((1.1, -2.6), 3, 0.18), ((-2.6, -3.2), 4, 0.3)]
    for pi, ((cx, cy), n, s) in enumerate(piles):
        for k in range(n):
            r = s * random.uniform(0.45, 1.0)
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1, location=(cx + random.uniform(-s, s) * 1.2, cy + random.uniform(-s, s), r * 0.45))
            o = bpy.context.object; o.name = f"rock{pi}_{k}"; o.scale = (r * random.uniform(1.0, 1.5), r * random.uniform(0.9, 1.3), r * random.uniform(0.6, 0.9))
            o.rotation_euler[2] = random.uniform(0, math.tau); apply_scale(o)
            o.modifiers.new("sub", "SUBSURF").levels = 2
            d = o.modifiers.new("dis", "DISPLACE"); d.texture = rock_tex(f"rk{pi}{k}", "VORONOI", 0.35); d.strength = r * 0.25; d.texture_coords = "GLOBAL"
            smooth(o); paint(o, M["stone"]); put(o)
        if pi == 1:   # 큰 무더기 위에 작은 돌 하나 더 쌓기
            pass

def stage1_bed():
    """[4:00] 침대: 반쪽 모델 + Mirror + Bevel + Subsurf. 베개는 Cloth Pressure, 이불은 Cloth 로 덮는다."""
    bm = bmesh.new()
    box(bm, (0.50, 0, 0.28), (0.10, 2.1, 0.20))          # 옆 레일
    box(bm, (0.50, 1.0, 0.48), (0.10, 0.10, 0.96))       # 머리 기둥
    box(bm, (0.50, -1.0, 0.32), (0.10, 0.10, 0.64))      # 발 기둥
    box(bm, (0.25, 1.0, 0.62), (0.50, 0.06, 0.48))       # 머리판
    box(bm, (0.25, -1.0, 0.44), (0.50, 0.06, 0.24))      # 발판
    box(bm, (0.25, 0, 0.22), (0.50, 2.0, 0.08))          # 바닥판
    bed = mesh_obj("bed_frame", bm); bed.location = (1.22, 1.85, 0)
    mi = bed.modifiers.new("mirror", "MIRROR"); mi.use_axis[0] = True; mi.use_clip = True; mi.merge_threshold = 0.001
    bv = bed.modifiers.new("bevel", "BEVEL"); bv.width = 0.025; bv.segments = 2; bv.limit_method = "ANGLE"
    bed.modifiers.new("sub", "SUBSURF").levels = 1; smooth(bed); paint(bed, M["wood"])
    bpy.ops.mesh.primitive_cube_add(size=1, location=(1.22, 1.85, 0.36)); mat = bpy.context.object; mat.name = "mattress"
    mat.scale = (0.96, 1.92, 0.16); apply_scale(mat)
    b2 = mat.modifiers.new("bevel", "BEVEL"); b2.width = 0.05; b2.segments = 3
    mat.modifiers.new("sub", "SUBSURF").levels = 1; smooth(mat); paint(mat, M["linen"])
    mat.modifiers.new("col", "COLLISION"); bed.modifiers.new("col", "COLLISION")
    # 베개: 잘게 나눈 큐브 + Cloth(Pressure) 로 부풀림
    bm = bmesh.new(); box(bm, (0, 0, 0), (0.62, 0.34, 0.08))
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=7, use_grid_fill=True)
    pil = mesh_obj("pillow", bm); pil.location = (1.22, 2.5, 0.53)
    cm = pil.modifiers.new("cloth", "CLOTH"); st = cm.settings
    st.use_pressure = True; st.uniform_pressure_force = 6.0; st.effector_weights.gravity = 0.0; st.quality = 6
    cm.point_cache.frame_start = 1; cm.point_cache.frame_end = 30
    pil.modifiers.new("sub", "SUBSURF").levels = 1; smooth(pil); paint(pil, M["linen"])
    # 이불: 평면 + Cloth 로 매트리스 위에 떨어뜨림
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=36, y_subdivisions=44, size=1, location=(1.22, 1.55, 0.62))
    bl = bpy.context.object; bl.name = "blanket"; bl.scale = (1.36, 1.6, 1); apply_scale(bl)
    cm2 = bl.modifiers.new("cloth", "CLOTH"); cm2.settings.quality = 6; cm2.settings.mass = 0.25
    cm2.collision_settings.distance_min = 0.008; cm2.point_cache.frame_start = 1; cm2.point_cache.frame_end = 30
    so = bl.modifiers.new("solid", "SOLIDIFY"); so.thickness = 0.025
    bl.modifiers.new("sub", "SUBSURF").levels = 1; smooth(bl); paint(bl, M["quilt"])

def stage1_hearth():
    """[5:30] 아궁이: 반단면 프로필을 Spin(300°, 입구 60° 열림) + Solidify + Subsurf, 안에 장작."""
    prof = [(0.58, 0.0), (0.60, 0.28), (0.55, 0.52), (0.44, 0.72), (0.28, 0.86), (0.14, 0.92)]
    bm = bmesh.new(); vs = [bm.verts.new((r, 0, z)) for r, z in prof]
    es = [bm.edges.new((a, b)) for a, b in zip(vs, vs[1:])]
    bmesh.ops.spin(bm, geom=vs + es, cent=(0, 0, 0), axis=(0, 0, 1), angle=math.radians(300), steps=30)
    ov = mesh_obj("hearth", bm); ov.location = (-0.85, 2.7, 0.0); ov.rotation_euler[2] = math.radians(-60 + 180 + 60)
    s = ov.modifiers.new("solid", "SOLIDIFY"); s.thickness = 0.07
    ov.modifiers.new("sub", "SUBSURF").levels = 2
    d = ov.modifiers.new("dis", "DISPLACE"); d.texture = rock_tex("oven_t", "CLOUDS", 0.25); d.strength = 0.03
    smooth(ov); paint(ov, M["oven"])
    # 굴뚝 대신 위로 뚫린 구멍. 장작 3개
    for k, (rx, rz) in enumerate([(80, 20), (80, -25), (95, 85)]):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.045, depth=0.62, vertices=12, location=(-0.85, 2.62, 0.07 + 0.04 * (k == 2)),
                                            rotation=(math.radians(rx), 0, math.radians(rz)))
        lg = bpy.context.object; lg.name = f"log{k}"; lg.modifiers.new("b", "BEVEL").width = 0.01; paint(lg, M["wood"])
    # 장작더미(아궁이 옆)
    for k in range(6):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.05, depth=0.5, vertices=12, location=(-1.65 + (k % 3) * 0.105, 2.2, 0.05 + (k // 3) * 0.09),
                                            rotation=(math.radians(90), 0, 0))
        paint(bpy.context.object, M["wood"])

def stage1_fire_placeholder():
    """불꽃 자리(단계 2g 전까지는 단순 발광체)."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1, location=(-0.85, 2.64, 0.22))
    f = bpy.context.object; f.name = "fire"; f.scale = (0.17, 0.15, 0.30); put(f, COL_NOLINE)
    paint(f, emit("fire_flat", (1.0, 0.62, 0.22, 1), 4.0)); smooth(f); return f

def stage1_shelf():
    """[6:30] 책장 + 책: 책 한 권 → Array → 낱권 분리 → 랜덤 트랜스폼."""
    X0, Y0, W, D, H = 0.42, 3.22, 1.05, 0.30, 1.95
    bm = bmesh.new()
    for sx in (-1, 1): box(bm, (sx * W / 2, 0, H / 2), (0.04, D, H))
    for z in (0.04, 0.50, 0.96, 1.42, 1.93): box(bm, (0, 0, z), (W, D, 0.035))
    box(bm, (0, D / 2 - 0.01, H / 2), (W, 0.02, H))
    sh = mesh_obj("shelf", bm); sh.location = (X0, Y0, 0); sh.modifiers.new("b", "BEVEL").width = 0.008; paint(sh, M["wood"])
    for row, z in enumerate((0.52, 0.98, 1.44)):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(X0 - W / 2 + 0.06, Y0 - 0.02, z + 0.12))
        bk = bpy.context.object; bk.name = f"books{row}"; bk.scale = (0.045, 0.2, 0.24); apply_scale(bk)
        ar = bk.modifiers.new("arr", "ARRAY"); ar.count = 15 - row * 2; ar.relative_offset_displace = (1.25, 0, 0)
        active(bk); bpy.ops.object.modifier_apply(modifier="arr")
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.mesh.separate(type="LOOSE"); bpy.ops.object.mode_set(mode="OBJECT")
        parts = [o for o in bpy.context.selected_objects]
        for o in parts:
            active(o); bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY")
        for k, o in enumerate(sorted(parts, key=lambda o: o.location.x)):
            sz = random.uniform(0.75, 1.15); o.scale = (random.uniform(0.8, 1.3), random.uniform(0.85, 1.0), sz)
            o.location.z = z + 0.12 * sz
            if random.random() < 0.18: o.rotation_euler[1] = math.radians(random.uniform(8, 18)) * random.choice((-1, 1))
            paint(o, random.choice(BOOK_M)); o.modifiers.new("b", "BEVEL").width = 0.006
    # 물약병: 프로필 Spin 360°
    def bottle(loc, s, m):
        prof = [(0.0, 0), (0.05, 0), (0.06, 0.03), (0.06, 0.07), (0.045, 0.1), (0.018, 0.12), (0.018, 0.16), (0.024, 0.17)]
        bm = bmesh.new(); vs = [bm.verts.new((r * s, 0, z * s)) for r, z in prof]; es = [bm.edges.new((a, b)) for a, b in zip(vs, vs[1:])]
        bmesh.ops.spin(bm, geom=vs + es, cent=(0, 0, 0), axis=(0, 0, 1), angle=math.tau, steps=24)
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-4)
        o = mesh_obj("potion", bm); o.location = loc; o.modifiers.new("sub", "SUBSURF").levels = 1; smooth(o); paint(o, m)
        bpy.ops.mesh.primitive_cylinder_add(radius=0.02 * s, depth=0.03 * s, location=(loc[0], loc[1], loc[2] + 0.18 * s)); paint(bpy.context.object, M["wood"])
    for k in range(5): bottle((X0 - 0.38 + k * 0.17, Y0 - 0.04, 1.955), random.uniform(0.9, 1.4), POT_M[k % 4])
    for k in range(3): bottle((X0 - 0.3 + k * 0.2, Y0 - 0.03, 0.06), random.uniform(1.1, 1.6), POT_M[(k + 1) % 4])

def stage1_props():
    """바구니+두루마리, 천장 줄(Catenary 곡선)+깃털, 빗자루, 랜턴(에셋)."""
    # 바구니: 원통 → 윗면 삭제 → Solidify. 두루마리 꽂기
    bpy.ops.mesh.primitive_cylinder_add(radius=0.2, depth=0.26, vertices=28, location=(-0.15, 2.35, 0.13))
    bk = bpy.context.object; bk.name = "basket"
    bm = bmesh.new(); bm.from_mesh(bk.data); bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z > 0.9], context="FACES")
    for v in bm.verts:
        if v.co.z > 0: v.co.x *= 1.18; v.co.y *= 1.18
    bm.to_mesh(bk.data); bm.free()
    bk.modifiers.new("s", "SOLIDIFY").thickness = 0.02; bk.modifiers.new("sub", "SUBSURF").levels = 1; smooth(bk); paint(bk, M["straw"])
    for k in range(5):
        a = k / 5 * math.tau
        bpy.ops.mesh.primitive_cylinder_add(radius=0.035, depth=0.5, vertices=16, location=(-0.15 + 0.08 * math.cos(a), 2.35 + 0.08 * math.sin(a), 0.3),
                                            rotation=(math.radians(10 * math.sin(a)), math.radians(12 * math.cos(a)), 0))
        sc_ = bpy.context.object; sc_.name = "scroll"; paint(sc_, M["paper"])
        bpy.ops.mesh.primitive_torus_add(major_radius=0.037, minor_radius=0.006, location=sc_.location, rotation=sc_.rotation_euler); paint(bpy.context.object, M["quilt"])
    for k in range(2):   # 바닥에 굴러다니는 두루마리
        bpy.ops.mesh.primitive_cylinder_add(radius=0.04, depth=0.45, vertices=16, location=(0.15 + k * 0.12, 1.2 + k * 0.25, 0.05), rotation=(0, math.radians(90), math.radians(30 + 40 * k)))
        paint(bpy.context.object, M["paper"])
    # 천장에 매단 줄: 현수선 y = a·cosh(x/a)
    cu = bpy.data.curves.new("rope", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.009
    sp = cu.splines.new("POLY"); n = 24; a = 2.2; x0, x1, ztop = -1.5, 1.5, 2.55
    sp.points.add(n)
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n; z = ztop - (a * math.cosh(x / a) - a * math.cosh(x1 / a)) * -1
        z = ztop + a * (math.cosh(x / a) - math.cosh(x1 / a)) * 1.0
        sp.points[i].co = (x, 0.45, z, 1)
    rope = bpy.data.objects.new("rope", cu); put(rope); rope.data.materials.append(M["rope"])
    # 깃털: 타원 평면(원 채우기) + 중앙깃
    for k in range(9):
        x = x0 + 0.3 + k * (x1 - x0 - 0.6) / 8; z = ztop + a * (math.cosh(x / a) - math.cosh(x1 / a))
        L = random.uniform(0.16, 0.24)
        bpy.ops.mesh.primitive_circle_add(vertices=20, radius=1, fill_type="NGON", location=(x, 0.45, z - L * 0.55), rotation=(math.radians(90), 0, math.radians(random.uniform(-25, 25))))
        f = bpy.context.object; f.name = "feather"; f.scale = (L * 0.22, L * 0.5, 1); f.rotation_euler[1] = math.radians(random.uniform(-15, 15))
        paint(f, random.choice([M["feather_w"], M["feather_t"], M["feather_o"]]))
        bpy.ops.mesh.primitive_cylinder_add(radius=0.003, depth=L * 1.1, location=(x, 0.44, z - L * 0.55), rotation=(0, f.rotation_euler[1], 0)); paint(bpy.context.object, M["rope"])
    # 빗자루: 자루(원통) + 솔(원뿔 Subsurf+Displace), 입구 오른쪽 벽에 기대기
    tilt = math.radians(-12)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.018, depth=1.25, vertices=12, location=(1.32, -0.42, 0.78), rotation=(0, tilt, 0)); paint(bpy.context.object, M["wood"])
    bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=0.13, radius2=0.03, depth=0.38, location=(1.32 + 0.045, -0.42, 0.19), rotation=(0, tilt, 0))
    br = bpy.context.object; br.name = "broom"; br.modifiers.new("sub", "SUBSURF").levels = 2
    d = br.modifiers.new("d", "DISPLACE"); d.texture = rock_tex("broom_t", "STUCCI", 0.05); d.strength = 0.02; smooth(br); paint(br, M["straw"])
    # 랜턴(CC0 에셋) — 입구 왼쪽 바닥
    try:
        p = f"{SRC}/Lantern_01/Lantern_01_1k.blend/Object/"
        for nm in ("Lantern_01", "Lantern_01_glass"): bpy.ops.wm.append(directory=p, filename=nm)
        la, lg = bpy.data.objects["Lantern_01"], bpy.data.objects["Lantern_01_glass"]
        la.location = (-1.12, -0.55, 0); lg.parent = la; lg.location = (0, 0, 0); la.scale = (1.3, 1.3, 1.3)
        paint(la, toon("lantern_metal", (0.50, 0.42, 0.34, 1))); paint(lg, emit("lantern_glow", (1.0, 0.66, 0.28, 1), 6.0)); put(lg, COL_NOLINE)
    except Exception as e:
        print("lantern skip", e)

def stage1_light_camera():
    """[9:08] 해 하나를 메인 조명으로, 동굴 안쪽으로 살짝 걸치게. 실내는 아궁이 불빛."""
    bpy.ops.object.light_add(type="SUN", location=(0, -5, 6), rotation=(math.radians(64), 0, math.radians(-28)))
    sun = bpy.context.object; sun.data.energy = 3.6; sun.data.color = (1.0, 0.80, 0.56); sun.data.angle = math.radians(3)
    bpy.ops.object.light_add(type="POINT", location=(-0.85, 2.45, 0.35)); f = bpy.context.object
    f.data.energy = 160; f.data.color = (1.0, 0.52, 0.18); f.data.shadow_soft_size = 0.12
    bpy.ops.object.light_add(type="POINT", location=(-1.12, -0.6, 0.35)); l2 = bpy.context.object
    l2.data.energy = 30; l2.data.color = (1.0, 0.6, 0.25); l2.data.shadow_soft_size = 0.05
    bpy.ops.object.light_add(type="AREA", location=(0.4, 1.4, 2.8), rotation=(0, 0, 0)); fill = bpy.context.object
    fill.data.energy = 40; fill.data.size = 2.5; fill.data.color = (0.75, 0.70, 1.0)    # 실내 보라 채움광
    w = bpy.data.worlds.new("sky"); sc.world = w; w.use_nodes = True
    bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.62, 0.70, 0.92, 1); bg.inputs[1].default_value = 0.55
    cd = bpy.data.cameras.new("cam"); cd.lens = 27
    cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
    cam.location = (0.35, -5.3, 1.05)
    tgt = Vector((0.0, 1.5, 1.75)); cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
    cd.dof.use_dof = on("2a"); cd.dof.focus_distance = 5.6; cd.dof.aperture_fstop = 3.5
    return cam

# =====================================================================
# 단계2 (영상 9:29~14:10)
# =====================================================================
def stage2d_lines():
    """[11:07] 흰 엣지(EEVEE 는 Bevel 노드 불가 → Freestyle 크리스 선, 따뜻한 크림) + [11:13] 갈색 외곽선."""
    sc.render.use_freestyle = True; sc.render.line_thickness_mode = "ABSOLUTE"; sc.render.line_thickness = 1.0
    vl = sc.view_layers[0]; vl.use_freestyle = True; fs = vl.freestyle_settings
    fs.crease_angle = math.radians(140)
    ink = fs.linesets[0] if fs.linesets else fs.linesets.new("ink")
    ink.select_silhouette = True; ink.select_border = True; ink.select_crease = False
    ink.linestyle = ink.linestyle or bpy.data.linestyles.new("ink"); ink.linestyle.color = (0.36, 0.20, 0.14); ink.linestyle.thickness = 2.0
    eh = fs.linesets.new("edge_hi"); eh.select_silhouette = False; eh.select_border = False; eh.select_crease = True
    eh.linestyle = bpy.data.linestyles.new("edge_hi"); eh.linestyle.color = (0.97, 0.88, 0.70); eh.linestyle.thickness = 1.3
    for ls in (ink, eh):
        ls.select_by_collection = True; ls.collection = COL_NOLINE; ls.collection_negation = "EXCLUSIVE"

def leaf_image():
    import numpy as np
    W = 128; yy, xx = np.mgrid[0:W, 0:W]; u = (xx - W / 2) / (W * 0.30); v = (yy - W / 2) / (W * 0.46)
    a = (u ** 2 + v ** 2 < 1.0).astype(np.float32); g = 0.55 + 0.25 * (yy / W); vein = (abs(xx - W / 2) < 1.5).astype(np.float32)
    px = np.zeros((W, W, 4), np.float32)
    px[..., 0] = (0.42 + 0.10 * g) * (1 - 0.3 * vein); px[..., 1] = (0.58 + 0.2 * g) * (1 - 0.2 * vein); px[..., 2] = 0.30 * g; px[..., 3] = a
    im = bpy.data.images.new("leaf_proc", W, W, alpha=True); im.pixels = px.ravel().tolist(); return im

def stage2e_plants(cam):
    """[9:53~10:07] 카메라를 바라보는 잎 카드(빌보드) 뭉치 + 바람 흔들림(드라이버) + 꽃. 잎 채도는 낮게."""
    limg = leaf_image()
    lm = bpy.data.materials.new("leaf"); lm.use_nodes = True; nt = lm.node_tree; nt.nodes.clear(); N = nt.nodes.new; L = nt.links.new
    o = N("ShaderNodeOutputMaterial"); d = N("ShaderNodeBsdfDiffuse"); s2r = N("ShaderNodeShaderToRGB"); bw = N("ShaderNodeRGBToBW"); rp = N("ShaderNodeValToRGB")
    rp.color_ramp.interpolation = "CONSTANT"; e = rp.color_ramp.elements
    e[0].color = (0.55, 0.50, 0.78, 1); e[1].position = 0.30; e[1].color = (1.0, 0.97, 0.86, 1)
    L(d.outputs[0], s2r.inputs[0]); L(s2r.outputs[0], bw.inputs[0]); L(bw.outputs[0], rp.inputs[0])
    ob = N("ShaderNodeObjectInfo"); im = N("ShaderNodeTexImage"); im.image = limg; im.extension = "CLIP"
    hs = N("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = 0.55; L(im.outputs[0], hs.inputs["Color"])
    mr = N("ShaderNodeMapRange"); L(ob.outputs["Random"], mr.inputs[0]); mr.inputs[3].default_value = 0.44; mr.inputs[4].default_value = 0.52; L(mr.outputs[0], hs.inputs["Hue"])
    mx = _mix(nt, rp.outputs[0], hs.outputs[0], "MULTIPLY", 1.0)
    em = N("ShaderNodeEmission"); L(mx.outputs[2], em.inputs[0])
    tr = N("ShaderNodeBsdfTransparent"); ms = N("ShaderNodeMixShader"); L(im.outputs[1], ms.inputs[0]); L(tr.outputs[0], ms.inputs[1]); L(em.outputs[0], ms.inputs[2]); L(ms.outputs[0], o.inputs[0])
    idx = [0]
    def card(loc, size):
        bpy.ops.mesh.primitive_plane_add(size=1, location=loc); c = bpy.context.object; c.name = "leaf"
        c.scale = (size, size * 1.4, 1); paint(c, lm); put(c, COL_NOLINE)
        tc = c.constraints.new("TRACK_TO"); tc.target = cam; tc.track_axis = "TRACK_Z"; tc.up_axis = "UP_Y"   # 빌보드
        c.rotation_mode = "XYZ"
        fc = c.driver_add("delta_location", 0); fc.driver.type = "SCRIPTED"; fc.driver.expression = f"sin(frame/9+{idx[0]})*0.012"   # 바람
        idx[0] += 1; return c
    # 아치 위에서 늘어지는 덩굴(정면 벽 앞)
    for k in range(95):
        t = random.random(); side = random.choice((-1, 1))
        a = math.pi * (0.5 + side * random.uniform(0.0, 0.55))
        r = 0.8 + 0.25 + random.uniform(-0.05, 0.12)
        x = r * math.cos(a); z = 1.6 + r * math.sin(a) + random.uniform(-0.05, 0.25)
        if random.random() < 0.35: z -= random.uniform(0.1, 0.9) * (abs(x) > 0.7)
        card((x, -0.48 - random.uniform(0, 0.08), z), random.uniform(0.06, 0.10))
    # 벽 위 언덕 덤불 + 돌무더기 둘레
    for k in range(70):
        card((random.uniform(-3.0, 3.0), random.uniform(-0.45, -0.2), random.uniform(3.6, 4.6)), random.uniform(0.08, 0.14))
    for cx, cy, n in ((-2.0, -1.4, 26), (2.15, -0.9, 22), (-0.95, -0.55, 10)):
        for k in range(n):
            a = random.uniform(0, math.tau); r = random.uniform(0.25, 0.6)
            card((cx + r * math.cos(a), cy + r * math.sin(a), random.uniform(0.05, 0.35)), random.uniform(0.05, 0.09))
    # 꽃: 꽃잎 5장 + 꽃술
    pet = [toon("petal_w", (1.0, 0.98, 0.92, 1)), toon("petal_y", (1.0, 0.86, 0.45, 1)), toon("petal_p", (0.98, 0.70, 0.74, 1))]
    core = toon("flower_core", (0.98, 0.70, 0.25, 1))
    for k in range(55):
        a = random.uniform(0, math.tau); cx, cy = random.choice(((-2.0, -1.4), (2.15, -0.9), (-0.95, -0.55), (1.1, -2.6), (-0.6, -2.2), (0.9, -1.4)))
        x, y = cx + random.uniform(0.2, 0.75) * math.cos(a), cy + random.uniform(0.2, 0.75) * math.sin(a); z = random.uniform(0.08, 0.2); s = random.uniform(0.025, 0.04)
        m = random.choice(pet)
        for p in range(5):
            pa = p / 5 * math.tau
            bpy.ops.mesh.primitive_circle_add(vertices=10, radius=1, fill_type="NGON", location=(x + s * math.cos(pa), y + s * math.sin(pa), z), rotation=(math.radians(20), 0, pa + math.pi / 2))
            pp = bpy.context.object; pp.scale = (s * 0.55, s, 1); paint(pp, m); put(pp, COL_NOLINE)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=s * 0.45, location=(x, y, z + 0.004)); paint(bpy.context.object, core); put(bpy.context.object, COL_NOLINE)

def stage2g_fire(f):
    """[13:36] 불꽃: Subsurf + Displace(Noise) 로 일렁이는 형태, 높이 그라데이션 흰→노랑→주황, 위쪽 투명. 연기 볼륨."""
    f.modifiers.new("sub", "SUBSURF").levels = 2
    d = f.modifiers.new("flame", "DISPLACE"); d.texture = rock_tex("flame_t", "CLOUDS", 0.18); d.strength = 0.07
    for k, (dx, sz) in enumerate([(-0.09, 0.7), (0.08, 0.62)]):   # 작은 불꽃 2개 더
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=14, radius=1, location=(f.location.x + dx, f.location.y + 0.02, f.location.z - 0.03))
        g = bpy.context.object; g.scale = (0.10 * sz, 0.09 * sz, 0.30 * sz); g.modifiers.new("sub", "SUBSURF").levels = 2
        dd = g.modifiers.new("flame", "DISPLACE"); dd.texture = d.texture; dd.strength = 0.05; put(g, COL_NOLINE); smooth(g)
        g.data.materials.append(None)
        g["flame"] = 1
    m = bpy.data.materials.new("fire"); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); N = nt.nodes.new; L = nt.links.new
    o = N("ShaderNodeOutputMaterial"); tc = N("ShaderNodeTexCoord"); sx = N("ShaderNodeSeparateXYZ"); L(tc.outputs["Generated"], sx.inputs[0])
    nz = N("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6; L(tc.outputs["Object"], nz.inputs["Vector"])
    ad = N("ShaderNodeMath"); ad.operation = "MULTIPLY_ADD"; L(nz.outputs["Fac"], ad.inputs[0]); ad.inputs[1].default_value = 0.25; L(sx.outputs["Z"], ad.inputs[2])
    rp = N("ShaderNodeValToRGB"); el = rp.color_ramp.elements
    el[0].position = 0.25; el[0].color = (1.0, 1.0, 0.92, 1); el[1].position = 0.62; el[1].color = (1.0, 0.86, 0.30, 1)
    e3 = el.new(0.88); e3.color = (1.0, 0.48, 0.12, 1)
    L(ad.outputs[0], rp.inputs[0])
    em = N("ShaderNodeEmission"); L(rp.outputs[0], em.inputs[0]); em.inputs[1].default_value = 5.0
    al = N("ShaderNodeMapRange"); L(ad.outputs[0], al.inputs[0]); al.inputs[1].default_value = 0.75; al.inputs[2].default_value = 1.05; al.inputs[3].default_value = 1.0; al.inputs[4].default_value = 0.0
    tr = N("ShaderNodeBsdfTransparent"); ms = N("ShaderNodeMixShader"); L(al.outputs[0], ms.inputs[0]); L(tr.outputs[0], ms.inputs[1]); L(em.outputs[0], ms.inputs[2]); L(ms.outputs[0], o.inputs[0])
    for ob in [f] + [x for x in bpy.data.objects if x.get("flame")]: paint(ob, m)
    # 연기: 아궁이 위 구멍에서 피어오르는 볼륨
    bpy.ops.mesh.primitive_cylinder_add(radius=0.28, depth=1.5, location=(-0.85, 2.7, 1.75)); sm = bpy.context.object; sm.name = "smoke"; put(sm, COL_NOLINE)
    vm = bpy.data.materials.new("smoke"); vm.use_nodes = True; nt = vm.node_tree; nt.nodes.clear(); N = nt.nodes.new; L = nt.links.new
    o = N("ShaderNodeOutputMaterial"); pv = N("ShaderNodeVolumePrincipled"); tc = N("ShaderNodeTexCoord"); sx = N("ShaderNodeSeparateXYZ"); L(tc.outputs["Generated"], sx.inputs[0])
    nz = N("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.5; nz.inputs["Detail"].default_value = 3; L(tc.outputs["Object"], nz.inputs["Vector"])
    fall = N("ShaderNodeMath"); fall.operation = "SUBTRACT"; fall.inputs[0].default_value = 1.0; L(sx.outputs["Z"], fall.inputs[1])
    rad = N("ShaderNodeVectorMath"); rad.operation = "LENGTH"
    vxy = N("ShaderNodeCombineXYZ"); sx2 = N("ShaderNodeSeparateXYZ"); L(tc.outputs["Object"], sx2.inputs[0]); L(sx2.outputs["X"], vxy.inputs[0]); L(sx2.outputs["Y"], vxy.inputs[1]); L(vxy.outputs[0], rad.inputs[0])
    rr = N("ShaderNodeMapRange"); L(rad.outputs["Value"], rr.inputs[0]); rr.inputs[1].default_value = 0.2; rr.inputs[2].default_value = 1.0; rr.inputs[3].default_value = 1.0; rr.inputs[4].default_value = 0.0
    m1 = N("ShaderNodeMath"); m1.operation = "MULTIPLY"; L(nz.outputs["Fac"], m1.inputs[0]); L(fall.outputs[0], m1.inputs[1])
    m2 = N("ShaderNodeMath"); m2.operation = "MULTIPLY"; L(m1.outputs[0], m2.inputs[0]); L(rr.outputs[0], m2.inputs[1])
    m3 = N("ShaderNodeMath"); m3.operation = "MULTIPLY"; L(m2.outputs[0], m3.inputs[0]); m3.inputs[1].default_value = 4.0
    L(m3.outputs[0], pv.inputs["Density"]); pv.inputs["Color"].default_value = (0.86, 0.82, 0.92, 1); L(pv.outputs[0], o.inputs["Volume"])
    paint(sm, vm)

def stage_final_comp():
    """[14:08] 햇빛 안개(World Volume Scatter, 볼륨 그림자로 빛줄기) + Glare Bloom + 색 균형."""
    w = sc.world
    vs = w.node_tree.nodes.new("ShaderNodeVolumeScatter"); vs.inputs["Density"].default_value = 0.018; vs.inputs["Color"].default_value = (1.0, 0.88, 0.75, 1)
    w.node_tree.links.new(vs.outputs[0], w.node_tree.nodes["World Output"].inputs["Volume"])
    try: sc.eevee.use_volumetric_shadows = True
    except Exception as e: print("vol shadow", e)
    ng = bpy.data.node_groups.new("comp", "CompositorNodeTree"); sc.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers"); gl = ng.nodes.new("CompositorNodeGlare"); cb = ng.nodes.new("CompositorNodeColorBalance"); go = ng.nodes.new("NodeGroupOutput")
    gl.inputs["Type"].default_value = "Bloom"; gl.inputs["Threshold"].default_value = 0.85; gl.inputs["Strength"].default_value = 0.55; gl.inputs["Size"].default_value = 0.6
    cb.inputs["Type"].default_value = "Lift/Gamma/Gain"
    try:
        cb.inputs["Color Lift"].default_value = (1.0, 0.98, 1.04, 1); cb.inputs["Color Gain"].default_value = (1.04, 1.0, 0.95, 1)
    except Exception as e: print("cb", e)
    ng.links.new(rl.outputs["Image"], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], cb.inputs["Image"]); ng.links.new(cb.outputs["Image"], go.inputs[0])

# =====================================================================
t0 = time.time()
stage1_blockout(); stage1_dummy(); stage1_grass(); stage1_rocks(); stage1_bed(); stage1_hearth()
fire = stage1_fire_placeholder(); stage1_shelf(); stage1_props(); cam = stage1_light_camera()
if on("2d"): stage2d_lines()
if on("2e"): stage2e_plants(cam)
if on("2g"): stage2g_fire(fire)
if on("final"): stage_final_comp()
FR = 30; sc.frame_start = 1; sc.frame_end = FR
for fr in range(1, FR + 1): sc.frame_set(fr)          # 베개·이불 Cloth 시뮬레이션 진행
print("BUILD_SEC", round(time.time() - t0, 1), "objects", len(bpy.data.objects))
sc.render.filepath = OUT; sc.render.image_settings.file_format = "PNG"
t = time.time(); bpy.ops.render.render(write_still=True)
print("RENDER_SEC", round(time.time() - t, 1))
