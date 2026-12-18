"""Stage 2 - canyon_day_street: neutral-light daytime street PBR, NO emission.

Modes road (tiled asphalt + tire-wear/oil lanes), paint (worn grey-white lane paint over
asphalt), slab (granite paving tiles, dark kerb faces, contact AO). Catalog PBR optional.
"""
def _n(lo, hi, d):
    return {"type": "number", "minimum": lo, "maximum": hi, "default": d}


def _c(d):
    return {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": d}


BLOCK = {
    "id": "s2.canyon_day_street",
    "stage": 2,
    "version": "1.0.0",
    "summary": "주간 중립광 도로·보도 재질(발광 0): road 아스팔트 타일링+타이어 마모·기름때, paint 바랜 차선 도색, slab 보도블록+연석 어두운 면+접지 AO",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "mode": {"type": "string", "enum": ["road", "paint", "slab"], "default": "road"},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 4401},
            "wall_color": _c("#8E9094"), "wall_roughness": _n(0.0, 1.0, 0.65), "roughness_var": _n(0.0, 0.5, 0.08),
            "roughness_scale": _n(0.01, 50.0, 0.22), "grime_strength": _n(0.0, 1.0, 0.3), "grime_color": _c("#1A1C20"),
            "grime_scale": _n(0.01, 50.0, 0.12), "ao_strength": _n(0.0, 1.0, 0.5), "ao_distance": _n(0.5, 80.0, 3.0),
            "bump_strength": _n(0.0, 1.0, 0.05), "bump_scale": _n(0.05, 200.0, 1.5),
            "facade_asset_id": {"type": ["string", "null"], "maxLength": 80},
            "facade_keywords": {"type": "array", "maxItems": 6, "items": {"type": "string", "minLength": 1, "maxLength": 30}, "default": []},
            "facade_uv_scale": _n(0.001, 1.0, 0.25), "facade_tint": _c("#FFFFFF"),
            "facade_brightness": _n(0.05, 4.0, 1.0), "facade_normal_strength": _n(0.0, 2.0, 1.0),
            "fallback": {"type": "boolean", "default": True},
            "street_base_color": _c("#3A3D42"), "street_paint_color": _c("#8A8E94"), "street_curb_color": _c("#3C3E42"),
            "lane_w_m": _n(1.0, 8.0, 3.0), "wear_strength": _n(0.0, 1.0, 0.35), "paint_wear": _n(0.0, 1.0, 0.4),
            "curb_strength": _n(0.0, 1.0, 0.9), "tile_m": _n(0.2, 10.0, 1.2),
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
    n.projection, n.projection_blend = "BOX", 0.25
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
    try:
        bsdf.inputs[key].default_value = val
    except Exception:
        pass


def _pick_asset(api, params):
    ids = [params["facade_asset_id"]] if params.get("facade_asset_id") else []
    kws = params.get("facade_keywords") or []
    if kws and not ids:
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
        api.warn("%s -> procedural facade only" % getattr(last, "code", "E_ASSET"))
    return None


def _apply_street(api, params, nodes, links, bsdf, mode):
    """road: tiled asphalt + tire-wear/oil lanes. paint: worn grey-white paint over asphalt.
    slab: granite paving tiles (joints) + dark kerb on vertical faces + contact AO. Emission 0."""
    hexlin, NM, MIX = api.hex_rgba, api._node_math, api._node_mix
    geo = nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    nrm = geo.outputs.get("True Normal") or geo.outputs["Normal"]
    asset = _pick_asset(api, params)
    maps_used, used_asset = ["procedural"], None
    base = tuple(hexlin(params["street_base_color"]))[:3] if mode != "slab" else tuple(hexlin(params["wall_color"]))[:3]
    col, rough_tex, normal_tex = base, None, None
    if asset is not None:
        api.note_asset_used(asset["asset_id"])
        used_asset = asset["asset_id"]
        tc = nodes.new("ShaderNodeTexCoord")
        mp = nodes.new("ShaderNodeMapping")
        sc = float(params["facade_uv_scale"])
        mp.inputs["Scale"].default_value = (sc, sc, sc)
        links.new(tc.outputs["Object"], mp.inputs["Vector"])
        bvec = mp.outputs["Vector"]
        cn = _img(api, nodes, links, bvec, asset, "color", "sRGB", (-1300, 700), "street_color")
        if cn is not None:
            t, fb = hexlin(params["facade_tint"]), float(params["facade_brightness"])
            col = MIX(nodes, links, "MULTIPLY", cn.outputs["Color"], (t[0] * fb, t[1] * fb, t[2] * fb), fac=1.0,
                      loc=(-900, 700), label="street_tint")
            maps_used.append("color")
        rough_tex = _img(api, nodes, links, bvec, asset, "roughness", "Non-Color", (-1300, 440), "street_rough")
        normal_tex = _img(api, nodes, links, bvec, asset, "normal", "Non-Color", (-1300, -80), "street_normal")
        maps_used += [n for n, t_ in (("roughness", rough_tex), ("normal", normal_tex)) if t_ is not None]
    sep = nodes.new("ShaderNodeSeparateXYZ")
    links.new(pos, sep.inputs["Vector"])
    px, py, pz = sep.outputs["X"], sep.outputs["Y"], sep.outputs["Z"]
    # grime (always) - broad dirt patches
    gfac0 = _noise(nodes, links, pos, params["grime_scale"], 6.0, (-1250, 1020), 0.55)
    gramp = nodes.new("ShaderNodeValToRGB")
    gramp.color_ramp.elements[0].position, gramp.color_ramp.elements[1].position = 0.38, 0.74
    links.new(gfac0, gramp.inputs["Fac"])
    gfac = NM(nodes, links, "MULTIPLY", gramp.outputs["Color"], float(params["grime_strength"]), (-750, 1020), "grime_fac")
    rough_add = 0.0
    if mode == "road":
        lw = float(params["lane_w_m"])
        u = NM(nodes, links, "FRACT", NM(nodes, links, "DIVIDE", px, lw, (-1100, -300), "lane_u0"), None, (-940, -300), "lane_u")
        d = NM(nodes, links, "MULTIPLY", NM(nodes, links, "ABSOLUTE", NM(nodes, links, "SUBTRACT", u, 0.5, (-780, -300), "lane_c"), None, (-620, -300), "lane_abs"), lw, (-460, -300), "lane_d")
        # wheel tracks at ~0.8 m off lane centre; oil strip at centre; both modulated by long Y-stretched noise
        trk = _mr(nodes, links, NM(nodes, links, "ABSOLUTE", NM(nodes, links, "SUBTRACT", d, 0.8, (-300, -300), "trk0"), None, (-140, -300), "trk1"),
                  (0.0, 0.4, 1.0, 0.0), (20, -300))
        oil = _mr(nodes, links, d, (0.0, 0.55, 1.0, 0.0), (20, -420))
        sm = nodes.new("ShaderNodeMapping")
        sm.inputs["Scale"].default_value = (1.6, 0.03, 1.6)
        links.new(pos, sm.inputs["Vector"])
        sn = _mr(nodes, links, _noise(nodes, links, sm.outputs["Vector"], 1.0, 5.0, (-300, -560), 0.55), (0.3, 0.7, 0.2, 1.0), (-100, -560))
        ws = float(params["wear_strength"])
        trk_f = NM(nodes, links, "MULTIPLY", NM(nodes, links, "MULTIPLY", trk, sn, (180, -300), "trk_n"), ws, (340, -300), "trk_f")
        oil_f = NM(nodes, links, "MULTIPLY", NM(nodes, links, "MULTIPLY", oil, sn, (180, -420), "oil_n"), ws * 0.8, (340, -420), "oil_f")
        col = MIX(nodes, links, "MULTIPLY", col, (1.14, 1.14, 1.14), fac=trk_f, loc=(520, 700), label="track_light")
        col = MIX(nodes, links, "MIX", col, tuple(hexlin(params["grime_color"]))[:3], fac=oil_f, loc=(700, 700), label="oil_dark")
        rough_add = NM(nodes, links, "SUBTRACT", NM(nodes, links, "MULTIPLY", oil_f, 0.06, (520, -420), "oil_r"),
                       NM(nodes, links, "MULTIPLY", trk_f, 0.08, (520, -300), "trk_r"), (700, -360), "wear_r")
    elif mode == "paint":
        pcol = tuple(hexlin(params["street_paint_color"]))[:3]
        wn = _noise(nodes, links, pos, 1.3, 6.0, (-300, -300), 0.6)
        wn2 = _noise(nodes, links, pos, 7.0, 3.0, (-300, -420), 0.5)
        wmix = NM(nodes, links, "ADD", NM(nodes, links, "MULTIPLY", wn, 0.7, (-100, -300), "wn_a"), NM(nodes, links, "MULTIPLY", wn2, 0.3, (-100, -420), "wn_b"), (80, -360), "wn_ab")
        wr = float(params["paint_wear"])
        # worn = where noise low; threshold rises with paint_wear; slightly rough edge from wn2
        paint = _mr(nodes, links, wmix, (0.30 + 0.25 * wr, 0.42 + 0.25 * wr, 0.0, 1.0), (260, -360))
        pcol_dirty = MIX(nodes, links, "MIX", pcol, tuple(hexlin(params["grime_color"]))[:3], fac=NM(nodes, links, "MULTIPLY", gfac, 0.5, (400, -480), "pg"), loc=(560, -480), label="paint_dirty")
        col = MIX(nodes, links, "MIX", col, pcol_dirty, fac=paint, loc=(740, 700), label="paint_over_asphalt")
        rough_add = NM(nodes, links, "MULTIPLY", NM(nodes, links, "SUBTRACT", 1.0, paint, (260, -520), "pr0"), 0.12, (560, -560), "paint_r")
    else:  # slab
        tm = float(params["tile_m"])
        ju = NM(nodes, links, "FRACT", NM(nodes, links, "DIVIDE", px, tm, (-700, -300), "su_d"), None, (-540, -300), "su")
        jv = NM(nodes, links, "FRACT", NM(nodes, links, "DIVIDE", py, tm, (-700, -400), "sv_d"), None, (-540, -400), "sv")
        e = 0.03
        jl = NM(nodes, links, "MAXIMUM",
                NM(nodes, links, "MAXIMUM", NM(nodes, links, "LESS_THAN", ju, e, (-380, -300), "j1"), NM(nodes, links, "GREATER_THAN", ju, 1.0 - e, (-380, -340), "j2"), (-220, -320), "j12"),
                NM(nodes, links, "MAXIMUM", NM(nodes, links, "LESS_THAN", jv, e, (-380, -400), "j3"), NM(nodes, links, "GREATER_THAN", jv, 1.0 - e, (-380, -440), "j4"), (-220, -420), "j34"),
                (-60, -370), "joint")
        col = MIX(nodes, links, "MIX", col, tuple(hexlin(params["grime_color"]))[:3], fac=NM(nodes, links, "MULTIPLY", jl, 0.75, (120, -370), "jf"), loc=(520, 700), label="joint_dark")
        # kerb: vertical faces -> dark granite
        vert = NM(nodes, links, "LESS_THAN", NM(nodes, links, "ABSOLUTE", sep_z(nodes, links, nrm), None, (-380, -560), "nz_abs"), 0.5, (-220, -560), "vert")
        kf = NM(nodes, links, "MULTIPLY", vert, float(params["curb_strength"]), (-60, -560), "kerb_f")
        col = MIX(nodes, links, "MIX", col, tuple(hexlin(params["street_curb_color"]))[:3], fac=kf, loc=(700, 700), label="kerb_mix")
    col = MIX(nodes, links, "MIX", col, tuple(hexlin(params["grime_color"]))[:3], fac=gfac, loc=(900, 700), label="grime_mix")
    ao = nodes.new("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = float(params["ao_distance"])
    if hasattr(ao, "samples"):
        ao.samples = 16
    ao_fac = NM(nodes, links, "MULTIPLY", ao.outputs["AO"], float(params["ao_strength"]), (1100, 900), "ao_fac")
    links.new(MIX(nodes, links, "MULTIPLY", col, ao.outputs["Color"], fac=ao_fac, loc=(1300, 700), label="ao_mul"), bsdf.inputs["Base Color"])
    rv = float(params["roughness_var"])
    rn = _mr(nodes, links, _noise(nodes, links, pos, params["roughness_scale"], 4.0, (900, 100)), (0.34, 0.66, -rv, rv), (1100, 100))
    rb = NM(nodes, links, "MULTIPLY", rough_tex.outputs["Color"], float(params["wall_roughness"]) * 1.6, (900, -100), "r_tex") if rough_tex is not None else float(params["wall_roughness"])
    ra = NM(nodes, links, "ADD", NM(nodes, links, "ADD", rb, rn, (1500, -100), "r1"), rough_add, (1660, -100), "r2") if not isinstance(rough_add, float) else NM(nodes, links, "ADD", rb, rn, (1660, -100), "r2")
    links.new(NM(nodes, links, "MINIMUM", NM(nodes, links, "MAXIMUM", ra, 0.05, (1820, -100), "rmin"), 1.0, (1980, -100), "rmax"), bsdf.inputs["Roughness"])
    _set(bsdf, "Metallic", 0.0)
    nrm_sock = None
    if normal_tex is not None:
        nm = nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = float(params["facade_normal_strength"])
        links.new(normal_tex.outputs["Color"], nm.inputs["Color"])
        nrm_sock = nm.outputs["Normal"]
    if float(params["bump_strength"]) > 0.0:
        bn = _noise(nodes, links, pos, params["bump_scale"], 8.0, (900, -900))
        bp = nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = float(params["bump_strength"])
        bp.inputs["Distance"].default_value = 0.05
        links.new(bn, bp.inputs["Height"])
        if nrm_sock is not None:
            links.new(nrm_sock, bp.inputs["Normal"])
        nrm_sock = bp.outputs["Normal"]
    if nrm_sock is not None:
        links.new(nrm_sock, bsdf.inputs["Normal"])
    _set(bsdf, "Emission Strength", 0.0)
    return {"asset_id": used_asset, "maps_used": maps_used}


def sep_z(nodes, links, vec):
    sp = nodes.new("ShaderNodeSeparateXYZ")
    links.new(vec, sp.inputs["Vector"])
    return sp.outputs["Z"]


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    objects = api.resolve_objects(params["target"])
    api.remove_owned(block="s2.canyon_day_street", macro_id=macro_id)
    mat = api.new_material("MAT_" + macro_id, block=api.block_id, macro_id=macro_id)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is None:
        raise api.error("E_BLOCK", "material node tree missing Principled BSDF")
    info = _apply_street(api, params, mat.node_tree.nodes, mat.node_tree.links, bsdf, params["mode"])
    api.assign_material(objects, mat)
    api.update()
    info.update({"objects": [o.name for o in objects], "count": len(objects), "materials": [mat.name],
                 "mode": params["mode"], "emission": 0.0})
    return info
