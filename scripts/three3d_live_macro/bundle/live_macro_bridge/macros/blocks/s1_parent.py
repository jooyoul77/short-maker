"""Stage 1 — parent: parent child object(s) (glob aware) to a parent object."""
import bpy

BLOCK = {
    "id": "s1.parent",
    "stage": 1,
    "version": "1.0.0",
    "summary": "부모 설정(접시·금괴·텍스트→빔, 빔→피벗). child는 글롭(macro/gold_bar_*) 허용, keep_transform으로 월드 위치 유지",
    "params_schema": {
        "type": "object",
        "properties": {
            "child": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "parent": {"type": "string", "minLength": 1, "maxLength": 200},
            "keep_transform": {"type": "boolean", "default": True},
        },
        "required": ["child", "parent"],
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 15,
}


def apply(api, params, ctx):
    parent_obj = api.find(params["parent"])
    children = api.resolve_objects(params["child"])
    keep = bool(params.get("keep_transform", True))
    done = []
    for ch in children:
        if ch == parent_obj:
            continue
        api.update()
        mw = ch.matrix_world.copy()
        ch.parent = parent_obj
        if keep:
            ch.matrix_parent_inverse = parent_obj.matrix_world.inverted()
            ch.matrix_world = mw
        else:
            ch.matrix_parent_inverse.identity()
        done.append(ch.name)
        api.update()
    return {"parent": parent_obj.name, "parented": done, "count": len(done)}
