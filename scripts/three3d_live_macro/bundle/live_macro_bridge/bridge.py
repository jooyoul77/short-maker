"""Bridge core: file queue state machine, validation, execution, snapshots,
heartbeat. Called by the GUI timer (every 0.15 s) and directly by the
headless smoke harness (no timer loop in --background).
"""
from __future__ import annotations

import json
import os
import re
import time
import traceback
from pathlib import Path

import bpy

from .api import Api
from .config import Config
from .registry import BlockRegistry
from .util import (BRIDGE_VERSION, CMD_ID_RE, MACRO_ID_RE, PROTOCOL_VERSION,
                   BridgeError, append_jsonl, atomic_write_json, jsonable,
                   log, log_exception, now_iso, os_replace_retry, pid_alive,
                   read_json, stamp_compact, tail_text)
from . import schema as schema_mod

MODULE_DIR = Path(__file__).resolve().parent


def _sha256_file(path, limit=None):
    import hashlib
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while True:
                b = f.read(1 << 20)
                if not b:
                    break
                h.update(b)
    except Exception:
        return None
    return h.hexdigest()


class Bridge:
    def __init__(self, cfg=None, headless=False, registry=None):
        self.cfg = cfg or Config()
        self.cfg.ensure_runtime_dirs()
        self.headless = bool(headless or bpy.app.background)
        self.registry = registry or BlockRegistry(self.cfg)
        if registry is None:
            self.registry.load()
        self.session = None
        self.viewport_mode = "SOLID"
        self.pid = os.getpid()
        self._last_status_write = 0.0
        self._catalog = None
        self._catalog_mtime = None
        self._last_snapshot = None
        self._log_path = self.cfg.audit / "bridge.log"

    # ------------------------------------------------------------- catalog
    def load_catalog(self):
        try:
            st = self.cfg.catalog_path.stat()
        except Exception:
            return None
        try:
            if self._catalog is None or self._catalog_mtime != st.st_mtime:
                self._catalog = read_json(self.cfg.catalog_path, None)
                self._catalog_mtime = st.st_mtime
        except Exception:
            return None
        return self._catalog

    # ------------------------------------------------------------- sessions
    def init_session(self, new=True, session_id=None, recipe_id=None):
        prev = read_json(self.cfg.session_path, None)
        history = []
        if isinstance(prev, dict):
            history = list(prev.get("previous_sessions") or [])
            if prev.get("session_id") and new:
                history.append({
                    "session_id": prev.get("session_id"),
                    "started_at": prev.get("started_at"),
                    "snapshots": len(prev.get("snapshots") or []),
                    "recipe_id": prev.get("recipe_id"),
                })
                history = history[-10:]
        if session_id is None:
            session_id = "s_" + stamp_compact()
        if not new and isinstance(prev, dict) and prev.get("session_id") == session_id:
            self.session = prev
        else:
            cat_sha = _sha256_file(self.cfg.catalog_path) if self.cfg.catalog_path.exists() else None
            self.session = {
                "schema": "lm_session_v1",
                "session_id": session_id,
                "recipe_id": recipe_id,
                "started_at": now_iso(),
                "bridge_version": BRIDGE_VERSION,
                "protocol_version": PROTOCOL_VERSION,
                "blend_filepath": bpy.data.filepath,
                "last_seq": 0,
                "scene_revision": 0,
                "snapshots": [],
                "assets_used": [],
                "catalog_sha": cat_sha,
                "viewport_mode": "SOLID",
                "previous_sessions": history,
            }
        atomic_write_json(self.cfg.session_path, self.session)
        self.viewport_mode = "SOLID"
        return self.session

    def resume_session_from_snapshot(self, snapshot_path):
        """Undo/resume relaunch: keep the same session id and rewind to the
        snapshot entry (seq / revision / snapshot index)."""
        prev = read_json(self.cfg.session_path, None)
        if not isinstance(prev, dict):
            return False
        try:
            target = str(Path(snapshot_path).resolve())
        except Exception:
            target = str(snapshot_path)
        snaps = prev.get("snapshots") or []
        idx = None
        for i, s in enumerate(snaps):
            try:
                sp = str(Path(s.get("path", "")).resolve())
            except Exception:
                sp = s.get("path", "")
            if sp == target:
                idx = i
                break
        if idx is None:
            return False
        entry = snaps[idx]
        prev["snapshots"] = snaps[:idx + 1]
        prev["last_seq"] = int(entry.get("seq") or 0)
        prev["scene_revision"] = int(entry.get("scene_revision") or 0)
        prev["resumed_from"] = str(snapshot_path)
        prev["resumed_at"] = now_iso()
        prev["last_snapshot"] = str(snapshot_path)
        self.session = prev
        atomic_write_json(self.cfg.session_path, self.session)
        self._last_snapshot = str(snapshot_path)
        self.viewport_mode = prev.get("viewport_mode") or "SOLID"
        return True

    def recover_interrupted(self):
        n = 0
        for p in sorted(self.cfg.processing.glob("*.json")) + sorted(self.cfg.processing.glob("*.json.tmp")):
            cmd = read_json(p, None) or {}
            rid = cmd.get("id") if isinstance(cmd, dict) else None
            if not rid:
                stem = p.name[:-5] if p.name.endswith(".json") else p.stem
                rid = stem.split("_", 1)[-1] if "_" in stem else stem
            result = self._make_result(
                rid=rid, seq=cmd.get("seq") if isinstance(cmd, dict) else None,
                block=cmd.get("block") if isinstance(cmd, dict) else None,
                macro_id=cmd.get("macro_id") if isinstance(cmd, dict) else "",
                stage=cmd.get("stage") if isinstance(cmd, dict) else None,
                status="failed",
                error=BridgeError("E_INTERRUPTED", "bridge restarted while command was processing"),
                started=time.time(), started_iso=now_iso(),
            )
            try:
                atomic_write_json(self.cfg.outbox / (str(rid) + ".result.json"), result)
            except Exception:
                pass
            try:
                os_replace_retry(p, self.cfg.failed / p.name.replace(".json.tmp", ".json"))
            except Exception:
                pass
            n += 1
        return n

    def note_asset_used(self, asset_id):
        if self.session is None or not asset_id:
            return
        used = self.session.setdefault("assets_used", [])
        if asset_id not in used:
            used.append(asset_id)

    # ----------------------------------------------------------- heartbeat
    def build_status(self):
        scene = getattr(bpy.context, "scene", None)
        s = self.session or {}
        try:
            queue_depth = sum(1 for p in os.scandir(self.cfg.inbox) if p.name.endswith(".json") and not p.name.startswith("."))
        except Exception:
            queue_depth = 0
        return {
            "protocol_version": PROTOCOL_VERSION,
            "bridge_version": BRIDGE_VERSION,
            "blender_version": bpy.app.version_string.split()[0] if bpy.app.version_string else "",
            "pid": self.pid,
            "session_id": s.get("session_id"),
            "recipe_id": s.get("recipe_id"),
            "blend_filepath": bpy.data.filepath or "",
            "scene_name": getattr(scene, "name", None),
            "scene_revision": int(s.get("scene_revision") or 0),
            "last_seq": int(s.get("last_seq") or 0),
            "last_status": s.get("last_status"),
            "last_snapshot": s.get("last_snapshot") or self._last_snapshot,
            "objects_count": len(scene.objects) if scene else 0,
            "materials_count": len(bpy.data.materials),
            "viewport_mode": self.viewport_mode,
            "queue_depth": queue_depth,
            "render_engine": getattr(scene.render, "engine", None) if scene else None,
            "registry_blocks": len(self.registry.blocks),
            "registry_errors": len(self.registry.errors),
            "headless": self.headless,
            "updated_at": now_iso(),
        }

    def write_status(self, force=True):
        now = time.time()
        if not force and (now - self._last_status_write) < 0.5:
            return
        self._last_status_write = now
        try:
            atomic_write_json(self.cfg.status_path, self.build_status())
        except Exception as e:  # noqa: BLE001
            log("status write failed: %r" % (e,))

    def update_status_text(self):
        if self.headless or self.session is None:
            return
        try:
            stage = (self.session.get("last_stage") or "-")
            text = "LIVE MACRO %s | seq %s | stage %s" % (
                self.session.get("session_id"), self.session.get("last_seq"), stage)
            bpy.context.workspace.status_text_set(text)
        except Exception:
            pass

    def redraw_all_view3d(self):
        if self.headless:
            return
        try:
            wm = bpy.context.window_manager
            for win in wm.windows:
                screen = getattr(win, "screen", None)
                if screen is None:
                    continue
                for area in screen.areas:
                    if area.type == "VIEW_3D":
                        area.tag_redraw()
        except Exception:
            pass

    def _audit(self, entry):
        entry = dict(entry)
        entry.setdefault("ts", now_iso())
        try:
            append_jsonl(self.cfg.audit / "commands.jsonl", entry)
        except Exception:
            pass

    # ----------------------------------------------------------- snapshots
    def create_snapshot(self, api=None, label=None, note=None):
        if self.session is None:
            raise BridgeError("E_SESSION", "no active session")
        sid = self.session["session_id"]
        seq = api.seq if api is not None else int(self.session.get("last_seq") or 0)
        stage = api.stage if api is not None else int(self.session.get("last_stage") or 0)
        label = label or ("S%d" % stage if stage else "SNAP")
        out_dir = self.cfg.snapshots / sid
        out_dir.mkdir(parents=True, exist_ok=True)
        final = out_dir / ("%04d_%s_SUCCESS.blend" % (seq, label))
        tmp = out_dir / ("%04d_%s_SUCCESS.tmp.blend" % (seq, label))
        ok = False
        method = None
        err1 = None
        try:
            win = None
            try:
                wm = bpy.context.window_manager
                if wm is not None and len(wm.windows):
                    win = wm.windows[0]
            except Exception:
                win = None
            kwargs = dict(filepath=str(tmp), copy=True, check_existing=False, compress=True, relative_remap=False)
            if win is not None:
                with bpy.context.temp_override(window=win, screen=win.screen):
                    bpy.ops.wm.save_as_mainfile(**kwargs)
            else:
                bpy.ops.wm.save_as_mainfile(**kwargs)
            if tmp.exists() and tmp.stat().st_size > 0:
                ok = True
                method = "save_as_mainfile"
        except Exception as e:  # noqa: BLE001
            err1 = e
        if not ok:
            try:
                ids = set()
                for name in ("scenes", "objects", "collections", "meshes", "materials", "worlds",
                             "cameras", "lights", "actions", "images", "curves", "node_groups", "texts"):
                    coll = getattr(bpy.data, name, None)
                    if coll is not None:
                        ids.update(i for i in coll if i is not None)
                bpy.data.libraries.write(str(tmp), ids, path_remap="NONE", fake_user=False, compress=True)
                if tmp.exists() and tmp.stat().st_size > 0:
                    ok = True
                    method = "libraries.write"
            except Exception as e2:  # noqa: BLE001
                raise BridgeError("E_SNAPSHOT", "snapshot save failed: %r / %r" % (err1, e2))
        if not ok:
            raise BridgeError("E_SNAPSHOT", "snapshot file not written: %s" % final)
        os_replace_retry(tmp, final)
        size = final.stat().st_size
        entry = {
            "seq": seq,
            "stage": stage,
            "label": label,
            "note": note,
            "path": str(final),
            "size_bytes": size,
            "method": method,
            "scene_revision": int(self.session.get("scene_revision") or 0),
            "recipe_id": self.session.get("recipe_id"),
            "assets_used": list(self.session.get("assets_used") or []),
            "bridge_version": BRIDGE_VERSION,
            "catalog_sha": self.session.get("catalog_sha"),
            "created_at": now_iso(),
        }
        self.session.setdefault("snapshots", []).append(entry)
        self.session["last_snapshot"] = str(final)
        self.session["last_stage"] = stage
        self._last_snapshot = str(final)
        atomic_write_json(self.cfg.session_path, self.session)
        scene = getattr(bpy.context, "scene", None)
        return {
            "snapshot": str(final),
            "label": label,
            "stage": stage,
            "size_bytes": size,
            "method": method,
            "scene_revision": int(self.session.get("scene_revision") or 0),
            "objects_count": len(scene.objects) if scene else 0,
        }

    # --------------------------------------------------------------- queue
    def _inbox_files(self):
        try:
            names = [e.name for e in os.scandir(self.cfg.inbox)
                     if e.is_file() and e.name.endswith(".json") and not e.name.startswith(".")]
        except Exception:
            return []
        return sorted(names)

    def next_inbox_file(self):
        for name in self._inbox_files():
            src = self.cfg.inbox / name
            dst = self.cfg.processing / name
            try:
                os_replace_retry(src, dst)
                return dst, name
            except Exception:
                continue
        return None

    def enqueue(self, cmd, seq=None):
        """Write a command JSON atomically into inbox/ (host-side helpers use
        the same naming convention)."""
        self.cfg.inbox.mkdir(parents=True, exist_ok=True)
        rid = cmd.get("id")
        s = int(seq if seq is not None else cmd.get("seq") or 0)
        name = "%06d_%s.json" % (s, rid)
        tmp = self.cfg.inbox / ("." + name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(jsonable(cmd), f, ensure_ascii=False, indent=2)
        os_replace_retry(tmp, self.cfg.inbox / name)
        return name

    # ------------------------------------------------------------ result
    def _scene_counts(self):
        scene = getattr(bpy.context, "scene", None)
        return (len(scene.objects) if scene else 0), len(bpy.data.materials)

    def _make_result(self, rid, seq, block, macro_id, stage, status, result=None, error=None,
                     started=None, started_iso=None, warnings=None, snapshot=None, duration_ms=None):
        objs, mats = self._scene_counts()
        dur = duration_ms
        if dur is None and started is not None:
            dur = int(max(0.0, time.time() - started) * 1000)
        rev = int((self.session or {}).get("scene_revision") or 0)
        return {
            "protocol_version": PROTOCOL_VERSION,
            "id": rid,
            "seq": seq,
            "status": status,
            "block": block,
            "macro_id": macro_id or "",
            "stage": stage,
            "started_at": started_iso or now_iso(),
            "finished_at": now_iso(),
            "duration_ms": int(dur or 0),
            "result": jsonable(result),
            "error": error.to_dict() if isinstance(error, BridgeError) else error,
            "scene_revision": rev,
            "objects_count": objs,
            "materials_count": mats,
            "snapshot": snapshot,
            "warnings": list(warnings or []),
        }

    def _write_result(self, rid, result):
        atomic_write_json(self.cfg.outbox / (str(rid) + ".result.json"), result)

    def _finish_file(self, proc_path, result):
        target_dir = self.cfg.done if result.get("status") == "succeeded" else self.cfg.failed
        name = Path(proc_path).name
        try:
            os_replace_retry(proc_path, target_dir / name)
        except Exception as e:  # noqa: BLE001
            log("finish_file move failed: %r" % (e,))
        self._audit({
            "type": "command",
            "id": result.get("id"),
            "seq": result.get("seq"),
            "block": result.get("block"),
            "macro_id": result.get("macro_id"),
            "stage": result.get("stage"),
            "status": result.get("status"),
            "duration_ms": result.get("duration_ms"),
            "error_code": (result.get("error") or {}).get("code") if isinstance(result.get("error"), dict) else None,
            "scene_revision": result.get("scene_revision"),
            "objects_count": result.get("objects_count"),
            "snapshot": result.get("snapshot"),
        })
        if self.session is not None:
            self.session["last_status"] = result.get("status")
            atomic_write_json(self.cfg.session_path, self.session)
        self.write_status(force=True)
        self.update_status_text()
        self.redraw_all_view3d()

    # ------------------------------------------------------------ process
    def process_next(self):
        """Take the first inbox command and handle it. Returns the result dict
        or None if the inbox is empty. Never raises for command-level errors."""
        got = self.next_inbox_file()
        if got is None:
            return None
        proc_path, fname = got
        stem = Path(fname).stem
        name_id = stem.split("_", 1)[-1] if re.match(r"^\d+_", stem) else stem
        try:
            with open(proc_path, "r", encoding="utf-8") as f:
                cmd = json.load(f)
        except Exception as e:  # noqa: BLE001
            result = self._make_result(rid=name_id, seq=None, block=None, macro_id=None, stage=None,
                                       status="failed", error=BridgeError("E_BAD_JSON", "invalid JSON: %r" % e),
                                       started=time.time())
            self._write_result(name_id, result)
            self._finish_file(proc_path, result)
            return result
        if not isinstance(cmd, dict):
            result = self._make_result(rid=name_id, seq=None, block=None, macro_id=None, stage=None,
                                       status="failed", error=BridgeError("E_BAD_CMD", "command must be a JSON object"),
                                       started=time.time())
            self._write_result(name_id, result)
            self._finish_file(proc_path, result)
            return result

        rid = cmd.get("id") if isinstance(cmd.get("id"), str) and cmd.get("id") else name_id
        seq = cmd.get("seq") if isinstance(cmd.get("seq"), int) and not isinstance(cmd.get("seq"), bool) else None
        block = cmd.get("block") if isinstance(cmd.get("block"), str) else None
        macro_id = cmd.get("macro_id") if isinstance(cmd.get("macro_id"), str) else ""
        stage = cmd.get("stage") if isinstance(cmd.get("stage"), int) and not isinstance(cmd.get("stage"), bool) else None

        # idempotent replay: same id already has a stored final result
        try:
            stored = read_json(self.cfg.outbox / (rid + ".result.json"), None)
        except Exception:
            stored = None
        if isinstance(stored, dict) and stored.get("id") == rid and stored.get("status") in ("succeeded", "failed"):
            self._audit({"type": "replay", "id": rid, "seq": seq, "block": block, "stored_status": stored.get("status")})
            try:
                os_replace_retry(proc_path, (self.cfg.done if stored.get("status") == "succeeded" else self.cfg.failed) / Path(proc_path).name)
            except Exception:
                pass
            return stored

        started = time.time()
        started_iso = now_iso()
        api = None
        mode_meta = None
        error = None
        result_data = None
        timeout_sec = 30.0
        accepted = False
        try:
            error = self._validate(cmd, rid, seq, block, macro_id, stage)
            if error is not None:
                raise error
            # from here on the command is accepted (last_seq advances)
            meta = self.registry.get(block)
            mode_meta = meta
            filled = schema_mod.fill_defaults(meta["params_schema"], cmd.get("params") or {})
            t = cmd.get("timeout_sec", meta.get("timeout_sec", 30))
            timeout_sec = float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) else 30.0
            accepted = True
            self.session["last_seq"] = int(seq)
            self.session["last_stage"] = int(stage)
            api = Api(self, {
                "session_id": self.session["session_id"],
                "macro_id": macro_id,
                "block": block,
                "seq": seq,
                "stage": stage,
            }, filled)
            # mark running (observability)
            try:
                self._write_result(rid, self._make_result(
                    rid=rid, seq=seq, block=block, macro_id=macro_id, stage=stage,
                    status="running", started=started, started_iso=started_iso))
            except Exception:
                pass
            fn = meta["apply"]
            ctx = api.ctx_dict()
            out = fn(api, filled, ctx)
            result_data = out if isinstance(out, dict) else ({} if out is None else {"value": jsonable(out)})
            dur = time.time() - started
            if dur > timeout_sec:
                error = BridgeError("E_TIMEOUT", "block took %.2fs > timeout_sec %.1f" % (dur, timeout_sec),
                                    extra={"duration_ms": int(dur * 1000)})
            else:
                if meta.get("mutates", True):
                    self.session["scene_revision"] = int(self.session.get("scene_revision") or 0) + 1
        except BridgeError as e:
            error = e
        except BaseException as e:  # noqa: BLE001
            error = BridgeError("E_BLOCK", "%s: %s" % (type(e).__name__, e),
                                extra={"traceback": tail_text(traceback.format_exc(), 3000)})

        warnings = list(getattr(api, "warnings", []) if api is not None else [])
        snapshot = None
        if result_data and isinstance(result_data, dict):
            snapshot = result_data.get("snapshot")
        if error is None:
            status = "succeeded"
        else:
            status = "failed"
            if isinstance(error, BridgeError) and error.extra.get("traceback"):
                pass
        result = self._make_result(
            rid=rid, seq=seq, block=block, macro_id=macro_id, stage=stage,
            status=status, result=result_data, error=error, started=started,
            started_iso=started_iso, warnings=warnings, snapshot=snapshot,
        )
        try:
            self._write_result(rid, result)
        except Exception as e:  # noqa: BLE001
            log("result write failed: %r" % (e,))
        self._finish_file(proc_path, result)
        return result

    def _validate(self, cmd, rid, seq, block, macro_id, stage):
        """Returns BridgeError or None."""
        if not isinstance(rid, str) or not re.match(CMD_ID_RE, rid):
            return BridgeError("E_BAD_CMD", "invalid or missing id")
        pv = cmd.get("protocol_version")
        if pv != PROTOCOL_VERSION:
            return BridgeError("E_PROTOCOL", "protocol_version must be 1 (got %r)" % (pv,))
        if self.session is None:
            return BridgeError("E_SESSION", "no active session")
        sid = cmd.get("session_id")
        if sid != self.session.get("session_id"):
            return BridgeError("E_SESSION", "session_id mismatch (current %s)" % self.session.get("session_id"))
        if seq is None:
            return BridgeError("E_SEQ", "seq must be an integer")
        last_seq = int(self.session.get("last_seq") or 0)
        if seq <= last_seq:
            return BridgeError("E_SEQ", "seq %s <= last_seq %s" % (seq, last_seq))
        exp = cmd.get("expected_scene_revision")
        if exp is not None:
            if not isinstance(exp, int) or isinstance(exp, bool):
                return BridgeError("E_REVISION", "expected_scene_revision must be an integer")
            if exp != int(self.session.get("scene_revision") or 0):
                return BridgeError("E_REVISION", "expected_scene_revision %s != current %s" % (exp, self.session.get("scene_revision")))
        if not isinstance(block, str) or not block:
            return BridgeError("E_NO_BLOCK", "missing block id")
        meta = self.registry.get(block)
        if meta is None:
            return BridgeError("E_NO_BLOCK", "block not registered: %s" % block)
        if stage is None or not (1 <= stage <= 4):
            return BridgeError("E_STAGE", "stage must be 1..4")
        bstage = meta.get("stage")
        if bstage in (1, 2, 3, 4) and stage != bstage:
            return BridgeError("E_STAGE", "block %s belongs to stage %s, got stage %s" % (block, bstage, stage))
        if macro_id:
            if len(macro_id) > 40 or not re.match(MACRO_ID_RE, macro_id):
                return BridgeError("E_MACRO_ID", "macro_id must match %s" % MACRO_ID_RE)
        elif meta.get("requires_macro_id"):
            return BridgeError("E_MACRO_ID", "block %s requires a top-level macro_id" % block)
        params = cmd.get("params", {})
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return BridgeError("E_PARAMS", "params must be an object")
        filled = schema_mod.fill_defaults(meta["params_schema"], params)
        errs = schema_mod.validate(meta["params_schema"], filled)
        if errs:
            first = errs[0]
            return BridgeError("E_PARAMS", "%s: %s" % (first.get("path"), first.get("message")),
                               path=first.get("path"), extra={"errors": errs[:10]})
        t = cmd.get("timeout_sec", meta.get("timeout_sec", 30))
        if not isinstance(t, (int, float)) or isinstance(t, bool) or t <= 0 or t > 120:
            return BridgeError("E_PARAMS", "timeout_sec must be in (0, 120]", path="timeout_sec")
        return None

    # -------------------------------------------------------------- tick
    def tick(self):
        """One GUI timer tick: heartbeat + process at most one command."""
        try:
            if self.session is None:
                return
            self.write_status(force=False)
            res = self.process_next()
            if res is None:
                self.write_status(force=False)
        except BaseException as e:  # noqa: BLE001
            log_exception(e, "tick")


