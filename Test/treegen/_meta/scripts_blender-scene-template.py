# Regenerate editor/engines/templates/scene.blend.txt with the oldest Blender to support:
#   blender -b --factory-startup -P scripts/blender-scene-template.py
import base64
import tempfile
from pathlib import Path

import bpy

startup = """# Build the scene the first time this file opens, then save it as an ordinary .blend.
import bpy
from pathlib import Path


def build():
    if "TreeGen" in bpy.data.collections:
        return
    script = Path(bpy.data.filepath).parent / "import_scene.py"
    exec(compile(script.read_text(encoding="utf8"), str(script), "exec"),
         {"__file__": str(script), "__name__": "__main__"})
    text = bpy.data.texts.get("TreeGen startup.py")
    if text:
        bpy.data.texts.remove(text)
    bpy.ops.wm.save_mainfile()


bpy.app.timers.register(build, first_interval=0.1)
"""
bpy.ops.wm.read_factory_settings(use_empty=True)
text = bpy.data.texts.new("TreeGen startup.py")
text.write(startup)
text.use_module = True
with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "scene.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    data = path.read_bytes()
out = Path(__file__).resolve().parent.parent / "editor/engines/templates/scene.blend.txt"
out.write_text(base64.b64encode(data).decode("ascii"), encoding="ascii")
print("Wrote", out, len(data))
