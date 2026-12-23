"""한국 신축 아파트 주방 3D v5 — 올림픽파크포레온 34D 화이트우드 실사 1:1 재현(무광 베이지 아일랜드+오크 엣지, 푸시도어 상부장, 600각 무광 타일,
매립 다운라이트·실링 에어컨·감지기, 얇은 걸레받이, 내추럴 오크 마루, 쉬폰 커튼+우드 블라인드). 스틸 전용(mp4 없음). v4 파일은 무변경.
  python scripts/mbuild_apt_kitchen_real_v5.py all [--samples 96] [--telegram]   # v4 vs v5 Before/After 시트 + 풀해상도 스틸


런처(일반 python):
  python scripts/mbuild_apt_kitchen_real_v2.py assets                 # CC0 에셋만 내려받기(캐시)
  python scripts/mbuild_apt_kitchen_real_v2.py all [--samples 96] [--telegram] [--config cfg.json]
  python scripts/mbuild_apt_kitchen_real_v2.py sheet|video [--light afternoon]
블렌더 내부(자동 호출): blender -b -P 이파일 -- cfg.json MODE OUT SAMPLES LIGHT
JSON 스위치: {"tone": antique_walnut|white_warm|wood_natural|modern_gray, "light": morning|afternoon|evening,
              "props": [flowers,dishes,mug,board]}
에셋: Poly Haven(CC0)·ambientCG(CC0) 2K — 캐시 D:\\tools\\3d-studio\\assets_cc0 (저장소 밖). 후보표 docs/reports/cc0_interior_assets_20261223.md
"""
import json
import math
import os
import random
import sys

try:
    import bpy
    from mathutils import Vector
    INSIDE = True
except ImportError:
    INSIDE = False

BLENDER = r"D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe"
OUTROOT = r"D:\shorts_preview\mbuild_apt_kitchen_v5"
V2FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mbuild_apt_kitchen_real_v4.py")
CACHE = r"D:\tools\3d-studio\assets_cc0"
HERE = os.path.dirname(os.path.abspath(__file__))
LIGHTS = ("morning", "afternoon", "evening")
LED_3000K = (1.0, 0.62, 0.32)   # v4: 2700K 쪽으로 더 따뜻하게

# 사용 에셋: 이름 -> (출처, id)
ASSETS = {
    "ceramic": ("ph", "marble_01"),            # 세라믹 상판(대리석결 세라믹)
    "porcelain": ("ph", "long_white_tiles"),   # 백스플래시 포세린 타일
    "oak": ("ph", "oak_veneer_01"),            # 오크 우드(하부장·아일랜드)
    "floor": ("ph", "wood_floor"),             # 오크 마루
    "wall": ("ph", "white_plaster_02"),        # 무광 화이트 도장 벽
    "steel": ("acg", "Metal032"),              # 스테인리스
    "walnut": ("ph", "european_walnut_veneer_04"),  # v4 짙은 월넛(하부장·아일랜드)
    "hdri": ("ph_hdri", "white_home_studio"),  # 실내 HDRI
}

TONES = {
    "kr_newapt": dict(wall=(1, 0.975, 0.94), lower=(0.9, 0.865, 0.79), upper=(0.94, 0.92, 0.87), island=(0.9, 0.865, 0.79),
                      lower_oak=False, floor_tint=(1.0, 0.9, 0.78)),
    "antique_walnut": dict(wall=(1, 0.96, 0.88), lower=(0.9, 0.9, 0.88), upper=(0.9, 0.86, 0.76), island=(0.9, 0.9, 0.88),
                           lower_oak=True, floor_tint=(0.92, 0.85, 0.78)),
    "white_warm": dict(wall=(1, 1, 1), lower=(0.9, 0.9, 0.88), upper=(0.93, 0.93, 0.92), island=(0.9, 0.9, 0.88),
                       lower_oak=False, floor_tint=(1.0, 0.95, 0.9)),
    "wood_natural": dict(wall=(1, 0.98, 0.94), lower=(1, 1, 1), upper=(0.88, 0.86, 0.8), island=(1, 1, 1),
                         lower_oak=True, floor_tint=(0.95, 0.9, 0.85)),
    "modern_gray": dict(wall=(0.8, 0.8, 0.82), lower=(0.28, 0.29, 0.3), upper=(0.5, 0.51, 0.52), island=(0.22, 0.23, 0.24),
                        lower_oak=False, floor_tint=(0.7, 0.7, 0.72)),
}

# 광원 3종: 태양·창밖 하늘·HDRI·3000K 간접등·펜던트·노출
LIGHTMODES = {
    "morning": dict(sun_col=(1.0, 0.94, 0.84), sun_e=6.0, sun_dir=(0.85, 0.5, -0.28), sky=(0.8, 0.9, 1.0), sky_st=4.5,
                    hdri=0.55, led_st=1.5, led_e=15, pend=1.0, exposure=-0.15),
    "afternoon": dict(sun_col=(1.0, 0.82, 0.58), sun_e=10.0, sun_dir=(0.9, 0.1, -0.45), sky=(1.0, 0.95, 0.85), sky_st=3.0,
                      hdri=0.35, led_st=4.0, led_e=30, pend=3.0, exposure=-0.3),
    "evening": dict(sun_col=(1.0, 0.55, 0.3), sun_e=1.2, sun_dir=(0.95, 0.1, -0.08), sky=(0.32, 0.42, 0.75), sky_st=0.9,
                    hdri=0.06, led_st=16.0, led_e=170, pend=14.0, exposure=0.35),
}


# ───────────────────────── 에셋 다운로드 (런처) ─────────────────────────
def _get(url, dest):
    import urllib.request
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "asset-fetch/1.0"})
    with urllib.request.urlopen(req, timeout=180) as r, open(dest + ".part", "wb") as f:
        f.write(r.read())
    os.replace(dest + ".part", dest)
    return dest


def _json(url):
    import urllib.request
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "asset-fetch/1.0"}), timeout=60))


