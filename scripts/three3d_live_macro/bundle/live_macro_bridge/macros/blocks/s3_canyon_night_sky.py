"""Stage 3 — canyon_night_sky: Covingsworth-style separated night/sunset sky.

Visible camera background: deep blue zenith -> mid blue -> horizon band with a
warm sunset glow toward +Y (the canyon vanishing point) and a few sparse
stars. Scene lighting (diffuse/glossy rays) uses a separate flat cool blue
background strength so the sky look and the ambient light level are controlled
independently (Light Path > Is Camera Ray mix).
"""
import bpy

BLOCK = {
    "id": "s3.canyon_night_sky",
    "stage": 3,
    "version": "1.0.0",
    "summary": "야경·노을 하늘(보이는 배경)과 씬 환경광을 분리: 딥블루 제니스→지평선 노을 글로우(+Y 방향)·별 + 조명용 단색 하늘(Is Camera Ray Mix)으로 독립 제어",
    "params_schema": {
        "type": "object",
        "properties": {
            "zenith_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{6}$", "default": "#030714"},
            "mid_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{6}$", "default": "#0A1734"},
            "horizon_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{6}$", "default": "#22345F"},
            "sunset_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{6}$", "default": "#E07A3F"},
            "sunset_strength": {"type": "number", "minimum": 0.0, "maximum": 10.0, "default": 1.3},
            "sunset_power": {"type": "number", "minimum": 0.5, "maximum": 32.0, "default": 6.0},
            "sunset_dir": {"type": "array", "items": {"type": "number", "minimum": -1.0, "maximum": 1.0},
                           "minItems": 3, "maxItems": 3, "default": [0.0, 0.99, 0.13]},
            "sunset_band": {"type": "number", "minimum": 0.03, "maximum": 0.8, "default": 0.22},
            "star_amount": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.35},
            "star_scale": {"type": "number", "minimum": 20.0, "maximum": 800.0, "default": 240.0},
            "camera_strength": {"type": "number", "minimum": 0.0, "maximum": 10.0, "default": 1.0},
            "lighting_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{6}$", "default": "#1A2C55"},
            "lighting_strength": {"type": "number", "minimum": 0.0, "maximum": 10.0, "default": 0.35},
            "horizon_height": {"type": "number", "minimum": 0.05, "maximum": 1.0, "default": 0.55},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 20,
}


