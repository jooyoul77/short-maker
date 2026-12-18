"""Stage 2 — procedural_variation: subtle noise bump on target materials (over CC0 PBR)."""
import bpy

BLOCK = {
    "id": "s2.procedural_variation",
    "stage": 2,
    "version": "1.0.0",
    "summary": "절차적 결(Noise→Bump) 약하게 추가해 CC0 텍스처의 매끈함을 보강. 노멀맵이 이미 있으면 건너뜀",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "strength": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.12},
            "noise_scale": {"type": "number", "minimum": 1.0, "maximum": 500.0, "default": 28.0},
            "seed": {"type": "integer", "minimum": 0, "maximum": 1000000, "default": 1234},
        },
        "required": ["target"],
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 20,
}


def apply(api, params, ctx):
    objects = api.resolve_objects(params["target"])
    mats = []
    seen = set()
    for o in objects:
        data = getattr(o, "data", None)
        for m in getattr(data, "materials", []) or []:
            if m is not None and m.name not in seen and m.use_nodes and m.node_tree is not None:
                seen.add(m.name)
                mats.append(m)
    modified = []
    skipped = []
    for m in mats:
        nt = m.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        if bsdf is None:
            continue
        for n in list(nt.nodes):
            if n.label == "LM_Variation":
                nt.nodes.remove(n)
        if bsdf.inputs["Normal"].is_linked:
            skipped.append(m.name)
            continue
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.label = "LM_Variation"
        noise.location = (-500, -720)
        noise.inputs["Scale"].default_value = float(params["noise_scale"])
        noise.inputs["Detail"].default_value = 3.0
        try:
            noise.noise_dimensions = "3D"
        except Exception:
            pass
        bump = nt.nodes.new("ShaderNodeBump")
        bump.label = "LM_Variation"
        bump.location = (-250, -650)
        bump.inputs["Strength"].default_value = float(params["strength"])
        bump.inputs["Distance"].default_value = 0.02
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        modified.append(m.name)
    return {"objects": [o.name for o in objects], "materials_modified": modified, "skipped": skipped}
