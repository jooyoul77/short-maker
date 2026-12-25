"""QA 게이트 스모크용 샘플 3개(good/floating/overexposed)를 만든다. blender -b --python 으로 실행."""
import sys, bpy


def build(name, out, float_mm=0.0, sun=3.0):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=10); g = bpy.context.object; g.name = "Ground"
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.5 + float_mm / 1000)); c = bpy.context.object; c.name = "Chair"
    bpy.ops.object.camera_add(location=(0, -5, 1.6), rotation=(1.48, 0, 0)); sc.camera = bpy.context.object; sc.camera.name = "HeroCamera"
    bpy.ops.object.light_add(type="SUN", location=(2, -2, 5)); bpy.context.object.data.energy = sun
    sc.render.engine = "BLENDER_WORKBENCH"; sc.render.resolution_x, sc.render.resolution_y = 320, 180
    sc.render.filepath = f"{out}/{name}.png"
    sh = sc.display.shading; sh.light = "FLAT"; sh.color_type = "SINGLE"; sh.single_color = (0.45, 0.4, 0.35)
    if name == "overexposed":
        sh.single_color = (1, 1, 1); sc.view_settings.exposure = 6.0
        sc.world = bpy.data.worlds.new("w"); sc.world.color = (1, 1, 1)
    bpy.ops.render.render(write_still=True)
    bpy.ops.wm.save_as_mainfile(filepath=f"{out}/{name}.blend")


out = sys.argv[sys.argv.index("--") + 1]
build("good", out); build("floating", out, float_mm=80); build("overexposed", out)
