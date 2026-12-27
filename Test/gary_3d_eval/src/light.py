"""太阳 + 天空。太阳方位 148°、高 28°。天空图里的太阳只给镜头看，照明用太阳灯（影子才利落、噪点才少）。"""
import bpy, math, os
from mathutils import Vector, Matrix
from .core import ROOT, link
AZ, EL = 148., 28.
SUN = Vector((math.sin(math.radians(AZ)) * math.cos(math.radians(EL)), math.cos(math.radians(AZ)) * math.cos(math.radians(EL)), math.sin(math.radians(EL))))
HDRI = 'kloofendal_38d_partly_cloudy_puresky'; HDRI_U, HDRI_EL = .60009765625, 37.79296875   # 天空图里太阳的水平位置（0–1）和高度角
def setup(sun=3.7, sky=.7, fill=2.3, hdri=HDRI, u=HDRI_U, el=HDRI_EL, res='4k', cap=5., color=(1., .905, .78)):
    """sun: 太阳灯垂直面照度；sky: 镜头直接看见的天空倍率；fill: 照明用的天光再乘多少倍。
    真照片里影子只比晒处暗 1–2 档、发青（review/NOTES.md 量的）；第一版天光太弱，影子暗 4 档还发黄，所以太阳 5.2→3.7、照明天光 ×2.3，看见的天不变。"""
    s = bpy.context.scene
    l = bpy.data.lights.new('SUN', 'SUN'); l.energy = sun; l.color = color; l.angle = math.radians(.7)
    o = bpy.data.objects.new('SUN', l); link(o); o.rotation_euler = SUN.to_track_quat('Z', 'Y').to_euler(); o.location = SUN * 30
    w = bpy.data.worlds.new('SKY'); s.world = w; w.use_nodes = True; t = w.node_tree; t.nodes.clear(); N = t.nodes.new
    out, bg, tc, mp, env = N('ShaderNodeOutputWorld'), N('ShaderNodeBackground'), N('ShaderNodeTexCoord'), N('ShaderNodeMapping'), N('ShaderNodeTexEnvironment')
    p = [f'{ROOT}/assets/ph/hdri/{hdri}_{res}.{e}' for e in ('exr', 'hdr')]; env.image = bpy.data.images.load([x for x in p if os.path.exists(x)][0], check_existing=True)
    # 把场景里的太阳方向转到天空图里太阳的位置：先绕竖轴转方位，再把高度差倾过去（北边天际线会抬起几度，被房子挡住）
    ph = math.pi - 2 * math.pi * u; e = math.radians(el); v2 = Vector((math.cos(ph) * math.cos(e), math.sin(ph) * math.cos(e), math.sin(e)))
    Rz = Matrix.Rotation(ph - math.atan2(SUN.y, SUN.x), 3, 'Z'); q = (Rz @ SUN).rotation_difference(v2); mp.inputs['Rotation'].default_value = (q.to_matrix() @ Rz).to_euler('XYZ')
    t.links.new(tc.outputs['Generated'], mp.inputs[0]); t.links.new(mp.outputs[0], env.inputs[0])
    lp = N('ShaderNodeLightPath'); mn = N('ShaderNodeMix'); mn.data_type = 'RGBA'
    cl = N('ShaderNodeMix'); cl.data_type = 'RGBA'; cl.blend_type = 'DARKEN'; cl.inputs[0].default_value = 1.; cl.inputs[7].default_value = (cap, cap, cap, 1)
    t.links.new(env.outputs[0], cl.inputs[6]); t.links.new(lp.outputs['Is Camera Ray'], mn.inputs[0]); t.links.new(cl.outputs[2], mn.inputs[6]); t.links.new(env.outputs[0], mn.inputs[7])
    t.links.new(mn.outputs[2], bg.inputs[0]); t.links.new(bg.outputs[0], out.inputs[0])
    see = N('ShaderNodeMath'); see.operation = 'MAXIMUM'; t.links.new(lp.outputs['Is Camera Ray'], see.inputs[0]); t.links.new(lp.outputs['Is Glossy Ray'], see.inputs[1])
    st = N('ShaderNodeMapRange'); st.inputs['To Min'].default_value = sky * fill; st.inputs['To Max'].default_value = sky; t.links.new(see.outputs[0], st.inputs['Value']); t.links.new(st.outputs[0], bg.inputs[1])
    w.cycles.sampling_method = 'MANUAL'; w.cycles.sample_map_resolution = 1024
    return o
def portal(name, loc, rot, sx, sy):
    """门窗口的光门户：告诉渲染器天光从这里进屋，屋里噪点少一半以上。面朝屋里。"""
    l = bpy.data.lights.new(name, 'AREA'); l.shape = 'RECTANGLE'; l.size = sx; l.size_y = sy; l.cycles.is_portal = True
    o = bpy.data.objects.new(name, l); link(o); o.location = loc; o.rotation_euler = rot; return o