def fetch_assets():
    """CC0 2K 에셋을 내려받아 {이름: {color, rough, normal, metal, hdri}} 경로 반환."""
    import glob
    import zipfile
    out = {}
    for name, (src, aid) in ASSETS.items():
        d = os.path.join(CACHE, aid)
        if src == "ph":
            f = _json(f"https://api.polyhaven.com/files/{aid}")
            maps = {}
            for key, k2 in (("color", "Diffuse"), ("rough", "Rough"), ("normal", "nor_gl")):
                if k2 in f and "2k" in f[k2]:
                    u = f[k2]["2k"]["jpg"]["url"]
                    maps[key] = _get(u, os.path.join(d, os.path.basename(u)))
            out[name] = maps
        elif src == "ph_hdri":
            u = _json(f"https://api.polyhaven.com/files/{aid}")["hdri"]["2k"]["hdr"]["url"]
            out[name] = {"hdri": _get(u, os.path.join(d, os.path.basename(u)))}
        else:  # ambientCG
            z = _get(f"https://ambientcg.com/get?file={aid}_2K-JPG.zip", os.path.join(d, aid + "_2K-JPG.zip"))
            if not glob.glob(os.path.join(d, "*_Color.jpg")):
                zipfile.ZipFile(z).extractall(d)
            pick = lambda suf: (glob.glob(os.path.join(d, f"*_{suf}.jpg")) or [None])[0]
            maps = {"color": pick("Color"), "rough": pick("Roughness"), "normal": pick("NormalGL"), "metal": pick("Metalness")}
            out[name] = {k: v for k, v in maps.items() if v}
        print("asset", name, aid, list(out[name]))
    return out


