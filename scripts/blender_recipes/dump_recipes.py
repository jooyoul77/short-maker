"""Blender 5.2.6 레시피 덤프. 실행: blender -b [file.blend] --python dump_recipes.py -- out.json [mode]
mode: api(노드 카탈로그, 빈 씬) | file(열린 .blend 의 머티리얼·라이트·월드·컴포지터)"""
import bpy, sys, json
argv = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
out = argv[0]; mode = argv[1] if len(argv) > 1 else "file"

def val(v):
    try:
        if hasattr(v, "__len__") and not isinstance(v, str): return [round(x,4) if isinstance(x,float) else x for x in v]
        return round(v,4) if isinstance(v,float) else v
    except Exception: return str(v)

def node_info(n):
    d = {"type": n.bl_idname, "name": n.name}
    props = {}
    for p in n.bl_rna.properties:
        if p.identifier in ("rna_type","name","label","location","width","height","dimensions","select","show_options","show_preview","show_texture","hide","mute","inputs","outputs","internal_links","parent","bl_idname","bl_label","bl_description","bl_icon","bl_static_type","bl_width_default","bl_width_min","bl_width_max","bl_height_default","bl_height_min","bl_height_max","type","width_hidden","use_custom_color","color","image_user","image","node_tree","color_ramp","texture_mapping","color_mapping","location_absolute","warning_propagation"): continue
        try:
            v = getattr(n, p.identifier)
            if isinstance(v,(int,float,bool,str)) or (hasattr(v,'__len__') and not hasattr(v,'bl_rna')): props[p.identifier]=val(v)
        except Exception: pass
    if props: d["props"] = props
    if hasattr(n,"color_ramp") and n.color_ramp:
        cr = n.color_ramp
        d["ramp"] = {"interp": cr.interpolation, "color_mode": cr.color_mode, "stops": [[round(e.position,3), val(e.color)] for e in cr.elements]}
    ins = {}
    for s in n.inputs:
        if s.is_linked or not hasattr(s,"default_value"): continue
        ins[s.name] = val(s.default_value)
    d["inputs"] = ins
    return d

def tree_dump(nt, depth=0):
    r = {"nodes":[node_info(n) for n in nt.nodes],
         "links":[[l.from_node.name,l.from_socket.identifier,l.to_node.name,l.to_socket.identifier] for l in nt.links]}
    groups = {}
    for n in nt.nodes:
        if n.bl_idname=="ShaderNodeGroup" and n.node_tree and depth<2 and n.node_tree.name not in groups:
            groups[n.node_tree.name]=tree_dump(n.node_tree,depth+1)
    if groups: r["groups"]=groups
    return r

res = {"blender": bpy.app.version_string}
if mode == "api":
    cat = {}
    for tname in ("ShaderNodeTree","CompositorNodeTree","GeometryNodeTree"):
        nt = bpy.data.node_groups.new("t", tname)
        items = {}
        for c in dir(bpy.types):
            cls = getattr(bpy.types,c)
            if c.startswith(("ShaderNode","CompositorNode","GeometryNode","FunctionNode","NodeGroup")) and hasattr(cls,"bl_rna") and cls.__name__==c:
                try: n = nt.nodes.new(c)
                except Exception: continue
                items[c] = {"in":[s.identifier+":"+s.type for s in n.inputs],"out":[s.identifier+":"+s.type for s in n.outputs]}
                nt.nodes.remove(n)
        cat[tname]=items
        bpy.data.node_groups.remove(nt)
    res["catalog"]=cat
    sc = bpy.context.scene
    res["engines"] = [e.identifier for e in sc.render.bl_rna.properties["engine"].enum_items]
    res["eevee_props"] = [p.identifier for p in sc.eevee.bl_rna.properties]
    res["view_transforms"] = [e.identifier for e in sc.view_settings.bl_rna.properties["view_transform"].enum_items]
    res["looks"] = [e.identifier for e in sc.view_settings.bl_rna.properties["look"].enum_items]
    res["light_props"] = [p.identifier for p in bpy.data.lights.new("l","POINT").bl_rna.properties]
else:
    sc = bpy.context.scene
    res["scene"] = {"engine": sc.render.engine, "res":[sc.render.resolution_x,sc.render.resolution_y],
        "view_transform": sc.view_settings.view_transform, "look": sc.view_settings.look,
        "exposure": sc.view_settings.exposure, "gamma": sc.view_settings.gamma}
    ev = {}
    for p in sc.eevee.bl_rna.properties:
        try:
            v=getattr(sc.eevee,p.identifier)
            if isinstance(v,(int,float,bool,str)): ev[p.identifier]=val(v)
        except Exception: pass
    res["eevee"]=ev
    res["lights"] = [{"name":l.name,"type":l.type,"energy":val(l.energy),"color":val(l.color),
        **({"angle":val(l.angle)} if l.type=="SUN" else {}),
        **({"shadow_soft_size":val(l.shadow_soft_size)} if hasattr(l,"shadow_soft_size") else {}),
        **({"size":val(l.size)} if l.type=="AREA" else {}),
        **({"spot_size":val(l.spot_size),"spot_blend":val(l.spot_blend)} if l.type=="SPOT" else {}),
        "use_nodes": bool(getattr(l,"use_nodes",False))} for l in bpy.data.lights]
    res["worlds"] = [{"name":w.name,"tree":tree_dump(w.node_tree)} for w in bpy.data.worlds if w.use_nodes and w.node_tree]
    mats = {}
    for m in bpy.data.materials:
        if m.use_nodes and m.node_tree and len(mats)<40: mats[m.name]=tree_dump(m.node_tree)
    res["materials"]=mats
    res["scene_compositor_tree"] = tree_dump(sc.compositing_node_group) if getattr(sc,"compositing_node_group",None) else None
    res["freestyle"] = {"use": sc.render.use_freestyle, "thickness": sc.render.line_thickness}
    res["cameras"]=[{"name":c.name,"lens":val(c.lens),"sensor":val(c.sensor_width),"dof":c.dof.use_dof,"fstop":val(c.dof.aperture_fstop)} for c in bpy.data.cameras]
json.dump(res, open(out,"w",encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
print("DUMP_OK", out)
