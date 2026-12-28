"""cinema 1프레임 헤드리스 스모크. 사용: blender -b --python cinema_smoke.py -- 출력폴더  (이후 `python -m studio.blender_kit.cinema_smoke 출력폴더` 로 합성)."""
import sys
from pathlib import Path


def _load_cinema():  # 패키지 __init__(yaml 필요)을 피해 파일로 직접 로드
    import importlib.util
    sp = importlib.util.spec_from_file_location("cinema", Path(__file__).with_name("cinema.py"))
    m = importlib.util.module_from_spec(sp); sys.modules["cinema"] = m; sp.loader.exec_module(m)
    return m


def scene_and_render(out: Path):
    import bpy, numpy as np
    from mathutils import Vector
    cinema = _load_cinema()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    mat = bpy.data.materials.new("brick"); mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.55, 0.22, 0.15, 1)
    bpy.ops.mesh.primitive_plane_add(size=400); bpy.context.object.name = "Ground"
    objs = []
    for i in range(24):  # 거리별 건물 블록 24개: 같은 재질이어도 부품마다 색이 달라야 한다
        bpy.ops.mesh.primitive_cube_add(size=1, location=((i % 6 - 2.5) * 9, 15 + (i // 6) * 40, 6))
        o = bpy.context.object; o.name = f"Block{i}"; o.scale = (3, 3, 6 + (i % 5)); o.location.z = o.scale.z
        o.data.materials.append(mat.copy()); objs.append(o)
    n = cinema.apply_part_jitter(objs, amount=0.25, seed="smoke")
    bpy.ops.object.camera_add(location=(0, -30, 6), rotation=(1.45, 0, 0)); cam = bpy.context.object; sc.camera = cam
    bpy.ops.object.light_add(type="SUN", rotation=(0.8, 0.2, 0.6)); bpy.context.object.data.energy = 4
    sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.5, 0.6, 0.8)
    sc.render.engine = "CYCLES"; sc.cycles.samples = 16; sc.cycles.device = "CPU"
    W, H = 320, 180
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.filepath = str(out / "beauty.png"); bpy.ops.render.render(write_still=True)
    # 카메라 광선 + 거리(ray_cast)
    bpy.context.view_layer.update()
    mw = cam.matrix_world; origin = mw.translation
    ang = cam.data.angle_x; tx = np.tan(ang / 2); ty = tx * H / W
    rays = np.zeros((H, W, 3), np.float32); dist = np.full((H, W), np.inf, np.float32)
    dg = bpy.context.evaluated_depsgraph_get()
    for y in range(H):
        for x in range(W):
            d = mw.to_3x3() @ Vector(((2 * (x + .5) / W - 1) * tx, (1 - 2 * (y + .5) / H) * ty, -1)).normalized()
            rays[y, x] = d
            hit, loc, *_ = sc.ray_cast(dg, origin, d)
            if hit:
                dist[y, x] = (loc - origin).length
    np.save(out / "rays.npy", rays); np.save(out / "dist.npy", dist)
    (out / "cam.txt").write_text(" ".join(map(str, origin)))
    (out / "jitter_n.txt").write_text(str(n))


def compose(out: Path, dens=0.0012):
    import numpy as np
    from PIL import Image
    cinema = _load_cinema()
    img = np.asarray(Image.open(out / "beauty.png").convert("RGB"), np.float32) / 255.0
    dist = np.load(out / "dist.npy"); rays = np.load(out / "rays.npy")
    cam = tuple(float(v) for v in (out / "cam.txt").read_text().split())
    lit = lambda P: (np.sin(P[..., 0] * 0.35) > 0).astype(np.float32)  # 스모크용 가짜 햇빛 마스크(창살 그림자)
    res = cinema.apply_haze(img, dist, dens=dens, rays=rays, cam_pos=cam, lit_fn=lit, shaft_gain=0.35)
    final = np.clip(res, 0, 1)
    both = np.concatenate([img, final], axis=1)
    p = out / "cinema_preview.png"
    Image.fromarray((both * 255).astype(np.uint8)).resize((1280, 360), Image.LANCZOS).save(p)
    issues = cinema.check_tiles(final, 4, 3)
    return p, issues


if __name__ == "__main__":
    if "--" in sys.argv:  # blender 안
        o = Path(sys.argv[sys.argv.index("--") + 1]).resolve(); o.mkdir(parents=True, exist_ok=True); scene_and_render(o)
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        p, issues = compose(Path(sys.argv[1])); print(p); print("tile_issues:", issues)
