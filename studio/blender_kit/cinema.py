"""cinematic-city-blender(MIT) 기법 3종 이식 — 부품별 색 랜덤화·안개/빛줄기 후처리·타일 픽셀 QA.

스펙 `docs/specs/cinema_port.md`. 코드 복사 없이 아이디어만 재구현. numpy·표준 라이브러리만, bpy 는 lazy.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

FAR = 5000.0  # inf/nan 거리(하늘)를 대신하는 값(m)


# ── 1. 부품별 미세 색 랜덤화 ─────────────────────────────────────────
def part_rnd(key: str) -> float:
    """key 로 결정되는 [0,1) 난수(시계·random·hash() 미사용)."""
    v = int.from_bytes(hashlib.sha1(key.encode("utf-8")).digest()[:8], "big")
    return v / float(1 << 64)


def jitter_rgb(rgb, rnd: float, amount: float = 0.06) -> tuple:
    """rnd 0.5=원색, 0→1 이면 명도 배율 (1-amount)→(1+amount). 0~1 클램프."""
    k = 1.0 + (rnd - 0.5) * 2.0 * amount
    return tuple(min(1.0, max(0.0, float(c) * k)) for c in tuple(rgb)[:3])


def apply_part_jitter(objects, amount: float = 0.06, seed: str = "") -> int:
    """객체별 `rnd` 저장 + 재질 Base Color 에 Object Info(Random)×곱 노드 연결(중복 생성 안 함). 처리 재질 수 반환."""
    import bpy  # noqa: F401  (lazy)

    n = 0
    for obj in objects:
        obj["rnd"] = part_rnd(seed + obj.name)
        for slot in getattr(obj, "material_slots", []):
            mat = slot.material
            if not mat or not mat.use_nodes or mat.get("cinema_jitter"):
                continue
            nt = mat.node_tree
            bsdf = next((x for x in nt.nodes if x.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                continue
            info = nt.nodes.new("ShaderNodeObjectInfo")
            mul = nt.nodes.new("ShaderNodeMix")
            mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
            mul.inputs[0].default_value = 1.0
            # 랜덤 0..1 → 명도 (1-a)..(1+a): Map Range
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs[3].default_value, mr.inputs[4].default_value = 1.0 - amount, 1.0 + amount
            nt.links.new(info.outputs["Random"], mr.inputs[0])
            sock = bsdf.inputs["Base Color"]
            if sock.links:
                nt.links.new(sock.links[0].from_socket, mul.inputs[6])
            else:
                mul.inputs[6].default_value = sock.default_value
            comb = nt.nodes.new("ShaderNodeCombineColor")
            for i in range(3):
                nt.links.new(mr.outputs[0], comb.inputs[i])
            nt.links.new(comb.outputs[0], mul.inputs[7])
            nt.links.new(mul.outputs[2], sock)
            mat["cinema_jitter"] = True
            n += 1
    return n


# ── 2. 안개·빛줄기 후처리 ────────────────────────────────────────────
def apply_haze(img, dist, dens: float = 0.0009, color=(0.78, 0.82, 0.9), rays=None, cam_pos=None,
               lit_fn=None, shaft_gain: float = 0.0, steps: int = 24, sun_color=(1.0, 0.92, 0.75)):
    """거리 기반 안개 + (선택) 광선 행진 빛줄기. 입력은 수정하지 않고 float32 복사본 반환."""
    img = np.asarray(img, np.float32)
    d = np.nan_to_num(np.asarray(dist, np.float32), nan=FAR, posinf=FAR, neginf=FAR)
    d = np.clip(d, 0.0, FAR)
    t = np.exp(-dens * d)[..., None].astype(np.float32)
    out = img * t + np.asarray(color, np.float32) * (1.0 - t)
    if lit_fn is not None and rays is not None and cam_pos is not None and shaft_gain > 0 and dens > 0:
        rays = np.asarray(rays, np.float32)
        cam = np.asarray(cam_pos, np.float32)
        acc = np.zeros(d.shape, np.float32)
        dm = np.minimum(d, 3.0 / dens)  # 투과율 5% 이후는 기여 없음(하늘 픽셀 폭주 방지)
        step = dm / steps
        for i in range(steps):
            s = (i + 0.5) * step
            p = cam + rays * s[..., None]
            acc += np.asarray(lit_fn(p), np.float32) * np.exp(-dens * s) * step
        out = out + (shaft_gain * dens * acc)[..., None] * np.asarray(sun_color, np.float32)
    return out.astype(np.float32)


# ── 3. 타일별 실제 픽셀 QA ───────────────────────────────────────────
def tile_boxes(h: int, w: int, cols: int, rows: int) -> dict:
    xs = [round(i * w / cols) for i in range(cols + 1)]
    ys = [round(j * h / rows) for j in range(rows + 1)]
    return {f"r{j}_c{i}": (xs[i], ys[j], xs[i + 1] - xs[i], ys[j + 1] - ys[j])
            for j in range(rows) for i in range(cols)}


def _hot_frac(t: np.ndarray) -> float:
    g = t.mean(axis=2) if t.ndim == 3 else t
    if g.shape[0] < 3 or g.shape[1] < 3:
        return 0.0
    c = g[1:-1, 1:-1]
    nb = (g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]) / 4.0
    return float((np.abs(c - nb) >= 0.5).mean())


def check_tiles(img, cols: int = 4, rows: int = 3, black_mean: float = 0.02, flat_std: float = 0.004,
                clip_frac: float = 0.5, hot_frac: float = 0.001) -> list:
    """타일별 결함 [(타일, 종류)]. 우선순위 black>blown>flat, hot_pixels 는 별도."""
    img = np.asarray(img, np.float32)
    issues = []
    for name, (x, y, w, h) in tile_boxes(img.shape[0], img.shape[1], cols, rows).items():
        t = img[y:y + h, x:x + w]
        if t.mean() < black_mean:
            issues.append((name, "black"))
        elif (t >= 0.98).mean() > clip_frac:
            issues.append((name, "blown"))
        elif t.std() < flat_std:
            issues.append((name, "flat"))
        if _hot_frac(t) > hot_frac:
            issues.append((name, "hot_pixels"))
    return issues


def save_tiles(img_path, out_dir, cols: int = 4, rows: int = 3) -> list:
    from PIL import Image

    im = Image.open(img_path)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    res = []
    for name, (x, y, w, h) in tile_boxes(im.height, im.width, cols, rows).items():
        p = out / f"{name}.png"
        im.crop((x, y, x + w, y + h)).save(p)
        res.append(p)
    return res
