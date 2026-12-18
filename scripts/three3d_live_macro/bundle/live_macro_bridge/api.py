"""Safe API shim injected into macro blocks as `api`.

Ownership model: every datablock created by a block is tagged with
lm_session / lm_block / lm_macro_id / lm_stage custom properties. Re-running
the same (session, block, macro_id) removes only those owned datablocks and
recreates them (upsert). Nothing outside the current session's ownership is
deleted.
"""
from __future__ import annotations

import fnmatch
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector

from .util import BridgeError, log, jsonable, now_iso

ASSET_ID_RE = r"^[A-Za-z0-9_.-]{3,80}$"


def _srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear(hexstr):
    s = str(hexstr).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) == 6:
        s = s + "FF"
    if len(s) != 8:
        raise BridgeError("E_PARAMS", "bad hex color: %r" % (hexstr,))
    try:
        r, g, b, a = [int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4, 6)]
    except ValueError:
        raise BridgeError("E_PARAMS", "bad hex color: %r" % (hexstr,))
    return (_srgb_to_linear(r), _srgb_to_linear(g), _srgb_to_linear(b), a)


def _has_wildcard(s):
    return ("*" in s) or ("?" in s)


class Api:
    def __init__(self, bridge, cmd, params):
        self.bridge = bridge
        self.cfg = bridge.cfg
        self.session_id = cmd["session_id"]
        self.macro_id = cmd.get("macro_id") or ""
        self.block_id = cmd["block"]
        self.seq = cmd["seq"]
        self.stage = int(cmd.get("stage") or 0)
        self.seed = int(params.get("seed", 1234)) if isinstance(params, dict) and isinstance(params.get("seed", 1234), int) else 1234
        self.params = params
        self.warnings = []

    # ------------------------------------------------------------------ misc
    def error(self, code, message, path=None, extra=None):
        """Build a structured BridgeError (blocks raise api.error(...))."""
        return BridgeError(code, message, path=path, extra=extra)

    def warn(self, msg):
        msg = str(msg)
        self.warnings.append(msg)
        log("WARN %s: %s" % (self.block_id, msg))

    def hex_rgba(self, hexstr):
        return hex_to_linear(hexstr)

    def log(self, msg):
        log("%s: %s" % (self.block_id, msg))

    def _category(self):
        return self.block_id.split(".")[0]

    def ctx_dict(self):
        return {
            "session_id": self.session_id,
            "macro_id": self.macro_id,
            "block_id": self.block_id,
            "seq": self.seq,
            "stage": self.stage,
            "seed": self.seed,
        }

    def update(self):
        try:
            bpy.context.view_layer.update()
        except Exception:
            pass

    # -------------------------------------------------------------- ownership
    def tag(self, idb, kind=None, macro_id=None, stage=None, block=None):
        if idb is None:
            return
        try:
            idb["lm_kind"] = kind or self._category()
            idb["lm_session"] = self.session_id
            idb["lm_block"] = block or self.block_id
            idb["lm_macro_id"] = self.macro_id if macro_id is None else macro_id
            idb["lm_stage"] = int(self.stage if stage is None else stage)
        except Exception as e:  # noqa: BLE001
            log("tag failed: %r" % (e,))

    def tag_new_object(self, obj, macro_id=None, stage=None, block=None, collection=None):
        self.tag(obj, kind="object", macro_id=macro_id, stage=stage, block=block)
        data = getattr(obj, "data", None)
        if data is not None:
            self.tag(data, kind="data", macro_id=macro_id, stage=stage, block=block)
        return obj

    def _owned_match(self, idb, block, macro_id, macro_prefix, any_block=False):
        try:
            if idb.get("lm_session") != self.session_id:
                return False
        except Exception:
            return False
        if not any_block:
            if block is not None and idb.get("lm_block") != block:
                return False
        if macro_id is not None and idb.get("lm_macro_id") != macro_id:
            return False
        if macro_prefix is not None and not str(idb.get("lm_macro_id") or "").startswith(macro_prefix):
            return False
        return True

    def _unassign_material(self, mat):
        for obj in bpy.data.objects:
            data = getattr(obj, "data", None)
            mats = getattr(data, "materials", None) if data is not None else None
            if mats is None:
                continue
            try:
                for i, m in enumerate(list(mats)):
                    if m == mat:
                        mats[i] = None
            except Exception:
                pass

    def remove_owned(self, block="__self__", macro_id="__self__", macro_prefix=None,
                     include_objects=True, include_materials=True, include_worlds=False,
                     any_block=False):
        """Remove datablocks owned by (session, block, macro_id/prefix).

        block="__self__" -> current block; macro_id="__self__" -> current macro_id
        (which may be "" for non-owner blocks).
        """
        if block == "__self__":
            block = self.block_id
        if macro_id == "__self__":
            macro_id = self.macro_id if self.macro_id else None
        removed = {"objects": 0, "materials": 0, "worlds": 0, "data": 0}

        if include_objects:
            for obj in list(bpy.data.objects):
                if not self._owned_match(obj, block, macro_id, macro_prefix, any_block):
                    continue
                try:
                    obj.parent = None
                except Exception:
                    pass
                try:
                    for c in list(obj.constraints):
                        obj.constraints.remove(c)
                except Exception:
                    pass
                try:
                    obj.modifiers.clear()
                except Exception:
                    pass
                data = getattr(obj, "data", None)
                mats = getattr(data, "materials", None) if data is not None else None
                if mats is not None:
                    try:
                        mats.clear()
                    except Exception:
                        pass
                try:
                    obj.animation_data_clear()
                except Exception:
                    pass
                try:
                    bpy.data.objects.remove(obj, do_unlink=True)
                    removed["objects"] += 1
                except Exception as e:  # noqa: BLE001
                    log("object remove failed: %r" % (e,))

        if include_materials:
            for mat in list(bpy.data.materials):
                if not self._owned_match(mat, block, macro_id, macro_prefix, any_block):
                    continue
                self._unassign_material(mat)
                try:
                    bpy.data.materials.remove(mat)
                    removed["materials"] += 1
                except Exception as e:  # noqa: BLE001
                    log("material remove failed: %r" % (e,))

        if include_worlds:
            for w in list(bpy.data.worlds):
                if not self._owned_match(w, block, macro_id, macro_prefix, any_block):
                    continue
                try:
                    if bpy.context.scene.world == w:
                        bpy.context.scene.world = None
                    bpy.data.worlds.remove(w)
                    removed["worlds"] += 1
                except Exception:
                    pass

        removed["data"] = self._purge_owned_orphans()
        self.update()
        return removed

    def _purge_owned_orphans(self):
        n = 0
        for coll_name in ("meshes", "curves", "lights", "cameras"):
            coll = getattr(bpy.data, coll_name, None)
            if coll is None:
                continue
            for d in list(coll):
                try:
                    if d.get("lm_session") == self.session_id and d.users == 0:
                        coll.remove(d)
                        n += 1
                except Exception:
                    pass
        for img in list(bpy.data.images):
            try:
                if img.get("lm_session") == self.session_id and img.users == 0:
                    bpy.data.images.remove(img)
                    n += 1
            except Exception:
                pass
        return n

    def purge_owned_session(self):
        """system.purge_owned: drop every object/material/world of this session."""
        res = self.remove_owned(block=None, macro_id=None, include_objects=True,
                                include_materials=True, include_worlds=True, any_block=True)
        # leftover owned collections are left in place (LM_Stage* infrastructure)
        return res

    # ------------------------------------------------------------ collections
    def ensure_collection(self, name):
        name = str(name or "LM_Stage1")
        col = bpy.data.collections.get(name)
        scene = bpy.context.scene
        if col is None:
            col = bpy.data.collections.new(name)
            scene.collection.children.link(col)
            return col
        # make sure it is linked to the scene somewhere
        try:
            linked = any(col.name in [c.name for c in parent.children] for parent in [scene.collection] + list(scene.collection.children_recursive))
            if not linked:
                scene.collection.children.link(col)
        except Exception:
            pass
        return col

    def link_object(self, obj, col):
        try:
            for c in list(obj.users_collection):
                c.objects.unlink(obj)
        except Exception:
            pass
        col.objects.link(obj)
        return obj

    # ---------------------------------------------------------------- asset
    def resolve_asset(self, asset_id, kinds=None):
        import re
        if not isinstance(asset_id, str) or not re.match(ASSET_ID_RE, asset_id) or ".." in asset_id:
            raise BridgeError("E_ASSET", "invalid asset_id: %r" % (asset_id,))
        cat = self.bridge.load_catalog()
        if not cat:
            raise BridgeError("E_ASSET", "catalog.json missing or unreadable: %s" % self.cfg.catalog_path)
        assets = cat.get("assets") or []
        asset = None
        for a in assets:
            if a.get("asset_id") == asset_id:
                asset = a
                break
        if asset is None:
            raise BridgeError("E_ASSET", "unknown asset_id: %s" % asset_id)
        if kinds and asset.get("kind") not in kinds:
            raise BridgeError("E_ASSET", "asset %s kind=%s not in %s" % (asset_id, asset.get("kind"), list(kinds)))
        policy = cat.get("license_policy") or {}
        allowed = policy.get("allowed") or ["CC0-1.0", "CC-BY-4.0"]
        blocked = policy.get("blocked") or []
        lic = str(asset.get("license") or "unknown")
        if any(fnmatch.fnmatchcase(lic, p) for p in blocked) or not any(fnmatch.fnmatchcase(lic, p) for p in allowed):
            raise BridgeError("E_LICENSE", "asset %s license %r not allowed" % (asset_id, lic))
        rel = str(asset.get("path") or "")
        if not rel or rel.startswith(("/", "\\")) or ".." in Path(rel).parts or ":" in rel:
            raise BridgeError("E_PATH", "bad asset path for %s: %r" % (asset_id, rel))
        root = self.cfg.assets_dir.resolve()
        ap = (root / rel).resolve()
        try:
            common = Path(*Path(str(ap)).parts[:len(root.parts)])
        except Exception:
            common = None
        if common != root:
            raise BridgeError("E_PATH", "asset path escapes assets root: %s" % asset_id)
        if not ap.exists():
            raise BridgeError("E_ASSET", "asset file missing on disk: %s (%s)" % (asset_id, rel))
        out = dict(asset)
        out["_abs"] = str(ap)
        out["_dir"] = str(ap.parent if ap.is_dir() else ap.parent)
        out["_asset_dir"] = str(ap if ap.is_dir() else ap.parent)
        return out

    def search_assets(self, keywords=None, kinds=None, limit=8):
        """Search catalog.json assets by keyword over asset_id / category / tags.

        Returns catalog entries (license-filtered). Missing catalog -> [].
        """
        cat = self.bridge.load_catalog()
        if not cat:
            return []
        policy = cat.get("license_policy") or {}
        allowed = policy.get("allowed") or ["CC0-1.0", "CC-BY-4.0"]
        blocked = policy.get("blocked") or []
        kws = [str(k).lower() for k in (keywords or []) if str(k).strip()]
        out = []
        for a in cat.get("assets") or []:
            if kinds and a.get("kind") not in kinds:
                continue
            lic = str(a.get("license") or "unknown")
            if any(fnmatch.fnmatchcase(lic, p) for p in blocked):
                continue
            if not any(fnmatch.fnmatchcase(lic, p) for p in allowed):
                continue
            hay = " ".join([str(a.get("asset_id") or ""), str(a.get("category") or ""),
                            " ".join(str(t) for t in (a.get("tags") or []))]).lower()
            if kws and not all(k in hay for k in kws):
                continue
            out.append(a)
            if len(out) >= int(limit):
                break
        return out

    def map_path(self, asset, key):
        maps = asset.get("maps") or {}
        fn = maps.get(key)
        if not fn:
            return None
        base = Path(asset["_abs"]) if Path(asset["_abs"]).is_dir() else Path(asset["_abs"]).parent
        p = (base / fn).resolve()
        return str(p) if p.exists() else None

    # --------------------------------------------------------------- targets
    def _match_objects(self, token):
        out = []
        if token.startswith("macro/"):
            pat = token[len("macro/"):]
            for o in bpy.data.objects:
                if o.get("lm_session") != self.session_id:
                    continue
                mid = str(o.get("lm_macro_id") or "")
                if (_has_wildcard(pat) and fnmatch.fnmatchcase(mid, pat)) or (not _has_wildcard(pat) and mid == pat):
                    out.append(o)
        else:
            if _has_wildcard(token):
                out = [o for o in bpy.data.objects if fnmatch.fnmatchcase(o.name, token)]
            else:
                o = bpy.data.objects.get(token)
                if o is not None:
                    out = [o]
        return out

    def resolve_objects(self, spec, allow_empty=False, types=None):
        if spec is None:
            tokens = []
        elif isinstance(spec, str):
            tokens = [spec.strip()] if spec.strip() else []
        elif isinstance(spec, (list, tuple)):
            tokens = [str(t).strip() for t in spec if str(t).strip()]
        else:
            tokens = [str(spec)]
        found = []
        seen = set()
        for tok in tokens:
            for o in self._match_objects(tok):
                if types and o.type not in types:
                    continue
                if o.name not in seen:
                    seen.add(o.name)
                    found.append(o)
        if not found and not allow_empty:
            raise BridgeError("E_TARGET", "no objects matched target %r" % (spec,), path="target")
        return found

    def find(self, name, required=True):
        objs = self.resolve_objects(name, allow_empty=not required)
        return objs[0] if objs else None

    # ------------------------------------------------------------- placement
    def place(self, obj, location=None, rotation_deg=None, scale=None, snap_to_floor=False):
        if location is not None:
            obj.location = Vector([float(v) for v in location])
        if rotation_deg is not None:
            obj.rotation_euler = tuple(math.radians(float(v)) for v in rotation_deg)
        if scale is not None:
            if isinstance(scale, (int, float)):
                obj.scale = (float(scale),) * 3
            else:
                obj.scale = tuple(float(v) for v in scale)
        self.update()
        if snap_to_floor:
            zmin = self.bbox_min_z(obj)
            if abs(zmin) > 1e-9:
                obj.location.z = obj.location.z - zmin
                self.update()
        return obj

    def world_bbox(self, obj):
        mn = [float("inf")] * 3
        mx = [float("-inf")] * 3
        try:
            corners = [Vector(c) for c in obj.bound_box]
        except Exception:
            corners = [Vector((0, 0, 0))]
        mw = obj.matrix_world
        for c in corners:
            w = mw @ c
            for i in range(3):
                mn[i] = min(mn[i], w[i])
                mx[i] = max(mx[i], w[i])
        return {"min": [round(v, 5) for v in mn], "max": [round(v, 5) for v in mx],
                "size": [round(mx[i] - mn[i], 5) for i in range(3)]}

    def bbox(self, obj):
        return self.world_bbox(obj)

    def bbox_min_z(self, obj):
        return self.world_bbox(obj)["min"][2]

    # -------------------------------------------------------------- materials
    def _unassign_and_remove_stale(self, name, block=None, macro_id=None):
        existing = bpy.data.materials.get(name)
        if existing is None:
            return name
        same_owner = (existing.get("lm_session") == self.session_id
                      and existing.get("lm_block") == block
                      and existing.get("lm_macro_id") == macro_id)
        old_session = existing.get("lm_block") and existing.get("lm_session") != self.session_id
        if same_owner or old_session:
            self._unassign_material(existing)
            try:
                bpy.data.materials.remove(existing)
            except Exception:
                pass
            return name
        return name + "_" + (macro_id or "alt")

    def new_material(self, name, block=None, macro_id=None):
        block = block or self.block_id
        macro_id = self.macro_id if macro_id is None else macro_id
        name = self._unassign_and_remove_stale(name, block=block, macro_id=macro_id)
        if bpy.data.materials.get(name) is not None:
            name = name + "_" + (macro_id or "mat")
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        self.tag(mat, kind="material", macro_id=macro_id, block=block)
        return mat

    def assign_material(self, objects, mat, mode="assign"):
        n = 0
        for obj in objects:
            data = getattr(obj, "data", None)
            mats = getattr(data, "materials", None) if data is not None else None
            if mats is None:
                continue
            if mode == "clear":
                mats.clear()
                n += 1
                continue
            try:
                if len(mats) == 0:
                    mats.append(mat)
                else:
                    mats.clear()
                    mats.append(mat)
                n += 1
            except Exception as e:  # noqa: BLE001
                self.warn("material assign failed on %s: %r" % (obj.name, e))
        return n

    def load_image(self, path, colorspace="sRGB", block=None, macro_id=None):
        p = str(Path(path).resolve())
        img = None
        for im in bpy.data.images:
            try:
                fp = bpy.path.abspath(im.filepath) if im.filepath else ""
                if fp and str(Path(fp).resolve()) == p:
                    img = im
                    break
            except Exception:
                pass
        if img is None:
            img = bpy.data.images.load(p, check_existing=False)
            img.filepath = p
            self.tag(img, kind="image", macro_id=macro_id, block=block)
        if colorspace:
            try:
                img.colorspace_settings.name = colorspace
            except Exception:
                pass
        return img

    def _mix_rgb(self, nodes, links, fac, c1_socket, c2_socket, out_to):
        """Multiply-mix AO into Base Color using whichever Mix node exists."""
        try:
            mix = nodes.new("ShaderNodeMixRGB")
            mix.blend_type = "MULTIPLY"
            mix.inputs["Fac"].default_value = float(fac)
            links.new(c1_socket, mix.inputs["Color1"])
            links.new(c2_socket, mix.inputs["Color2"])
            links.new(mix.outputs["Color"], out_to)
            return mix
        except Exception:
            mix = nodes.new("ShaderNodeMix")
            try:
                mix.data_type = "RGBA"
                mix.blend_type = "MULTIPLY"
                # ShaderNodeMix sockets: Factor(0), A(6), B(7) for RGBA
                mix.inputs[0].default_value = float(fac)
                links.new(c1_socket, mix.inputs[6])
                links.new(c2_socket, mix.inputs[7])
                links.new(mix.outputs[2], out_to)
                return mix
            except Exception:
                return None

    def build_pbr_material(self, asset, name, uv_scale=1.0, projection="box",
                           ao_strength=0.5, default_metallic=0.0,
                           default_roughness=0.5, block=None, macro_id=None):
        block = block or self.block_id
        mat = self.new_material(name, block=block, macro_id=macro_id)
        nt = mat.node_tree
        nodes, links = nt.nodes, nt.links
        bsdf = nodes.get("Principled BSDF")
        out = nodes.get("Material Output")
        if bsdf is None or out is None:
            raise BridgeError("E_BLOCK", "material node tree missing Principled BSDF / Material Output")

        tc = nodes.new("ShaderNodeTexCoord")
        tc.location = (-1150, 0)
        mp = nodes.new("ShaderNodeMapping")
        mp.location = (-950, 0)
        mp.inputs["Scale"].default_value = (float(uv_scale),) * 3
        if projection == "uv":
            links.new(tc.outputs["UV"], mp.inputs["Vector"])
            img_proj = "FLAT"
        else:
            links.new(tc.outputs["Object"], mp.inputs["Vector"])
            img_proj = "BOX"

        def add_img(map_path, colorspace, loc, label):
            img = self.load_image(map_path, colorspace, block=block, macro_id=macro_id)
            n = nodes.new("ShaderNodeTexImage")
            n.image = img
            n.label = label
            n.location = loc
            try:
                n.projection = img_proj
                if img_proj == "BOX":
                    n.projection_blend = 0.25
            except Exception:
                pass
            links.new(mp.outputs["Vector"], n.inputs["Vector"])
            return n

        used = []
        color_path = self.map_path(asset, "color")
        rough_path = self.map_path(asset, "roughness")
        metal_path = self.map_path(asset, "metalness")
        normal_path = self.map_path(asset, "normal")
        ao_path = self.map_path(asset, "ao")
        opacity_path = self.map_path(asset, "opacity")

        color_node = add_img(color_path, "sRGB", (-650, 300), "color") if color_path else None
        if color_node is not None:
            if ao_path and float(ao_strength) > 0.0:
                ao_node = add_img(ao_path, "Non-Color", (-650, 560), "ao")
                mix = self._mix_rgb(nodes, links, ao_strength, color_node.outputs["Color"], ao_node.outputs["Color"], bsdf.inputs["Base Color"])
                if mix is None:
                    links.new(color_node.outputs["Color"], bsdf.inputs["Base Color"])
                used.append("ao")
            else:
                links.new(color_node.outputs["Color"], bsdf.inputs["Base Color"])
            used.append("color")
        else:
            self.warn("material %s has no color map; using default base" % asset.get("asset_id"))

        if rough_path:
            rn = add_img(rough_path, "Non-Color", (-650, 40), "roughness")
            links.new(rn.outputs["Color"], bsdf.inputs["Roughness"])
            used.append("roughness")
        else:
            bsdf.inputs["Roughness"].default_value = float(default_roughness)

        if metal_path:
            mn = add_img(metal_path, "Non-Color", (-650, -220), "metalness")
            links.new(mn.outputs["Color"], bsdf.inputs["Metallic"])
            used.append("metalness")
        else:
            bsdf.inputs["Metallic"].default_value = float(default_metallic)

        if normal_path:
            nn = add_img(normal_path, "Non-Color", (-650, -480), "normal")
            nmap = nodes.new("ShaderNodeNormalMap")
            nmap.location = (-300, -430)
            nmap.inputs["Strength"].default_value = 1.0
            links.new(nn.outputs["Color"], nmap.inputs["Color"])
            links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
            used.append("normal")

        if opacity_path:
            # Decal / road-line alpha map (e.g. acg_RoadLines* _Opacity.jpg) -> Principled Alpha
            on = add_img(opacity_path, "Non-Color", (-650, -740), "opacity")
            try:
                links.new(on.outputs["Color"], bsdf.inputs["Alpha"])
            except Exception:
                pass
            try:
                mat.surface_render_method = "DITHERED"
            except Exception:
                try:
                    mat.blend_method = "CLIP"
                except Exception:
                    pass
            try:
                mat.use_transparent_shadow = True
            except Exception:
                pass
            used.append("opacity")

        for key in ("displacement",):
            if self.map_path(asset, key):
                used.append(key)

        return {"mat": mat, "maps_used": used, "projection": projection, "uv_scale": float(uv_scale)}

    def build_procedural_material(self, kind, name, block=None, macro_id=None):
        mat = self.new_material(name, block=block, macro_id=macro_id)
        nt = mat.node_tree
        nodes, links = nt.nodes, nt.links
        bsdf = nodes.get("Principled BSDF")
        if kind == "procedural_gold":
            bsdf.inputs["Base Color"].default_value = hex_to_linear("#F2C14E")
            bsdf.inputs["Metallic"].default_value = 1.0
            bsdf.inputs["Roughness"].default_value = 0.24
        elif kind == "procedural_clay":
            bsdf.inputs["Base Color"].default_value = hex_to_linear("#8E939B")
            bsdf.inputs["Metallic"].default_value = 0.0
            bsdf.inputs["Roughness"].default_value = 0.62
        elif kind == "procedural_silver":
            bsdf.inputs["Base Color"].default_value = hex_to_linear("#D7DCE2")
            bsdf.inputs["Metallic"].default_value = 1.0
            bsdf.inputs["Roughness"].default_value = 0.28
        else:
            raise BridgeError("E_PARAMS", "unknown procedural fallback %r" % (kind,))
        # light procedural variation so the fallback is not flat
        try:
            noise = nodes.new("ShaderNodeTexNoise")
            noise.inputs["Scale"].default_value = 18.0
            noise.inputs["Detail"].default_value = 4.0
            bump = nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = 0.08
            links.new(noise.outputs["Fac"], bump.inputs["Height"])
            links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        except Exception:
            pass
        return {"mat": mat, "maps_used": ["procedural"], "projection": "procedural", "uv_scale": 1.0}

    def build_principled_material(self, name, base_color="#CCCCCC", metallic=0.0, roughness=0.4,
                                  transmission=0.0, ior=1.45, emission_color=None,
                                  emission_strength=0.0, coat_weight=0.0, alpha=1.0,
                                  block=None, macro_id=None):
        mat = self.new_material(name, block=block, macro_id=macro_id)
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = hex_to_linear(base_color)
        bsdf.inputs["Metallic"].default_value = float(metallic)
        bsdf.inputs["Roughness"].default_value = float(roughness)
        bsdf.inputs["IOR"].default_value = float(ior)
        bsdf.inputs["Transmission Weight"].default_value = float(transmission)
        bsdf.inputs["Coat Weight"].default_value = float(coat_weight)
        if emission_strength and float(emission_strength) > 0.0:
            col = emission_color or base_color
            bsdf.inputs["Emission Color"].default_value = hex_to_linear(col)
            bsdf.inputs["Emission Strength"].default_value = float(emission_strength)
        if alpha < 1.0:
            bsdf.inputs["Alpha"].default_value = float(alpha)
            try:
                mat.blend_method = "BLEND"
            except Exception:
                pass
        return mat

    # ------------------------------------------------------------ osm helpers
    def json_read(self, path, max_bytes=8 * 1024 * 1024):
        """Read a JSON file confined to the studio tree (blocks never call open())."""
        if not isinstance(path, str) or not path.strip():
            raise BridgeError("E_PARAMS", "json path must be a non-empty string", path="source")
        p = Path(path)
        if not p.is_absolute():
            p = self.cfg.studio / p
        p = p.resolve()
        roots = []
        for r in (self.cfg.studio, self.cfg.assets_dir, self.cfg.root):
            try:
                roots.append(Path(r).resolve())
            except Exception:
                pass
        inside = False
        for r in roots:
            try:
                p.relative_to(r)
                inside = True
                break
            except Exception:
                pass
        if not inside:
            raise BridgeError("E_PATH", "json path outside studio: %r" % (path,), path="source")
        if not p.is_file():
            raise BridgeError("E_JSON", "json file not found: %s" % p, path="source")
        if p.stat().st_size > int(max_bytes):
            raise BridgeError("E_LIMIT", "json file too large: %d bytes" % p.stat().st_size, path="source")
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:  # noqa: BLE001
            raise BridgeError("E_JSON", "json parse failed: %r" % (e,), path="source")

    def geo_project(self, lat, lon, origin_lat, origin_lon):
        """Equirectangular local projection (meters): +X east, +Y north."""
        vals = [float(lat), float(lon), float(origin_lat), float(origin_lon)]
        if not all(math.isfinite(v) for v in vals):
            raise BridgeError("E_COORDS", "non-finite lat/lon", path="coords")
        la, lo, ola, olo = vals
        if abs(la) > 90.0 or abs(ola) > 90.0:
            raise BridgeError("E_COORDS", "latitude out of range", path="coords")
        x = (lo - olo) * 111320.0 * math.cos(math.radians(ola))
        y = (la - ola) * 110540.0
        return [x, y]

    def build_extruded_city_mesh(self, name, buildings, meter_scale=1.0):
        """Extrude many footprints into ONE bpy mesh (caps triangulated, side quads).

        buildings: [{xy:[[x,y]...] meters, height: meters, bid: int}].
        UV layers: 'UVMap' = real meters (u along perimeter, v = height) for the
        city window / facade shader; 'lm_bid' carries the building index for hashing.
        """
        from mathutils.geometry import tessellate_polygon
        verts, faces, face_uv, face_bid = [], [], [], []
        used, skipped = 0, 0
        s = float(meter_scale)
        for b in buildings:
            ring = []
            for pt in b.get("xy") or []:
                if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                    x, y = float(pt[0]), float(pt[1])
                    if math.isfinite(x) and math.isfinite(y):
                        ring.append((x, y))
            if len(ring) > 1 and abs(ring[0][0] - ring[-1][0]) < 1e-9 and abs(ring[0][1] - ring[-1][1]) < 1e-9:
                ring.pop()
            if len(ring) < 3 or len(ring) > 512:
                skipped += 1
                continue
            h = float(b.get("height") or 0.0)
            if not math.isfinite(h) or h <= 0.0:
                skipped += 1
                continue
            n = len(ring)
            sa = 0.0
            for i in range(n):
                x1, y1 = ring[i]
                x2, y2 = ring[(i + 1) % n]
                sa += x1 * y2 - x2 * y1
            if abs(sa) < 2.0:
                skipped += 1
                continue
            if sa < 0.0:
                ring.reverse()
            base = len(verts)
            for (x, y) in ring:
                verts.append((x * s, y * s, 0.0))
            for (x, y) in ring:
                verts.append((x * s, y * s, h * s))
            tris = tessellate_polygon([[Vector((x, y, 0.0)) for (x, y) in ring]])
            bid = float(b.get("bid", used))
            for tri in tris:
                if len(tri) != 3:
                    continue
                ia, ib, ic = int(tri[0]), int(tri[1]), int(tri[2])
                ax, ay = ring[ia]
                bx, by = ring[ib]
                cx, cy = ring[ic]
                if (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) < 0.0:
                    ib, ic = ic, ib
                faces.append((base + n + ia, base + n + ib, base + n + ic))
                face_uv.append([ring[ia], ring[ib], ring[ic]])
                face_bid.append((bid, bid, bid))
                faces.append((base + ia, base + ic, base + ib))
                face_uv.append([ring[ia], ring[ic], ring[ib]])
                face_bid.append((bid, bid, bid))
            u = [0.0]
            for i in range(n):
                x1, y1 = ring[i]
                x2, y2 = ring[(i + 1) % n]
                u.append(u[-1] + math.hypot(x2 - x1, y2 - y1))
            for i in range(n):
                j = (i + 1) % n
                faces.append((base + i, base + j, base + n + j, base + n + i))
                face_uv.append([(u[i], 0.0), (u[j], 0.0), (u[j], h), (u[i], h)])
                face_bid.append((bid, bid, bid, bid))
            used += 1
        if not faces:
            raise BridgeError("E_COORDS", "no valid footprint to extrude")
        mesh = bpy.data.meshes.new(name + "_mesh")
        mesh.from_pydata(verts, [], faces)
        mesh.validate(verbose=False)
        mesh.update()
        uv_ok = len(mesh.polygons) == len(face_uv)
        if uv_ok:
            uv1 = mesh.uv_layers.new(name="UVMap")
            uv2 = mesh.uv_layers.new(name="lm_bid")
            flat1, flat2 = [], []
            for uvs, bids in zip(face_uv, face_bid):
                for (uu, vv) in uvs:
                    flat1.extend((float(uu), float(vv)))
                for bb in bids:
                    flat2.extend((float(bb), 0.0))
            try:
                uv1.data.foreach_set("uv", flat1)
                uv2.data.foreach_set("uv", flat2)
            except Exception:
                for pi, poly in enumerate(mesh.polygons):
                    ls = poly.loop_start
                    for k in range(poly.loop_total):
                        uv1.data[ls + k].uv = face_uv[pi][k]
                        uv2.data[ls + k].uv = (face_bid[pi][k], 0.0)
        return {"mesh": mesh, "buildings": used, "skipped": skipped,
                "vertices": len(mesh.vertices), "faces": len(mesh.polygons), "uv_ok": uv_ok}

    def _node_math(self, nodes, links, op, a=None, b=None, loc=(0, 0), label=None):
        n = nodes.new("ShaderNodeMath")
        n.operation = op
        n.location = loc
        if label:
            n.label = label
        for idx, val in ((0, a), (1, b)):
            if val is None:
                continue
            if isinstance(val, (int, float)):
                n.inputs[idx].default_value = float(val)
            else:
                links.new(val, n.inputs[idx])
        return n.outputs[0]

    def _node_mix(self, nodes, links, blend, a, b, fac=None, loc=(0, 0), label=None):
        n = nodes.new("ShaderNodeMixRGB")
        n.blend_type = blend
        n.location = loc
        if label:
            n.label = label
        if isinstance(a, (tuple, list)):
            n.inputs["Color1"].default_value = tuple(a) + ((1.0,) if len(a) == 3 else ())
        else:
            links.new(a, n.inputs["Color1"])
        if isinstance(b, (tuple, list)):
            n.inputs["Color2"].default_value = tuple(b) + ((1.0,) if len(b) == 3 else ())
        else:
            links.new(b, n.inputs["Color2"])
        if fac is not None:
            if isinstance(fac, (int, float)):
                n.inputs["Fac"].default_value = float(fac)
            else:
                links.new(fac, n.inputs["Fac"])
        return n.outputs["Color"]

    def build_city_window_material(self, name, p, block=None, macro_id=None):
        """Procedural UV-grid window emission (strength 1.5~4, lit ratio 25~35%)
        with optional parallel acg_Facade* PBR + emission map wiring."""
        block = block or self.block_id
        mat = self.new_material(name, block=block, macro_id=macro_id)
        nt = mat.node_tree
        nodes, links = nt.nodes, nt.links
        bsdf = nodes.get("Principled BSDF")
        if bsdf is None:
            raise BridgeError("E_BLOCK", "material node tree missing Principled BSDF")
        lit_ratio = float(p.get("lit_ratio", 0.28))
        strength = float(p.get("emission_strength", 2.5))
        win_w = max(0.2, float(p.get("window_width_m", 1.6)))
        floor_h = max(0.5, float(p.get("floor_height_m", 3.3)))
        margin_x = float(p.get("margin_x", 0.14))
        margin_y = float(p.get("margin_y", 0.22))
        seed = float(p.get("seed", 4102))
        win_rgba = hex_to_linear(p.get("window_color", "#FFD9A0"))
        frame_rgba = hex_to_linear(p.get("frame_color", "#0A1018"))
        roof_rgba = hex_to_linear(p.get("roof_color", "#0B0E13"))
        seed_uv = str(p.get("seed_uv_map", "lm_bid"))

        uv = nodes.new("ShaderNodeUVMap")
        uv.uv_map = "UVMap"
        uv.location = (-1600, 260)
        sep = nodes.new("ShaderNodeSeparateXYZ")
        sep.location = (-1400, 260)
        links.new(uv.outputs["UV"], sep.inputs["Vector"])
        u, v = sep.outputs["X"], sep.outputs["Y"]

        cu = self._node_math(nodes, links, "DIVIDE", u, win_w, (-1200, 360), "col")
        cv = self._node_math(nodes, links, "DIVIDE", v, floor_h, (-1200, 180), "row")
        fu = self._node_math(nodes, links, "FRACT", cu, None, (-1000, 420), "frac_u")
        fv = self._node_math(nodes, links, "FRACT", cv, None, (-1000, 240), "frac_v")
        m1 = self._node_math(nodes, links, "GREATER_THAN", fu, margin_x, (-820, 460), "u_in")
        m2 = self._node_math(nodes, links, "LESS_THAN", fu, 1.0 - margin_x, (-820, 340), "u_out")
        m3 = self._node_math(nodes, links, "GREATER_THAN", fv, margin_y, (-820, 220), "v_in")
        m4 = self._node_math(nodes, links, "LESS_THAN", fv, 1.0 - margin_y, (-820, 100), "v_out")
        win_mask = self._node_math(nodes, links, "MULTIPLY", self._node_math(nodes, links, "MULTIPLY", m1, m2, (-620, 420)), self._node_math(nodes, links, "MULTIPLY", m3, m4, (-620, 200)), (-440, 300), "window_mask")

        cu_floor = self._node_math(nodes, links, "FLOOR", cu, None, (-1000, 60), "cell_u")
        cv_floor = self._node_math(nodes, links, "FLOOR", cv, None, (-1000, -60), "cell_v")
        uvb = nodes.new("ShaderNodeUVMap")
        uvb.uv_map = seed_uv
        uvb.location = (-1600, -200)
        sepb = nodes.new("ShaderNodeSeparateXYZ")
        sepb.location = (-1400, -200)
        links.new(uvb.outputs["UV"], sepb.inputs["Vector"])
        bidz = self._node_math(nodes, links, "ADD", self._node_math(nodes, links, "MULTIPLY", sepb.outputs["X"], 13.0, (-1200, -200)), seed, (-1000, -200), "bid_seed")
        comb = nodes.new("ShaderNodeCombineXYZ")
        comb.location = (-800, -100)
        links.new(cu_floor, comb.inputs["X"])
        links.new(cv_floor, comb.inputs["Y"])
        links.new(bidz, comb.inputs["Z"])
        wn = nodes.new("ShaderNodeTexWhiteNoise")
        wn.noise_dimensions = "3D"
        wn.location = (-600, -100)
        links.new(comb.outputs["Vector"], wn.inputs["Vector"])
        lit = self._node_math(nodes, links, "LESS_THAN", wn.outputs["Value"], lit_ratio, (-380, -100), "lit")

        geo = nodes.new("ShaderNodeNewGeometry")
        geo.location = (-1600, -480)
        gsep = nodes.new("ShaderNodeSeparateXYZ")
        gsep.location = (-1400, -480)
        try:
            links.new(geo.outputs["True Normal"], gsep.inputs["Vector"])
        except Exception:
            links.new(geo.outputs["Normal"], gsep.inputs["Vector"])
        nz = self._node_math(nodes, links, "ABSOLUTE", gsep.outputs["Z"], None, (-1200, -480), "abs_nz")
        side = self._node_math(nodes, links, "LESS_THAN", nz, 0.5, (-1020, -480), "side_mask")
        roof_mask = self._node_math(nodes, links, "GREATER_THAN", nz, 0.5, (-1020, -600), "roof_mask")
        lit_mask = self._node_math(nodes, links, "MULTIPLY", self._node_math(nodes, links, "MULTIPLY", win_mask, lit, (-240, 200)), side, (-60, 120), "lit_window_mask")
        win_scaled = self._node_math(nodes, links, "MULTIPLY", lit_mask, strength, (120, 120), "strength")
        em_col = nodes.new("ShaderNodeCombineColor")
        em_col.location = (480, 160)
        for ch, idx in (("Red", 0), ("Green", 1), ("Blue", 2)):
            links.new(self._node_math(nodes, links, "MULTIPLY", win_scaled, win_rgba[idx], (300, 160 - idx * 60), "win_" + ch), em_col.inputs[ch])
        total_em = em_col.outputs["Color"]

        base_socket = tuple(frame_rgba[:3])
        rough_val = 0.42
        metal_val = 0.05
        facade_used = None
        maps_used = ["procedural"]
        facade_id = p.get("facade_asset_id")
        if facade_id:
            try:
                asset = self.resolve_asset(facade_id, kinds=("material",))
                self.note_asset_used(asset["asset_id"])
                facade_used = asset["asset_id"]
                fuv = nodes.new("ShaderNodeTexCoord")
                fuv.location = (-1600, -860)
                fmap = nodes.new("ShaderNodeMapping")
                fmap.location = (-1400, -860)
                sc = float(p.get("facade_uv_scale", 0.08))
                fmap.inputs["Scale"].default_value = (sc, sc, sc)
                links.new(fuv.outputs["UV"], fmap.inputs["Vector"])

                def _img_node(key, colorspace, loc, label):
                    path = self.map_path(asset, key)
                    if not path:
                        return None
                    img = self.load_image(path, colorspace, block=block, macro_id=macro_id)
                    n = nodes.new("ShaderNodeTexImage")
                    n.image = img
                    n.label = label
                    n.location = loc
                    try:
                        n.projection = "FLAT"
                    except Exception:
                        pass
                    links.new(fmap.outputs["Vector"], n.inputs["Vector"])
                    return n

                cnode = _img_node("color", "sRGB", (-1100, -760), "facade_color")
                if cnode is not None:
                    tint_rgba = hex_to_linear(p.get("facade_color_tint", "#6E7C90"))
                    fb = float(p.get("facade_brightness", 1.0))
                    base_socket = self._node_mix(nodes, links, "MULTIPLY", cnode.outputs["Color"],
                                                 (max(0.0, tint_rgba[0]) * fb, max(0.0, tint_rgba[1]) * fb,
                                                  max(0.0, tint_rgba[2]) * fb),
                                                 fac=1.0, loc=(-700, -760), label="facade_tint")
                    maps_used.append("color")
                rnode = _img_node("roughness", "Non-Color", (-1100, -1020), "facade_rough")
                if rnode is not None:
                    links.new(rnode.outputs["Color"], bsdf.inputs["Roughness"])
                    maps_used.append("roughness")
                mnode = _img_node("metalness", "Non-Color", (-1100, -1280), "facade_metal")
                if mnode is not None:
                    links.new(mnode.outputs["Color"], bsdf.inputs["Metallic"])
                    maps_used.append("metalness")
                nnode = _img_node("normal", "Non-Color", (-1100, -1540), "facade_normal")
                if nnode is not None:
                    nmap = nodes.new("ShaderNodeNormalMap")
                    nmap.location = (-750, -1480)
                    nmap.inputs["Strength"].default_value = float(p.get("facade_normal_strength", 0.6))
                    links.new(nnode.outputs["Color"], nmap.inputs["Color"])
                    links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
                    maps_used.append("normal")
                enode = _img_node("emission", "sRGB", (-1100, -1800), "facade_emission")
                if enode is not None:
                    fes = float(p.get("facade_emission_strength", 2.0))
                    em_solid = nodes.new("ShaderNodeCombineColor")
                    em_solid.location = (-800, -1800)
                    for ch in ("Red", "Green", "Blue"):
                        em_solid.inputs[ch].default_value = fes
                    fem = self._node_mix(nodes, links, "MULTIPLY", enode.outputs["Color"], em_solid.outputs["Color"], fac=1.0, loc=(480, -200), label="facade_emission_scaled")
                    total_em = self._node_mix(nodes, links, "ADD", total_em, fem, fac=1.0, loc=(660, 40), label="total_emission")
                    maps_used.append("emission")
            except Exception as e:  # noqa: BLE001
                code = getattr(e, "code", None)
                if code in ("E_ASSET", "E_LICENSE") and p.get("facade_fallback", True):
                    self.warn("%s: %s -> procedural windows only" % (code, getattr(e, "message", str(e))))
                else:
                    raise

        # roof colour mask: roofs get dark flat colour (no windows)
        base_after_roof = self._node_mix(nodes, links, "MIX", base_socket, (roof_rgba[0], roof_rgba[1], roof_rgba[2]), fac=roof_mask, loc=(660, 520), label="roof_mix")
        links.new(base_after_roof, bsdf.inputs["Base Color"])
        if not any(k in maps_used for k in ("roughness",)):
            bsdf.inputs["Roughness"].default_value = rough_val
        if not any(k in maps_used for k in ("metalness",)):
            bsdf.inputs["Metallic"].default_value = metal_val
        links.new(total_em, bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.0
        return {"mat": mat, "maps_used": maps_used, "facade_asset_id": facade_used,
                "lit_ratio": lit_ratio, "emission_strength": strength}

    # ------------------------------------------------------------ mesh helpers
    def mesh_object_from_pydata(self, name, verts, faces, collection, macro_id=None,
                                material=None, uvs=None, smooth=False):
        """Create one mesh object from python lists (tagged to this block)."""
        mesh = bpy.data.meshes.new(name + "_mesh")
        mesh.from_pydata(verts, [], faces)
        mesh.validate(verbose=False)
        mesh.update()
        if uvs is not None and len(uvs) == len(faces):
            try:
                layer = mesh.uv_layers.new(name="UVMap")
                flat = []
                for face_uv in uvs:
                    for (uu, vv) in face_uv:
                        flat.extend((float(uu), float(vv)))
                layer.data.foreach_set("uv", flat)
            except Exception as e:  # noqa: BLE001
                self.warn("uv write failed: %r" % (e,))
        if smooth:
            for poly in mesh.polygons:
                poly.use_smooth = True
        col = self.ensure_collection(collection)
        obj = bpy.data.objects.new(name, mesh)
        self.link_object(obj, col)
        if material is not None:
            mesh.materials.append(material)
        self.tag_new_object(obj, macro_id=macro_id if macro_id is not None else self.macro_id)
        self.update()
        return obj

    def append_box(self, V, F, center, size, rot_z=0.0):
        cx, cy, cz = [float(v) for v in center]
        hx, hy, hz = [float(v) * 0.5 for v in size]
        c, s = math.cos(float(rot_z)), math.sin(float(rot_z))
        base = len(V)
        for (lx, ly, lz) in ((-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
                             (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)):
            V.append((cx + lx * c - ly * s, cy + lx * s + ly * c, cz + lz))
        for q in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            F.append(tuple(base + i for i in q))
        return base

    def append_cylinder(self, V, F, base_center, radius, height, segs=10, top_radius=None, rot_z=0.0):
        """Upright cylinder / cone; base_center is the bottom centre."""
        cx, cy, cz = [float(v) for v in base_center]
        r1 = float(radius)
        r2 = float(radius if top_radius is None else top_radius)
        h = float(height)
        n = max(3, int(segs))
        base = len(V)
        for i in range(n):
            a = 2.0 * math.pi * i / n + float(rot_z)
            V.append((cx + math.cos(a) * r1, cy + math.sin(a) * r1, cz))
        if r2 <= 1e-9:
            apex = len(V)
            V.append((cx, cy, cz + h))
            for i in range(n):
                F.append((base + i, base + (i + 1) % n, apex))
        else:
            for i in range(n):
                a = 2.0 * math.pi * i / n + float(rot_z)
                V.append((cx + math.cos(a) * r2, cy + math.sin(a) * r2, cz + h))
            for i in range(n):
                j = (i + 1) % n
                F.append((base + i, base + j, base + n + j, base + n + i))
            F.append(tuple(base + n + i for i in range(n)))
        F.append(tuple(base + i for i in reversed(range(n))))
        return base

    def append_quad(self, V, F, pts):
        base = len(V)
        for p in pts:
            V.append((float(p[0]), float(p[1]), float(p[2])))
        F.append(tuple(base + i for i in range(4)))
        return base

    def build_steam_material(self, name, color="#EEF2F6", alpha=0.26, noise_scale=3.2,
                             block=None, macro_id=None):
        """Soft billboard steam card: UV noise alpha + vertical fade (UV v = 0..1)."""
        block = block or self.block_id
        mat = self.new_material(name, block=block, macro_id=macro_id)
        nt = mat.node_tree
        nodes, links = nt.nodes, nt.links
        bsdf = nodes.get("Principled BSDF")
        try:
            bsdf.inputs["Base Color"].default_value = hex_to_linear(color)
            bsdf.inputs["Roughness"].default_value = 1.0
            bsdf.inputs["Specular IOR Level"].default_value = 0.0
        except Exception:
            pass
        tc = nodes.new("ShaderNodeTexCoord")
        tc.location = (-950, 0)
        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-720, 80)
        noise.inputs["Scale"].default_value = float(noise_scale)
        noise.inputs["Detail"].default_value = 4.0
        noise.inputs["Roughness"].default_value = 0.62
        links.new(tc.outputs["UV"], noise.inputs["Vector"])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.location = (-480, 80)
        ramp.color_ramp.elements[0].position = 0.40
        ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        ramp.color_ramp.elements[1].position = 0.72
        ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
        links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        sep = nodes.new("ShaderNodeSeparateXYZ")
        sep.location = (-720, -220)
        links.new(tc.outputs["UV"], sep.inputs["Vector"])
        rise = self._node_math(nodes, links, "MINIMUM", self._node_math(nodes, links, "DIVIDE", sep.outputs["Y"], 0.16, (-500, -180)), 1.0, (-320, -180), "rise")
        inv = self._node_math(nodes, links, "SUBTRACT", 1.0, sep.outputs["Y"], (-500, -320), "inv")
        fall = self._node_math(nodes, links, "MINIMUM", self._node_math(nodes, links, "DIVIDE", inv, 0.42, (-320, -320)), 1.0, (-140, -260), "fall")
        fade = self._node_math(nodes, links, "MULTIPLY", rise, fall, (40, -220), "v_fade")
        masked = self._node_math(nodes, links, "MULTIPLY", ramp.outputs["Color"], fade, (180, -40), "masked")
        final = self._node_math(nodes, links, "MULTIPLY", masked, float(alpha), (340, -40), "alpha")
        links.new(final, bsdf.inputs["Alpha"])
        try:
            mat.surface_render_method = "BLENDED"
        except Exception:
            try:
                mat.blend_method = "BLEND"
            except Exception:
                pass
        try:
            mat.use_transparent_shadow = True
        except Exception:
            pass
        return mat

    def import_vehicle_asset(self, asset_id, name, collection, center, heading_rad,
                             target_len_units, z_ground=0.0, forward="-Y", macro_id=None):
        """Import one GLB/FBX vehicle model, normalise to target length, rotate by heading
        (radians, XY plane) and place centre at (center[0], center[1], z_ground)."""
        asset = self.resolve_asset(asset_id, kinds=("model",))
        self.note_asset_used(asset["asset_id"])
        path = asset["_abs"]
        before = set(bpy.data.objects)
        low = str(path).lower()
        if low.endswith(".glb") or low.endswith(".gltf"):
            bpy.ops.import_scene.gltf(filepath=path)
        elif low.endswith(".fbx"):
            bpy.ops.import_scene.fbx(filepath=path)
        else:
            raise BridgeError("E_ASSET", "unsupported model format: %s" % asset_id)
        new_objs = [o for o in bpy.data.objects if o not in before]
        meshes = [o for o in new_objs if o.type == "MESH"]
        if not meshes:
            raise BridgeError("E_ASSET", "model asset has no mesh: %s" % asset_id)
        col = self.ensure_collection(collection)
        root = bpy.data.objects.new(name, None)
        root.empty_display_size = 0.08
        col.objects.link(root)
        mid = macro_id if macro_id is not None else self.macro_id
        for o in new_objs:
            try:
                for c in list(o.users_collection):
                    c.objects.unlink(o)
            except Exception:
                pass
            try:
                col.objects.link(o)
            except Exception:
                pass
            if o.parent is None:
                mw = o.matrix_world.copy()
                o.parent = root
                o.matrix_parent_inverse = root.matrix_world.inverted()
                o.matrix_world = mw
            self.tag_new_object(o, macro_id=mid)
        self.tag_new_object(root, macro_id=mid)
        self.update()

        def _bb():
            bb = {"min": [1e9, 1e9, 1e9], "max": [-1e9, -1e9, -1e9]}
            for o in meshes:
                b = self.world_bbox(o)
                for i in range(3):
                    bb["min"][i] = min(bb["min"][i], b["min"][i])
                    bb["max"][i] = max(bb["max"][i], b["max"][i])
            return bb

        bb = _bb()
        sx = max(1e-6, bb["max"][0] - bb["min"][0])
        sy = max(1e-6, bb["max"][1] - bb["min"][1])
        axis = "Y" if sy >= sx else "X"
        fwd = forward if forward else ("-Y" if axis == "Y" else "-X")
        f0 = {"-Y": (0.0, -1.0), "+Y": (0.0, 1.0), "-X": (-1.0, 0.0), "+X": (1.0, 0.0)}.get(fwd, (0.0, -1.0))
        f1 = (math.cos(float(heading_rad)), math.sin(float(heading_rad)))
        theta = math.atan2(f0[0] * f1[1] - f0[1] * f1[0], f0[0] * f1[0] + f0[1] * f1[1])
        scale = float(target_len_units) / max(sx, sy)
        root.scale = (scale, scale, scale)
        root.rotation_euler = (0.0, 0.0, theta)
        root.location = (0.0, 0.0, 0.0)
        self.update()
        bb2 = _bb()
        cx = (bb2["min"][0] + bb2["max"][0]) * 0.5
        cy = (bb2["min"][1] + bb2["max"][1]) * 0.5
        root.location = (float(center[0]) - cx, float(center[1]) - cy, float(z_ground) - bb2["min"][2])
        self.update()
        return {"root": root, "objects": [o.name for o in new_objs], "asset_id": asset["asset_id"],
                "scale": round(scale, 5), "length_axis": axis, "forward": fwd,
                "yaw_deg": round(math.degrees(theta), 2), "children": len(new_objs)}

    def osm_pick_buildings(self, data, origin_lat=None, origin_lon=None, floor_height=3.3,
                           fallback_height=12.0, overrides=None, max_buildings=2000,
                           max_vertices=100000, selection="tallest", center=True, skip_roofs=True):
        """Same selection/centering rules as s1.osm_city_block; adds centroid_m / area_m2."""
        feats = data.get("features") if isinstance(data, dict) else None
        if not isinstance(feats, list) or not feats:
            raise BridgeError("E_JSON", "OSM json has no features")
        meta_origin = data.get("origin") or {}
        if origin_lat is None:
            origin_lat = meta_origin.get("lat", 37.527)
        if origin_lon is None:
            origin_lon = meta_origin.get("lon", 126.927)
        overrides = overrides or []

        def _ov(feat):
            oid = feat.get("osm_id") or ""
            nm = feat.get("name") or ""
            best = None
            for ov in overrides:
                if ov.get("osm_id") and ov["osm_id"] == oid:
                    return ov
                if ov.get("exact_name") and ov["exact_name"] == nm:
                    best = ov
                elif ov.get("name_contains") and ov["name_contains"] in nm and best is None:
                    best = ov
            return best

        cands = []
        for idx, f in enumerate(feats):
            if skip_roofs and f.get("building") == "roof":
                continue
            coords = f.get("coords") or []
            if len(coords) < 3:
                continue
            try:
                xy = [self.geo_project(c[1], c[0], origin_lat, origin_lon) for c in coords]
            except Exception:
                continue
            ov = _ov(f)
            if ov and ov.get("height") is not None:
                h = float(ov["height"])
            elif f.get("height"):
                h = float(f["height"])
            elif f.get("levels"):
                h = float(f["levels"]) * float(floor_height)
            else:
                h = float(fallback_height)
            if not (h > 0.0):
                continue
            cands.append({"idx": idx, "xy": xy, "height": h, "osm_id": f.get("osm_id") or "",
                          "name": f.get("name") or "", "override": bool(ov and ov.get("height") is not None)})
        if not cands:
            raise BridgeError("E_COORDS", "no valid building footprint")
        xs = [p[0] for c in cands for p in c["xy"]]
        ys = [p[1] for c in cands for p in c["xy"]]
        cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
        if center:
            for c in cands:
                c["xy"] = [[p[0] - cx, p[1] - cy] for p in c["xy"]]
        if selection == "tallest":
            cands.sort(key=lambda c: (-c["height"], c["osm_id"]))
        elif selection == "nearest":
            cands.sort(key=lambda c: (abs(c["xy"][0][0]) + abs(c["xy"][0][1]), c["osm_id"]))
        else:
            cands.sort(key=lambda c: c["osm_id"])
        chosen, vcount = [], 0
        for c in cands:
            n = len(c["xy"])
            if len(chosen) >= int(max_buildings):
                break
            if vcount + n * 2 > int(max_vertices):
                break
            c["bid"] = len(chosen) + 1
            chosen.append(c)
            vcount += n * 2
        for c in chosen:
            ring = c["xy"]
            a = cxx = cyy = 0.0
            for i in range(len(ring)):
                x1, y1 = ring[i]
                x2, y2 = ring[(i + 1) % len(ring)]
                cr = x1 * y2 - x2 * y1
                a += cr
                cxx += (x1 + x2) * cr
                cyy += (y1 + y2) * cr
            area = abs(a) / 2.0
            if area > 1e-6:
                c["centroid_m"] = [cxx / (3.0 * a), cyy / (3.0 * a)]
            else:
                c["centroid_m"] = [sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)]
            c["area_m2"] = area
            xs2 = [p[0] for p in ring]
            ys2 = [p[1] for p in ring]
            c["inradius_m"] = max(0.0, min(c["centroid_m"][0] - min(xs2), max(xs2) - c["centroid_m"][0],
                                            c["centroid_m"][1] - min(ys2), max(ys2) - c["centroid_m"][1]))
        return {"buildings": chosen, "cx": cx, "cy": cy, "candidates": len(cands),
                "origin": {"lat": origin_lat, "lon": origin_lon}}

    # ----------------------------------------------------------------- lights
    def aim(self, obj, target):
        self.update()
        loc = obj.matrix_world.translation if obj.parent is not None else obj.location
        d = Vector([float(v) for v in target]) - Vector(loc)
        if d.length < 1e-9:
            return
        obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

    def create_light(self, macro_id, p, block=None, collection="LM_Stage3"):
        block = block or self.block_id
        self.remove_owned(block=block, macro_id=macro_id, include_materials=False)
        ltype = str(p.get("type", "AREA")).upper()
        if ltype not in ("AREA", "SPOT", "SUN", "POINT"):
            raise BridgeError("E_PARAMS", "bad light type %r" % (ltype,), path="type")
        data = bpy.data.lights.new(macro_id, ltype)
        obj = bpy.data.objects.new(macro_id, data)
        col = self.ensure_collection(collection)
        self.link_object(obj, col)
        obj.location = Vector([float(v) for v in p.get("location", [0.0, 0.0, 2.0])])
        if p.get("look_at") is not None:
            self.aim(obj, p["look_at"])
        data.energy = float(p.get("energy_w", 100.0))
        ct = p.get("color_temp_k")
        if ct is not None:
            try:
                data.use_temperature = True
                data.temperature = float(min(12000.0, max(1000.0, float(ct))))
                data.color = (1.0, 1.0, 1.0)
            except Exception as e:  # noqa: BLE001
                self.warn("temperature failed: %r" % (e,))
        elif p.get("color"):
            data.color = hex_to_linear(p["color"])[:3]
        try:
            data.use_shadow = bool(p.get("use_shadow", True))
        except Exception:
            pass
        if ltype == "AREA":
            data.size = float(p.get("size", 1.0))
            try:
                if p.get("shape") in ("SQUARE", "RECTANGLE", "DISK", "ELLIPSE"):
                    data.shape = p["shape"]
            except Exception:
                pass
        elif ltype == "SPOT":
            data.spot_size = math.radians(float(p.get("spot_size_deg", 45.0)))
            data.spot_blend = float(p.get("spot_blend", 0.4))
            data.shadow_soft_size = float(p.get("size", 0.25))
        elif ltype == "POINT":
            data.shadow_soft_size = float(p.get("size", 0.25))
        elif ltype == "SUN":
            data.angle = math.radians(float(p.get("angle_deg", 1.0)))
        self.tag_new_object(obj, macro_id=macro_id, block=block)
        self.update()
        return obj

    # ------------------------------------------------------------- animation
    def configure_dof(self, cam_obj, focus_target_name=None, focus_distance_m=None,
                      fstop=2.8, bokeh_max_size=64.0, aperture_blades=6):
        scene = bpy.context.scene
        dof = cam_obj.data.dof
        dof.use_dof = True
        dof.aperture_fstop = float(fstop)
        try:
            dof.aperture_blades = int(aperture_blades)
        except Exception:
            pass
        focus_name = None
        if focus_target_name:
            ft = self.resolve_objects(focus_target_name)[0]
            dof.focus_object = ft
            focus_name = ft.name
        elif focus_distance_m is not None:
            dof.focus_object = None
            dof.focus_distance = float(focus_distance_m)
        try:
            scene.eevee.bokeh_max_size = float(bokeh_max_size)
        except Exception as e:  # noqa: BLE001
            self.warn("bokeh_max_size: %r" % (e,))
        self.update()
        return {"camera": cam_obj.name, "use_dof": bool(dof.use_dof),
                "fstop": float(dof.aperture_fstop), "focus_object": focus_name,
                "focus_distance": float(dof.focus_distance), "bokeh_max_size": float(bokeh_max_size)}

    def iter_fcurves(self, idb):
        ad = getattr(idb, "animation_data", None)
        act = getattr(ad, "action", None) if ad else None
        if act is None:
            return []
        out = []
        try:
            if hasattr(act, "layers"):
                slot = getattr(ad, "action_slot", None)
                for layer in act.layers:
                    for strip in layer.strips:
                        cb = None
                        try:
                            if slot is not None:
                                cb = strip.channelbag(slot)
                        except Exception:
                            cb = None
                        if cb is None:
                            try:
                                cbs = list(strip.channelbags)
                                cb = cbs[0] if cbs else None
                            except Exception:
                                cb = None
                        if cb is not None:
                            out.extend(list(cb.fcurves))
            elif hasattr(act, "fcurves"):
                out.extend(list(act.fcurves))
        except Exception as e:  # noqa: BLE001
            log("iter_fcurves failed: %r" % (e,))
        return out

    def find_fcurves(self, idb, data_path, index=None):
        res = []
        for fc in self.iter_fcurves(idb):
            if fc.data_path == data_path and (index is None or fc.array_index == index):
                res.append(fc)
        return res

    def remove_fcurves(self, idb, data_path, index=None):
        removed = 0
        for fc in list(self.find_fcurves(idb, data_path, index)):
            try:
                ad = idb.animation_data
                act = ad.action
                slot = getattr(ad, "action_slot", None)
                done = False
                if hasattr(act, "layers"):
                    for layer in act.layers:
                        for strip in layer.strips:
                            try:
                                cb = strip.channelbag(slot) if slot is not None else None
                                if cb is None:
                                    cb = strip.channelbags[0] if len(strip.channelbags) else None
                                if cb is not None and fc in list(cb.fcurves):
                                    cb.fcurves.remove(fc)
                                    done = True
                                    break
                            except Exception:
                                pass
                        if done:
                            break
                elif hasattr(act, "fcurves"):
                    act.fcurves.remove(fc)
                    done = True
                if done:
                    removed += 1
            except Exception as e:  # noqa: BLE001
                log("remove_fcurves failed: %r" % (e,))
        return removed

    # ---------------------------------------------------------------- snapshot
    def snapshot(self, label=None, note=None):
        return self.bridge.create_snapshot(api=self, label=label, note=note)

    # ------------------------------------------------------------------ other
    def catalog_assets_used(self):
        return list(self.bridge.session.get("assets_used") or [])

    def note_asset_used(self, asset_id):
        self.bridge.note_asset_used(asset_id)
