---
name: blender-chanok-recipes
description: 100% 순수 블렌더(bpy) 작업에서 박스형 도형 대신 먼저 참고하는 레시피 모음. 쿠션·이불·모디파이어 베벨/서브디브/어레이·재질·조명·카메라 스니펫 TOP 15. 차녹(@chanok10101) 분석 기반.
---
# blender-chanok-recipes
**연결 안내: 100% 순수 블렌더 작업은 박스(큐브)를 쓰기 전에 이 스킬과 `docs/reports/chanok_blender_recipes_20261223.md` 를 먼저 본다.**

⚠ 채널 영상엔 자막·설명 수치가 없어 **채널 확인 수치는 1번(쿠션)뿐**. 나머지는 블렌더 표준 bpy 권장값이며 "채널 수치" 아님. 편별 수치가 확인되면 갱신. 블렌더 4.x 기준, 렌더 전 반드시 1컷 시험.

```python
import bpy, bmesh, math
from mathutils import Vector

def _obj(o): bpy.context.view_layer.objects.active=o; o.select_set(True); return o
def _mod(o,t,**kw):
    m=o.modifiers.new(t.title(),t)
    for k,v in kw.items(): setattr(m,k,v)
    return m

# 1. 쿠션 (채널 확인: Subdivide=20, Cloth Pressure=3, Gravity=0)
def make_pressure_cushion(size=1.0, cuts=20, pressure=3.0, frames=40):
    bpy.ops.mesh.primitive_cube_add(size=size); o=_obj(bpy.context.object)
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.subdivide(number_cuts=cuts); bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.use_gravity=False                       # Gravity=0
    c=_mod(o,'CLOTH'); s=c.settings; s.use_pressure=True; s.uniform_pressure_force=pressure
    c.collision_settings.use_self_collision=True
    for f in range(1,frames+1): bpy.context.scene.frame_set(f)
    bpy.ops.object.modifier_apply(modifier=c.name); bpy.ops.object.shade_smooth(); return o

# 2. 늘어진 담요 (표준값)
def make_draped_blanket(loc=(0,0,1.2), size=2.0, res=60, frames=60):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=res,y_subdivisions=res,size=size,location=loc)
    o=_obj(bpy.context.object); c=_mod(o,'CLOTH'); c.settings.quality=8; c.settings.mass=0.3
    c.collision_settings.use_self_collision=True
    for f in range(1,frames+1): bpy.context.scene.frame_set(f)
    bpy.ops.object.modifier_apply(modifier=c.name); bpy.ops.object.shade_smooth(); return o

# 3. 베벨 + 스무스 (박스 모서리 제거 — 모든 가구 기본)
def apply_bevel_smooth(o, width=0.02, segments=3):
    _mod(o,'BEVEL',width=width,segments=segments,limit_method='ANGLE'); bpy.context.view_layer.objects.active=o
    bpy.ops.object.shade_smooth(); return o

# 4. 서브디비전
def add_subsurf(o, levels=2, render=3): return _mod(o,'SUBSURF',levels=levels,render_levels=render)

# 5. 어레이 (층·난간·타일)
def add_array(o, count=5, offset=(1.05,0,0)):
    m=_mod(o,'ARRAY',count=count); m.use_relative_offset=True; m.relative_offset_displace=offset; return m

# 6. 솔리디파이 (얇은 천·벽 두께)
def add_solidify(o, t=0.02): return _mod(o,'SOLIDIFY',thickness=t,offset=0)

# 7. 디스플레이스 (나무결·주름 질감)
def add_displace(o, strength=0.02, scale=0.3):
    tx=bpy.data.textures.new('disp','CLOUDS'); tx.noise_scale=scale
    return _mod(o,'DISPLACE',texture=tx,strength=strength)

# 8. 미러 (캐릭터·대칭 소품)
def add_mirror(o): return _mod(o,'MIRROR',use_axis=(True,False,False),use_clip=True)

# 9. 아웃라인 (인버티드 헐: 솔리디파이 + 법선 반전 + 검정 재질)
def add_outline(o, t=0.015):
    m=bpy.data.materials.new('outline'); m.diffuse_color=(0,0,0,1); o.data.materials.append(m)
    s=_mod(o,'SOLIDIFY',thickness=-t,use_flip_normals=True,use_rim=False,material_offset=len(o.data.materials)-1); return s

# 10. PBR 재질 (Principled)
def make_pbr(name, color=(0.8,0.8,0.8,1), rough=0.5, metal=0.0):
    m=bpy.data.materials.new(name); m.use_nodes=True; b=m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value=color; b.inputs['Roughness'].default_value=rough; b.inputs['Metallic'].default_value=metal; return m

# 11. 그라데이션 재질 (Gradient Texture → ColorRamp)
def make_gradient(name, c1=(1,.3,.3,1), c2=(1,.9,.4,1)):
    m=bpy.data.materials.new(name); m.use_nodes=True; n=m.node_tree.nodes; l=m.node_tree.links
    g=n.new('ShaderNodeTexGradient'); r=n.new('ShaderNodeValToRGB'); tc=n.new('ShaderNodeTexCoord')
    r.color_ramp.elements[0].color=c1; r.color_ramp.elements[1].color=c2
    l.new(tc.outputs['Generated'],g.inputs['Vector']); l.new(g.outputs['Fac'],r.inputs['Fac'])
    l.new(r.outputs['Color'],n['Principled BSDF'].inputs['Base Color']); return m

# 12. 다중 머티리얼 슬롯
def assign_materials(o, mats, face_slots=None):
    for m in mats: o.data.materials.append(m)
    if face_slots:
        for p,i in zip(o.data.polygons,face_slots): p.material_index=i

# 13. AgX + HDRI 조명
def setup_agx_hdri(hdri_path, strength=1.0):
    sc=bpy.context.scene; sc.view_settings.view_transform='AgX'
    w=sc.world or bpy.data.worlds.new('W'); sc.world=w; w.use_nodes=True; n=w.node_tree.nodes
    e=n.new('ShaderNodeTexEnvironment'); e.image=bpy.data.images.load(hdri_path)
    bg=n['Background']; bg.inputs['Strength'].default_value=strength; w.node_tree.links.new(e.outputs['Color'],bg.inputs['Color'])

# 14. 3점 조명 (면광원)
def three_point_light(target=(0,0,1), key=800):
    for nm,loc,en in (('key',(3,-3,3),key),('fill',(-3,-2,2),key*.4),('rim',(0,3,3),key*.6)):
        d=bpy.data.lights.new(nm,'AREA'); d.energy=en; d.size=2
        o=bpy.data.objects.new(nm,d); bpy.context.collection.objects.link(o); o.location=loc
        c=o.constraints.new('TRACK_TO'); t=bpy.data.objects.new(nm+'_t',None); t.location=target
        bpy.context.collection.objects.link(t); c.target=t; c.track_axis='TRACK_NEGATIVE_Z'; c.up_axis='UP_Y'

# 15. 카메라 + 렌더 설정
def setup_camera(loc=(4,-4,2.5), target=(0,0,0.8), lens=50, res=(1080,1920)):
    cd=bpy.data.cameras.new('cam'); cd.lens=lens; co=bpy.data.objects.new('cam',cd); bpy.context.collection.objects.link(co)
    co.location=loc; d=Vector(target)-Vector(loc); co.rotation_euler=d.to_track_quat('-Z','Y').to_euler()
    sc=bpy.context.scene; sc.camera=co; sc.render.resolution_x,sc.render.resolution_y=res
    sc.render.film_transparent=False; return co
```
