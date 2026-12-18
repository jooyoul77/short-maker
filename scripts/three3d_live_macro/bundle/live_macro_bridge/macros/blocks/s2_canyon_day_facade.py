"""Stage 2 - canyon_day_facade: neutral-light daytime facade PBR, NO emission (window grid, Facade* PBR, joints,
reveal/recess shadow, grime, AO, bump, raytraced glass). Modes parc1/curtain/stone/podium."""
def _n(lo, hi, d):
    return {"type": "number", "minimum": lo, "maximum": hi, "default": d}


def _c(d):
    return {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": d}


BLOCK = {
    "id": "s2.canyon_day_facade",
    "stage": 2,
    "version": "1.0.0",
    "summary": "주간 중립광 외벽 재질(발광 0): parc1·curtain·stone·podium 모드, 월드좌표 창 격자(벽/유리 분리)+Facade* PBR(색·조도·금속·노멀만)+패널 줄눈·창 안쪽 그림자·빗물 줄무늬 그라임·AO·조도 변조·bump 레이어, 텍스처 없으면 절차 폴백",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "mode": {"type": "string", "enum": ["parc1", "curtain", "stone", "podium"], "default": "curtain"},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 4301},
            "wall_color": _c("#7A8392"), "glass_color": _c("#1E2C3A"), "glass_color_b": _c("#2C6B8F"),
            "glass_variation": _n(0.0, 1.0, 0.5), "sky_tint": _c("#9FB8D0"), "sky_strength": _n(0.0, 1.0, 0.25),
            "wall_roughness": _n(0.0, 1.0, 0.7), "wall_metallic": _n(0.0, 1.0, 0.0),
            "glass_roughness": _n(0.0, 1.0, 0.07), "glass_metallic": _n(0.0, 1.0, 0.15), "glass_ior": _n(1.0, 2.5, 1.52),
            "roughness_var": _n(0.0, 0.5, 0.08), "roughness_scale": _n(0.01, 50.0, 0.22),
            "window_width_m": _n(0.4, 20.0, 2.7), "floor_height_m": _n(0.5, 20.0, 4.4),
            "margin_x": _n(0.0, 0.45, 0.05), "margin_y": _n(0.0, 0.45, 0.12),
            "phase_x": _n(-50.0, 50.0, 0.0), "phase_y": _n(-50.0, 50.0, 0.0),
            "recess_shadow": _n(0.0, 1.0, 0.0), "joint_strength": _n(0.0, 1.0, 0.0),
            "joint_w_m": _n(0.5, 20.0, 1.35), "joint_h_m": _n(0.5, 20.0, 2.2),
            "grime_strength": _n(0.0, 1.0, 0.3), "grime_color": _c("#1A1C20"), "grime_scale": _n(0.01, 50.0, 0.12),
            "streak_stretch": _n(0.02, 1.0, 0.12), "ao_strength": _n(0.0, 1.0, 0.5), "ao_distance": _n(0.5, 80.0, 5.0),
            "bump_strength": _n(0.0, 1.0, 0.05), "bump_scale": _n(0.05, 200.0, 1.5), "coat_weight": _n(0.0, 1.0, 0.0),
            "facade_asset_id": {"type": ["string", "null"], "maxLength": 80},
            "facade_keywords": {"type": "array", "maxItems": 6, "items": {"type": "string", "minLength": 1, "maxLength": 30}, "default": ["facade"]},
            "facade_uv_scale": _n(0.001, 1.0, 0.04), "facade_tint": _c("#FFFFFF"),
            "facade_brightness": _n(0.05, 4.0, 1.0), "facade_mix": _n(0.0, 1.0, 0.5),
            "facade_normal_strength": _n(0.0, 2.0, 0.5),
            "facade_saturation": _n(0.0, 2.0, 1.0), "glass_transmission": _n(0.0, 1.0, 0.0),
            "reveal_dark": _n(0.0, 1.0, 0.0), "reveal_w": _n(0.0, 0.3, 0.06),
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
    n.label, n.location, n.projection, n.projection_blend = label, loc, "BOX", 0.25
    links.new(vec, n.inputs["Vector"])
    return n

def _mr(nodes, links, val, rng, loc):
    """MapRange helper: rng = (from_min, from_max, to_min, to_max), clamped."""
    n = nodes.new("ShaderNodeMapRange")
    n.location, n.clamp = loc, True
    for k, v in zip(("From Min", "From Max", "To Min", "To Max"), rng):
        n.inputs[k].default_value = float(v)
    links.new(val, n.inputs["Value"])
    return n.outputs["Result"]

def _noise(nodes, links, vec, scale, detail, loc, rough=None):
    n = nodes.new("ShaderNodeTexNoise")
    n.location, n.noise_dimensions = loc, "3D"
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = float(scale), float(detail)
    if rough is not None:
        n.inputs["Roughness"].default_value = rough
    links.new(vec, n.inputs["Vector"])
    return n.outputs["Fac"]

def _set(bsdf, key, val):
    if key in bsdf.inputs:
        bsdf.inputs[key].default_value = val

def _pick_asset(api, params):
    ids = [params["facade_asset_id"]] if params.get("facade_asset_id") else []
    kws = params.get("facade_keywords") or []
    if kws and not ids:
        ids = [a.get("asset_id") for a in api.search_assets(kws, kinds=("material",), limit=4)]
    last = None
    for cid in dict.fromkeys(ids):
        try:
            return api.resolve_asset(cid, kinds=("material",))
        except Exception as e:  # noqa: BLE001
            if getattr(e, "code", None) not in ("E_ASSET", "E_LICENSE", "E_PATH"):
                raise
            last = e
    if last is not None and params.get("fallback", True):
        api.warn("%s -> procedural facade only" % getattr(last, "code", "E_ASSET"))
    return None


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    objects = api.resolve_objects(params["target"])
    api.remove_owned(block="s2.canyon_day_facade", macro_id=macro_id)
    mat = api.new_material("MAT_" + macro_id, block=api.block_id, macro_id=macro_id)
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")
    if bsdf is None:
        raise api.error("E_BLOCK", "material node tree missing Principled BSDF")
    hexlin, NM, MIX = api.hex_rgba, api._node_math, api._node_mix
    mode = params["mode"]
    def lerp(a, b, f, loc, label):
        if isinstance(a, (int, float)):
            return NM(nodes, links, "ADD", float(a), NM(nodes, links, "MULTIPLY", f, float(b) - float(a), loc, label + "_d"),
                      (loc[0] + 160, loc[1]), label)
        d = NM(nodes, links, "SUBTRACT", float(b), a, loc, label + "_s")
        return NM(nodes, links, "ADD", a, NM(nodes, links, "MULTIPLY", d, f, (loc[0] + 160, loc[1] - 80), label + "_m"),
                  (loc[0] + 320, loc[1]), label)
    geo = nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    nrm = geo.outputs.get("True Normal") or geo.outputs["Normal"]
    psep, nsep = nodes.new("ShaderNodeSeparateXYZ"), nodes.new("ShaderNodeSeparateXYZ")
    links.new(pos, psep.inputs["Vector"]), links.new(nrm, nsep.inputs["Vector"])
    px, py, pz = psep.outputs["X"], psep.outputs["Y"], psep.outputs["Z"]
    nz = nsep.outputs["Z"]
    nabsx = NM(nodes, links, "ABSOLUTE", nsep.outputs["X"], None, (-1550, -260), "abs_nx")
    mask_x = NM(nodes, links, "GREATER_THAN", nabsx, 0.5, (-1370, -260), "wall_x")
    inv = NM(nodes, links, "SUBTRACT", 1.0, mask_x, (-1200, -260), "inv_x")
    hx, hy = NM(nodes, links, "SUBTRACT", px, float(params["phase_x"]), (-1370, 120), "hx"), NM(nodes, links, "SUBTRACT", py, float(params["phase_y"]), (-1200, 20), "hy")
    h = NM(nodes, links, "ADD", NM(nodes, links, "MULTIPLY", hy, mask_x, (-1020, 60), "hy_sel"),
           NM(nodes, links, "MULTIPLY", hx, inv, (-1020, -60), "hx_sel"), (-840, 20), "h")
    ww, fh = float(params["window_width_m"]), float(params["floor_height_m"])
    cu, cv = NM(nodes, links, "DIVIDE", h, ww, (-660, 80), "cu"), NM(nodes, links, "DIVIDE", pz, fh, (-660, -60), "cv")
    fu, fv = NM(nodes, links, "FRACT", cu, None, (-480, 120), "fu"), NM(nodes, links, "FRACT", cv, None, (-480, -40), "fv")
    mx, my = float(params["margin_x"]), float(params["margin_y"])
    m1, m2 = NM(nodes, links, "GREATER_THAN", fu, mx, (-300, 200), "u_in"), NM(nodes, links, "LESS_THAN", fu, 1.0 - mx, (-300, 110), "u_out")
    m3, m4 = NM(nodes, links, "GREATER_THAN", fv, my, (-300, 20), "v_in"), NM(nodes, links, "LESS_THAN", fv, 1.0 - my, (-300, -70), "v_out")
    wm0 = NM(nodes, links, "MULTIPLY",
             NM(nodes, links, "MULTIPLY", m1, m2, (-120, 170), "u_mask"),
             NM(nodes, links, "MULTIPLY", m3, m4, (-120, 50), "v_mask"), (60, 120), "win_mask")
    wallsel = NM(nodes, links, "LESS_THAN", NM(nodes, links, "ABSOLUTE", nz, None, (-1370, -420), "abs_nz"),
                 0.5, (-1180, -420), "wall_only")
    wm = NM(nodes, links, "MULTIPLY", wm0, wallsel, (240, 120), "glass_mask")
    rdk = float(params["reveal_dark"])
    ring = None
    if rdk > 0.0:
        rw, dil = float(params["reveal_w"]), None
        for k, (op, src, v) in enumerate((("GREATER_THAN", fu, mx - rw), ("LESS_THAN", fu, 1.0 - mx + rw),
                                          ("GREATER_THAN", fv, my - rw * 0.6), ("LESS_THAN", fv, 1.0 - my + rw * 0.6))):
            c = NM(nodes, links, op, src, v, (-300, 300 + 80 * k), "reveal_c%d" % k)
            dil = c if dil is None else NM(nodes, links, "MULTIPLY", dil, c, (-120, 300 + 80 * k), "reveal_m%d" % k)
        ring = NM(nodes, links, "MULTIPLY", NM(nodes, links, "SUBTRACT", dil, wm0, (240, 400), "ring0"), wallsel, (420, 400), "reveal_ring")
    cellu, cellv = NM(nodes, links, "FLOOR", cu, None, (-480, -220), "cell_u"), NM(nodes, links, "FLOOR", cv, None, (-480, -300), "cell_v")
    seed = float(int(params["seed"]) % 100000)
    si = nodes.new("ShaderNodeCombineXYZ")
    links.new(cellu, si.inputs["X"]), links.new(cellv, si.inputs["Y"])
    si.inputs["Z"].default_value = seed
    wn = nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "3D"
    links.new(si.outputs["Vector"], wn.inputs["Vector"])
    gvar = NM(nodes, links, "MULTIPLY", wn.outputs["Value"], float(params["glass_variation"]), (80, -220), "gvar")
    gcol = MIX(nodes, links, "MIX", tuple(hexlin(params["glass_color"]))[:3], tuple(hexlin(params["glass_color_b"]))[:3],
               fac=gvar, loc=(260, -220), label="glass_cell_color")
    skr = _mr(nodes, links, pz, (10.0, 240.0, 0.0, float(params["sky_strength"])), (260, -400))
    gcol = MIX(nodes, links, "MIX", gcol, tuple(hexlin(params["sky_tint"]))[:3], fac=skr,
               loc=(460, -300), label="glass_sky")
    rs = float(params["recess_shadow"])
    if rs > 0.0:
        sh = _mr(nodes, links, fv, (0.35, 0.95, 0.0, rs), (260, -560))
        gcol = MIX(nodes, links, "MIX", gcol, (0.003, 0.004, 0.008), fac=sh,
                   loc=(640, -420), label="recess_dark")
    asset = _pick_asset(api, params)
    maps_used, used_asset = ["procedural_windows"], None
    wall_rgb = tuple(hexlin(params["wall_color"]))[:3]
    wall_col = wall_rgb
    rough_tex = normal_tex = None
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
            src = cn.outputs["Color"]
            if float(params["facade_saturation"]) < 0.999:
                hs = nodes.new("ShaderNodeHueSaturation")
                hs.location = (-1100, 700)
                hs.inputs["Saturation"].default_value = float(params["facade_saturation"])
                links.new(src, hs.inputs["Color"])
                src = hs.outputs["Color"]
            tcol = MIX(nodes, links, "MULTIPLY", src, (tint[0] * fb, tint[1] * fb, tint[2] * fb),
                       fac=1.0, loc=(-900, 700), label="facade_tint")
            wall_col = MIX(nodes, links, "OVERLAY", wall_rgb, tcol, fac=float(params["facade_mix"]),
                           loc=(-650, 700), label="wall_tex_overlay")
            maps_used.append("color")
        rough_tex = _img(api, nodes, links, bvec, asset, "roughness", "Non-Color", (-1300, 440), "facade_rough")
        normal_tex = _img(api, nodes, links, bvec, asset, "normal", "Non-Color", (-1300, -80), "facade_normal")
        maps_used += [nm_ for nm_, t_ in (("roughness", rough_tex), ("normal", normal_tex)) if t_ is not None]
    js = float(params["joint_strength"])
    if js > 0.0:
        jw, jh = float(params["joint_w_m"]), float(params["joint_h_m"])
        ju = NM(nodes, links, "FRACT", NM(nodes, links, "DIVIDE", h, jw, (-480, -520), "ju_d"), None, (-300, -520), "ju")
        jv = NM(nodes, links, "FRACT", NM(nodes, links, "DIVIDE", pz, jh, (-480, -600), "jv_d"), None, (-300, -600), "jv")
        jl = NM(nodes, links, "MAXIMUM", NM(nodes, links, "LESS_THAN", ju, 0.035, (-120, -520), "ju_l"),
                NM(nodes, links, "LESS_THAN", jv, 0.03, (-120, -600), "jv_l"), (60, -560), "joint_line")
        jf = NM(nodes, links, "MULTIPLY", jl, js, (240, -560), "joint_fac")
        wall_col = MIX(nodes, links, "MIX", wall_col, tuple(hexlin(params["grime_color"]))[:3], fac=jf,
                       loc=(-400, 560), label="panel_joint")
    if ring is not None:
        wall_col = MIX(nodes, links, "MIX", wall_col, (0.004, 0.005, 0.007), fac=NM(nodes, links, "MULTIPLY", ring, rdk, (-250, 600), "reveal_f"),
                       loc=(-200, 640), label="reveal_dark")
    gsc = float(params["grime_scale"])
    gm = nodes.new("ShaderNodeMapping")
    gm.location = (-1450, 1180)
    gm.inputs["Scale"].default_value = (gsc, gsc, gsc * float(params["streak_stretch"]))
    links.new(pos, gm.inputs["Vector"])
    gfac0 = _noise(nodes, links, gm.outputs["Vector"], 1.0, 6.0, (-1250, 1020), 0.55)
    gramp = nodes.new("ShaderNodeValToRGB")
    gramp.location = (-1000, 1020)
    gramp.color_ramp.elements[0].position = 0.42
    gramp.color_ramp.elements[1].position = 0.78
    links.new(gfac0, gramp.inputs["Fac"])
    gfac = NM(nodes, links, "MULTIPLY", gramp.outputs["Color"], float(params["grime_strength"]), (-750, 1020), "grime_fac")
    base0 = MIX(nodes, links, "MIX", wall_col, gcol, fac=wm, loc=(900, 400), label="wall_glass_mix")
    col1 = MIX(nodes, links, "MIX", base0, tuple(hexlin(params["grime_color"]))[:3], fac=gfac,
               loc=(1100, 600), label="grime_mix")
    ao = nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (900, 900)
    ao.inputs["Distance"].default_value = float(params["ao_distance"])
    if hasattr(ao, "samples"):
        ao.samples = 16
    ao_fac = NM(nodes, links, "MULTIPLY", ao.outputs["AO"], float(params["ao_strength"]), (1100, 900), "ao_fac")
    base_out = MIX(nodes, links, "MULTIPLY", col1, ao.outputs["Color"], fac=ao_fac, loc=(1300, 700), label="ao_mul")
    links.new(base_out, bsdf.inputs["Base Color"])
    rn = _noise(nodes, links, pos, params["roughness_scale"], 4.0, (900, 100))
    rv = float(params["roughness_var"])
    rr = _mr(nodes, links, rn, (0.34, 0.66, -rv, rv), (1100, 100))
    if rough_tex is not None:
        wr = NM(nodes, links, "MULTIPLY", rough_tex.outputs["Color"], float(params["wall_roughness"]) * 1.6,
                (900, -100), "wall_r_tex")
    else:
        wr = float(params["wall_roughness"])
    r_mix = lerp(wr, float(params["glass_roughness"]), wm, (1100, -100), "r_glass_mix")
    r_g = NM(nodes, links, "ADD", r_mix, NM(nodes, links, "MULTIPLY", gfac, 0.25, (1500, -160), "r_grime"),
             (1660, -100), "r_grime_add")
    ra = NM(nodes, links, "ADD", r_g, rr, (1820, -100), "r_add")
    r1 = NM(nodes, links, "MAXIMUM", ra, 0.03, (1980, -100), "r_min")
    r2 = NM(nodes, links, "MINIMUM", r1, 1.0, (2140, -100), "r_max")
    links.new(r2, bsdf.inputs["Roughness"])
    m_out = lerp(float(params["wall_metallic"]), float(params["glass_metallic"]), wm, (1100, -400), "metal_mix")
    links.new(m_out, bsdf.inputs["Metallic"])
    _set(bsdf, "IOR", float(params["glass_ior"]))
    nrm_sock = None
    if normal_tex is not None:
        nmap = nodes.new("ShaderNodeNormalMap")
        nmap.location = (900, -700)
        nmap.inputs["Strength"].default_value = float(params["facade_normal_strength"])
        links.new(normal_tex.outputs["Color"], nmap.inputs["Color"])
        nrm_sock = nmap.outputs["Normal"]
    if float(params["bump_strength"]) > 0.0:
        bn = _noise(nodes, links, pos, params["bump_scale"], 8.0, (900, -900))
        bump = nodes.new("ShaderNodeBump")
        bump.location = (1100, -900)
        bump.inputs["Strength"].default_value = float(params["bump_strength"])
        bump.inputs["Distance"].default_value = 0.05
        links.new(bn, bump.inputs["Height"])
        if nrm_sock is not None:
            links.new(nrm_sock, bump.inputs["Normal"])
        nrm_sock = bump.outputs["Normal"]
    if nrm_sock is not None:
        links.new(nrm_sock, bsdf.inputs["Normal"])
    cw_ = float(params["coat_weight"])
    if cw_ > 0.0:
        links.new(lerp(0.0, cw_, wm, (1100, -560), "coat_glass"), bsdf.inputs["Coat Weight"])
        _set(bsdf, "Coat Roughness", 0.05)
    gt = float(params["glass_transmission"])
    if gt > 0.0 and "Transmission Weight" in bsdf.inputs:
        links.new(lerp(0.0, gt, wm, (1100, -700), "trans_glass"), bsdf.inputs["Transmission Weight"])
        mat.use_raytrace_refraction = True
    _set(bsdf, "Emission Strength", 0.0)
    api.assign_material(objects, mat)
    api.update()
    keys = ("wall_color", "glass_color", "wall_roughness", "glass_roughness", "wall_metallic", "glass_metallic", "glass_ior",
            "facade_saturation")
    return {"objects": [o.name for o in objects], "count": len(objects), "materials": [mat.name], "mode": mode,
            "asset_id": used_asset, "maps_used": maps_used, "emission": 0.0, "window_width_m": ww, "floor_height_m": fh,
            "joint_strength": js, "recess_shadow": rs, "glass_transmission": gt, "reveal_dark": rdk, "coat_weight": cw_,
            **{k: params[k] for k in keys}}
