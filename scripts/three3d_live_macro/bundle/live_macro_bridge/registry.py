"""Block registry: loads the curated macro blocks (macros/blocks/*.py) plus
the bridge built-ins. No code strings are ever accepted from the queue; only
the BLOCK ids registered here can run.
"""
from __future__ import annotations

import re
from pathlib import Path

from .util import BridgeError

BLOCK_ID_RE = re.compile(r"^(s[1-4]|system|test)\.[a-z][a-z0-9_]*$")

# Static guard for block source files: blocks must work through the api shim,
# never through file / network / process / dynamic-code access.
FORBIDDEN_PATTERNS = [
    (r"\bexec\s*\(", "exec()"),
    (r"\beval\s*\(", "eval()"),
    (r"\b__import__\s*\(", "__import__()"),
    (r"\bcompile\s*\(", "compile()"),
    (r"\bimport\s+(subprocess|socket|urllib|http|requests|shutil|ctypes|pickle|pathlib|importlib)\b", "forbidden import"),
    (r"\bfrom\s+(subprocess|socket|urllib|http|requests|shutil|ctypes|pickle|pathlib|importlib)\b", "forbidden import"),
    (r"\bos\.(system|popen|remove|unlink|rename|replace|spawn\w*|exec\w*|kill|makedirs|mkdir)\s*\(", "forbidden os call"),
    (r"\bshutil\.", "shutil"),
    (r"\bopen\s*\(", "open()"),
    (r"\bsys\.exit\s*\(", "sys.exit"),
    (r"\bsys\.modules\b", "sys.modules"),
    (r"__builtins__", "__builtins__"),
    (r"bpy\.ops\.(wm\.(open|save|read|quit)|script\.|preferences\.|outliner\.)", "forbidden wm/script operator"),
    (r"bpy\.ops\.render\.render", "render operator inside block"),
]

REQUIRED_META = ("id", "stage", "version", "summary", "params_schema")


def scan_source(source: str):
    """Return list of forbidden-token hits (rule label) for a block source."""
    hits = []
    for pat, label in FORBIDDEN_PATTERNS:
        if re.search(pat, source):
            hits.append(label)
    return hits


def validate_meta(block, source=None):
    errs = []
    if not isinstance(block, dict):
        return ["BLOCK is not a dict"]
    for k in REQUIRED_META:
        if k not in block:
            errs.append("missing BLOCK[%r]" % k)
    bid = block.get("id", "")
    if not isinstance(bid, str) or not BLOCK_ID_RE.match(bid):
        errs.append("bad block id %r" % (bid,))
    stage = block.get("stage")
    if not isinstance(stage, int) or isinstance(stage, bool):
        errs.append("stage must be int")
    elif bid[:2] in ("s1", "s2", "s3", "s4"):
        if int(bid[1]) != stage:
            errs.append("id prefix stage does not match stage=%r" % (stage,))
    if not isinstance(block.get("version"), str):
        errs.append("version must be str")
    if not isinstance(block.get("summary"), str) or not block.get("summary"):
        errs.append("summary must be non-empty str")
    schema = block.get("params_schema")
    if not isinstance(schema, dict) or schema.get("type") != "object":
        errs.append("params_schema must be an object schema")
    else:
        if schema.get("additionalProperties") is not False:
            errs.append("params_schema.additionalProperties must be false")
        props = schema.get("properties") or {}
        for req in schema.get("required") or []:
            if req not in props:
                errs.append("required property %r not declared in properties" % req)
    if "apply" not in block and not block.get("_builtin"):
        errs.append("missing apply")
    apply_fn = block.get("apply")
    if bid and not (bid.startswith("system.") or bid.startswith("test.")):
        if apply_fn is not None and not callable(apply_fn):
            errs.append("apply is not callable")
    if source is not None:
        if len(source.splitlines()) > 300:
            errs.append("block file exceeds 300 lines")
        if source.count("\ndef apply(") + (1 if source.startswith("def apply(") else 0) != 1:
            errs.append("block file must define exactly one apply(api, params, ctx)")
        for hit in scan_source(source):
            errs.append("forbidden token: %s" % hit)
    return errs


class BlockRegistry:
    def __init__(self, cfg):
        self.cfg = cfg
        self.blocks = {}
        self.file_of = {}
        self.errors = []
        self.loaded_files = []

    def load(self):
        self.blocks.clear()
        self.file_of.clear()
        self.errors = []
        self.loaded_files = []

        # 1) bridge built-ins
        try:
            from . import builtin_blocks
            for block, fn in builtin_blocks.BUILTIN_BLOCKS:
                meta = dict(block)
                meta["apply"] = fn
                meta["_builtin"] = True
                errs = validate_meta(meta)
                if errs:
                    self.errors.append({"block": meta.get("id"), "source": "builtin", "errors": errs})
                    continue
                self.blocks[meta["id"]] = meta
                self.file_of[meta["id"]] = "<builtin>"
        except Exception as e:  # noqa: BLE001
            self.errors.append({"block": "<builtin>", "source": "builtin", "errors": [repr(e)]})

        # 2) curated block files
        blocks_dir = Path(self.cfg.blocks_dir)
        if not blocks_dir.is_dir():
            self.errors.append({"block": "<dir>", "source": str(blocks_dir), "errors": ["blocks directory missing"]})
            return self
        import importlib.util
        for path in sorted(blocks_dir.glob("*.py")):
            if path.name.startswith("_"):
                continue
            try:
                source = path.read_text(encoding="utf-8")
            except Exception as e:  # noqa: BLE001
                self.errors.append({"block": path.stem, "source": path.name, "errors": ["unreadable: %r" % e]})
                continue
            try:
                spec = importlib.util.spec_from_file_location("lm_block_" + path.stem, str(path))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
            except Exception as e:  # noqa: BLE001
                self.errors.append({"block": path.stem, "source": path.name, "errors": ["import failed: %r" % e]})
                continue
            block = getattr(mod, "BLOCK", None)
            fn = getattr(mod, "apply", None)
            if isinstance(block, dict) and callable(fn):
                block = dict(block)
                block["apply"] = fn
            errs = validate_meta(block, source=source)
            if errs:
                self.errors.append({"block": (block or {}).get("id", path.stem), "source": path.name, "errors": errs})
                continue
            bid = block["id"]
            if bid in self.blocks:
                self.errors.append({"block": bid, "source": path.name, "errors": ["duplicate block id"]})
                continue
            self.blocks[bid] = block
            self.file_of[bid] = path.name
            self.loaded_files.append(path.name)
        return self

    # ---- lookups ---------------------------------------------------------
    def get(self, block_id):
        return self.blocks.get(block_id)

    def ids(self):
        return sorted(self.blocks)

    def summary(self):
        out = []
        for bid in sorted(self.blocks):
            b = self.blocks[bid]
            out.append({
                "id": bid,
                "stage": b.get("stage"),
                "version": b.get("version"),
                "summary": b.get("summary"),
                "file": self.file_of.get(bid),
            })
        return out

    def validate(self):
        errs = list(self.errors)
        seen = set()
        for bid, b in self.blocks.items():
            if bid in seen:
                errs.append({"block": bid, "errors": ["duplicate id"]})
            seen.add(bid)
        return errs

    # ---- test hook --------------------------------------------------------
    def add_test_block(self, block, fn):
        meta = dict(block)
        meta["apply"] = fn
        meta["_builtin"] = True
        errs = validate_meta(meta)
        if errs:
            raise ValueError("bad test block: %r" % errs)
        self.blocks[meta["id"]] = meta
        self.file_of[meta["id"]] = "<test>"
        return meta["id"]