# ───────────────────────── 블렌더 내부 ─────────────────────────
def build(cfg, MODE, OUT, SAMPLES, LIGHT):
    tone = TONES[cfg.get("tone", "white_warm")]
    props = cfg.get("props", ["flowers", "dishes", "mug", "board"])
    A = cfg["assets"]; L = LIGHTMODES[LIGHT]
    res = cfg.get("res", [1080, 1920])
    os.makedirs(OUT, exist_ok=True); random.seed(11)
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene

    def mat(name, col, rough=0.5, metal=0.0, emit=None, st=0.0, coat=0.0):
        m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
        if coat: b.inputs["Coat Weight"].default_value = coat
        if emit: b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = st
        return m

    def pbr(name, key, size_m, tint=(1, 1, 1), rough_mul=1.0, metal=0.0, coat=0.0, normal_str=1.0, sat=1.0, val=1.0, rvar=0.12, bump=0.0, bump_scale=300.0):
        """CC0 PBR: Object 좌표 + 박스 투영(UV 없이 면마다 실크기 m 로 타일링)."""
        mp = A[key]; m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
        tc = nt.nodes.new("ShaderNodeTexCoord"); mapn = nt.nodes.new("ShaderNodeMapping")
        for i in range(3): mapn.inputs["Scale"].default_value[i] = 1.0 / size_m
        nt.links.new(tc.outputs["Object"], mapn.inputs["Vector"])

        def img(path, cs):
            n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(path); n.image.colorspace_settings.name = cs
            n.projection = 'BOX'; n.projection_blend = 0.25; nt.links.new(mapn.outputs["Vector"], n.inputs["Vector"]); return n
        if "color" in mp:
            c = img(mp["color"], "sRGB"); mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'
            mx.inputs["Factor"].default_value = 1.0; mx.inputs["B"].default_value = (*tint, 1)
            hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = sat; hs.inputs["Value"].default_value = val
            nt.links.new(c.outputs["Color"], hs.inputs["Color"]); nt.links.new(hs.outputs["Color"], mx.inputs["A"])
            nt.links.new(mx.outputs["Result"], b.inputs["Base Color"])
        if "rough" in mp:
            r = img(mp["rough"], "Non-Color"); ma = nt.nodes.new("ShaderNodeMath"); ma.operation = 'MULTIPLY'; ma.inputs[1].default_value = rough_mul
            # v4: 거칠기 맵 × 배율 + 저주파 Noise 편차(얼룩진 반사 = 생활감/미세 스크래치)
            nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 9.0; nz.inputs["Detail"].default_value = 8.0
            nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
            va = nt.nodes.new("ShaderNodeMath"); va.operation = 'MULTIPLY_ADD'; va.inputs[1].default_value = 2 * rvar; va.inputs[2].default_value = 1 - rvar
            nt.links.new(nz.outputs["Fac"], va.inputs[0])
            mv = nt.nodes.new("ShaderNodeMath"); mv.operation = 'MULTIPLY'; nt.links.new(ma.outputs["Value"], mv.inputs[0]); nt.links.new(va.outputs["Value"], mv.inputs[1])
            cl = nt.nodes.new("ShaderNodeMath"); cl.operation = 'MINIMUM'; cl.inputs[1].default_value = 1.0; nt.links.new(mv.outputs["Value"], cl.inputs[0])
            nt.links.new(r.outputs["Color"], ma.inputs[0]); nt.links.new(cl.outputs["Value"], b.inputs["Roughness"])
        if "normal" in mp:
            n = img(mp["normal"], "Non-Color"); nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = normal_str
            nt.links.new(n.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
        if bump:  # v4: 페인트 미세 엠보싱(고주파 Noise Bump) — 법선맵 없을 때/위에 추가
            bn = nt.nodes.new("ShaderNodeTexNoise"); bn.inputs["Scale"].default_value = bump_scale; bn.inputs["Detail"].default_value = 3.0
            nt.links.new(tc.outputs["Object"], bn.inputs["Vector"])
            bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.002
            nt.links.new(bn.outputs["Fac"], bp.inputs["Height"])
            if b.inputs["Normal"].is_linked: nt.links.new(b.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
            nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
        if "metal" in mp and metal:
            mt = img(mp["metal"], "Non-Color"); nt.links.new(mt.outputs["Color"], b.inputs["Metallic"])
        elif metal:
            b.inputs["Metallic"].default_value = metal
        if coat: b.inputs["Coat Weight"].default_value = coat
        return m

    def sss(m, w=0.15, rad=(0.4, 0.3, 0.2)):
        b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Subsurface Weight"].default_value = w; b.inputs["Subsurface Radius"].default_value = rad; return m

    def matte(name, col, rough=0.5, rvar=0.08, bump=0.0, speck=0.0):
        """무광 솔리드: 저주파 Noise 로 거칠기 편차 + (선택)미세 Bump/색 스펙클."""
        m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*col, 1)
        tc = nt.nodes.new("ShaderNodeTexCoord"); nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 14.0; nz.inputs["Detail"].default_value = 6.0
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = rough - rvar; mr.inputs["To Max"].default_value = rough + rvar
        nt.links.new(nz.outputs["Fac"], mr.inputs["Value"]); nt.links.new(mr.outputs["Result"], b.inputs["Roughness"])
        if speck:
            sn = nt.nodes.new("ShaderNodeTexNoise"); sn.inputs["Scale"].default_value = 220.0; sn.inputs["Detail"].default_value = 2.0
            nt.links.new(tc.outputs["Object"], sn.inputs["Vector"])
            mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = 'RGBA'; mx.inputs["Factor"].default_value = speck
            mx.inputs["A"].default_value = (*col, 1); mx.inputs["B"].default_value = (col[0] * 0.8, col[1] * 0.78, col[2] * 0.74, 1)
            nt.links.new(sn.outputs["Fac"], mx.inputs["Factor"]); nt.links.new(mx.outputs["Result"], b.inputs["Base Color"])
        if bump:
            bn = nt.nodes.new("ShaderNodeTexNoise"); bn.inputs["Scale"].default_value = 300.0; bn.inputs["Detail"].default_value = 3.0
            nt.links.new(tc.outputs["Object"], bn.inputs["Vector"])
            bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.0015
            nt.links.new(bn.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
        return m

    def box(loc, size, m, bevel=0.0, hide=False):
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o = bpy.context.object; o.scale = size
        bpy.ops.object.transform_apply(scale=True); o.data.materials.append(m)
        if bevel:
            md = o.modifiers.new("b", "BEVEL"); md.width = bevel; md.segments = 3
        o.hide_render = hide
        return o

    def cyl(loc, r, d, m, rot=(0, 0, 0), v=32):
        bpy.ops.mesh.primitive_cylinder_add(vertices=v, radius=r, depth=d, location=loc, rotation=rot); o = bpy.context.object
        o.data.materials.append(m); [setattr(p, "use_smooth", True) for p in o.data.polygons]; return o

    def sph(loc, scale, m):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=1, location=loc); o = bpy.context.object
        o.scale = scale; o.data.materials.append(m); [setattr(p, "use_smooth", True) for p in o.data.polygons]; return o

    def tube(points, r, m):
        cu = bpy.data.curves.new("tube", 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = 4
        sp = cu.splines.new('POLY'); sp.points.add(len(points) - 1)
        for p, c in zip(sp.points, points): p.co = (*c, 1)
        o = bpy.data.objects.new("tube", cu); sc.collection.objects.link(o); o.data.materials.append(m); return o

    RX0, RX1, RY0, RY1, H = -3.0, 3.0, -2.4, 3.0, 2.6
    wallm = matte("wall", tone["wall"], 0.85, 0.05, bump=0.12)     # 웜화이트 무광 실크벽지(약한 미세 Bump) — 회색 콘크리트 제거
    steel = pbr("steel", "steel", 0.6, metal=1.0, rough_mul=0.9)
    ceramic = matte("ceramic", (0.86, 0.79, 0.68), 0.5, 0.12, speck=0.25)   # 매트 연베이지 세라믹(미세 Roughness 편차)
    porcelain = matte("porcelain", (0.84, 0.78, 0.68), 0.5, 0.06)   # 600x600 무광 사각 타일(줄눈=Brick)
    _pn = porcelain.node_tree; _tc = _pn.nodes.new("ShaderNodeTexCoord"); _sp = _pn.nodes.new("ShaderNodeSeparateXYZ"); _cb = _pn.nodes.new("ShaderNodeCombineXYZ")
    _bk = _pn.nodes.new("ShaderNodeTexBrick"); _bk.offset = 0.0; _bk.squash = 1.0
    _bk.inputs["Scale"].default_value = 1.0; _bk.inputs["Brick Width"].default_value = 0.6; _bk.inputs["Row Height"].default_value = 0.6
    _bk.inputs["Mortar Size"].default_value = 0.0035; _bk.inputs["Color1"].default_value = (0.84, 0.78, 0.68, 1); _bk.inputs["Color2"].default_value = (0.82, 0.76, 0.66, 1)
    _bk.inputs["Mortar"].default_value = (0.62, 0.58, 0.52, 1)
    _pn.links.new(_tc.outputs["Object"], _sp.inputs[0]); _pn.links.new(_sp.outputs["X"], _cb.inputs["X"]); _pn.links.new(_sp.outputs["Z"], _cb.inputs["Y"])
    _pn.links.new(_cb.outputs["Vector"], _bk.inputs["Vector"]); _pn.links.new(_bk.outputs["Color"], _pn.nodes["Principled BSDF"].inputs["Base Color"])
    floor = pbr("floor", "floor", 1.2, tint=tone["floor_tint"], rough_mul=0.8, coat=0.03, rvar=0.15, sat=0.7, val=1.5)   # 내추럴 오크 반무광
    oak = pbr("oak", "oak", 0.8, rough_mul=0.9, coat=0.15, rvar=0.2)
    walnut = pbr("walnut", "walnut", 0.45, tint=(0.62, 0.5, 0.45), rough_mul=0.8, coat=0.06, rvar=0.3, val=0.7, normal_str=0.8)   # 결 따라 반무광 편차
    if tone["lower_oak"]: oak_low = walnut
    else: oak_low = oak
    paint_low = matte("lower", tone["lower"], 0.55, 0.06, bump=0.1)   # 무광 솔리드 도어
    paint_isl = matte("island", tone["island"], 0.55, 0.06, bump=0.1)
    paint_up = matte("upper", tone["upper"], 0.6, 0.05, bump=0.1)         # v4 크림/웜그레이 무광 몰딩
    gap = mat("gap", (0.05, 0.05, 0.05), 0.9)
    brass = mat("brass", (0.78, 0.55, 0.25), 0.32, 1.0)   # v4 브러시드 황동: 이방성 반사
    brass.node_tree.nodes["Principled BSDF"].inputs["Anisotropic"].default_value = 0.6
    _bn = brass.node_tree.nodes.new("ShaderNodeTexNoise"); _bn.inputs["Scale"].default_value = 400.0; _bn.inputs["Detail"].default_value = 2.0
    _bb = brass.node_tree.nodes.new("ShaderNodeBump"); _bb.inputs["Strength"].default_value = 0.15; _bb.inputs["Distance"].default_value = 0.0005
    brass.node_tree.links.new(_bn.outputs["Fac"], _bb.inputs["Height"]); brass.node_tree.links.new(_bb.outputs["Normal"], brass.node_tree.nodes["Principled BSDF"].inputs["Normal"])
    # 바닥: 오크 마루(통판 1장) + 벽·천장(창 구멍)
    box((0, 0.3, -0.025), (6.0, 5.6, 0.05), floor)
    WY0, WY1, WZ0, WZ1 = -1.2, 2.1, 0.4, 2.35      # 대형 통창
    box((0, RY1, H / 2), (6.2, 0.2, H), wallm); box((RX1, 0.3, H / 2), (0.2, 5.6, H), wallm)
    box((RX0, (RY0 + WY0) / 2, H / 2), (0.2, WY0 - RY0, H), wallm); box((RX0, (WY1 + RY1) / 2, H / 2), (0.2, RY1 - WY1, H), wallm)
    box((RX0, (WY0 + WY1) / 2, WZ0 / 2), (0.2, WY1 - WY0, WZ0), wallm); box((RX0, (WY0 + WY1) / 2, (WZ1 + H) / 2), (0.2, WY1 - WY0, H - WZ1), wallm)
    ceil = box((0, 0.3, H), (6.2, 5.6, 0.1), wallm)
    box((0, RY0, H / 2), (6.2, 0.2, H), wallm, hide=True)
    wf = mat("wframe", (0.93, 0.93, 0.92), 0.4)
    for y in (WY0, WY1): box((RX0 + 0.03, y, (WZ0 + WZ1) / 2), (0.16, 0.06, WZ1 - WZ0 + 0.06), wf)
    for z in (WZ0, WZ1): box((RX0 + 0.03, (WY0 + WY1) / 2, z), (0.16, WY1 - WY0 + 0.06, 0.06), wf)
    for y in (WY0 + (WY1 - WY0) / 3, WY0 + 2 * (WY1 - WY0) / 3): box((RX0 + 0.03, y, (WZ0 + WZ1) / 2), (0.1, 0.045, WZ1 - WZ0), wf)
    box((RX0 + 0.12, (WY0 + WY1) / 2, WZ0 + 0.02), (0.3, WY1 - WY0 + 0.1, 0.04), ceramic)   # 창턱
    # v3 창밖 톤 매칭: 단색 흰 판 → 위(하늘)→아래(실내 톤에 가까운 옅은 안개) 그라데이션 + 먼 스카이라인 실루엣
    skym = mat("sky", (1, 1, 1), 1, emit=L["sky"], st=L["sky_st"] * 0.8)
    snt = skym.node_tree; sb = snt.nodes["Principled BSDF"]
    stc = snt.nodes.new("ShaderNodeTexCoord"); ssep = snt.nodes.new("ShaderNodeSeparateXYZ"); sramp = snt.nodes.new("ShaderNodeMapRange")
    sramp.inputs["From Min"].default_value = 0.1; sramp.inputs["From Max"].default_value = 2.4
    smix = snt.nodes.new("ShaderNodeMix"); smix.data_type = 'RGBA'
    smix.inputs["A"].default_value = (0.78, 0.78, 0.76, 1); smix.inputs["B"].default_value = (*L["sky"], 1)
    snt.links.new(stc.outputs["Generated"], ssep.inputs[0]); snt.links.new(ssep.outputs["Z"], sramp.inputs["Value"])
    snt.links.new(sramp.outputs["Result"], smix.inputs["Factor"]); snt.links.new(smix.outputs["Result"], sb.inputs["Emission Color"])
    box((RX0 - 0.8, (WY0 + WY1) / 2, (WZ0 + WZ1) / 2), (0.02, WY1 - WY0 + 0.6, WZ1 - WZ0 + 0.6), skym)
    city = mat("city", (1, 1, 1), 1, emit=tuple(0.6 * c + 0.4 * 0.62 for c in L["sky"]), st=L["sky_st"] * 0.55)
    for cy_, cw_, chh_ in ((-1.5, 0.5, 0.55), (-0.9, 0.4, 0.8), (-0.4, 0.55, 0.45), (0.2, 0.4, 0.95), (0.7, 0.6, 0.6), (1.3, 0.45, 0.75), (1.8, 0.5, 0.5)):
        box((RX0 - 0.76, cy_, 0.1 + chh_ / 2), (0.04, cw_, chh_), city)
    # v3 경계 밀착 마감: 걸레받이 + 실리콘 마감선(바닥·벽·상판·창턱 경계)
    bb = matte("baseboard", (0.95, 0.93, 0.89), 0.5, 0.04)
    sil = mat("silicone", (0.97, 0.97, 0.96), 0.22, coat=0.4)
    box((RX0 + 0.1 + 0.0045, (RY0 + 2.4) / 2, 0.0425), (0.009, 2.4 - RY0, 0.085), bb, 0.001)     # 좌벽(창 아래 포함)
    box((RX1 - 0.1 - 0.0045, (RY0 + 2.3) / 2, 0.0425), (0.009, 2.3 - RY0, 0.085), bb, 0.001)     # 우벽(냉장고 앞까지)
    def bead(a, b, r=0.0045):
        a = Vector(a); b = Vector(b); d = b - a
        cy_ = bpy.data.objects.new("bead", bpy.data.curves.new("bead", 'CURVE')); cu = cy_.data; cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = 3
        sp = cu.splines.new('POLY'); sp.points.add(1); sp.points[0].co = (*a, 1); sp.points[1].co = (*b, 1)
        sc.collection.objects.link(cy_); cy_.data.materials.append(sil); return cy_
    bead((RX0 + 0.1 + 0.009, RY0, 0.085), (RX0 + 0.1 + 0.009, 2.4, 0.085))                       # 걸레받이 윗선(좌)
    bead((RX1 - 0.1 - 0.009, RY0, 0.085), (RX1 - 0.1 - 0.009, 2.3, 0.085))                       # 걸레받이 윗선(우)
    bead((RX0 + 0.1 + 0.002, WY0, WZ0 + 0.04), (RX0 + 0.1 + 0.002, WY1, WZ0 + 0.04))        # 창턱-벽
    # 하부장 + 세라믹 상판 (냉장고 x 2.1~2.9 제외)
    CT = 0.88; LX0, LX1 = -2.9, 2.05
    box(((LX0 + LX1) / 2, 2.7, (CT - 0.07) / 2 + 0.07), (LX1 - LX0, 0.6, CT - 0.07), paint_low, 0.004)
    box(((LX0 + LX1) / 2, 2.7, 0.035), (LX1 - LX0, 0.55, 0.07), mat("kick", (0.12, 0.12, 0.12), 0.7))
    SX0, SX1 = -0.55, 0.35
    box(((LX0 + SX0) / 2, 2.68, CT + 0.02), (SX0 - LX0, 0.66, 0.04), ceramic, 0.003)
    box(((SX1 + LX1) / 2, 2.68, CT + 0.02), (LX1 - SX1, 0.66, 0.04), ceramic, 0.003)
    box(((SX0 + SX1) / 2, 2.42, CT + 0.02), (SX1 - SX0, 0.16, 0.04), ceramic, 0.003); box(((SX0 + SX1) / 2, 2.96, CT + 0.02), (SX1 - SX0, 0.12, 0.04), ceramic, 0.003)
    box(((SX0 + SX1) / 2, 2.68, CT - 0.12), (SX1 - SX0, 0.5, 0.02), steel)                 # 싱크볼
    # 거위목 수전: 세로대 → 큰 아치 → 토출구
    fx, fy, fz = 0.0, 2.9, CT + 0.04
    cyl((fx, fy, fz + 0.02), 0.022, 0.04, steel)
    arc = [(fx, fy, fz + 0.02), (fx, fy, fz + 0.30)]
    for i in range(1, 11):
        a = math.pi * i / 10
        arc.append((fx, fy - 0.11 * (1 - math.cos(a)) - 0.0, fz + 0.30 + 0.11 * math.sin(a)))
    arc.append((fx, fy - 0.22, fz + 0.24)); arc.append((fx, fy - 0.22, fz + 0.2))
    tube(arc, 0.011, steel)
    cyl((fx + 0.07, fy, fz + 0.03), 0.01, 0.06, steel)                                     # 레버
    # 3구 인덕션: 블랙 글라스 + 링 3개(삼각 배치)
    CX, CY = 1.2, 2.68
    glass = mat("indglass", (0.015, 0.016, 0.02), 0.06, coat=0.8)
    box((CX, CY, CT + 0.043), (0.72, 0.52, 0.006), glass, 0.002)
    ring = mat("ring", (0.5, 0.5, 0.52), 0.35, 0.6)
    for (dx, dy, r) in ((-0.17, -0.1, 0.1), (0.17, -0.1, 0.1), (0.0, 0.12, 0.085)):
        bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.0035, location=(CX + dx, CY + dy, CT + 0.047)); o = bpy.context.object
        o.data.materials.append(ring)
    box((CX, CY - 0.235, CT + 0.047), (0.2, 0.012, 0.002), mat("indled", (1, 1, 1), 1, emit=(0.8, 0.9, 1.0), st=2.0))
    # 하부장 문 틈 + 손잡이
    for i in range(8):
        x = LX0 + (i + 0.5) * (LX1 - LX0) / 8
        box((x, 2.395, 0.5), (0.007, 0.01, 0.78), gap)
    # 백스플래시(포세린 타일) + 상부장
    box((0.0, 2.895, 1.18), (5.8, 0.02, 0.62), porcelain)
    UX0, UX1 = -2.9, 2.05
    UW = (UX1 - UX0) / 8; GX0 = UX0 + 6 * UW; GX1 = GX0 + UW      # 6번 칸 = 유리 찬장
    box(((UX0 + UX1) / 2, 2.82, 1.92), (UX1 - UX0, 0.35, 0.8), paint_up, 0.002)      # 손잡이 없는 푸시도어 상부장(8칸, 틈선만)
    for i in range(1, 8):
        x = UX0 + i * (UX1 - UX0) / 8
        box((x, 2.64, 1.92), (0.005, 0.01, 0.78), gap)
    # 상판-백스플래시 / 백스플래시-상부장 실리콘 마감선
    bead((LX0, 2.882, CT + 0.043), (SX0, 2.882, CT + 0.043)); bead((SX1, 2.882, CT + 0.043), (LX1, 2.882, CT + 0.043))
    bead((UX0, 2.882, 1.5), (UX1, 2.882, 1.5))
    # 상부장 하부 3000K 간접등(LED 스트립 + 영역광)
    led = mat("led", (1, 1, 1), 1, emit=LED_3000K, st=L["led_st"])
    box(((UX0 + UX1) / 2, 2.68, 1.5), (UX1 - UX0 - 0.1, 0.02, 0.015), led)
    ar = bpy.data.objects.new("ledlight", bpy.data.lights.new("ledlight", 'AREA')); sc.collection.objects.link(ar)
    ar.data.shape = 'RECTANGLE'; ar.data.size = UX1 - UX0; ar.data.size_y = 0.25; ar.data.energy = L["led_e"]; ar.data.color = LED_3000K
    ar.location = ((UX0 + UX1) / 2, 2.65, 1.46); ar.rotation_euler = (0, 0, 0)
    # 냉장고
    box((2.5, 2.65, 1.0), (0.8, 0.7, 2.0), steel, 0.01)
    box((2.5, 2.295, 1.0), (0.01, 0.01, 2.0), gap)
    # 아일랜드(오크 사이드 + 세라믹 상판)
    IX0, IX1, IY0, IY1 = -1.3, 1.4, 0.55, 1.35
    box(((IX0 + IX1) / 2, (IY0 + IY1) / 2 - 0.05, 0.43), (IX1 - IX0 - 0.1, IY1 - IY0 - 0.1, 0.86), paint_isl, 0.005)
    box(((IX0 + IX1) / 2, (IY0 + IY1) / 2, CT + 0.02), (IX1 - IX0 + 0.05, IY1 - IY0 + 0.05, 0.04), oak, 0.002)       # 얇은 오크 엣지
    box(((IX0 + IX1) / 2, (IY0 + IY1) / 2, CT + 0.0425), (IX1 - IX0 + 0.012, IY1 - IY0 + 0.012, 0.006), ceramic, 0.001)  # 세라믹 상판(엣지 안쪽)
    for i in range(5):
        box((IX0 + 0.1 + (i + 0.5) * (IX1 - IX0 - 0.2) / 5, IY0 + 0.045, 0.45), (0.007, 0.01, 0.8), gap)
    box(((IX0 + IX1) / 2, IY0 + 0.02, 0.06), (IX1 - IX0 - 0.2, 0.01, 0.015), led)
    pm = mat("pend", (0.1, 0.1, 0.1), 0.4, 0.8); glow = mat("glow", (1, 1, 1), 1, emit=LED_3000K, st=L["pend"])
    for px in (-0.5, 0.6):
        cyl((px, 0.95, 2.1), 0.004, 1.0, pm); sph((px, 0.95, 1.62), (0.13, 0.13, 0.13), glow)
        cyl((px, 0.95, 1.7), 0.07, 0.1, pm)
    # 소품: 꽃·접시·머그컵·도마
    if "flowers" in props:
        vm = mat("vase", (0.95, 0.95, 0.93), 0.1, coat=0.6); cyl((-0.7, 0.95, CT + 0.14), 0.055, 0.28, vm)
        for k in range(9):
            a = random.random() * 6.28; r = random.uniform(0.0, 0.05); hh = random.uniform(0.2, 0.34)
            cyl((-0.7 + math.cos(a) * r, 0.95 + math.sin(a) * r, CT + 0.28 + hh / 2), 0.003, hh, mat("stem", (0.15, 0.35, 0.1), 0.6), v=6)
            col = random.choice([(0.9, 0.35, 0.4), (0.95, 0.8, 0.85), (0.98, 0.9, 0.5)])
            sph((-0.7 + math.cos(a) * r * 2.5, 0.95 + math.sin(a) * r * 2.5, CT + 0.28 + hh), (0.03, 0.03, 0.022), mat("bl", col, 0.5))
    if "dishes" in props:
        pl = sss(mat("plate", (0.96, 0.96, 0.94), 0.12, coat=0.5), 0.12)
        for k in range(4): cyl((0.65, 0.95, CT + 0.04 + k * 0.014), 0.11, 0.012, pl)
        cyl((0.65, 0.95, CT + 0.04 + 4 * 0.014 + 0.02), 0.045, 0.03, pl)
    if "mug" in props:
        cyl((1.1, 0.85, CT + 0.05), 0.04, 0.09, mat("mug", (0.25, 0.4, 0.55), 0.2, coat=0.6))
    if "board" in props:
        box((-1.9, 2.6, CT + 0.055), (0.45, 0.3, 0.025), oak, 0.006)
        sph((-1.85, 2.6, CT + 0.095), (0.05, 0.05, 0.04), mat("lemon", (0.95, 0.8, 0.15), 0.4)); sph((-1.7, 2.58, CT + 0.092), (0.045, 0.045, 0.035), mat("lime", (0.4, 0.7, 0.15), 0.4))
    # v3 생활 데코: 칼꽂이 · 양념병 3개 · 접은 행주 · 실내 화분(상판/창턱 위, 실제 비율)
    CTT = CT + 0.04                                                                   # 상판 윗면
    kb = mat("knifeblock", (0.45, 0.3, 0.17), 0.5, coat=0.2); kh = mat("knifehandle", (0.04, 0.04, 0.045), 0.35); ks = mat("knifesteel", (0.8, 0.8, 0.82), 0.2, 1.0)
    box((-1.45, 2.78, CTT + 0.1), (0.1, 0.14, 0.2), kb, 0.005)
    for k, (kx, kz) in enumerate(((-0.025, 0.0), (0.0, 0.01), (0.025, 0.0), (-0.012, -0.015))):
        box((-1.45 + kx, 2.78 + kz * 2, CTT + 0.2 + 0.035), (0.016, 0.014, 0.07), kh, 0.002)
    for i, (bx, h_, col_, cap_) in enumerate(((1.68, 0.13, (0.55, 0.32, 0.12), (0.1, 0.1, 0.1)), (1.82, 0.16, (0.92, 0.92, 0.9), (0.55, 0.38, 0.22)), (1.96, 0.115, (0.2, 0.28, 0.16), (0.9, 0.9, 0.88)))):
        sg = mat("spice%d" % i, col_, 0.12, coat=0.6)
        cyl((bx, 2.82, CTT + h_ / 2), 0.031, h_, sg); cyl((bx, 2.82, CTT + h_ + 0.012), 0.027, 0.024, mat("cap%d" % i, cap_, 0.4))
        box((bx, 2.82 - 0.0315, CTT + h_ * 0.5), (0.04, 0.002, h_ * 0.4), mat("lab%d" % i, (0.96, 0.94, 0.88), 0.7))
    tw = sss(mat("towel", (0.9, 0.88, 0.82), 0.95), 0.2); tws = mat("towelstripe", (0.35, 0.45, 0.55), 0.95)
    for k in range(3):
        t_ = box((-0.74, 2.7, CTT + 0.012 + k * 0.022), (0.27 - k * 0.008, 0.17, 0.022), tw, 0.008); t_.rotation_euler = (0, 0, math.radians(3 - k * 1.5))
    t_ = box((-0.74, 2.7 - 0.0, CTT + 0.012 + 2 * 0.022 + 0.0125), (0.012, 0.17, 0.003), tws); t_.rotation_euler = (0, 0, math.radians(0))
    pot = sss(mat("pot", (0.88, 0.86, 0.82), 0.5, coat=0.15), 0.1); soil = mat("soil", (0.1, 0.07, 0.05), 0.9); leaf = sss(mat("leaf", (0.12, 0.33, 0.1), 0.45, coat=0.05), 0.3, (0.1, 0.4, 0.05))
    for (px_, py_, pz_, pr_, ph_, nl_) in ((-2.68, 2.72, CTT, 0.07, 0.13, 9),):
        cyl((px_, py_, pz_ + ph_ / 2), pr_, ph_, pot); cyl((px_, py_, pz_ + ph_ - 0.005), pr_ * 0.9, 0.012, soil)
        for k in range(nl_):
            a = 6.2832 * k / nl_ + random.random() * 0.4; tilt = random.uniform(0.5, 0.9); ln = random.uniform(0.11, 0.17)
            lf = sph((px_ + math.cos(a) * 0.035, py_ + math.sin(a) * 0.035, pz_ + ph_ + 0.04 + ln * 0.5 * math.cos(tilt)), (0.022, 0.022, ln), leaf)
            lf.rotation_euler = (math.sin(a) * tilt, -math.cos(a) * tilt, 0)
    # ── v5 한국 신축 디테일 ──
    CEIL = H - 0.05                                                                    # 천장 아랫면
    trim = matte("dltrim", (0.95, 0.94, 0.92), 0.4, 0.03); dlg = mat("dlglow", (1, 1, 1), 1, emit=LED_3000K, st=14.0)
    for row_y in (0.6, 1.9):                                                           # 소형 매립 다운라이트 일렬
        for k in range(6):
            dx = -2.2 + k * 0.9
            cyl((dx, row_y, CEIL - 0.004), 0.05, 0.008, trim); cyl((dx, row_y, CEIL - 0.009), 0.037, 0.004, dlg)
            if k % 2 == 0:
                sp_ = bpy.data.objects.new("dl", bpy.data.lights.new("dl", 'SPOT')); sc.collection.objects.link(sp_)
                sp_.data.energy = 90 if LIGHT != "evening" else 220; sp_.data.spot_size = math.radians(100); sp_.data.spot_blend = 0.7; sp_.data.color = LED_3000K
                sp_.data.shadow_soft_size = 0.04; sp_.location = (dx, row_y, CEIL - 0.03)
    ac = matte("acpanel", (0.96, 0.96, 0.95), 0.35, 0.03)                              # 실링 에어컨(천장 매립 패널)
    box((1.55, -0.3, CEIL - 0.008), (0.84, 0.84, 0.016), ac, 0.004); box((1.55, -0.3, CEIL - 0.0185), (0.62, 0.62, 0.006), mat("acvent", (0.78, 0.78, 0.77), 0.6))
    for k in range(-3, 4): box((1.55, -0.3 + k * 0.075, CEIL - 0.0225), (0.58, 0.012, 0.004), gap)
    box((1.55, -0.3 + 0.42, CEIL - 0.02), (0.06, 0.012, 0.004), mat("acled", (0.2, 1.0, 0.4), 1, emit=(0.2, 1.0, 0.4), st=3.0))
    cyl((-1.8, 1.7, CEIL - 0.012), 0.055, 0.024, ac); cyl((-1.8, 1.7, CEIL - 0.026), 0.03, 0.006, mat("smoke", (0.9, 0.9, 0.9), 0.5))   # 화재감지기
    cyl((-1.8 + 0.035, 1.7, CEIL - 0.031), 0.004, 0.003, mat("smokeled", (1, 0.1, 0.05), 1, emit=(1, 0.1, 0.05), st=4.0))
    # 바닥 판재 줄눈(긴 판재 결, 폭 190mm)
    seam = mat("seam", (0.12, 0.08, 0.05), 0.8)
    # 창가: 쉬폰 화이트 커튼(주름 스트립, 반투명) + 우드 블라인드(상단 1/3 내림)
    cur = mat("curtain", (0.97, 0.96, 0.93), 0.9); cb_ = cur.node_tree.nodes["Principled BSDF"]; cb_.inputs["Alpha"].default_value = 0.42
    cb_.inputs["Subsurface Weight"].default_value = 0.0
    NS = 46; cy0, cy1 = WY0 - 0.25, WY1 + 0.25
    for k in range(NS):
        yy = cy0 + (cy1 - cy0) * k / (NS - 1)
        box((RX0 + 0.42 + 0.035 * math.sin(k * 1.35), yy, 1.3), (0.012, (cy1 - cy0) / NS * 1.6, 2.4), cur)
    box((RX0 + 0.42, (cy0 + cy1) / 2, 2.52), (0.03, cy1 - cy0 + 0.1, 0.03), mat("crod", (0.9, 0.9, 0.88), 0.4))
    blind = oak
    box((RX0 + 0.16, (WY0 + WY1) / 2, WZ1 - 0.03), (0.07, WY1 - WY0 - 0.1, 0.06), blind, 0.004)
    for k in range(14):
        sl = box((RX0 + 0.16, (WY0 + WY1) / 2, WZ1 - 0.08 - k * 0.052), (0.06, WY1 - WY0 - 0.12, 0.007), blind); sl.rotation_euler = (0, math.radians(32), 0)
    box((RX0 + 0.12, (WY0 + WY1) / 2, WZ1 - 0.08 - 13 * 0.052 - 0.03), (0.02, WY1 - WY0 - 0.16, 0.012), blind)
    # 식탁 의자(원목) — 아일랜드 옆
    chm = oak
    for cx_ in (1.55, 2.05):
        cyy = 0.2
        box((cx_, cyy, 0.45), (0.44, 0.44, 0.04), chm, 0.008)
        for lx_, ly_ in ((-0.19, -0.19), (0.19, -0.19), (-0.19, 0.19), (0.19, 0.19)): box((cx_ + lx_, cyy + ly_, 0.215), (0.035, 0.035, 0.43), chm, 0.004)
        for lx_ in (-0.19, 0.19): box((cx_ + lx_, cyy - 0.21, 0.7), (0.035, 0.03, 0.5), chm, 0.004)
        box((cx_, cyy - 0.21, 0.82), (0.44, 0.03, 0.12), chm, 0.01)
    # 조명: 창 햇빛 + 보조광 + 실내 HDRI 월드
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN')); sc.collection.objects.link(sun)
    sun.data.energy = L["sun_e"]; sun.data.angle = math.radians(2.5); sun.data.color = L["sun_col"]
    sun.rotation_euler = Vector(L["sun_dir"]).normalized().to_track_quat('-Z', 'Y').to_euler()
    fill = bpy.data.objects.new("fill", bpy.data.lights.new("fill", 'AREA')); sc.collection.objects.link(fill)
    fill.data.shape = 'RECTANGLE'; fill.data.size = 3.0; fill.data.size_y = 1.5; fill.data.energy = 60 if LIGHT != "evening" else 25; fill.data.color = (1.0, 0.95, 0.9)
    fill.location = (0, -1.8, 2.4); fill.rotation_euler = (Vector((0, 1.5, 0.8)) - Vector((0, -1.8, 2.4))).normalized().to_track_quat('-Z', 'Y').to_euler()
    sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True; wt = sc.world.node_tree
    for n in list(wt.nodes): wt.nodes.remove(n)
    env = wt.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(A["hdri"]["hdri"])
    bg = wt.nodes.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = L["hdri"]
    wo = wt.nodes.new("ShaderNodeOutputWorld")
    wt.links.new(env.outputs["Color"], bg.inputs["Color"]); wt.links.new(bg.outputs[0], wo.inputs[0])
    # v4 모서리 Bevel 셰이더 노드(렌더 시 미세 하이라이트 걸림): 법선 입력을 Bevel 출력으로
    for m_ in list(bpy.data.materials):
        if not m_.use_nodes or m_.name in ("cabglass", "sky", "city", "led", "glow", "cabled", "indled"): continue
        nt_ = m_.node_tree; b_ = nt_.nodes.get("Principled BSDF")
        if b_ is None: continue
        bv = nt_.nodes.new("ShaderNodeBevel"); bv.samples = 8; bv.inputs["Radius"].default_value = 0.003
        if b_.inputs["Normal"].is_linked: nt_.links.new(b_.inputs["Normal"].links[0].from_socket, bv.inputs["Normal"])
        nt_.links.new(bv.outputs["Normal"], b_.inputs["Normal"])
    # v3 접촉 그림자(AO): 모든 PBR 베이스컬러에 AO 노드(다른 오브젝트 포함) 곱 → 맞닿는 틈·모서리가 깊게 가라앉아 '붕 뜸' 제거
    for m_ in list(bpy.data.materials):
        if not m_.use_nodes: continue
        nt_ = m_.node_tree; b_ = nt_.nodes.get("Principled BSDF")
        if b_ is None or b_.inputs["Emission Strength"].default_value > 0.2 or m_.name in ("cabglass", "sky"): continue
        bc = b_.inputs["Base Color"]; ao = nt_.nodes.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inside = False; ao.only_local = False
        ao.inputs["Distance"].default_value = 0.14
        mx_ = nt_.nodes.new("ShaderNodeMix"); mx_.data_type = 'RGBA'; mx_.inputs["Factor"].default_value = 0.9
        if bc.is_linked:
            src = bc.links[0].from_socket; nt_.links.new(src, ao.inputs["Color"]); nt_.links.new(src, mx_.inputs["A"])
        else:
            ao.inputs["Color"].default_value = bc.default_value; mx_.inputs["A"].default_value = bc.default_value
        nt_.links.new(ao.outputs["Color"], mx_.inputs["B"]); nt_.links.new(mx_.outputs["Result"], bc)
    # 렌더 설정 (OptiX GPU + OIDN)
    sc.render.engine = 'CYCLES'; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 8
    sc.cycles.device = 'CPU'
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA"):
            pr.compute_device_type = t; pr.get_devices(); gp = [x for x in pr.devices if x.type == t]
            if gp:
                for x in pr.devices: x.use = (x.type == t)
                sc.cycles.device = 'GPU'; print("GPU", t); break
    except Exception as e:
        print("gpu err", e)
    try: sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Base Contrast'; sc.view_settings.exposure = L["exposure"]
    cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
    ceil.visible_shadow = False

    def aim(pos, tgt, lens):
        cam.lens = lens; co.location = pos; co.rotation_euler = (tgt - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()

    if MODE == "sheet":
        sc.render.resolution_x, sc.render.resolution_y = 960, 540
        for name, pos, tgt, lens in (("1_wide", (-0.6, -1.9, 1.45), (0.1, 2.0, 1.0), 22), ("2_counter", (0.2, 0.3, 1.4), (0.5, 2.7, 1.0), 30)):
            aim(pos, Vector(tgt), lens); sc.render.filepath = os.path.join(OUT, f"{LIGHT}_{name}.png"); bpy.ops.render.render(write_still=True)
    else:  # still: 세로 풀해상도 1장 (mp4 없음)
        sc.render.resolution_x, sc.render.resolution_y = res
        aim((-0.3, -2.0, 1.25), Vector((-0.3, 2.7, 1.0)), 18)
        sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = os.path.join(OUT, f"{LIGHT}_still.png")
        bpy.ops.render.render(write_still=True)


# ───────────────────────── 런처 ─────────────────────────
def launcher(argv):
    import shutil, subprocess
    mode = argv[0]; samples = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 96
    tele = "--telegram" in argv
    cfgp = argv[argv.index("--config") + 1] if "--config" in argv else os.path.join(HERE, "configs", "apt_kitchen_v5.json")
    cfg = json.load(open(cfgp, encoding="utf-8"))
    os.makedirs(OUTROOT, exist_ok=True)
    cfg["assets"] = fetch_assets()
    if mode == "assets":
        return 0
    run_cfg = os.path.join(OUTROOT, "_run_cfg.json"); json.dump(cfg, open(run_cfg, "w", encoding="utf-8"), ensure_ascii=False)
    light = argv[argv.index("--light") + 1] if "--light" in argv else cfg.get("light", "afternoon")
    outs = []

    old_cfg = os.path.join(OUTROOT, "_run_cfg_v4.json"); json.dump(dict(cfg, tone="antique_walnut"), open(old_cfg, "w", encoding="utf-8"), ensure_ascii=False)

    def run(script, m, out, s, lt):
        r = subprocess.run([BLENDER, "-b", "-P", script, "--", old_cfg if script == V2FILE else run_cfg, m, out, str(s), lt], capture_output=True, text=True)
        print(r.stdout[-400:], r.stderr[-300:])
        return r.returncode == 0

    if mode in ("sheet", "all"):
        d2 = os.path.join(OUTROOT, "_tmp_v4a"); d3 = os.path.join(OUTROOT, "_tmp_v5")
        shutil.rmtree(d2, ignore_errors=True); shutil.rmtree(d3, ignore_errors=True)
        if run(V2FILE, "sheet", d2, samples, light) and run(os.path.abspath(__file__), "sheet", d3, samples, light):
            sheet = os.path.join(OUTROOT, "v4_vs_v5_before_after.png")
            from PIL import Image, ImageDraw, ImageFont
            W, Hh = 960, 540; im = Image.new("RGB", (W * 2, Hh * 2), (20, 20, 20)); dr = ImageDraw.Draw(im)
            try: ft = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 34)
            except Exception: ft = ImageFont.load_default()
            for c, (d, lab) in enumerate(((d2, "BEFORE v4"), (d3, "AFTER v5 한국신축 실사 1:1"))):
                for r_, nm in enumerate(("1_wide", "2_counter")):
                    im.paste(Image.open(os.path.join(d, f"{light}_{nm}.png")).convert("RGB"), (c * W, r_ * Hh))
                dr.text((c * W + 16, 12), lab, font=ft, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
            im.save(sheet); outs.append(sheet)
            shutil.rmtree(d2, ignore_errors=True); shutil.rmtree(d3, ignore_errors=True)
    if mode in ("still", "all"):
        d = os.path.join(OUTROOT, "_tmp_still"); shutil.rmtree(d, ignore_errors=True)
        if run(os.path.abspath(__file__), "still", d, max(128, samples), light):
            dst = os.path.join(OUTROOT, f"kitchen_v5_still_{light}.png"); shutil.copy(os.path.join(d, f"{light}_still.png"), dst)
            outs.append(dst); shutil.rmtree(d, ignore_errors=True)
    # 블렌더는 -b 서브프로세스라 종료 시 VRAM 자동 반환
    print("OUT", outs)
    if tele and outs:
        sys.path.insert(0, os.path.join(HERE, "..", "tools")); import telegram_notify as tn
        for p in outs:
            tn.send_video(p, "한국형 주방 3D v5 " + os.path.basename(p), force=True)
        tn.send_text("주방 3D v5(신축 실사 1:1 스틸) 완료: " + ", ".join(os.path.basename(p) for p in outs) + " → " + OUTROOT)
    return 0 if outs else 1


if __name__ == "__main__":
    if INSIDE:
        a = sys.argv[sys.argv.index("--") + 1:]
        build(json.load(open(a[0], encoding="utf-8")), a[1], a[2], int(a[3]), a[4])
    else:
        sys.exit(launcher(sys.argv[1:] or ["all"]))
