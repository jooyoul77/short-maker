import bpy, sys, os, importlib.util, traceback
for name,root in [("realworn","src/RealWorn/realworn"),("livepbr_materials","src/livepbr-blender-extension/livepbr_materials"),("open_painter","src/open_painter/src/open_painter" if os.path.isdir("src/open_painter/src/open_painter") else "src/open_painter")]:
    try:
        r=os.path.abspath(root); sp=importlib.util.spec_from_file_location(name,r+"/__init__.py",submodule_search_locations=[r])
        m=importlib.util.module_from_spec(sp); sys.modules[name]=m; sp.loader.exec_module(m); m.register(); print("LOAD_PASS",name,root); m.unregister()
    except Exception: print("LOAD_FAIL",name,root); traceback.print_exc()
