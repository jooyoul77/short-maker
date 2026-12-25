"""Froggie 1단계 blockout: 단순 박스만. 색·질감·비·조명·디테일 없음(회색 Workbench)."""
import bpy, math, sys
out = sys.argv[sys.argv.index("--")+1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
GR = {}
def mat(v):
    if v not in GR:
        m = bpy.data.materials.new(f"g{v}"); m.diffuse_color = (v, v, v, 1); GR[v] = m
    return GR[v]
def box(name, loc, size, rot=(0,0,0), g=0.5):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.object; o.name = name; o.scale = (size[0]/2, size[1]/2, size[2]/2)
    o.rotation_euler = tuple(math.radians(r) for r in rot); o.data.materials.append(mat(g)); return o

CZ, CY, T = 1.8, -5.0, 0.357
def scr(sx, sy, y):
    d = y - CY; half = T*d
    return ((sx-0.5)*2*half*1.436, y, CZ - (sy-0.5)*2*half), 2*half*1.436
def put(name, sx, sy, y, wfrac, aspect=0.75, rot=0, g=0.5, thick=0.06):
    loc, W = scr(sx, sy, y); w = wfrac*W*0.72
    return box(name, loc, (w, thick, w*aspect), (-8, 0, rot), g)
def bar(name, a, b, y, th, g=0.35):
    (x1,_,z1),_ = scr(*a, y); (x2,_,z2),_ = scr(*b, y)
    L = math.hypot(x2-x1, z2-z1); ang = math.degrees(math.atan2(z2-z1, x2-x1))
    o = box(name, ((x1+x2)/2, y, (z1+z2)/2), (L, th, th), g=g); o.rotation_euler = (0, -math.radians(ang), 0); return o
box("bg", (0, 8, 2), (30, 0.3, 14), g=0.22)
box("log", (-0.3, 0.2, 0.6), (4.6, 1.8, 1.2), g=0.38)
loc,W = scr(0.5, 0.33, 2.0); box("frog_slot", loc, (0.12*W, 0.6, 0.12*W*1.0), g=1.0)
for i,(sx,sy,y,w,r,g) in enumerate([
 (0.10,0.63,-1.0,0.22,15,0.72),(0.22,0.52,-0.6,0.20,-20,0.7),(0.13,0.36,-0.3,0.17,10,0.68),(0.27,0.31,0.0,0.14,-15,0.66),
 (0.66,0.62,-1.0,0.21,25,0.72),(0.70,0.80,-1.2,0.19,-10,0.7),(0.84,0.42,0.0,0.17,10,0.66),(0.88,0.28,0.5,0.13,-20,0.6),
 (0.45,0.68,-0.2,0.12,5,0.7),(0.46,0.50,1.5,0.14,0,0.45),(0.28,0.16,3.0,0.14,10,0.4),(0.55,0.12,3.0,0.13,-10,0.4),(0.36,0.30,4.0,0.13,0,0.42),
 (0.05,0.85,-2.0,0.18,20,0.6),(0.93,0.70,-1.8,0.16,-15,0.6)]):
    put(f"leaf{i}", sx, sy, y, w, 0.8, r, g)
bar("stem_L", (0.16,0.45), (0.2,0.9), -0.4, 0.1, 0.5); bar("stem_R", (0.66,0.65), (0.72,0.95), -0.8, 0.1, 0.5)
bar("branch_L1", (0.0,0.12), (0.45,0.30), 3.5, 0.28); bar("branch_L2", (0.0,0.28), (0.15,0.22), 3.5, 0.2)
bar("branch_R1", (0.58,0.16), (1.0,0.42), 3.5, 0.3); bar("branch_R2", (0.7,0.03), (1.0,0.10), 3.5, 0.22)
for i,(sx,sy,y) in enumerate([(0.09,0.68,-1.3),(0.10,0.72,-1.3),(0.73,0.74,-1.5),(0.69,0.68,-1.3),(0.63,0.62,-1.3),(0.80,0.14,3.2),(0.74,0.10,3.2),(0.38,0.27,3.2),(0.15,0.08,3.2)]):
    loc,W = scr(sx,sy,y); box(f"flower{i}", loc, (0.035*W,0.05,0.035*W), g=0.95)
# 카메라/조명(워크벤치용 플랫)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.location = (0,-5.0,1.8); cam.rotation_euler = (math.radians(90),0,0); cam.data.lens = 35
sc.camera = cam
sc.render.resolution_x, sc.render.resolution_y = 1440, 1003
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "MATERIAL"
sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.1,0.1,0.1)
sc.render.filepath = out + "/01_blockout.png"
bpy.ops.wm.save_as_mainfile(filepath="D:/shorts-maker/Test/blender_froggie_8step/s1_blockout.blend")
bpy.ops.render.render(write_still=True)
