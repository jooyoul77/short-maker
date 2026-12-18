"""Stage 1 — canyon_backdrop: simple far-distance city massing along one side of
the avenue (beyond the eight detailed hero towers), so the top of the 9:16
canyon frame reads as a continuing city instead of empty ground."""
import random

BLOCK = {
    "id": "s1.canyon_backdrop",
    "stage": 1,
    "version": "1.0.0",
    "summary": "먼 거리 배경 도시 매스: 협곡 좌/우 도로변을 따라 이어지는 단순 저·중층 블록(높이·깊이·길이 변주, 옥상 코니스)",
    "params_schema": {
        "type": "object",
        "properties": {
            "side": {"type": "integer", "enum": [-1, 1], "default": 1},
            "y0": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": 104.0},
            "y1": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": 520.0},
            "x_front": {"type": "number", "minimum": 1.0, "maximum": 200.0, "default": 29.0},
            "depth_min": {"type": "number", "minimum": 4.0, "maximum": 200.0, "default": 20.0},
            "depth_max": {"type": "number", "minimum": 4.0, "maximum": 200.0, "default": 32.0},
            "len_min": {"type": "number", "minimum": 4.0, "maximum": 300.0, "default": 22.0},
            "len_max": {"type": "number", "minimum": 4.0, "maximum": 300.0, "default": 40.0},
            "gap_min": {"type": "number", "minimum": 0.0, "maximum": 100.0, "default": 4.0},
            "gap_max": {"type": "number", "minimum": 0.0, "maximum": 100.0, "default": 10.0},
            "z_base": {"type": "number", "minimum": 0.0, "maximum": 200.0, "default": 1.0},
            "h_min": {"type": "number", "minimum": 6.0, "maximum": 300.0, "default": 26.0},
            "h_max": {"type": "number", "minimum": 6.0, "maximum": 300.0, "default": 74.0},
            "max_blocks": {"type": "integer", "minimum": 1, "maximum": 120, "default": 16},
            "collection": {"type": "string", "default": "LM_Backdrop", "maxLength": 64},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 8101},
        },
        "required": ["side"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 40,
}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.canyon_backdrop", macro_id=macro_id)
    sd = int(params["side"])
    y = float(params["y0"])
    y1 = float(params["y1"])
    xf = float(params["x_front"])
    zb = float(params["z_base"])
    rng = random.Random(int(params["seed"]) + (23 if sd < 0 else 47))
    V, F = [], []
    n = 0
    while y < y1 and n < int(params["max_blocks"]):
        bl = rng.uniform(float(params["len_min"]), float(params["len_max"]))
        if y + bl > y1:
            bl = y1 - y
        if bl < 6.0:
            break
        dp = rng.uniform(float(params["depth_min"]), float(params["depth_max"]))
        h = rng.uniform(float(params["h_min"]), float(params["h_max"]))
        cx, cy = sd * (xf + dp / 2.0), y + bl / 2.0
        api.append_box(V, F, (cx, cy, zb + h / 2.0), (dp, bl - 1.2, h))
        api.append_box(V, F, (cx, cy, zb + h + 0.6), (dp + 0.6, bl - 0.6, 1.2))
        if rng.random() < 0.55:
            h2 = rng.uniform(4.0, 12.0)
            d2, l2 = dp * rng.uniform(0.45, 0.7), (bl - 1.2) * rng.uniform(0.45, 0.7)
            api.append_box(V, F, (cx + sd * (dp - d2) * 0.35, cy, zb + h + 1.2 + h2 / 2.0), (d2, l2, h2))
        else:
            api.append_box(V, F, (cx - sd * (dp * 0.2), cy, zb + h + 1.9), (dp * 0.35, bl * 0.3, 1.4))
        n += 1
        y += bl + rng.uniform(float(params["gap_min"]), float(params["gap_max"]))
    obj = api.mesh_object_from_pydata(macro_id, V, F, params["collection"], macro_id=macro_id)
    api.update()
    return {"side": sd, "objects": [obj.name], "blocks": n, "y_end": round(y, 1),
            "faces": len(F), "height_range": [float(params["h_min"]), float(params["h_max"])]}
