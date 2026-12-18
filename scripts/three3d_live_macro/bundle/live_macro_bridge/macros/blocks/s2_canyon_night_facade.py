"""Stage 2 — canyon_night_facade: night curtain-wall / Parc.1 glass material.

World-space procedural window grid (no UV needed: horizontal coordinate picked
from the wall normal, v = height) with per-cell white-noise "lit office" ratio
and warm orange / warm yellow / cool-white colour ramp, added on top of an
optional catalog ambientCG Facade* PBR texture (color, roughness, metalness,
normal, emission map) and Max Hay-style layering: Noise grime multiply +
Ambient Occlusion darkening + Noise-modulated roughness. Catalog missing on the
Linux sandbox -> warns and keeps the procedural layered material.
"""
BLOCK = {
    "id": "s2.canyon_night_facade",
    "stage": 2,
    "version": "1.0.0",
    "summary": "야경 커튼월 유리 재질: 월드좌표 창문 격자(점등 비율·따뜻한 주황/노랑/쿨 화이트 랜덤) 발광 + Facade* PBR 텍스처(색·조도·금속·노멀·발광 맵) + Noise 그라임·AO·조도 변조 레이어(Max Hay), 텍스처 없으면 절차적 폴백",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 4101},
            "base_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#162338"},
            "metallic": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.55},
            "roughness": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.20},
            "roughness_var": {"type": "number", "minimum": 0.0, "maximum": 0.5, "default": 0.10},
            "roughness_scale": {"type": "number", "minimum": 0.01, "maximum": 50.0, "default": 0.22},
            "window_width_m": {"type": "number", "minimum": 0.4, "maximum": 20.0, "default": 2.7},
            "floor_height_m": {"type": "number", "minimum": 0.5, "maximum": 20.0, "default": 4.4},
            "margin_x": {"type": "number", "minimum": 0.0, "maximum": 0.45, "default": 0.18},
            "margin_y": {"type": "number", "minimum": 0.0, "maximum": 0.45, "default": 0.25},
            "phase_x": {"type": "number", "minimum": -50.0, "maximum": 50.0, "default": 0.0},
            "phase_y": {"type": "number", "minimum": -50.0, "maximum": 50.0, "default": 0.0},
            "lit_ratio": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.32},
            "emission_strength": {"type": "number", "minimum": 0.0, "maximum": 30.0, "default": 3.0},
            "window_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#FFB45A"},
            "window_color_b": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#FFE0A8"},
            "window_color_c": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#CFE0FF"},
            "grime_strength": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.35},
            "grime_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#05080E"},
            "grime_scale": {"type": "number", "minimum": 0.01, "maximum": 50.0, "default": 0.09},
            "ao_strength": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.55},
            "ao_distance": {"type": "number", "minimum": 0.5, "maximum": 80.0, "default": 6.0},
            "coat_weight": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.15},
            "facade_asset_id": {"type": ["string", "null"], "maxLength": 80},
            "facade_keywords": {"type": "array", "maxItems": 6, "items": {"type": "string", "minLength": 1, "maxLength": 30}, "default": ["facade"]},
            "facade_uv_scale": {"type": "number", "minimum": 0.001, "maximum": 1.0, "default": 0.04},
            "facade_tint": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#8C9BB5"},
            "facade_brightness": {"type": "number", "minimum": 0.05, "maximum": 4.0, "default": 0.8},
            "facade_emission_strength": {"type": "number", "minimum": 0.0, "maximum": 20.0, "default": 3.0},
            "facade_emission_tint": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#FFD4A6"},
            "facade_normal_strength": {"type": "number", "minimum": 0.0, "maximum": 2.0, "default": 0.6},
            "fallback": {"type": "boolean", "default": True},
        },
        "required": ["target"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 45,
}


def _img(api, nodes, links, vec, asset, key, cs, loc, label):
    path = api.map_path(asset, key)
    if not path:
        return None
    n = nodes.new("ShaderNodeTexImage")
    n.image = api.load_image(path, cs, block=api.block_id, macro_id=api.macro_id)
    n.label, n.location = label, loc
    try:
        n.projection = "BOX"
        n.projection_blend = 0.25
    except Exception:
        pass
    links.new(vec, n.inputs["Vector"])
    return n


