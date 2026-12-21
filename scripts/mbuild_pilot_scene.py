"""MBuild식 3D 몸 + 2D 머리 훅 장면 (스펙 docs/specs/395). 모델·그림 모두 코드 생성 오리지널.

blender -b --factory-startup -P scripts/mbuild_pilot_scene.py -- --out DIR [--still N]
"""
import argparse
import math
import random
import sys

import bpy
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--still", type=int, default=0)
args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
random.seed(395)
END, SWITCH = 135, 75


def linear(c):
    return tuple(((v / 255) / 12.92 if v / 255 <= 0.04045 else (((v / 255) + 0.055) / 1.055) ** 2.4) for v in c) + (1,)


def mat(rgb, rough=0.8):
    m = bpy.data.materials.new("m")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = linear(rgb)
    b.inputs["Roughness"].default_value = rough
    return m


def done(m, bevel=0.0):
    o = bpy.context.object
    o.data.materials.append(m)
    if bevel:
        mod = o.modifiers.new("b", "BEVEL")
        mod.width, mod.segments = bevel, 4
        for p in o.data.polygons:
            p.use_smooth = True
    return o


def box(loc, size, m, bevel=0.0, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.rotation_euler = rot
    return done(m, bevel)


def cyl(loc, r, depth, m, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, location=loc, rotation=rot, vertices=24)
    return done(m)


# 방: 바닥·뒷벽·왼벽
wall = mat((244, 232, 208))
for i in range(22):
    box((-5.25 + i * 0.5, -3.5, -0.05), (0.495, 12, 0.1), mat(random.choice([(176, 124, 80), (188, 136, 90), (164, 114, 74)])))
box((0, 2.6, 4), (11, 0.2, 8), wall)
box((-3.6, -1.5, 4), (0.2, 8, 8), wall)
box((-0.0, 2.47, 0.12), (7.2, 0.06, 0.24), mat((214, 196, 168)))
box((0.3, -0.3, 0.012), (2.6, 1.8, 0.024), mat((126, 160, 150)), 0.01)  # 러그

# 비 오는 창
WX, WZ = 1.3, 3.2
box((WX, 2.46, WZ), (1.8, 0.06, 2.0), mat((52, 84, 128), 0.3))
white = mat((250, 250, 246))
for dx in (-0.9, 0, 0.9):
    box((WX + dx, 2.39, WZ), (0.09, 0.08, 2.09), white, 0.015)
for dz in (-1.0, 0, 1.0):
    box((WX, 2.39, WZ + dz), (1.89, 0.08, 0.09), white, 0.015)
box((WX, 2.33, WZ - 1.09), (2.1, 0.24, 0.08), white, 0.02)
rain = mat((182, 208, 236), 0.2)
for _ in range(30):
    x = WX + random.uniform(-0.82, 0.82)
    drop = box((x, 2.42, WZ), (0.014, 0.01, random.uniform(0.1, 0.2)), rain)
    phase, speed = random.random(), random.uniform(0.07, 0.11)
    for f in range(1, END + 1):
        drop.location.z = WZ + 0.85 - ((phase * 1.7 + f * speed) % 1.7)
        drop.keyframe_insert("location", frame=f)

# 빨래 건조대
metal = mat((186, 190, 196), 0.35)
cyl((-1.05, 1.2, 1.9), 0.035, 1.6, metal, (0, math.pi / 2, 0))
for x in (-1.82, -0.28):
    for s in (-1, 1):
        cyl((x, 1.2 + s * 0.2, 0.95), 0.028, 1.94, metal, (s * math.atan(0.2 / 0.95), 0, 0))
colors = [(232, 112, 96), (240, 196, 88), (100, 150, 190), (150, 184, 130), (236, 236, 232)]
for i, c in enumerate(colors):
    h = random.uniform(0.6, 0.9)
    pivot = bpy.data.objects.new("pivot", None)
    scene.collection.objects.link(pivot)
    pivot.location = (-1.65 + i * 0.3, 1.2, 1.9)
    cloth = box((0, 0, -h / 2), (0.26, 0.09, h), mat(c, 0.95), 0.03)
    cloth.parent = pivot
    for f in range(1, END + 1, 6):
        pivot.rotation_euler.x = math.radians(5) * math.sin(f / 18 + i)
        pivot.keyframe_insert("rotation_euler", frame=f)

# 캐릭터: 3D 몸
CX = 0.55
knit, skin, pants, shoe = mat((214, 112, 78), 1), mat((246, 204, 172)), mat((70, 82, 112)), mat((250, 248, 240))
for s in (-1, 1):
    cyl((CX + s * 0.19, 0, 0.3), 0.14, 0.46, pants)
    box((CX + s * 0.2, -0.07, 0.08), (0.28, 0.4, 0.16), shoe, 0.07)
    arm = cyl((CX + s * 0.52, 0, 0.88), 0.11, 0.62, knit, (0, -s * math.radians(24), 0))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.13, location=(CX + s * 0.66, 0, 0.57))
    done(skin)
box((CX, 0, 0.9), (0.84, 0.58, 0.9), knit, 0.27)
for k in range(5):  # 니트 골지
    box((CX, -0.292, 0.54 + k * 0.055), (0.56, 0.012, 0.018), mat((188, 92, 62), 1))


