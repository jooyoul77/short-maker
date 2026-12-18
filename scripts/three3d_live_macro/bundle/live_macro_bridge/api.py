"""Safe API shim injected into macro blocks as `api`.

Ownership model: every datablock created by a block is tagged with
lm_session / lm_block / lm_macro_id / lm_stage custom properties. Re-running
the same (session, block, macro_id) removes only those owned datablocks and
recreates them (upsert). Nothing outside the current session's ownership is
deleted.
"""
from __future__ import annotations

import fnmatch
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
