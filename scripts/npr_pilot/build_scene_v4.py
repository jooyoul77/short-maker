# 참조: docs/reports/blender_5_2_node_recipes.md (5.2.6 검증 노드·소켓·조명 수치)
"""지브리 NPR 파일럿 v4 (Blender 5.2 EEVEE). v3 A/B 결과로 실험 강도 조정. 사용:
blender -b --python build_scene_v4.py -- <out.png> [samples] [flags]
flags: 쉼표 목록 ao,edge,break,leaf | all(기본) | none
(영상 pT-AhzMNo-w 기법 A/B용. 실험 4개를 각각 on/off)"""
import bpy, math, sys, os, time
from mathutils import Vector
argv = sys.argv[sys.argv.index("--")+1:]
OUT = argv[0]; SAMPLES = int(argv[1]) if len(argv) > 1 else 48
_fl = argv[2] if len(argv) > 2 else "all"
FLAGS = {"ao","edge","break","leaf"} if _fl == "all" else (set() if _fl == "none" else set(_fl.split(",")))
print("FLAGS", sorted(FLAGS))
SRC = "D:/shared_assets/blender_sources/models"
TEX = "D:/shared_assets/blender_renders/npr_tex"
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
sc.eevee.taa_render_samples = SAMPLES
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"

def append(name, objs):
    path = f"{SRC}/{name}/{name}_1k.blend/Object/"
    out = []
    for o in objs:
        bpy.ops.wm.append(directory=path, filename=o)
        out.append(bpy.data.objects[o])
    return out

