"""Headless block registry contract harness:

    blender -b --factory-startup --python test_block.py --python-exit-code 3 -- \
            --studio <studio_dir> [--list] [--block <id>] [--out <json>]

Validates every registered BLOCK: metadata, id/stage agreement, params_schema
(additionalProperties=false, required declared, defaults conform), static
forbidden-token scan and one-apply rule. With --block <id> additionally checks
that an empty params object is rejected when the block declares required keys.
"""
from __future__ import annotations

import json
import os
import sys


def _args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    a = {"studio": None, "list": False, "block": None, "out": None}
    i = 0
    while i < len(argv):
        k = argv[i]
        if k == "--studio" and i + 1 < len(argv):
            a["studio"] = argv[i + 1]; i += 2
        elif k == "--block" and i + 1 < len(argv):
            a["block"] = argv[i + 1]; i += 2
        elif k == "--out" and i + 1 < len(argv):
            a["out"] = argv[i + 1]; i += 2
        elif k == "--list":
            a["list"] = True; i += 1
        else:
            i += 1
    return a


def main():
    a = _args()
    studio = os.path.abspath(a["studio"] or os.environ.get("LIVE_MACRO_STUDIO") or "D:/tools/3d-studio")
    os.environ["LIVE_MACRO_STUDIO"] = studio
    os.environ["LIVE_MACRO_ROOT"] = os.path.join(studio, "live_macro_bridge")
    if studio not in sys.path:
        sys.path.insert(0, studio)
    from live_macro_bridge.config import Config
    from live_macro_bridge.registry import BlockRegistry, validate_meta
    from live_macro_bridge import schema as schema_mod

    cfg = Config(studio=studio)
    reg = BlockRegistry(cfg).load()
    errs = reg.validate()
    checks = []

    def check(name, ok, detail=None):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    check("registry_validate_zero_errors", not errs, errs[:6])
    for bid in reg.ids():
        b = reg.blocks[bid]
        schema = b["params_schema"]
        props = schema.get("properties") or {}
        defaults_ok = True
        for k, ps in props.items():
            if isinstance(ps, dict) and "default" in ps:
                e = schema_mod.validate({"type": "object", "properties": {k: ps}, "additionalProperties": False},
                                        {k: ps["default"]})
                if e:
                    defaults_ok = False
        check("block_%s_schema_defaults" % bid, defaults_ok, None)
    if a["block"]:
        b = reg.get(a["block"])
        check("block_exists_%s" % a["block"], b is not None, None)
        if b is not None:
            req = b["params_schema"].get("required") or []
            if req:
                e = schema_mod.validate(b["params_schema"], {})
                check("block_%s_rejects_empty" % a["block"], len(e) > 0, e[:3])

    if a["list"]:
        for bid in reg.ids():
            b = reg.blocks[bid]
            print("%-28s stage=%s v%s  %s" % (bid, b.get("stage"), b.get("version"), b.get("summary")))
    failed = [c for c in checks if not c["ok"]]
    out = {"ok": not failed, "blocks": len(reg.ids()), "checks": len(checks), "failed": len(failed),
           "failures": failed[:10], "registry_errors": errs[:10]}
    if a["out"]:
        os.makedirs(os.path.dirname(os.path.abspath(a["out"])), exist_ok=True)
        with open(a["out"], "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
    print("BLOCK_TEST_RESULT " + json.dumps({"ok": out["ok"], "blocks": out["blocks"], "failed": out["failed"]}, ensure_ascii=True), flush=True)
    if not out["ok"]:
        raise RuntimeError("test_block failed")


if __name__ == "__main__":
    main()
