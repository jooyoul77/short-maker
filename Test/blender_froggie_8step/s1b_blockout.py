"""Froggie 1b: 실측 JSON 기반 실루엣 blockout (색·질감·비·조명 없음, 회색 Workbench)."""
import bpy, bmesh, math, sys, json
D = "D:/shorts-maker/Test/blender_froggie_8step/"
out = sys.argv[sys.argv.index("--")+1]
L = json.load(open(D+"froggie_object_layout.json", encoding="utf-8"))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
CZ, CY, T, ASP = 1.8, -5.0, 0.357, 1011/704
YL = {"fg": -1.8, "mid": 0.3, "bg": 3.5}
GL = {"fg": 0.78, "mid": 0.55, "bg": 0.32}
_m = {}
def mat(v):
    v = round(v, 2)
    if v not in _m:
        m = bpy.data.materials.new(f"g{v}"); m.diffuse_color = (v, v, v, 1); _m[v] = m
    return _m[v]
def hw(y):  # 깊이 y 에서 화면 반높이(세계)
    return T*(y-CY)
def w3(sx, sy, y):
    h = hw(y); return ((sx-0.5)*2*h*ASP, y, CZ-(sy-0.5)*2*h)
def mk(name, verts, faces, g, thick=0.0):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); o.data.materials.append(mat(g))
    if thick:
        md = o.modifiers.new("s", "SOLIDIFY"); md.thickness = thick
    return o
def poly(name, pts, y, g, thick=0.05):
    """pts: 정규화 화면 좌표 다각형(볼록/오목 모두 팬 삼각형 → 중심 기준)."""
    cx = sum(p[0] for p in pts)/len(pts); cy = sum(p[1] for p in pts)/len(pts)
    v = [w3(cx, cy, y)] + [w3(p[0], p[1], y) for p in pts]
    f = [(0, i+1, (i+1) % len(pts)+1) for i in range(len(pts))]
    return mk(name, v, f, g, thick)
def xf(pts, x, y, w, h, ang):
    a = math.radians(ang); c, s = math.cos(a), math.sin(a); r = []
    for px, py in pts:
        X, Y = px*w, py*h   # 로컬(tip=+x, 위=+y 화면 위)
        r.append((x + X*c - Y*s, y - (X*s + Y*c)))   # 화면 y 는 아래로 증가
    return r
def leaf_pts(n=18):
    top = []
    for i in range(n+1):
        t = i/n; x = -0.5+t; yy = 0.5*(math.sin(math.pi*t**0.75))**0.9
        top.append((x, yy))
    return top + [(x, -yy) for x, yy in reversed(top[1:-1])]
def ell_pts(n=16):
    return [(0.5*math.cos(2*math.pi*i/n), 0.5*math.sin(2*math.pi*i/n)) for i in range(n)]
cnt = {"fg": 0, "mid": 0, "bg": 0}
def zoff(layer):
    cnt[layer] += 1; return YL[layer] + cnt[layer]*0.012
# 배경 판
poly("bg_plane", [(-0.2, -0.2), (1.2, -0.2), (1.2, 1.2), (-0.2, 1.2)], 7.0, 0.16, 0)
# 원경: 가지·덩굴
for b in L["branches"]["items"]:
    y = zoff("bg"); P = b["pts"]
    for i in range(len(P)-1):
        (x1, y1), (x2, y2) = P[i], P[i+1]; dx, dy = (x2-x1)*ASP, (y2-y1)
        n = math.hypot(dx, dy); nx, ny = -dy/n*b["th"]/2/ASP, dx/n*b["th"]/2
        poly(f"{b['id']}_{i}", [(x1+nx, y1+ny), (x2+nx, y2+ny), (x2-nx, y2-ny), (x1-nx, y1-ny)], y, 0.45, 0.06)
for s in L["stems"]:
    (x1, y1), (x2, y2) = s["from"], s["to"]; th = s["th"]
    poly(s["id"], [(x1-th, y1), (x1+th, y1), (x2+th, y2), (x2-th, y2)], zoff(s["layer"]), 0.5, 0.04)
# 잎
LP = leaf_pts()
for lf in L["leaves"]:
    shape = ell_pts() if lf["id"] == "FR_BUSH" else LP
    pts = xf(shape, lf["x"], lf["y"], lf["w"], lf["h"], lf["angle"])
    poly(lf["id"], pts, zoff(lf["layer"]), GL[lf["layer"]] + (0.1 if lf["id"] in ("ML1",) else 0), 0.05)