def _pick_asset(api, params):
    ids = [params["facade_asset_id"]] if params.get("facade_asset_id") else []
    kws = params.get("facade_keywords") or []
    if kws:
        for a in api.search_assets(kws, kinds=("material",), limit=4):
            if a.get("asset_id") not in ids:
                ids.append(a.get("asset_id"))
    last = None
    for cid in ids:
        try:
            return api.resolve_asset(cid, kinds=("material",))
        except Exception as e:  # noqa: BLE001
            if getattr(e, "code", None) not in ("E_ASSET", "E_LICENSE", "E_PATH"):
                raise
            last = e
    if last is not None and params.get("fallback", True):
        api.warn("%s -> procedural windows only" % getattr(last, "code", "E_ASSET"))
    return None


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    objects = api.resolve_objects(params["target"])
    api.remove_owned(block="s2.canyon_night_facade", macro_id=macro_id)
    mat = api.new_material("MAT_" + macro_id, block=api.block_id, macro_id=macro_id)
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")
    if bsdf is None:
        raise api.error("E_BLOCK", "material node tree missing Principled BSDF")
    hexlin, NM, MIX = api.hex_rgba, api._node_math, api._node_mix

    geo = nodes.new("ShaderNodeNewGeometry")
    geo.location = (-1950, 0)
    pos = geo.outputs["Position"]
    nrm = geo.outputs.get("True Normal")
    if nrm is None:
        nrm = geo.outputs["Normal"]
    psep = nodes.new("ShaderNodeSeparateXYZ")
    psep.location = (-1750, 120)
    links.new(pos, psep.inputs["Vector"])
    nsep = nodes.new("ShaderNodeSeparateXYZ")
    nsep.location = (-1750, -200)
    links.new(nrm, nsep.inputs["Vector"])
    px, py, pz = psep.outputs["X"], psep.outputs["Y"], psep.outputs["Z"]
    nz = nsep.outputs["Z"]
    nabsx = NM(nodes, links, "ABSOLUTE", nsep.outputs["X"], None, (-1550, -260), "abs_nx")
    mask_x = NM(nodes, links, "GREATER_THAN", nabsx, 0.5, (-1370, -260), "wall_x")
    inv = NM(nodes, links, "SUBTRACT", 1.0, mask_x, (-1200, -260), "inv_x")
    hx = NM(nodes, links, "SUBTRACT", px, float(params["phase_x"]), (-1370, 120), "hx")
    hy = NM(nodes, links, "SUBTRACT", py, float(params["phase_y"]), (-1200, 20), "hy")
    h = NM(nodes, links, "ADD", NM(nodes, links, "MULTIPLY", hy, mask_x, (-1020, 60), "hy_sel"),
           NM(nodes, links, "MULTIPLY", hx, inv, (-1020, -60), "hx_sel"), (-840, 20), "h")
    ww, fh = float(params["window_width_m"]), float(params["floor_height_m"])
    cu = NM(nodes, links, "DIVIDE", h, ww, (-660, 80), "cu")
    cv = NM(nodes, links, "DIVIDE", pz, fh, (-660, -60), "cv")
    fu = NM(nodes, links, "FRACT", cu, None, (-480, 120), "fu")
    fv = NM(nodes, links, "FRACT", cv, None, (-480, -40), "fv")
    mx, my = float(params["margin_x"]), float(params["margin_y"])
    m1 = NM(nodes, links, "GREATER_THAN", fu, mx, (-300, 200), "u_in")
    m2 = NM(nodes, links, "LESS_THAN", fu, 1.0 - mx, (-300, 110), "u_out")
    m3 = NM(nodes, links, "GREATER_THAN", fv, my, (-300, 20), "v_in")
    m4 = NM(nodes, links, "LESS_THAN", fv, 1.0 - my, (-300, -70), "v_out")
    wm = NM(nodes, links, "MULTIPLY",
            NM(nodes, links, "MULTIPLY", m1, m2, (-120, 170), "u_mask"),
            NM(nodes, links, "MULTIPLY", m3, m4, (-120, 50), "v_mask"), (60, 120), "win_mask")
    wall = NM(nodes, links, "LESS_THAN", NM(nodes, links, "ABSOLUTE", nz, None, (-1370, -420), "abs_nz"),
              0.5, (-1180, -420), "wall_mask")
    cellu = NM(nodes, links, "FLOOR", cu, None, (-480, -220), "cell_u")
    cellv = NM(nodes, links, "FLOOR", cv, None, (-480, -300), "cell_v")
    seed = float(int(params["seed"]) % 100000)
    si = nodes.new("ShaderNodeCombineXYZ")
    si.location = (-300, -220)
    links.new(cellu, si.inputs["X"])
    links.new(cellv, si.inputs["Y"])
    si.inputs["Z"].default_value = seed
    wn = nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "3D"
    wn.location = (-120, -220)
    links.new(si.outputs["Vector"], wn.inputs["Vector"])
    lit = NM(nodes, links, "LESS_THAN", wn.outputs["Value"], float(params["lit_ratio"]), (80, -220), "lit")
    done = NM(nodes, links, "MULTIPLY", NM(nodes, links, "MULTIPLY", wm, lit, (240, 20), "lit_px"),
              wall, (400, 20), "lit_wall")
    scalar = NM(nodes, links, "MULTIPLY", done, float(params["emission_strength"]), (560, 20), "em_scalar")
    cc = nodes.new("ShaderNodeCombineColor")
    cc.location = (720, -140)
    for ch in ("Red", "Green", "Blue"):
        links.new(scalar, cc.inputs[ch])
    sj = nodes.new("ShaderNodeCombineXYZ")
    sj.location = (-300, -400)
    links.new(cellu, sj.inputs["X"])
    links.new(cellv, sj.inputs["Y"])
    sj.inputs["Z"].default_value = seed + 37.0
    wn2 = nodes.new("ShaderNodeTexWhiteNoise")
    wn2.noise_dimensions = "3D"
    wn2.location = (-120, -400)
    links.new(sj.outputs["Vector"], wn2.inputs["Vector"])
    cramp = nodes.new("ShaderNodeValToRGB")
    cramp.location = (80, -420)
    links.new(wn2.outputs["Value"], cramp.inputs["Fac"])
    ce = cramp.color_ramp.elements
    ce[0].position, ce[0].color = 0.0, hexlin(params["window_color"])
    ce[1].position, ce[1].color = 1.0, hexlin(params["window_color_c"])
    ce.new(0.56).color = hexlin(params["window_color_b"])
    total_em = MIX(nodes, links, "MULTIPLY", cramp.outputs["Color"], cc.outputs["Color"], fac=1.0,
                   loc=(900, -120), label="window_emission")

    # --- optional catalog Facade* texture layered under grime/AO ---------------
    asset = _pick_asset(api, params)
    maps_used, used_asset = ["procedural_windows"], None
    col_sock = tuple(hexlin(params["base_color"]))[:3]
    rough_tex = metal_tex = normal_tex = None
    if asset is not None:
        api.note_asset_used(asset["asset_id"])
        used_asset = asset["asset_id"]
        tc = nodes.new("ShaderNodeTexCoord")
        tc.location = (-1750, -640)
        mp = nodes.new("ShaderNodeMapping")
        mp.location = (-1550, -640)
        sc = float(params["facade_uv_scale"])
        mp.inputs["Scale"].default_value = (sc, sc, sc)
        links.new(tc.outputs["Object"], mp.inputs["Vector"])
        bvec = mp.outputs["Vector"]
        cn = _img(api, nodes, links, bvec, asset, "color", "sRGB", (-1300, 700), "facade_color")
        if cn is not None:
            tint, fb = hexlin(params["facade_tint"]), float(params["facade_brightness"])
            col_sock = MIX(nodes, links, "MULTIPLY", cn.outputs["Color"],
                           (tint[0] * fb, tint[1] * fb, tint[2] * fb), fac=1.0,
                           loc=(-900, 700), label="facade_tint")
            maps_used.append("color")
        rough_tex = _img(api, nodes, links, bvec, asset, "roughness", "Non-Color", (-1300, 440), "facade_rough")
        metal_tex = _img(api, nodes, links, bvec, asset, "metalness", "Non-Color", (-1300, 180), "facade_metal")
        normal_tex = _img(api, nodes, links, bvec, asset, "normal", "Non-Color", (-1300, -80), "facade_normal")
        for _nm, _n in (("roughness", rough_tex), ("metalness", metal_tex), ("normal", normal_tex)):
            if _n is not None:
                maps_used.append(_nm)
        en = _img(api, nodes, links, bvec, asset, "emission", "sRGB", (-1300, -340), "facade_emission")
        if en is not None:
            fes = float(params["facade_emission_strength"])
            et = hexlin(params["facade_emission_tint"])
            fem = MIX(nodes, links, "MULTIPLY", en.outputs["Color"], (et[0] * fes, et[1] * fes, et[2] * fes),
                      fac=1.0, loc=(900, -360), label="facade_em_scaled")
            total_em = MIX(nodes, links, "ADD", total_em, fem, fac=1.0, loc=(1080, -220), label="total_emission")
            maps_used.append("emission")

    # --- Max Hay grime + AO + roughness noise over the glass -------------------
    gtex = nodes.new("ShaderNodeTexNoise")
    gtex.location = (-1450, 1020)
    gtex.noise_dimensions = "3D"
    gtex.inputs["Scale"].default_value = float(params["grime_scale"])
    gtex.inputs["Detail"].default_value = 6.0
    gtex.inputs["Roughness"].default_value = 0.55
    links.new(pos, gtex.inputs["Vector"])
    gramp = nodes.new("ShaderNodeValToRGB")
    gramp.location = (-1200, 1020)
    gramp.color_ramp.elements[0].position = 0.40
    gramp.color_ramp.elements[1].position = 0.76
    links.new(gtex.outputs["Fac"], gramp.inputs["Fac"])
    gfac = NM(nodes, links, "MULTIPLY", gramp.outputs["Color"], float(params["grime_strength"]), (-950, 1020), "grime_fac")
    col1 = MIX(nodes, links, "MIX", col_sock, tuple(hexlin(params["grime_color"]))[:3], fac=gfac,
               loc=(-650, 820), label="grime_mix")
    ao = nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (-950, 1260)
    ao.inputs["Distance"].default_value = float(params["ao_distance"])
    try:
        ao.samples = 16
    except Exception:
        pass
    ao_fac = NM(nodes, links, "MULTIPLY", ao.outputs["AO"], float(params["ao_strength"]), (-700, 1260), "ao_fac")
    base_out = MIX(nodes, links, "MULTIPLY", col1, ao.outputs["Color"], fac=ao_fac, loc=(-380, 1020), label="ao_mul")
    links.new(base_out, bsdf.inputs["Base Color"])

    rn = nodes.new("ShaderNodeTexNoise")
    rn.location = (-1450, 280)
    rn.noise_dimensions = "3D"
    rn.inputs["Scale"].default_value = float(params["roughness_scale"])
    rn.inputs["Detail"].default_value = 4.0
    links.new(pos, rn.inputs["Vector"])
    rv = float(params["roughness_var"])
    rr = nodes.new("ShaderNodeMapRange")
    rr.location = (-1200, 280)
    rr.clamp = True
    rr.inputs["From Min"].default_value = 0.34
    rr.inputs["From Max"].default_value = 0.66
    rr.inputs["To Min"].default_value = -rv
    rr.inputs["To Max"].default_value = rv
    links.new(rn.outputs["Fac"], rr.inputs["Value"])
    if rough_tex is not None:
        rb = NM(nodes, links, "MULTIPLY", rough_tex.outputs["Color"], float(params["roughness"]) * 2.0, (-950, 280), "r_tex")
        ra = NM(nodes, links, "ADD", rb, rr.outputs["Result"], (-700, 280), "r_add")
    else:
        ra = NM(nodes, links, "ADD", float(params["roughness"]), rr.outputs["Result"], (-700, 280), "r_add")
    r1 = NM(nodes, links, "MAXIMUM", ra, 0.03, (-480, 280), "r_min")
    r2 = NM(nodes, links, "MINIMUM", r1, 1.0, (-280, 280), "r_max")
    links.new(r2, bsdf.inputs["Roughness"])
    if metal_tex is not None:
        links.new(metal_tex.outputs["Color"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = float(params["metallic"])
    if normal_tex is not None:
        nmap = nodes.new("ShaderNodeNormalMap")
        nmap.location = (-700, -80)
        nmap.inputs["Strength"].default_value = float(params["facade_normal_strength"])
        links.new(normal_tex.outputs["Color"], nmap.inputs["Color"])
        links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    try:
        bsdf.inputs["Coat Weight"].default_value = float(params["coat_weight"])
    except Exception:
        pass
    links.new(total_em, bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.0
    api.assign_material(objects, mat)
    api.update()
    return {"objects": [o.name for o in objects], "count": len(objects), "materials": [mat.name],
            "asset_id": used_asset, "maps_used": maps_used,
            "lit_ratio": float(params["lit_ratio"]), "emission_strength": float(params["emission_strength"]),
            "window_width_m": ww, "floor_height_m": fh, "base_color": params["base_color"],
            "metallic": float(params["metallic"]), "roughness": float(params["roughness"]),
            "grime_strength": float(params["grime_strength"]), "ao_strength": float(params["ao_strength"]),
            "coat_weight": float(params["coat_weight"])}
