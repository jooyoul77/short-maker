"""여의도 히어로 실사 카메라 필터 (Blender 5.x 컴포지터). three3d_yeouido_hero_v2.py `--filmic` 에서 호출.

체인(씬 선형 기준): RenderLayers → 대기 원근(Mist 믹스) → Glare(Fog Glow, 약하게) → Lens Distortion(색수차 0.002)
  → 비네팅(타원 마스크 블러 곱) → 필름 그레인(노이즈 곱) → 출력.  컬러 매니지먼트는 AgX + Medium High Contrast.
"""
import bpy


def _set(sock, val):
    try:
        sock.default_value = val
    except Exception as e:  # 열거형 이름 차이 진단용
        items = []
        try:
            items = [i.identifier for i in sock.bl_rna.properties["default_value"].enum_items]
        except Exception:
            pass
        print("FILMIC_SET_FAIL", sock.name, val, e, items)


def apply(scene, mist_start=70.0, mist_depth=900.0, haze_strength=0.55, haze_color=(0.50, 0.58, 0.68),
          glare_strength=0.18, glare_thresh=1.6, dispersion=0.002, vignette=0.28, grain=0.07, exposure=0.0):
    vl = scene.view_layers[0]
    vl.use_pass_mist = True
    w = scene.world
    w.mist_settings.start = mist_start
    w.mist_settings.depth = mist_depth
    w.mist_settings.falloff = "QUADRATIC"

    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = exposure
    scene.view_settings.gamma = 1.0

    g = bpy.data.node_groups.new("Filmic", "CompositorNodeTree")
    g.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    N = g.nodes.new
    rl = N("CompositorNodeRLayers")
    rl.scene = scene
    rl.layer = vl.name
    outn = N("NodeGroupOutput")

    def mix(a, b, fac, blend="MIX"):
        m = N("ShaderNodeMix")
        m.data_type = "RGBA"
        m.blend_type = blend
        m.clamp_result = False
        ins = [s for s in m.inputs if s.enabled]
        # 활성 소켓 순서: Factor, A, B
        fac_s, a_s, b_s = ins[0], ins[1], ins[2]
        if isinstance(fac, (int, float)):
            fac_s.default_value = fac
        else:
            g.links.new(fac, fac_s)
        for s, v in ((a_s, a), (b_s, b)):
            if hasattr(v, "bl_idname"):
                g.links.new(v, s)
            else:
                s.default_value = v
        return m, [o for o in m.outputs if o.enabled][0]

    img = rl.outputs["Image"]
    mist = rl.outputs["Mist"]

    # 1) 대기 원근: 하늘(mist≈1 인 배경)은 제외하고 멀리 있는 건물만 옅은 도심 공기층으로
    mul = N("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = haze_strength
    g.links.new(mist, mul.inputs[0])
    mfac = mul.outputs[0]
    if scene.get("filmic_protect_sky", True):
        inv = N("ShaderNodeMath")
        inv.operation = "LESS_THAN"          # mist < 0.999 → 지오메트리
        inv.inputs[1].default_value = 0.999
        g.links.new(mist, inv.inputs[0])
        both = N("ShaderNodeMath")
        both.operation = "MULTIPLY"
        g.links.new(mul.outputs[0], both.inputs[0])
        g.links.new(inv.outputs[0], both.inputs[1])
        mfac = both.outputs[0]
    _, cur = mix(img, (*haze_color, 1.0), mfac)

    # 2) Glare Fog Glow (약하게: 유리 반사·하늘 번짐)
    gl = N("CompositorNodeGlare")
    g.links.new(cur, gl.inputs["Image"])
    _set(gl.inputs["Type"], "Fog Glow")
    _set(gl.inputs["Quality"], "High")
    _set(gl.inputs["Threshold"], glare_thresh)
    _set(gl.inputs["Strength"], glare_strength)
    _set(gl.inputs["Size"], 0.6)
    cur = gl.outputs["Image"]

    # 3) Lens Distortion 극미세(색수차)
    ld = N("CompositorNodeLensdist")
    g.links.new(cur, ld.inputs["Image"])
    _set(ld.inputs["Distortion"], 0.0)
    _set(ld.inputs["Dispersion"], dispersion)
    _set(ld.inputs["Fit"], True)
    cur = ld.outputs["Image"]

    # 4) 비네팅
    em = N("CompositorNodeEllipseMask")
    _set(em.inputs["Size"], (1.25, 1.0))
    _set(em.inputs["Position"], (0.5, 0.5))
    _set(em.inputs["Value"], 1.0)
    bl = N("CompositorNodeBlur")
    g.links.new(em.outputs["Mask"], bl.inputs["Image"])
    _bs = scene.render.resolution_x * 0.22
    _set(bl.inputs["Size"], (_bs, _bs))
    _set(bl.inputs["Type"], "Gaussian")
    _, cur = mix(cur, bl.outputs["Image"], vignette, "MULTIPLY")      # 가장자리만 어둡게

    # 5) 필름 그레인
    ic = N("CompositorNodeImageCoordinates")
    g.links.new(cur, ic.inputs["Image"])
    nz = N("ShaderNodeTexNoise")
    nz.noise_dimensions = "3D"
    nz.inputs["Scale"].default_value = 0.85
    nz.inputs["Detail"].default_value = 1.0
    nz.inputs["Roughness"].default_value = 0.5
    g.links.new(ic.outputs["Pixel"], nz.inputs["Vector"])
    ctr = N("ShaderNodeMath")
    ctr.operation = "SUBTRACT"
    ctr.inputs[1].default_value = 0.5
    g.links.new(nz.outputs["Factor"], ctr.inputs[0])
    amp = N("ShaderNodeMath")
    amp.operation = "MULTIPLY_ADD"
    amp.inputs[1].default_value = grain * 2.0
    amp.inputs[2].default_value = 1.0
    g.links.new(ctr.outputs[0], amp.inputs[0])
    _, cur = mix(cur, amp.outputs[0], 1.0, "MULTIPLY")

    g.links.new(cur, outn.inputs[0])
    scene.compositing_node_group = g
    print("FILMIC_OK nodes", len(g.nodes))