# 꽃: 5장 원판 + 중심
for i, f in enumerate(L["flowers"]["items"]):
    y = zoff(f["layer"]); w = f["w"]; h = w*ASP
    for k in range(5):
        a = math.radians(90+72*k); px, py = f["x"]+math.cos(a)*w*0.30, f["y"]-math.sin(a)*h*0.30
        poly(f"fl{i}_p{k}", xf(ell_pts(10), px, py, w*0.42, h*0.42, 0), y, 0.95, 0.02)
    poly(f"fl{i}_c", xf(ell_pts(10), f["x"], f["y"], w*0.2, h*0.2, 0), y-0.01, 0.5, 0.02)
# 통나무: 기울어진 실린더(실제 3D) + 좌하단 단면
lg = L["log"]; y = YL["mid"]+0.0
cxw, _, czw = w3(lg["x"], lg["y"], y)
Wd = 2*hw(y)*ASP; Hh = 2*hw(y)
rad = lg["h"]*Hh/2*0.95; length = lg["w"]*Wd
bpy.ops.mesh.primitive_cylinder_add(radius=rad, depth=length, vertices=32, location=(cxw, y, czw))
o = bpy.context.object; o.name = "log"; o.data.materials.append(mat(0.28))
o.rotation_euler = (math.radians(-12), math.radians(90), math.radians(lg["angle"]))
poly("log_endcap", xf(ell_pts(24), 0.235, 0.915, 0.085, 0.13, 20), YL["mid"]-0.25, 0.62, 0.05)
# 개구리: 몸통 덩어리(중경 잎 뒤) + 머리 + 눈 + 실크햇 + 나비넥타이 + 사지
fr = L["frog"]; yF = YL["mid"]-0.3
def sph(name, sx, sy, wf, hf, y, g, depth=None):
    p = w3(sx, sy, y); W = 2*hw(y)*ASP; H = 2*hw(y)
    bpy.ops.mesh.primitive_uv_sphere_add(location=p, segments=24, ring_count=12)
    o = bpy.context.object; o.name = name; o.scale = (wf*W/2, (depth or wf*W)/2, hf*H/2); o.data.materials.append(mat(g)); return o
sph("frog_cloak", fr["body_cloak"]["x"], fr["body_cloak"]["y"], fr["body_cloak"]["w"], fr["body_cloak"]["h"], yF+0.6, 0.30)
b = fr["belly_bowtie"]; sph("frog_body", b["x"], 0.41, 0.10, 0.10, yF, 0.80)
h = fr["head"]; sph("frog_head", h["x"], h["y"], h["w"], h["h"], yF-0.05, 0.88)
for i, e in enumerate(fr["eyes"]):
    sph(f"frog_eye{i}", e["x"], e["y"]-0.03, 0.035, 0.05, yF-0.3, 0.97)
for i, l in enumerate(fr["limbs"]):
    sph(f"frog_arm{i}", l["x"]+(-0.01 if i==0 else 0.01), l["y"], 0.03, 0.06, yF-0.1, 0.80)
sph("frog_foot0", 0.46, 0.45, 0.05, 0.03, yF-0.15, 0.80); sph("frog_foot1", 0.56, 0.45, 0.05, 0.03, yF-0.15, 0.80)
th = fr["top_hat"]; W = 2*hw(yF)*ASP; H = 2*hw(yF)
p = w3(th["x"], th["y"], yF-0.1)
bpy.ops.mesh.primitive_cylinder_add(radius=th["w"]*W/2, depth=th["h"]*H*0.75, vertices=24, location=(p[0], p[1], p[2]+0.02))
hat = bpy.context.object; hat.name = "frog_hat"; hat.data.materials.append(mat(0.12))
bpy.ops.mesh.primitive_cylinder_add(radius=th["w"]*W*0.75, depth=0.02, vertices=24, location=(p[0], p[1], p[2]-th["h"]*H*0.35))
br = bpy.context.object; br.name = "frog_hat_brim"; br.data.materials.append(mat(0.12))
bt = w3(b["x"], 0.43, yF-0.35)
bpy.ops.mesh.primitive_cube_add(location=bt); bw = bpy.context.object; bw.name = "frog_bowtie"
bw.scale = (0.14, 0.03, 0.045); bw.data.materials.append(mat(0.2))
# 카메라
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.location = (0, CY, CZ); cam.rotation_euler = (math.radians(90), 0, 0); cam.data.lens = 35
sc.camera = cam
sc.render.resolution_x, sc.render.resolution_y = 1440, int(1440/ASP)
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading; sh.light = "FLAT"; sh.color_type = "MATERIAL"
sc.render.filepath = out + "/01b_blockout.png"
sc.world = bpy.data.worlds.new("w")
bpy.ops.wm.save_as_mainfile(filepath=D+"s1b_blockout.blend")
bpy.ops.render.render(write_still=True)