# ---------------------------------------------------------------------------
# Module-level bridge lifecycle (used by the extension and bootstrap)
# ---------------------------------------------------------------------------
_BRIDGE = None
_LOCK_HELD = False
_SUPPRESSED = False


def get_bridge():
    return _BRIDGE


def _acquire_lock(cfg):
    info = read_json(cfg.owner_lock, None)
    my_pid = os.getpid()
    if isinstance(info, dict) and info.get("pid") and int(info["pid"]) != my_pid and pid_alive(info["pid"]):
        return False, info
    atomic_write_json(cfg.owner_lock, {"pid": my_pid, "started_at": now_iso(), "bridge_version": BRIDGE_VERSION})
    return True, None


def _release_lock(cfg):
    global _LOCK_HELD
    info = read_json(cfg.owner_lock, None)
    if isinstance(info, dict) and info.get("pid") == os.getpid():
        try:
            cfg.owner_lock.unlink()
        except Exception:
            pass
    _LOCK_HELD = False


def start_live(cfg=None, source="manual", headless=False, force_new_session=False, session_id=None, recipe_id=None):
    """Initialize the singleton bridge for the currently loaded .blend file."""
    global _BRIDGE, _LOCK_HELD, _SUPPRESSED
    if _BRIDGE is not None:
        return _BRIDGE
    if _SUPPRESSED:
        return None
    cfg = cfg or Config()
    cfg.ensure_runtime_dirs()
    if not headless:
        ok, other = _acquire_lock(cfg)
        if not ok:
            _SUPPRESSED = True
            log("another live instance is running (pid %s); bridge suppressed in this window" % other.get("pid"))
            return None
        _LOCK_HELD = True
    bridge = Bridge(cfg, headless=headless)
    resumed = False
    fp = bpy.data.filepath or ""
    if not force_new_session and fp:
        try:
            snaps_dir = str(cfg.snapshots.resolve())
            if str(Path(fp).resolve()).startswith(snaps_dir):
                resumed = bridge.resume_session_from_snapshot(fp)
        except Exception:
            resumed = False
    if not resumed:
        rec = read_json(cfg.runtime_config, None) or {}
        bridge.init_session(new=True, session_id=session_id, recipe_id=recipe_id or rec.get("recipe_id"))
    bridge.recover_interrupted()
    _BRIDGE = bridge
    bridge.write_status(force=True)
    log("bridge started source=%s session=%s blocks=%d errors=%d resumed=%s" % (
        source, bridge.session.get("session_id"), len(bridge.registry.blocks), len(bridge.registry.errors), resumed))
    return bridge


def stop_live():
    global _BRIDGE
    if _BRIDGE is not None:
        try:
            _release_lock(_BRIDGE.cfg)
        except Exception:
            pass
        _BRIDGE = None


def reset_for_new_file():
    """load_post handler body: a new .blend was opened -> rebind session."""
    global _BRIDGE, _SUPPRESSED
    if _BRIDGE is None:
        return
    if _SUPPRESSED:
        return
    try:
        cfg = _BRIDGE.cfg
        new_bridge = Bridge(cfg, headless=_BRIDGE.headless)
        resumed = False
        fp = bpy.data.filepath or ""
        if fp:
            try:
                snaps_dir = str(cfg.snapshots.resolve())
                if str(Path(fp).resolve()).startswith(snaps_dir):
                    resumed = new_bridge.resume_session_from_snapshot(fp)
            except Exception:
                resumed = False
        if not resumed:
            new_bridge.init_session(new=True)
        new_bridge.recover_interrupted()
        _BRIDGE = new_bridge
        new_bridge.write_status(force=True)
        log("load_post: new session=%s resumed=%s" % (new_bridge.session.get("session_id"), resumed))
    except BaseException as e:  # noqa: BLE001
        log_exception(e, "load_post")