# ---------- NPR 머티리얼 ----------
def npr_mat(name, tex=None, base=(1,1,1,1), tile=1.0, emit=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = nt.nodes.new; L = nt.links.new
    out = N("ShaderNodeOutputMaterial")
    if emit:
        e = N("ShaderNodeEmission"); e.inputs[0].default_value = emit[:4]; e.inputs[1].default_value = emit[4]
        L(e.outputs[0], out.inputs[0]); return m
    d = N("ShaderNodeBsdfDiffuse"); s2r = N("ShaderNodeShaderToRGB")
    L(d.outputs[0], s2r.inputs[0])
    ramp = N("ShaderNodeValToRGB"); ramp.color_ramp.interpolation = "CONSTANT"
    el = ramp.color_ramp.elements
    el[0].position = 0.0; el[0].color = (0.52, 0.40, 0.70, 1)      # 그림자: 보라/푸른 틴트
    el[1].position = 0.30; el[1].color = (0.93, 0.80, 0.72, 1)     # 중간: 따뜻한 살구
    el[1].position = 0.34; e3 = el.new(0.66); e3.color = (1.0, 0.96, 0.82, 1)              # 하이라이트: 크림
    # 3단 사이 살짝 부드럽게 보이도록 값 추가 블러: 입력에 약한 노이즈 없이 상수 유지
    L(s2r.outputs[0], ramp.inputs[0]) if False else None
    sep = N("ShaderNodeRGBToBW"); L(s2r.outputs[0], sep.inputs[0])
    # [영상 10:40~10:55] 컬러램프 명암 분할 + Noise/Voronoi 로 붓터치처럼 경계를 흔든다
    tc0 = N("ShaderNodeTexCoord"); nz = N("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 28; nz.inputs["Detail"].default_value = 4
    L(tc0.outputs["Object"], nz.inputs["Vector"])
    vo = N("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 18; L(tc0.outputs["Object"], vo.inputs["Vector"])
    nmix = N("ShaderNodeMath"); nmix.operation = "MULTIPLY_ADD"; L(nz.outputs["Fac"], nmix.inputs[0]); nmix.inputs[1].default_value = 0.40 if "break" in FLAGS else 0.0
    L(sep.outputs[0], nmix.inputs[2])
    vmix = N("ShaderNodeMath"); vmix.operation = "MULTIPLY_ADD"; L(vo.outputs["Distance"], vmix.inputs[0]); vmix.inputs[1].default_value = -0.18 if "break" in FLAGS else 0.0
    L(nmix.outputs[0], vmix.inputs[2]); L(vmix.outputs[0], ramp.inputs[0])
    mix = N("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs[0].default_value = 1
    if tex:
        tc = N("ShaderNodeTexCoord"); mp = N("ShaderNodeMapping")
        mp.inputs[3].default_value = (tile, tile, tile)
        im = N("ShaderNodeTexImage"); im.image = bpy.data.images.load(f"{TEX}/{tex}.png"); im.extension = "MIRROR"
        L(tc.outputs["UV"], mp.inputs[0]); L(mp.outputs[0], im.inputs[0])
        # 수채화 색감 살짝 채도 올림
        hs = N("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = 1.15
        L(im.outputs[0], hs.inputs["Color"]); L(hs.outputs[0], mix.inputs[7])
    else:
        mix.inputs[7].default_value = base
    L(ramp.outputs[0], mix.inputs[6])
    # [영상 12:09] AO 를 꼭 연결: 틈새·구석 그림자
    ao = N("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.6
    aog = N("ShaderNodeGamma"); aog.inputs[1].default_value = 2.2; L(ao.outputs["Color"], aog.inputs[0])   # v4: AO 대비 강화
    aom = N("ShaderNodeMix"); aom.data_type = "RGBA"; aom.blend_type = "MULTIPLY"; aom.inputs[0].default_value = 1.0 if "ao" in FLAGS else 0.0
    L(mix.outputs[2], aom.inputs[6]); L(aog.outputs[0], aom.inputs[7])
    # [영상 11:07] 엣지를 하얀색으로 살림: Bevel 노멀과 원 노멀의 차이 = 모서리 마스크
    bv = N("ShaderNodeBevel"); bv.inputs["Radius"].default_value = 0.012
    gm = N("ShaderNodeNewGeometry"); dt = N("ShaderNodeVectorMath"); dt.operation = "DOT_PRODUCT"
    L(bv.outputs[0], dt.inputs[0]); L(gm.outputs["Normal"], dt.inputs[1])
    ed = N("ShaderNodeMapRange"); ed.inputs[1].default_value = 0.93; ed.inputs[2].default_value = 0.995
    ed.inputs[3].default_value = 1.0; ed.inputs[4].default_value = 0.0; L(dt.outputs["Value"], ed.inputs[0])
    em2 = N("ShaderNodeMix"); em2.data_type = "RGBA"; em2.inputs[7].default_value = (1.0, 0.97, 0.88, 1)
    L(ed.outputs[0], em2.inputs[0]); L(aom.outputs[2], em2.inputs[6])
    em2.inputs[0].default_value = 0.0
    if "edge" in FLAGS: L(ed.outputs[0], em2.inputs[0])
    em = N("ShaderNodeEmission"); L(em2.outputs[2], em.inputs[0]); L(em.outputs[0], out.inputs[0])
    return m

def paint(obj, mat):
    obj.data.materials.clear(); obj.data.materials.append(mat)

m_wood = npr_mat("npr_wood", "wood", tile=1.0)
m_wall = npr_mat("npr_wall", "wall", tile=1.0)
m_fab  = npr_mat("npr_fabric", None, base=(0.88, 0.42, 0.34, 1))
m_cer  = npr_mat("npr_ceramic", "fabric", tile=1.0)
m_mug  = npr_mat("npr_mug", None, base=(0.95, 0.55, 0.40, 1))
m_metal= npr_mat("npr_metal", None, base=(0.62, 0.50, 0.34, 1))
m_glow = npr_mat("npr_glow", emit=(1.0, 0.62, 0.22, 1, 5.0))
m_win  = npr_mat("npr_window", emit=(1.0, 0.74, 0.42, 1, 0.8))
m_sky  = npr_mat("npr_sky", emit=(0.95, 0.62, 0.45, 1, 1.4))

# ---------- 소품 ----------
table, = append("wooden_table_02", ["wooden_table_02"])
lant, lglass = append("Lantern_01", ["Lantern_01", "Lantern_01_glass"])
vase, = append("antique_ceramic_vase_01", ["antique_ceramic_vase_01"])
TOP = table.dimensions.z
table.location = (0, 0, 0); table.rotation_euler[2] = math.radians(8)
lant.location = (-0.22, 0.02, TOP); lglass.location = lant.location; lglass.parent = lant; lglass.location = (0,0,0)
lant.rotation_euler[2] = math.radians(-20)
vase.location = (0.28, 0.2, TOP); vase.scale = (0.7,0.7,0.7)
paint(table, m_wood); paint(lant, m_metal); paint(lglass, m_glow); paint(vase, m_cer)

# 머그컵(절차 생성)
bpy.ops.mesh.primitive_cylinder_add(radius=0.045, depth=0.09, location=(0.08, -0.12, TOP+0.045), vertices=48)
mug = bpy.context.object; mug.name = "mug"
bpy.ops.object.shade_smooth()
bpy.ops.mesh.primitive_torus_add(major_radius=0.028, minor_radius=0.008, location=(0.08+0.05, -0.12, TOP+0.045), rotation=(math.radians(90),0,0))
hnd = bpy.context.object; bpy.ops.object.shade_smooth()
paint(mug, m_mug); paint(hnd, m_mug)
bpy.ops.mesh.primitive_cylinder_add(radius=0.038, depth=0.004, location=(0.08, -0.12, TOP+0.088), vertices=48)  # 따뜻한 차 수면
tea = bpy.context.object; paint(tea, npr_mat("npr_tea", emit=(0.75,0.38,0.12,1,1.2)))
# 천(테이블 러너)
bpy.ops.mesh.primitive_plane_add(size=1, location=(-0.05, -0.02, TOP+0.003), rotation=(0,0,math.radians(8)))
cloth = bpy.context.object; cloth.scale = (0.9, 0.32, 1); paint(cloth, m_fab)

# 벽/바닥/창
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0)); fl = bpy.context.object; paint(fl, m_wood); fl.name="floor"
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0.85, 1.5), rotation=(math.radians(90),0,0)); wl = bpy.context.object; paint(wl, m_wall); wl.name="wall"
# 창(벽 앞쪽으로 살짝 띄운 발광면 + 창틀 4개)
bpy.ops.mesh.primitive_plane_add(size=1, location=(-0.55, 0.84, 1.25), rotation=(math.radians(90),0,0))
win = bpy.context.object; win.scale = (0.7, 0.8, 1); paint(win, m_win); win.name = "window"
wood_dark = npr_mat("npr_frame", None, base=(0.62,0.42,0.30,1))
WX, WZ, WW, WH, T = -0.55, 1.25, 0.7, 0.8, 0.035
bars = [((WX, 0.835, WZ+WH/2+T/2), (WW+2*T, 0.03, T)), ((WX, 0.835, WZ-WH/2-T/2), (WW+2*T, 0.05, T*1.4)),
        ((WX-WW/2-T/2, 0.835, WZ), (T, 0.03, WH)), ((WX+WW/2+T/2, 0.835, WZ), (T, 0.03, WH)),
        ((WX, 0.835, WZ), (0.015, 0.02, WH)), ((WX, 0.835, WZ+0.05), (WW, 0.02, 0.015))]
for loc, dim in bars:
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); bb = bpy.context.object
    bb.scale = dim; paint(bb, wood_dark)


# ---------- 실험4: 잎 카드 + 흩뿌리기 (영상 9:57~10:40) ----------
if "leaf" in FLAGS:
    import random, numpy as np
    random.seed(7)
    LEAF_PNG = f"{TEX}/leaf.png"
    if os.path.exists(LEAF_PNG):
        limg = bpy.data.images.load(LEAF_PNG)
    else:   # ComfyUI 잎이 없으면 절차 생성 잎(타원 + 중앙맥) 사용
        W = 128; yy, xx = np.mgrid[0:W, 0:W]; u = (xx-W/2)/(W*0.30); v = (yy-W/2)/(W*0.46)
        a = (u**2 + v**2 < 1.0).astype(np.float32)
        g = 0.55 + 0.25*(yy/W); vein = (abs(xx-W/2) < 1.5).astype(np.float32)
        px = np.zeros((W, W, 4), np.float32)
        px[...,0] = (0.30+0.10*g)*(1-0.35*vein); px[...,1] = (0.55+0.25*g)*(1-0.2*vein); px[...,2] = 0.22*g; px[...,3] = a
        limg = bpy.data.images.new("leaf_proc", W, W, alpha=True); limg.pixels = px.ravel().tolist()
    # 잎 머티리얼: 툰 음영 + 알파 컷 (영상: 선명한 잎은 지브리스럽지 않아서 채도/선명도 낮춤)
    lm = bpy.data.materials.new("npr_leaf"); lm.use_nodes = True
    nt = lm.node_tree; nt.nodes.clear(); N = nt.nodes.new; L = nt.links.new
    o = N("ShaderNodeOutputMaterial"); d = N("ShaderNodeBsdfDiffuse"); s2r = N("ShaderNodeShaderToRGB"); rp = N("ShaderNodeValToRGB")
    rp.color_ramp.interpolation = "CONSTANT"; e = rp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.55, 0.50, 0.75, 1); e[1].position = 0.38; e[1].color = (1.0, 0.96, 0.85, 1)
    bw = N("ShaderNodeRGBToBW"); L(d.outputs[0], s2r.inputs[0]); L(s2r.outputs[0], bw.inputs[0]); L(bw.outputs[0], rp.inputs[0])
    im = N("ShaderNodeTexImage"); im.image = limg; im.extension = "CLIP"
    hs = N("ShaderNodeHueSaturation"); hs.inputs["Hue"].default_value = 0.46; hs.inputs["Saturation"].default_value = 0.5; L(im.outputs[0], hs.inputs["Color"])
    mx = N("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1
    L(rp.outputs[0], mx.inputs[6]); L(hs.outputs[0], mx.inputs[7])
    em_ = N("ShaderNodeEmission"); L(mx.outputs[2], em_.inputs[0])
    tr = N("ShaderNodeBsdfTransparent"); mxs = N("ShaderNodeMixShader"); L(im.outputs[1], mxs.inputs[0])
    L(tr.outputs[0], mxs.inputs[1]); L(em_.outputs[0], mxs.inputs[2]); L(mxs.outputs[0], o.inputs[0])
    lm.blend_method = "BLEND" if hasattr(lm, "blend_method") else None
    # 창 왼쪽 벽을 타고 내려오는 덩굴 + 테이블 화분 쪽 잎 무더기
    def leaf_card(loc, rot, size):
        bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot)
        c = bpy.context.object; c.scale = (size, size*1.4, 1); c.data.materials.clear(); c.data.materials.append(lm)
        for uc in list(c.users_collection): uc.objects.unlink(c)
        LEAF_COL.objects.link(c); return c   # [v3 fix] Freestyle 에서 제외할 잎 컬렉션
    LEAF_COL = bpy.data.collections.new("leaves"); sc.collection.children.link(LEAF_COL)
    for i in range(70):
        t = random.random()
        x = -0.84 - 0.05*random.random() + 0.04*math.sin(t*9); z = 1.80 - 1.30*t
        leaf_card((x + random.uniform(-0.05, 0.05), 0.80 - random.uniform(0, 0.05), z),
                  (math.radians(90 + random.uniform(-25, 25)), math.radians(random.uniform(-40, 40)), math.radians(random.uniform(-60, 60))),
                  random.uniform(0.07, 0.12))
    for i in range(40):
        leaf_card((0.28 + random.uniform(-0.07, 0.07), 0.24 + random.uniform(0.0, 0.08), TOP + vase.dimensions.z + random.uniform(-0.01, 0.10)),
                  (math.radians(random.uniform(30, 120)), math.radians(random.uniform(-30, 30)), math.radians(random.uniform(0, 360))),
                  random.uniform(0.04, 0.07))

