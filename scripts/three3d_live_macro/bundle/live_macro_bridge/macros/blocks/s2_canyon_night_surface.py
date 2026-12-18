"""Stage 2 — canyon_night_surface: Max Hay-style layered PBR surface for the
night canyon.

Not one flat texture: base colour + world-space Noise grime layer + shader
Ambient Occlusion darkening + Noise-modulated Roughness (wet/puddle patches for
asphalt) + optional Noisy bump or normal map, and optional catalog PBR texture
(ambientCG / Poly Haven, box projection) layered UNDER the grime/AO/roughness
modulation. Optional Emission for lamp bulbs, signs, tail/head lights and
glowing lane paint. When the catalog/texture is missing (Linux sandbox) the
surface falls back to the procedural layered node graph with a warning.
"""
BLOCK = {
    "id": "s2.canyon_night_surface",
    "stage": 2,
    "version": "1.0.0",
    "summary": "야경 레이어 PBR 재질(Max Hay식): 베이스+노이즈 그라임+AO+노이즈 조도 변화(젖은 아스팔트)+범프/노멀 + 선택적 catalog PBR 텍스처(박스 투영, 없으면 절차적 폴백) + 선택적 Emission(전구·간판·차선·헤드/테일램프)",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 5201},
            "base_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#2A2D34"},
            "grime_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#0A0C10"},
            "metallic": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
            "roughness": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.6},
            "roughness_var": {"type": "number", "minimum": 0.0, "maximum": 0.8, "default": 0.15},
            "roughness_scale": {"type": "number", "minimum": 0.01, "maximum": 100.0, "default": 0.12},
            "grime_strength": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.4},
            "grime_scale": {"type": "number", "minimum": 0.01, "maximum": 100.0, "default": 0.4},
            "ao_strength": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.5},
            "ao_distance": {"type": "number", "minimum": 0.2, "maximum": 100.0, "default": 4.0},
            "bump_strength": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
            "bump_scale": {"type": "number", "minimum": 0.05, "maximum": 200.0, "default": 2.0},
            "emission_color": {"type": ["string", "null"], "pattern": "^#?[0-9a-fA-F]{3,8}$"},
            "emission_color_b": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#FFFFFF"},
            "emission_strength": {"type": "number", "minimum": 0.0, "maximum": 100.0, "default": 0.0},
            "emission_variation": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
            "emission_scale": {"type": "number", "minimum": 0.01, "maximum": 50.0, "default": 0.35},
            "tex_asset_id": {"type": ["string", "null"], "maxLength": 80},
            "tex_keywords": {"type": "array", "maxItems": 6, "items": {"type": "string", "minLength": 1, "maxLength": 30}, "default": []},
            "tex_scale": {"type": "number", "minimum": 0.001, "maximum": 5.0, "default": 0.25},
            "tex_tint": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#FFFFFF"},
            "tex_brightness": {"type": "number", "minimum": 0.05, "maximum": 4.0, "default": 1.0},
            "tex_normal_strength": {"type": "number", "minimum": 0.0, "maximum": 2.0, "default": 0.8},
            "coat_weight": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
            "fallback": {"type": "boolean", "default": True},
        },
        "required": ["target"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 30,
}


def _img(api, nodes, links, vec, asset, key, cs, loc, label):
    path = api.map_path(asset, key)
    if not path:
        return None
    img = api.load_image(path, cs, block=api.block_id, macro_id=api.macro_id)
    n = nodes.new("ShaderNodeTexImage")
    n.image = img
    n.label = label
    n.location = loc
    try:
        n.projection = "BOX"
        n.projection_blend = 0.25
    except Exception:
        pass
    links.new(vec, n.inputs["Vector"])
    return n