# 2D 머리 (직접 칠한 그림, 빌보드)
def head_image(name, happy):
    n = 512
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)  # y=0 이 바닥
    img = np.zeros((n, n, 4), np.float32)

    def paint(mask, rgb):
        img[mask] = (rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, 1)

    def ell(cx, cy, rx, ry):
        return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1

    def arc(cx, cy, w, h, th, up):
        t = (x - cx) / w
        curve = cy + (h * (1 - t * t) if up else -h * (1 - t * t))
        return (np.abs(t) <= 1) & (np.abs(y - curve) <= th)

    ink, hair, hairline = (52, 36, 32), (104, 66, 46), (66, 42, 32)
    paint(ell(256, 262, 232, 228) & (y > 70), hairline)
    paint(ell(256, 262, 222, 218) & (y > 80), hair)
    paint(ell(256, 222, 180, 172), hairline)
    paint(ell(256, 222, 172, 164), (250, 212, 180))
    bang = 318 + 20 * np.abs(np.sin((x - 120) / 62))
    paint(ell(256, 262, 222, 218) & (y > bang), hair)
    paint(ell(195, 420, 70, 20), (142, 96, 66))
    for s in (-1, 1):
        ex = 256 + s * 74
        paint(ell(256 + s * 116, 160, 34, 20), (244, 152, 146))
        if happy:
            paint(arc(ex, 208, 34, 24, 9, True), ink)
        else:
            paint(ell(ex, 212, 22, 30), ink)
            paint(ell(ex + 7, 224, 7, 9), (255, 255, 255))
            brow = 272 - s * (x - ex) * 0.34  # 안쪽이 올라간 걱정 눈썹
            paint((np.abs(x - ex) <= 34) & (np.abs(y - brow) <= 7), ink)
    if happy:
        mouth = ell(256, 140, 46, 46) & (y <= 140)
        paint(mouth, (150, 62, 60))
        paint(mouth & ell(256, 96, 30, 20), (240, 130, 128))
    else:
        paint((np.abs(x - 256) <= 48) & (np.abs(y - (122 + 9 * np.sin((x - 256) / 12))) <= 7), ink)
        paint(ell(410, 268, 24, 30) | ((y > 278) & (np.abs(x - 410) < (336 - y) * 0.36) & (y < 336)), (126, 196, 240))
    im = bpy.data.images.new(name, n, n, alpha=True)
    im.pixels.foreach_set(img.ravel())
    im.pack()
    return im


def head_plane(name, happy):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = head_image(name, happy)
    emit, clear, mix, out = (nt.nodes.new(t) for t in (
        "ShaderNodeEmission", "ShaderNodeBsdfTransparent", "ShaderNodeMixShader", "ShaderNodeOutputMaterial"))
    nt.links.new(tex.outputs["Color"], emit.inputs["Color"])
    nt.links.new(tex.outputs["Alpha"], mix.inputs["Fac"])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(emit.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    bpy.ops.mesh.primitive_plane_add(size=1.6, location=(CX, -0.06, 1.98), rotation=(math.pi / 2, 0, 0))
    return done(m)


for happy in (False, True):
    head = head_plane("happy" if happy else "worried", happy)
    for f, visible in ((1, not happy), (SWITCH, happy)):
        head.hide_render = head.hide_viewport = not visible
        head.keyframe_insert("hide_render", frame=f)
        head.keyframe_insert("hide_viewport", frame=f)
    for f in range(1, END + 1, 5):  # 살짝 숨쉬기, 표정 바뀔 때 통통
        pop = 0.12 * math.sin(math.pi * (f - SWITCH) / 15) if SWITCH <= f <= SWITCH + 15 else 0
        head.location.z = 1.98 + 0.025 * math.sin(f / 9) + pop
        head.keyframe_insert("location", frame=f)

# 카메라 푸시인
target = bpy.data.objects.new("target", None)
scene.collection.objects.link(target)
target.location = (0.0, 0, 1.85)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(cam)
cam.data.lens = 45
track = cam.constraints.new("TRACK_TO")
track.target, track.track_axis, track.up_axis = target, "TRACK_NEGATIVE_Z", "UP_Y"
for f, loc, tx in ((1, (1.5, -12.5, 3.8), 0.0), (END, (0.7, -9.2, 2.9), 0.15)):
    cam.location, target.location.x = loc, tx
    cam.keyframe_insert("location", frame=f)
    target.keyframe_insert("location", frame=f)
scene.camera = cam

# 조명
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (0.75, 0.78, 0.85, 1)
bg.inputs["Strength"].default_value = 0.45
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy, sun.data.color, sun.data.angle = 2.0, (1.0, 0.88, 0.72), math.radians(8)
sun.rotation_euler = (math.radians(48), 0, math.radians(28))
area = bpy.data.objects.new("area", bpy.data.lights.new("area", "AREA"))
area.data.energy, area.data.size, area.data.color = 80, 3, (1.0, 0.94, 0.86)
area.location, area.rotation_euler = (-1.0, -3.5, 4.0), (math.radians(52), 0, math.radians(-12))
for o in (sun, area):
    scene.collection.objects.link(o)

r = scene.render
r.engine = "BLENDER_EEVEE"
r.resolution_x, r.resolution_y, r.fps = 1080, 1920, 30
r.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Standard"
scene.frame_start, scene.frame_end = 1, END

if args.still:
    scene.frame_set(args.still)
    r.filepath = f"{args.out}/still_{args.still}.png"
    bpy.ops.render.render(write_still=True)
else:
    r.filepath = f"{args.out}/f_"
    bpy.ops.render.render(animation=True)
