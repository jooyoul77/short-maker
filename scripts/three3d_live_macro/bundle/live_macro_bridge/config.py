"""Path configuration for the live macro bridge.

Canonical studio layout (D:\\tools\\3d-studio):

    live_macro_bridge/            <- this package + runtime (inbox/outbox/snapshots/...)
        macros/blocks/*.py
        macros/recipes/*.json
        inbox/ processing/ done/ failed/ outbox/ snapshots/ previews/ renders/ audit/
        session.json status.json owner.lock
    live/blender_profile/         <- dedicated BLENDER_USER_RESOURCES
    live/base/live_base_stage0.blend
    assets/catalog.json
    start_live_blender.cmd  run_pilot_scale.py  live_macro.py  render_background.py

When the extension is installed into the dedicated profile
(live/blender_profile/extensions/user_default/live_macro_bridge) the package
file no longer sits in the studio tree, so the launch environment sets
LIVE_MACRO_ROOT / LIVE_MACRO_STUDIO (start_live_blender.cmd) and this module
also walks upward from its own file to find the studio root.
"""
from __future__ import annotations

import os
from pathlib import Path


def _env_path(*names):
    for n in names:
        v = os.environ.get(n)
        if v:
            return Path(v).expanduser().resolve()
    return None


def _candidate_studio_dirs(start: Path):
    seen = set()
    for base in [start] + list(start.parents)[:10]:
        for cand in (base, base.parent, base / "live_macro_bridge" / ".."):
            try:
                c = cand.resolve()
            except Exception:
                continue
            if str(c) in seen:
                continue
            seen.add(str(c))
            yield c


def _looks_like_studio(p: Path) -> bool:
    bridge = p / "live_macro_bridge"
    return (bridge / "macros").is_dir() or (p / "assets").is_dir() and (p / "live").is_dir()


def find_studio(start: Path | None = None) -> Path:
    env = _env_path("LIVE_MACRO_STUDIO", "THREE3D_STUDIO_DIR")
    if env is not None:
        return env
    here = (start or Path(__file__)).resolve()
    if here.is_file():
        here = here.parent
    # source tree: <studio>/live_macro_bridge/config.py
    if (here / "macros").is_dir():
        return here.parent
    for cand in _candidate_studio_dirs(here):
        if _looks_like_studio(cand):
            return cand
    default = Path("D:/tools/3d-studio")
    return default


def find_root(studio: Path) -> Path:
    env = _env_path("LIVE_MACRO_ROOT")
    if env is not None:
        return env
    return studio / "live_macro_bridge"


class Config:
    def __init__(self, studio=None, runtime_root=None, root=None):
        self.studio = Path(studio).resolve() if studio else find_studio()
        self.root = Path(root).resolve() if root else find_root(self.studio)
        self.runtime_root = Path(runtime_root).resolve() if runtime_root else self.root

        self.assets_dir = self.studio / "assets"
        self.catalog_path = self.assets_dir / "catalog.json"
        self.live_dir = self.studio / "live"
        self.profile_dir = self.live_dir / "blender_profile"
        self.base_blend = self.live_dir / "base" / "live_base_stage0.blend"

        self.blocks_dir = self.root / "macros" / "blocks"
        self.recipes_dir = self.root / "macros" / "recipes"
        self.tools_dir = self.root / "tools"

        self.inbox = self.runtime_root / "inbox"
        self.processing = self.runtime_root / "processing"
        self.done = self.runtime_root / "done"
        self.failed = self.runtime_root / "failed"
        self.outbox = self.runtime_root / "outbox"
        self.snapshots = self.runtime_root / "snapshots"
        self.previews = self.runtime_root / "previews"
        self.renders = self.runtime_root / "renders"
        self.audit = self.runtime_root / "audit"

        self.session_path = self.runtime_root / "session.json"
        self.status_path = self.runtime_root / "status.json"
        self.owner_lock = self.runtime_root / "owner.lock"
        self.runtime_config = self.root / "runtime_config.json"

    def ensure_runtime_dirs(self):
        for d in (self.inbox, self.processing, self.done, self.failed, self.outbox,
                  self.snapshots, self.previews, self.renders, self.audit):
            d.mkdir(parents=True, exist_ok=True)

    def rel(self, p) -> str:
        try:
            return str(Path(p).resolve().relative_to(self.studio))
        except Exception:
            return str(p)