# ---------- 조명 ----------
bpy.ops.object.light_add(type="SUN", location=(-2,-1,3), rotation=(math.radians(60),math.radians(10),math.radians(-125)))
sun = bpy.context.object; sun.data.energy = 3.0; sun.data.color = (1.0, 0.72, 0.45)   # 저녁 햇살
bpy.ops.object.light_add(type="POINT", location=(lant.location.x, lant.location.y, TOP+0.15))
pl = bpy.context.object; pl.data.energy = 90; pl.data.color = (1.0, 0.55, 0.2); pl.data.shadow_soft_size = 0.08
bpy.ops.object.light_add(type="AREA", location=(-0.55, 0.6, 1.25), rotation=(math.radians(90),0,0))
ar = bpy.context.object; ar.data.energy = 60; ar.data.size = 2.2; ar.data.spread = math.radians(140); ar.data.color = (1.0, 0.8, 0.55)
# 월드: 저녁 하늘 톤 + 얕은 대기 안개
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.55, 0.42, 0.62, 1); bg.inputs[1].default_value = 0.6
try:
    vs = w.node_tree.nodes.new("ShaderNodeVolumeScatter"); vs.inputs["Density"].default_value = 0.025
    vs.inputs["Color"].default_value = (1.0, 0.82, 0.7, 1)
    w.node_tree.links.new(vs.outputs[0], w.node_tree.nodes["World Output"].inputs["Volume"])