def apply(api, params, ctx):
    macro_id = api.macro_id or "night_sky"
    api.remove_owned(block="s3.canyon_night_sky", macro_id=macro_id, include_objects=False,
                     include_materials=False, include_worlds=True)
    hexlin = api.hex_rgba
    NM = api._node_math
    MIX = api._node_mix
    world = bpy.data.worlds.new("LM_NIGHT_SKY_World")
    world.use_nodes = True
    nt = world.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputWorld")
    out.location = (900, 0)

    tc = nodes.new("ShaderNodeTexCoord")
    tc.location = (-1500, 120)
    sep = nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-1320, 120)
    links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    z = sep.outputs["Z"]
    hh = float(params["horizon_height"])
    mr = nodes.new("ShaderNodeMapRange")
    mr.location = (-1120, 220)
    mr.clamp = True
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = hh
    mr.inputs["To Min"].default_value = 0.0
    mr.inputs["To Max"].default_value = 1.0
    links.new(z, mr.inputs["Value"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-900, 220)
    links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    el = ramp.color_ramp.elements
    el[0].position = 0.0
    el[0].color = hexlin(params["horizon_color"])
    el[1].position = 1.0
    el[1].color = hexlin(params["zenith_color"])
    e_mid = el.new(0.30)
    e_mid.color = hexlin(params["mid_color"])
    e_hor = el.new(0.045)
    e_hor.color = hexlin(params["horizon_color"])
    sky = ramp.outputs["Color"]

    # warm sunset glow in one direction (+Y toward the canyon end)
    dvec = nodes.new("ShaderNodeCombineXYZ")
    dvec.location = (-1320, -260)
    d = params["sunset_dir"]
    dvec.inputs["X"].default_value = float(d[0])
    dvec.inputs["Y"].default_value = float(d[1])
    dvec.inputs["Z"].default_value = float(d[2])
    dot = nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.location = (-1120, -260)
    links.new(tc.outputs["Generated"], dot.inputs[0])
    links.new(dvec.outputs["Vector"], dot.inputs[1])
    dmax = NM(nodes, links, "MAXIMUM", dot.outputs["Value"], 0.0, (-920, -260), "dot_max")
    dpow = NM(nodes, links, "POWER", dmax, float(params["sunset_power"]), (-740, -260), "dot_pow")
    sglow = NM(nodes, links, "MULTIPLY", dpow, float(params["sunset_strength"]), (-560, -260), "sunset_glow")
    hband = nodes.new("ShaderNodeMapRange")
    hband.location = (-1120, -420)
    hband.clamp = True
    hband.inputs["From Min"].default_value = 0.0
    hband.inputs["From Max"].default_value = float(params["sunset_band"])
    hband.inputs["To Min"].default_value = 1.0
    hband.inputs["To Max"].default_value = 0.0
    links.new(z, hband.inputs["Value"])
    hf = NM(nodes, links, "MULTIPLY", hband.outputs["Result"], hband.outputs["Result"], (-760, -420), "hband_sq")
    sglow = NM(nodes, links, "MULTIPLY", sglow, hf, (-560, -360), "sunset_horizon")
    sc = tuple(hexlin(params["sunset_color"]))[:3]
    glow_sock = MIX(nodes, links, "MULTIPLY", sc, (1.0, 1.0, 1.0), fac=1.0, loc=(-360, -260), label="sunset_rgb")
    glow_scaled = nodes.new("ShaderNodeMixRGB")
    glow_scaled.blend_type = "MULTIPLY"
    glow_scaled.location = (-360, -440)
    glow_scaled.inputs["Fac"].default_value = 1.0
    glow_scaled.inputs["Color1"].default_value = (sc[0], sc[1], sc[2], 1.0)
    links.new(sglow, glow_scaled.inputs["Color2"])
    sky = MIX(nodes, links, "ADD", sky, glow_scaled.outputs["Color"], fac=1.0, loc=(-120, 120), label="sky_plus_sunset")

    # sparse stars above the horizon
    st = float(params["star_amount"])
    if st > 0.0:
        sn = nodes.new("ShaderNodeTexNoise")
        sn.location = (-1120, -680)
        sn.noise_dimensions = "3D"
        sn.inputs["Scale"].default_value = float(params["star_scale"])
        sn.inputs["Detail"].default_value = 0.0
        links.new(tc.outputs["Generated"], sn.inputs["Vector"])
        sr = nodes.new("ShaderNodeValToRGB")
        sr.location = (-900, -680)
        sr.color_ramp.elements[0].position = 0.80
        sr.color_ramp.elements[1].position = 0.86
        links.new(sn.outputs["Fac"], sr.inputs["Fac"])
        smask = nodes.new("ShaderNodeMapRange")
        smask.location = (-1120, -920)
        smask.clamp = True
        smask.inputs["From Min"].default_value = 0.04
        smask.inputs["From Max"].default_value = 0.18
        links.new(z, smask.inputs["Value"])
        sfac = NM(nodes, links, "MULTIPLY", sr.outputs["Color"], st, (-680, -680), "star_fac")
        sfac2 = NM(nodes, links, "MULTIPLY", sfac, smask.outputs["Result"], (-500, -680), "star_mask")
        starcol = MIX(nodes, links, "MULTIPLY", (0.8, 0.88, 1.0), (1.0, 1.0, 1.0), fac=1.0, loc=(-680, -840), label="star_rgb")
        sc2 = nodes.new("ShaderNodeMixRGB")
        sc2.blend_type = "MULTIPLY"
        sc2.location = (-500, -840)
        sc2.inputs["Fac"].default_value = 1.0
        sc2.inputs["Color1"].default_value = (0.8, 0.88, 1.0, 1.0)
        links.new(sfac2, sc2.inputs["Color2"])
        sky = MIX(nodes, links, "ADD", sky, sc2.outputs["Color"], fac=1.0, loc=(80, 120), label="sky_plus_stars")

    # visible background vs lighting background separation
    lp = nodes.new("ShaderNodeLightPath")
    lp.location = (80, 460)
    bg_cam = nodes.new("ShaderNodeBackground")
    bg_cam.location = (320, 120)
    bg_cam.inputs["Strength"].default_value = float(params["camera_strength"])
    links.new(sky, bg_cam.inputs["Color"])
    bg_lit = nodes.new("ShaderNodeBackground")
    bg_lit.location = (320, -140)
    bg_lit.inputs["Color"].default_value = hexlin(params["lighting_color"])
    bg_lit.inputs["Strength"].default_value = float(params["lighting_strength"])
    mix = nodes.new("ShaderNodeMixShader")
    mix.location = (620, 0)
    links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    links.new(bg_lit.outputs[0], mix.inputs[1])
    links.new(bg_cam.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs["Surface"])
    world["lm_kind"] = "world"
    api.tag(world, kind="world", macro_id=macro_id, block="s3.canyon_night_sky")
    bpy.context.scene.world = world
    return {"world": world.name, "zenith": params["zenith_color"], "mid": params["mid_color"],
            "horizon": params["horizon_color"],
            "sunset": params["sunset_color"], "sunset_strength": float(params["sunset_strength"]),
            "sunset_power": float(params["sunset_power"]), "sunset_band": float(params["sunset_band"]),
            "camera_strength": float(params["camera_strength"]), "lighting_color": params["lighting_color"],
            "lighting_strength": float(params["lighting_strength"]), "star_amount": st}
