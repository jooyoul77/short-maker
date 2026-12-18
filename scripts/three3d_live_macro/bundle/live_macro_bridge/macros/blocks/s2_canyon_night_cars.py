"""Stage 2 — canyon_night_cars: vehicle body paint per kind (taxi yellow sedans,
plain sedans, SUVs, vans, Seoul-style blue/green/red buses) with glossy paint
(metallic + coat) for the night canyon cars."""
BLOCK = {
    "id": "s2.canyon_night_cars",
    "stage": 2,
    "version": "1.0.0",
    "summary": "야경 차량 18대 차종별 도색: 택시 노랑 세단(taxi_every 마다)+승용차 팔레트+SUV·밴·버스(파랑/초록/빨강) 광택 도장 재질(금속+코트)을 lm_vehicle_kind 별로 할당",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}, "default": "macro/street_cars"},
            "metallic": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.55},
            "roughness": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.26},
            "coat_weight": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.55},
            "taxi_every": {"type": "integer", "minimum": 1, "maximum": 6, "default": 2},
            "taxi_color": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$", "default": "#F2B41C"},
            "sedan_colors": {"type": "array", "maxItems": 8, "items": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$"},
                             "default": ["#E6E8EC", "#A9B2BC", "#14171C", "#22406E", "#7C1F24"]},
            "suv_colors": {"type": "array", "maxItems": 8, "items": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$"},
                           "default": ["#343A44", "#D7DBDF", "#1D2C4B", "#4A3B2C", "#6B6F76"]},
            "van_colors": {"type": "array", "maxItems": 8, "items": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$"},
                           "default": ["#E3E5E7", "#AEB4BA", "#D9DCDF"]},
            "bus_colors": {"type": "array", "maxItems": 8, "items": {"type": "string", "pattern": "^#?[0-9a-fA-F]{3,8}$"},
                           "default": ["#1F5FBF", "#2E8B57", "#C0392B"]},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 30,
}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    objects = api.resolve_objects(params["target"])
    api.remove_owned(block="s2.canyon_night_cars", macro_id=macro_id)
    counts = {}
    taxis = 0
    cars = []
    for obj in sorted(objects, key=lambda o: o.name):
        kind = str(obj.get("lm_vehicle_kind") or "sedan")
        k = counts.get(kind, 0)
        counts[kind] = k + 1
        is_taxi = False
        if kind == "sedan":
            if (k + 1) % int(params["taxi_every"]) == 0:
                color = params["taxi_color"]
                is_taxi = True
                taxis += 1
            else:
                pal = params["sedan_colors"] or ["#E6E8EC"]
                color = pal[(k // int(params["taxi_every"])) % len(pal)]
        elif kind == "suv":
            pal = params["suv_colors"] or ["#343A44"]
            color = pal[k % len(pal)]
        elif kind == "van":
            pal = params["van_colors"] or ["#E3E5E7"]
            color = pal[k % len(pal)]
        elif kind == "bus":
            pal = params["bus_colors"] or ["#1F5FBF"]
            color = pal[k % len(pal)]
        else:
            color = "#B8BFC8"
        suffix = obj.name.rsplit("_", 1)[-1]
        mat = api.build_principled_material(
            "MAT_%s_%s" % (macro_id, suffix), base_color=color,
            metallic=float(params["metallic"]), roughness=float(params["roughness"]),
            coat_weight=float(params["coat_weight"]), block=api.block_id, macro_id=macro_id)
        api.assign_material([obj], mat)
        cars.append({"car": obj.name, "kind": kind, "color": color, "taxi": is_taxi})
    api.update()
    return {"objects": [o.name for o in objects], "cars": len(cars), "kinds": counts,
            "taxis": taxis, "paints": cars}
