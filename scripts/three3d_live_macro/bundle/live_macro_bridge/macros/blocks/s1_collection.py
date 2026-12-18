"""Stage 1 — collection: create a collection and move objects into it."""
import bpy

BLOCK = {
    "id": "s1.collection",
    "stage": 1,
    "version": "1.0.0",
    "summary": "컬렉션 생성·오브젝트 이동(글롭 허용)",
    "params_schema": {
        "type": "object",
        "properties": {
            "name": {"type": "string", "minLength": 1, "maxLength": 64, "pattern": "^[A-Za-z0-9_ .-]+$"},
            "objects": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 200},
                        "minItems": 1, "maxItems": 64},
        },
        "required": ["name", "objects"],
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 15,
}


def apply(api, params, ctx):
    col = api.ensure_collection(params["name"])
    objs = api.resolve_objects(params["objects"])
    moved = []
    for o in objs:
        api.link_object(o, col)
        moved.append(o.name)
    return {"collection": col.name, "objects": moved, "count": len(moved)}