except Exception as e: print("fog skip", e)

# ---------- 카메라(얕은 DoF) ----------
cam_d = bpy.data.cameras.new("cam"); cam_d.lens = 50
cam = bpy.data.objects.new("cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0.55, -2.1, 1.4)
tgt = Vector((-0.1, 0.1, 1.0)); d = tgt - cam.location
cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
cam_d.dof.use_dof = True; cam_d.dof.focus_distance = (lant.location + Vector((0,0,0.12)) - cam.location).length
cam_d.dof.aperture_fstop = 1.4

# ---------- 외곽선(Freestyle) ----------
sc.render.use_freestyle = True; sc.render.line_thickness = 1.6
vl = sc.view_layers[0]; vl.use_freestyle = True
ls = vl.freestyle_settings.linesets.new("ink") if not vl.freestyle_settings.linesets else vl.freestyle_settings.linesets[0]
ls.linestyle = bpy.data.linestyles.new("ink_style") if ls.linestyle is None else ls.linestyle
ls.select_silhouette = True; ls.select_border = True; ls.select_crease = True
ls.linestyle.color = (0.36, 0.20, 0.14); ls.linestyle.thickness = 2.2   # [영상 11:13] 외곽선=2D 느낌 핵심. 검정 대신 갈색(검정은 밤티)
# [v3 fix] 잎 카드는 사각 테두리가 그려지므로 외곽선 대상에서 제외
if "leaf" in FLAGS:
    ls.select_by_collection = True; ls.collection = LEAF_COL; ls.collection_negation = "EXCLUSIVE"
# [v3 fix] Bevel 노드는 EEVEE 에서 무시됨(Cycles 전용) -> 엣지 하이라이트를 Freestyle 크리스 선(크림색)으로 대체
if "edge" in FLAGS:
    ls.select_crease = False
    eh = vl.freestyle_settings.linesets.new("edge_hi")
    eh.select_silhouette = False; eh.select_border = False; eh.select_crease = True
    if "leaf" in FLAGS: eh.select_by_collection = True; eh.collection = LEAF_COL; eh.collection_negation = "EXCLUSIVE"
    eh.linestyle = bpy.data.linestyles.new("edge_hi_style"); eh.linestyle.color = (0.86, 0.72, 0.54); eh.linestyle.thickness = 1.0
for o in (floor:=fl, wl, win): o.hide_render = False
# 바닥/벽은 외곽선 제외
for o in (fl, wl):
    try: o.visible_camera = True
    except: pass

# ---------- Bloom(컴포지터 Glare) ----------
try:
    sc.use_nodes = True
    nt = sc.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers"); gl = nt.nodes.new("CompositorNodeGlare"); co = nt.nodes.new("CompositorNodeComposite")
    gl.glare_type = "BLOOM" if "BLOOM" in [i.identifier for i in gl.bl_rna.properties["glare_type"].enum_items] else "FOG_GLOW"
    nt.links.new(rl.outputs[0], gl.inputs[0]); nt.links.new(gl.outputs[0], co.inputs[0])
    print("bloom ok")
except Exception as e:
    print("bloom skip", repr(e))
    try:
        ng = bpy.data.node_groups.new("comp", "CompositorNodeTree"); sc.compositing_node_group = ng
        rl = ng.nodes.new("CompositorNodeRLayers"); gl = ng.nodes.new("CompositorNodeGlare")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        go = ng.nodes.new("NodeGroupOutput")
        ng.links.new(rl.outputs[0], gl.inputs[0]); ng.links.new(gl.outputs[0], go.inputs[0])
        
        for k,v in (("Threshold",1.3),("Strength",0.6),("Size",0.5),("Mix",-0.5)):
            if k in gl.inputs: gl.inputs[k].default_value = v
        print("bloom ok (5.x group)", [i.name for i in gl.inputs])
    except Exception as e2: print("bloom skip2", repr(e2))

sc.render.filepath = OUT; sc.render.image_settings.file_format = "PNG"
t = time.time(); bpy.ops.render.render(write_still=True)
print("RENDER_SEC", round(time.time()-t, 1))