def _pick_asset(api, params):
    ids = []
    if params.get("tex_asset_id"):
        ids.append(params["tex_asset_id"])
    kws = params.get("tex_keywords") or []
    if kws:
        for a in api.search_assets(kws, kinds=("material",), limit=4):
            if a.get("asset_id") not in ids:
                ids.append(a.get("asset_id"))
    last = None
    for cid in ids:
        try:
            return api.resolve_asset(cid, kinds=("material",))
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "code", None)
            if code in ("E_ASSET", "E_LICENSE", "E_PATH"):
                last = e
                continue
            raise
    if last is not None and params.get("fallback", True):
        api.warn("%s -> procedural fallback (%s)" % (getattr(last, "code", "E_ASSET"),
                                                     getattr(last, "message", str(last))))
    return None


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    objects = api.resolve_objects(params["target"])
    api.remove_owned(block="s2.canyon_night_surface", macro_id=macro_id)
    mat = api.new_material("MAT_" + macro_id, block=api.block_id, macro_id=macro_id)
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")
    if bsdf is None:
        raise api.error("E_BLOCK", "material node tree missing Principled BSDF")
    hexlin = api.hex_rgba
    NM = api._node_math
    MIX = api._node_mix

    geo = nodes.new("ShaderNodeNewGeometry")
    geo.location = (-1750, 0)
    pos = geo.outputs["Position"]
    asset = _pick_asset(api, params)
    maps_used = ["procedural"]
    used_asset = None
    col_sock = tuple(hexlin(params["base_color"]))[:3]
    rough_sock = None
    metal_tex = None
    normal_tex = None
    if asset is not None:
        api.note_asset_used(asset["asset_id"])
        used_asset = asset["asset_id"]
        tc = nodes.new("ShaderNodeTexCoord")
        tc.location = (-1750, -420)
        mp = nodes.new("ShaderNodeMapping")
        mp.location = (-1550, -420)
        sc = float(params["tex_scale"])
        mp.inputs["Scale"].default_value = (sc, sc, sc)
        links.new(tc.outputs["Object"], mp.inputs["Vector"])
        bvec = mp.outputs["Vector"]
        cn = _img(api, nodes, links, bvec, asset, "color", "sRGB", (-1300, 380), "tex_color")
        if cn is not None:
            tint = hexlin(params["tex_tint"])
            fb = float(params["tex_brightness"])
            col_sock = MIX(nodes, links, "MULTIPLY", cn.outputs["Color"],
                           (tint[0] * fb, tint[1] * fb, tint[2] * fb), fac=1.0,
                           loc=(-900, 380), label="tex_tint")
            maps_used.append("color")
        rough_sock = _img(api, nodes, links, bvec, asset, "roughness", "Non-Color", (-1300, 120), "tex_rough")
        if rough_sock is not None:
            maps_used.append("roughness")
        metal_tex = _img(api, nodes, links, bvec, asset, "metalness", "Non-Color", (-1300, -140), "tex_metal")
        if metal_tex is not None:
            maps_used.append("metalness")
        normal_tex = _img(api, nodes, links, bvec, asset, "normal", "Non-Color", (-1300, -400), "tex_normal")
        if normal_tex is not None:
            maps_used.append("normal")

    # --- Max Hay grime layer (world-space Noise -> dark dirt patches) ---------
    gtex = nodes.new("ShaderNodeTexNoise")
    gtex.location = (-1450, 660)
    gtex.noise_dimensions = "3D"
    gtex.inputs["Scale"].default_value = float(params["grime_scale"])
    gtex.inputs["Detail"].default_value = 6.0
    gtex.inputs["Roughness"].default_value = 0.55
    links.new(pos, gtex.inputs["Vector"])
    gramp = nodes.new("ShaderNodeValToRGB")
    gramp.location = (-1200, 660)
    gramp.color_ramp.elements[0].position = 0.38
    gramp.color_ramp.elements[1].position = 0.74
    links.new(gtex.outputs["Fac"], gramp.inputs["Fac"])
    gfac = NM(nodes, links, "MULTIPLY", gramp.outputs["Color"], float(params["grime_strength"]), (-950, 660), "grime_fac")
    col1 = MIX(nodes, links, "MIX", col_sock, tuple(hexlin(params["grime_color"]))[:3], fac=gfac,
               loc=(-700, 520), label="grime_mix")

    # --- Ambient Occlusion darkening -----------------------------------------
    ao = nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (-950, 900)
    ao.inputs["Distance"].default_value = float(params["ao_distance"])
    try:
        ao.samples = 16
    except Exception:
        pass
    ao_fac = NM(nodes, links, "MULTIPLY", ao.outputs["AO"], float(params["ao_strength"]), (-700, 900), "ao_fac")
    base_out = MIX(nodes, links, "MULTIPLY", col1, ao.outputs["Color"], fac=ao_fac, loc=(-420, 700), label="ao_mul")
    links.new(base_out, bsdf.inputs["Base Color"])

    # --- Roughness: base + Noise patches (wet asphalt puddles) ----------------
    rn = nodes.new("ShaderNodeTexNoise")
    rn.location = (-1450, -120)
    rn.noise_dimensions = "3D"
    rn.inputs["Scale"].default_value = float(params["roughness_scale"])
    rn.inputs["Detail"].default_value = 4.0
    links.new(pos, rn.inputs["Vector"])
    rv = float(params["roughness_var"])
    rr = nodes.new("ShaderNodeMapRange")
    rr.location = (-1200, -120)
    rr.clamp = True
    rr.inputs["From Min"].default_value = 0.34
    rr.inputs["From Max"].default_value = 0.66
    rr.inputs["To Min"].default_value = -rv
    rr.inputs["To Max"].default_value = rv
    links.new(rn.outputs["Fac"], rr.inputs["Value"])
    if rough_sock is not None:
        rbase = NM(nodes, links, "MULTIPLY", rough_sock.outputs["Color"], float(params["roughness"]) * 2.0, (-950, -120), "r_tex")
        radd = NM(nodes, links, "ADD", rbase, rr.outputs["Result"], (-700, -120), "r_add")
    else:
        radd = NM(nodes, links, "ADD", float(params["roughness"]), rr.outputs["Result"], (-700, -120), "r_add")
    rclamp = NM(nodes, links, "MAXIMUM", radd, 0.03, (-460, -120), "r_min")
    rclamp2 = NM(nodes, links, "MINIMUM", rclamp, 1.0, (-240, -120), "r_max")
    links.new(rclamp2, bsdf.inputs["Roughness"])

    if metal_tex is not None:
        links.new(metal_tex.outputs["Color"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = float(params["metallic"])

    if normal_tex is not None:
        nmap = nodes.new("ShaderNodeNormalMap")
        nmap.location = (-700, -520)
        nmap.inputs["Strength"].default_value = float(params["tex_normal_strength"])
        links.new(normal_tex.outputs["Color"], nmap.inputs["Color"])
        links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    elif float(params["bump_strength"]) > 0.0:
        bn = nodes.new("ShaderNodeTexNoise")
        bn.location = (-1450, -760)
        bn.noise_dimensions = "3D"
        bn.inputs["Scale"].default_value = float(params["bump_scale"])
        bn.inputs["Detail"].default_value = 5.0
        links.new(pos, bn.inputs["Vector"])
        bump = nodes.new("ShaderNodeBump")
        bump.location = (-950, -760)
        bump.inputs["Strength"].default_value = float(params["bump_strength"])
        bump.inputs["Distance"].default_value = 0.04
        links.new(bn.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    try:
        bsdf.inputs["Coat Weight"].default_value = float(params["coat_weight"])
    except Exception:
        pass

    # --- Optional emission (lamps, signs, lights, lane paint) -----------------
    em_s = float(params["emission_strength"])
    if em_s > 0.0:
        ecol = tuple(hexlin(params.get("emission_color") or params["base_color"]))[:3]
        esock = None
        if float(params["emission_variation"]) > 0.0:
            en = nodes.new("ShaderNodeTexNoise")
            en.location = (-1450, -1020)
            en.noise_dimensions = "3D"
            en.inputs["Scale"].default_value = float(params["emission_scale"])
            en.inputs["Detail"].default_value = 2.0
            links.new(pos, en.inputs["Vector"])
            er = nodes.new("ShaderNodeValToRGB")
            er.location = (-1200, -1020)
            er.color_ramp.elements[0].position = 0.42
            er.color_ramp.elements[1].position = 0.62
            links.new(en.outputs["Fac"], er.inputs["Fac"])
            efac = NM(nodes, links, "MULTIPLY", er.outputs["Color"], float(params["emission_variation"]), (-950, -1020), "em_var")
            esock = MIX(nodes, links, "MIX", ecol, tuple(hexlin(params["emission_color_b"]))[:3], fac=efac,
                        loc=(-700, -1020), label="em_color_ramp")
        if esock is not None:
            esock = MIX(nodes, links, "MULTIPLY", esock, (em_s, em_s, em_s), fac=1.0, loc=(-430, -1020), label="em_scaled")
            links.new(esock, bsdf.inputs["Emission Color"])
        else:
            bsdf.inputs["Emission Color"].default_value = (ecol[0] * em_s, ecol[1] * em_s, ecol[2] * em_s, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 1.0
        maps_used.append("emission")

    api.assign_material(objects, mat)
    api.update()
    return {"objects": [o.name for o in objects], "count": len(objects), "materials": [mat.name],
            "asset_id": used_asset, "maps_used": maps_used,
            "metallic": float(params["metallic"]),
            "roughness": float(params["roughness"]), "roughness_var": rv,
            "grime_strength": float(params["grime_strength"]), "ao_strength": float(params["ao_strength"]),
            "bump_strength": float(params["bump_strength"]), "coat_weight": float(params["coat_weight"]),
            "emission_strength": em_s, "base_color": params["base_color"]}
