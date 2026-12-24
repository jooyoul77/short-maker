"""블렌더 다각도 자동 채점·수정 루프 (프로토타입, 스틸 전용 — mp4 금지).

흐름: 고정 4각도 Draft 캡처 → 10점 루브릭 채점 → 결함 하위 3개 수정안 → 재렌더. 최대 3라운드.
종료: 목표(8.0) 도달 | 3라운드 | 같은 최하위 항목이 2회 연속 개선 없음(중단 보고).
채점: Gemini 비전(무료 키) 우선 → 실패 시 오프라인 이미지 지표 휴리스틱(고지, 신뢰도 낮음).
  ※ typed_router 는 텍스트 전용이라 비전은 Gemini REST 직접 호출. Claude 폴백은 자동 호출하지 않는다.
라운드마다 `blender -b` 서브프로세스가 끝나므로 VRAM 이 반환된다.

일반 python:  python scripts/blender_critic_loop.py demo [--out DIR] [--no-telegram] [--offline]
다른 씬에 쓰기: 씬 스크립트가 `--params JSON` 을 받아 `--out DIR` 에 view_{front,iso,macro,light}.png 를 쓰면 된다.
  python scripts/blender_critic_loop.py run --scene 씬.py --out DIR
기존 #7994930381(주방 v4)·#7990296092(침실 v2) 산출물은 건드리지 않는다(출력은 별도 폴더).
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

try:
    import bpy  # noqa: F401
    INSIDE = True
except ImportError:
    INSIDE = False

BLENDER = r"D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe"
OUT_DEFAULT = r"D:\shorts_preview\critic_loop_demo"
TARGET, MAX_ROUNDS, STALL_LIMIT = 8.0, 3, 2
RES = (960, 540)
VIEWS = ["front", "iso", "macro", "light"]
VIEW_KO = {"front": "정면 메인", "iso": "45° 아이소", "macro": "재질/이음매 클로즈업", "light": "광원 대비샷"}
RUBRIC = {
    "scale": "구도/비율 (한국 아파트·실사 스케일)",
    "contact": "접촉 AO / 떠 보임 없음",
    "material": "재질 거칠기·생활감 (CG 티 제거)",
    "detail": "천/소품 디테일 (판자 느낌 제거)",
    "light": "조명/색관리 (AgX 노출·대비)",
}
# 결함 항목 → 수정 파라미터 (씬 스크립트가 해석). 데모 씬은 0→1 로 결함이 사라진다.
FIXES = {k: {k: 1.0} for k in RUBRIC}
INIT_PARAMS = {k: 0.0 for k in RUBRIC}


# ───────────────────────── 블렌더 내부: 데모 씬 ─────────────────────────
def _demo_scene(p, out_dir):
    """작은 방 + 소파 + 쿠션. 파라미터(0/1)가 1 이 되면 해당 결함이 고쳐진다."""
    import math
    import bpy
    from mathutils import Vector
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 24
    sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y = RES
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast" if p["light"] > 0.5 else "AgX - Base Contrast"
    except TypeError:
        pass
    sc.view_settings.exposure = 0.0 if p["light"] > 0.5 else 1.4  # 결함: 과노출·플랫

    def mat(name, col, rough, var=0.0):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        b = nt.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = col
        b.inputs["Roughness"].default_value = rough
        if var > 0:
            n = nt.nodes.new("ShaderNodeTexNoise")
            n.inputs["Scale"].default_value = 40
            r = nt.nodes.new("ShaderNodeMapRange")
            r.inputs["To Min"].default_value = max(0.0, rough - var)
            r.inputs["To Max"].default_value = min(1.0, rough + var)
            nt.links.new(n.outputs["Fac"], r.inputs["Value"])
            nt.links.new(r.outputs["Result"], b.inputs["Roughness"])
            bump = nt.nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = 0.3
            nt.links.new(n.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
        return m

    def box(name, loc, size, m, bevel=0.0):
        bpy.ops.mesh.primitive_cube_add(location=loc)
        o = bpy.context.object
        o.name, o.scale = name, (size[0] / 2, size[1] / 2, size[2] / 2)
        o.data.materials.append(m)
        bpy.ops.object.transform_apply(scale=True)
        if bevel:
            md = o.modifiers.new("bv", "BEVEL")
            md.width, md.segments = bevel, 3
        return o

    mv = p["material"] > 0.5
    floor = mat("floor", (0.45, 0.30, 0.18, 1), 0.5, 0.25 if mv else 0.0)
    wall = mat("wall", (0.85, 0.82, 0.76, 1), 0.9)
    fab = mat("fabric", (0.35, 0.42, 0.5, 1), 0.9, 0.1 if mv else 0.0)
    box("floor", (0, 0, -0.025), (4.2, 3.6, 0.05), floor)
    box("wall_b", (0, 1.8, 1.25), (4.2, 0.05, 2.5), wall)
    box("wall_l", (-2.1, 0, 1.25), (0.05, 3.6, 2.5), wall)
    s = 1.0 if p["scale"] > 0.5 else 1.35  # 결함: 소파가 비실사 스케일
    gap = 0.0 if p["contact"] > 0.5 else 0.06  # 결함: 바닥에서 떠 있음
    bv = 0.04 if p["detail"] > 0.5 else 0.0
    box("sofa", (0, 0.9, 0.22 * s + gap), (1.9 * s, 0.85 * s, 0.44 * s), fab, bv)
    box("sofa_back", (0, 1.28, 0.55 * s + gap), (1.9 * s, 0.18 * s, 0.5 * s), fab, bv)
    for i in range(3 if p["detail"] > 0.5 else 1):
        bpy.ops.mesh.primitive_cube_add(location=(-0.55 + 0.55 * i, 1.05, 0.62 * s + gap),
                                        rotation=(0.15 * i, 0.1, 0.25 * (i - 1)))
        c = bpy.context.object
        c.scale = (0.2, 0.06, 0.2)
        c.data.materials.append(mat(f"cush{i}", (0.8 - 0.2 * i, 0.6, 0.45, 1), 0.95, 0.1 if mv else 0.0))
        bpy.ops.object.transform_apply(scale=True)
        if p["detail"] > 0.5:
            md = c.modifiers.new("bv", "BEVEL")
            md.width, md.segments = 0.05, 4
            md = c.modifiers.new("ss", "SUBSURF")
            md.levels = 2
            bpy.ops.object.shade_smooth()
    bpy.ops.object.light_add(type="AREA", location=(-2.0, 0.2, 1.6))
    L = bpy.context.object
    L.data.energy, L.data.size = (120 if p["light"] > 0.5 else 1500), 1.6
    L.rotation_euler = (0, math.radians(-90), 0)
    L.data.color = (1.0, 0.86, 0.7) if p["light"] > 0.5 else (1, 1, 1)
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.55, 0.62, 0.75, 1)
    bg.inputs[1].default_value = 0.12 if p["light"] > 0.5 else 1.5
    if p["contact"] > 0.5:  # 접촉 그림자 보강
        box("ao_plate", (0, 0.9, 0.003), (1.7 * s, 0.7 * s, 0.006), mat("ao", (0.02, 0.02, 0.02, 1), 1.0))
    cams = {
        "front": ((0, -2.6, 1.2), (0, 1.0, 0.45), 32),
        "iso": ((2.6, -1.8, 1.5), (0, 1.0, 0.4), 30),
        "macro": ((0.5, 0.1, 0.75), (0.1, 1.05, 0.45), 50),
        "light": ((-1.4, -1.2, 1.0), (-1.0, 0.8, 0.6), 28),
    }
    for name, (pos, tgt, lens) in cams.items():
        bpy.ops.object.camera_add(location=pos)
        cam = bpy.context.object
        cam.data.lens = lens
        cam.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        sc.camera = cam
        sc.render.filepath = os.path.join(out_dir, f"view_{name}.png")
        bpy.ops.render.render(write_still=True)


# ───────────────────────── 채점 ─────────────────────────
def _prompt():
    items = "\n".join(f'- "{k}": {v} (0~2, 소수 1자리)' for k, v in RUBRIC.items())
    return ("너는 3D 실사 렌더 검수자다. 4장 순서: 정면·45°아이소·재질클로즈업·광원대비. 한국 아파트 실사 기준으로 엄격히 채점하라.\n"
            f"항목:\n{items}\n"
            '출력은 JSON 한 개만: {"scores":{"scale":x,...},"defects":{"scale":"한 줄 결함",...}}')


def _gemini_vision(paths):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from studio import gemini_text as gm
    k = gm.api_key()
    if not k:
        raise RuntimeError("Gemini 키 없음")
    parts = [{"text": _prompt()}] + [
        {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(Path(p).read_bytes()).decode()}} for p in paths]
    last = None
    for model in ("gemini-3.5-flash-lite", "gemini-2.5-flash-lite"):
        body = {"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}}
        req = urllib.request.Request(gm.GEMINI_API.format(model=model), data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": k})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                j = json.loads(r.read())
            d = json.loads(j["candidates"][0]["content"]["parts"][0]["text"])
            sc = {x: max(0.0, min(2.0, float(d["scores"][x]))) for x in RUBRIC}
            return {"scores": sc, "defects": d.get("defects", {}), "critic": f"gemini:{model}"}
        except Exception as e:  # 키·본문은 출력하지 않는다
            last = type(e).__name__
    raise RuntimeError(f"Gemini 비전 실패({last})")


def _heuristic(paths):
    """오프라인 폴백: 이미지 지표(노출·대비·질감·접촉부 어두움). 신뢰도 낮음."""
    import numpy as np
    from PIL import Image

    def lum(p):
        return np.asarray(Image.open(p).convert("L"), dtype=float) / 255.0
    f, iso, macro, lt = (lum(p) for p in paths)
    mean = float(np.mean([f.mean(), iso.mean(), lt.mean()]))
    contrast = float(np.mean([f.std(), iso.std(), lt.std()]))
    gy, gx = np.gradient(macro)
    tex = float(np.mean(np.abs(gx) + np.abs(gy)))
    lap = float(np.var(np.gradient(gx)[1] + np.gradient(gy)[0]))
    band = f[int(f.shape[0] * 0.62):int(f.shape[0] * 0.72), :]
    base_dark = float(band.min())
    clip = float(np.mean(f > 0.97))

    def cl(v):
        return round(max(0.0, min(2.0, v)), 1)
    sc = {
        "light": cl(2 - abs(mean - 0.38) * 6 - clip * 6 + min(contrast, 0.25) * 2),
        "material": cl(tex * 60),
        "detail": cl(lap * 4000 + tex * 20),
        "contact": cl(2.2 - base_dark * 3),
        "scale": 1.0,  # 비율은 지표로 판정 불가 → 중립
    }
    d = {"scale": "휴리스틱 판정 불가(중립 1.0)"}
    for k, msg in (("contact", "접촉부 어두움 부족"), ("material", "재질 질감 변화 부족"),
                   ("detail", "표면 디테일/모서리 부족"), ("light", "노출·대비 부적절")):
        d[k] = msg if sc[k] < 1.5 else ""
    return {"scores": sc, "defects": d, "critic": "heuristic(offline,낮은 신뢰)"}


def score(paths, offline=False):
    if not offline:
        try:
            return _gemini_vision(paths)
        except Exception as e:
            print(f"[critic] 비전 LLM 불가 → 휴리스틱 폴백(고지): {e}")
    r = _heuristic(paths)
    r["fallback_notice"] = "비전 LLM 불가로 오프라인 휴리스틱 채점(Claude 폴백은 자동 호출 안 함)"
    return r


# ───────────────────────── 루프 ─────────────────────────
def render_round(scene, params, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [BLENDER, "-b", "-P", str(scene), "--", "--params", json.dumps(params), "--out", str(out_dir)]
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    paths = [out_dir / f"view_{v}.png" for v in VIEWS]
    if not all(p.is_file() for p in paths):
        raise RuntimeError(f"렌더 실패 rc={r.returncode}: {(r.stdout + r.stderr)[-400:]}")
    return paths, round(time.time() - t0, 1)  # 서브프로세스 종료 = VRAM 반환


def apply_fixes(params, scores, k=3):
    worst = [w for w in sorted(RUBRIC, key=lambda x: scores[x])[:k] if scores[w] < 2.0]
    new = dict(params)
    for w in worst:
        new.update(FIXES[w])
    return new, worst


def contact_sheet(rounds, out_png, out_dir):
    from PIL import Image, ImageDraw, ImageFont
    tw, th = 320, 180
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/malgun.ttf", 16)
    except Exception:
        font = ImageFont.load_default()
    sheet = Image.new("RGB", (tw * 4 + 100, (th + 24) * len(rounds)), (20, 20, 20))
    dr = ImageDraw.Draw(sheet)
    for ri, rd in enumerate(rounds):
        y = ri * (th + 24)
        dr.text((6, y + 70), f"R{rd['round']}\n{rd['total']}/10", fill=(255, 220, 90), font=font)
        for vi, v in enumerate(VIEWS):
            im = Image.open(Path(out_dir) / f"R{rd['round']}" / f"view_{v}.png").convert("RGB").resize((tw, th))
            sheet.paste(im, (100 + vi * tw, y + 22))
            dr.text((100 + vi * tw + 4, y + 2), VIEW_KO[v], fill=(200, 200, 200), font=font)
    sheet.save(out_png)


def loop(scene, out_dir, offline=False):
    out_dir = Path(out_dir)
    params, rounds, stop = dict(INIT_PARAMS), [], f"최대 {MAX_ROUNDS}라운드 종료"
    stall, prev_w = 0, None
    for n in range(1, MAX_ROUNDS + 1):
        paths, secs = render_round(scene, params, out_dir / f"R{n}")
        s = score(paths, offline)
        total = round(sum(s["scores"].values()), 1)
        rd = {"round": n, "params": params, "scores": s["scores"], "total": total, "defects": s["defects"],
              "critic": s["critic"], "render_secs": secs}
        if "fallback_notice" in s:
            rd["fallback_notice"] = s["fallback_notice"]
        rounds.append(rd)
        print(f"[R{n}] {total}/10 {s['scores']} ({s['critic']})")
        if total >= TARGET:
            stop = f"목표 {TARGET} 도달"
            break
        # 동일 결함 정체: 직전 라운드의 최하위 항목이 이번에도 최하위이고 점수가 오르지 않음
        w0 = min(RUBRIC, key=lambda x: s["scores"][x])
        if n >= 2 and w0 == prev_w and s["scores"][w0] <= rounds[-2]["scores"][w0] + 0.05:
            stall += 1
        else:
            stall = 0
        prev_w = w0
        if stall >= STALL_LIMIT:
            stop = f"동일 결함({w0}) 개선 없음 반복 → 중단 보고"
            break
        new, worst = apply_fixes(params, s["scores"])
        rd["next_fixes"] = worst
        if not worst or new == params:
            stop = "더 고칠 항목 없음/수정안 소진"
            break
        params = new
        time.sleep(2)  # 라운드 간 쿨다운(GPU 열)
    out_dir.mkdir(parents=True, exist_ok=True)
    result = {"target": TARGET, "max_rounds": MAX_ROUNDS, "stop_reason": stop, "rounds": rounds,
              "trend": [r["total"] for r in rounds]}
    (out_dir / "scores.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    contact_sheet(rounds, out_dir / "trend_sheet.png", out_dir)
    return result


# ───────────────────── 블라인드 Spot the real one ─────────────────────
SPOT_OUT = r"D:\shorts_preview\critic_spot_real_test"
OLLAMA_CHAT = "http://127.0.0.1:11434/api/chat"
SPOT_VLM = "qwen3-vl:8b"
SPOT_PROMPT = (
    "Two photos, A (left) and B (right). Exactly one is a real photograph; the other is a 3D render.\n"
    "Answer in JSON only: {\"real\":\"A\"|\"B\",\"confidence\":0-1,\"fake_tells\":["
    "{\"category\":\"light_shadow\"|\"material_roughness\"|\"geometry_proportion_props\",\"reason\":\"...\","
    "\"blender_fix\":\"concrete numeric Blender change, e.g. 'Sun strength 3.0->2.2, Roughness 0.35->0.55'\"}"
    " (exactly 3, one per category)],\"only_minor_flaws_left\":true|false}"
)


def blind_pair(ref, render, seed, out_png, h=540):
    """무작위 좌/우 배치 합성(파일명·라벨 없음). 반환: render 가 놓인 쪽('A'|'B')."""
    import random
    from PIL import Image
    side = random.Random(seed).choice(["A", "B"])
    ims = [Image.open(p).convert("RGB") for p in ((render, ref) if side == "A" else (ref, render))]
    ims = [im.resize((int(im.width * h / im.height), h)) for im in ims]
    sheet = Image.new("RGB", (sum(i.width for i in ims) + 12, h), (0, 0, 0))
    x = 0
    for im in ims:
        sheet.paste(im, (x, 0))
        x += im.width + 12
    Image.new("RGB", (1, 1))  # no metadata carried over
    sheet.save(out_png, quality=92)
    return side


def _parse_json(txt):
    txt = txt.strip()
    a, b = txt.find("{"), txt.rfind("}")
    return json.loads(txt[a:b + 1])


def _ollama_unload():
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=json.dumps(
            {"model": SPOT_VLM, "keep_alive": 0}).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30).read()
    except Exception:
        pass


def _spot_vlm(png):
    img = base64.b64encode(Path(png).read_bytes()).decode()
    try:
        body = {"model": SPOT_VLM, "stream": False, "think": False, "format": "json", "keep_alive": 0,
                "options": {"temperature": 0.1, "num_ctx": 8192},
                "messages": [{"role": "user", "content": SPOT_PROMPT, "images": [img]}]}
        req = urllib.request.Request(OLLAMA_CHAT, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            return _parse_json(json.loads(r.read())["message"]["content"]), f"ollama:{SPOT_VLM}"
    except Exception as e:
        print(f"[spot] 로컬 비전 불가({type(e).__name__}) → 무료 Gemini 폴백")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from studio import gemini_text as gm
    k = gm.api_key()
    if not k:
        raise RuntimeError("로컬 비전·Gemini 키 모두 불가")
    body = {"contents": [{"parts": [{"text": SPOT_PROMPT}, {"inline_data": {"mime_type": "image/png", "data": img}}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}}
    req = urllib.request.Request(gm.GEMINI_API.format(model="gemini-2.5-flash-lite"), data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": k})
    with urllib.request.urlopen(req, timeout=90) as r:
        j = json.loads(r.read())
    return _parse_json(j["candidates"][0]["content"]["parts"][0]["text"]), "gemini:2.5-flash-lite"


def spot_real(ref, renders, out_dir, seed=None, max_rounds=3, trials=2):
    """라운드마다 render 후보 1장씩(renders 순서) 판정. trials=2 면 좌우를 뒤집어 위치 편향 상쇄.
    종료: 라운드 정답률이 50% 이하(구분 불가) | 연속 오판 | '사소한 흠만 남음' | max_rounds."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    seed = int(time.time()) % 100000 if seed is None else seed
    rounds, stop = [], f"최대 {max_rounds}라운드 종료"
    _ollama_unload()
    try:
        for n, render in enumerate(list(renders)[:max_rounds], 1):
            tr = []
            for t in range(trials):
                png = out_dir / f"R{n}_t{t + 1}_AB.jpg"
                side = blind_pair(ref, render, seed + n * 10 + t, png)
                if t == 1 and tr and tr[0]["render_side"] == side:  # 두 번째는 반드시 반대편
                    side = blind_pair(ref, render, seed + n * 10 + t + 1, png)
                v, critic = _spot_vlm(png)
                guess = str(v.get("real", "")).strip().upper()[:1]
                tr.append({"seed": seed + n * 10 + t, "render_side": side, "real_guess": guess,
                           "caught": guess in ("A", "B") and guess != side,  # 렌더를 가짜로 정확히 지목
                           "confidence": v.get("confidence"), "fake_tells": v.get("fake_tells", []),
                           "only_minor_flaws_left": bool(v.get("only_minor_flaws_left")), "critic": critic,
                           "sheet": png.name})
            acc = sum(x["caught"] for x in tr) / len(tr)
            rd = {"round": n, "render": str(render), "caught_rate": acc, "trials": tr}
            rounds.append(rd)
            print(f"[spot R{n}] 들킴 {acc:.0%} ({tr[0]['critic']})")
            if all(x["only_minor_flaws_left"] for x in tr):
                stop = "사소한 흠만 남음 판정"
                break
            if acc <= 0.5 and n >= 1 and len(tr) > 1:
                stop = "블라인드 판별이 50:50 혼동 수준 → 조기 종료"
                break
            if n >= 2 and rounds[-2]["caught_rate"] <= 0.5 and acc <= 0.5:
                stop = "연속 오판"
                break
    finally:
        _ollama_unload()
    res = {"mode": "spot-real", "ref": str(ref), "seed": seed, "max_rounds": max_rounds, "stop_reason": stop,
           "rounds": rounds, "next_round_fixes": [f for x in (rounds[-1]["trials"] if rounds else []) for f in x["fake_tells"]]}
    (out_dir / "spot_real.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    if rounds:
        from PIL import Image
        Image.open(out_dir / rounds[-1]["trials"][0]["sheet"]).save(out_dir / "compare_sheet.jpg", quality=92)
    return res


def telegram(png, caption):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import telegram_notify as tn
    a, cid = tn._creds()
    if not a or not cid:
        return False
    body, ct = tn._multipart({"chat_id": cid, "caption": caption[:1000]}, "photo", Path(png))
    req = urllib.request.Request(tn.API.format(token=a, method="sendPhoto"), data=body, headers={"Content-Type": ct})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return bool(json.loads(r.read()).get("ok"))
    except Exception:
        return False


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", nargs="?", default="demo", choices=["demo", "run"])
    ap.add_argument("--mode", dest="kind", default="critic", choices=["critic", "spot-real"])
    ap.add_argument("--ref")
    ap.add_argument("--render", nargs="+")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--max-rounds", type=int, default=3)
    ap.add_argument("--scene")
    ap.add_argument("--out", default=OUT_DEFAULT)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--no-telegram", action="store_true")
    a = ap.parse_args(argv)
    if a.kind == "spot-real":
        if not a.ref or not a.render:
            ap.error("--mode spot-real 은 --ref 와 --render 필요")
        out = a.out if a.out != OUT_DEFAULT else SPOT_OUT
        r = spot_real(a.ref, a.render, out, a.seed, a.max_rounds)
        print(json.dumps(r, ensure_ascii=False, indent=2)[:3000])
        return 0
    scene = Path(__file__).resolve() if a.mode == "demo" else Path(a.scene)
    res = loop(scene, a.out, a.offline)
    cap = f"블렌더 채점 루프: {' → '.join(str(t) for t in res['trend'])} /10 · {res['stop_reason']}"
    print(cap)
    if not a.no_telegram:
        print("telegram:", telegram(Path(a.out) / "trend_sheet.png", cap))
    return 0


if __name__ == "__main__":
    if INSIDE:  # blender -b -P 로 불린 경우: 데모 씬 렌더
        argv = sys.argv[sys.argv.index("--") + 1:]
        _demo_scene(json.loads(argv[argv.index("--params") + 1]), argv[argv.index("--out") + 1])
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        sys.exit(main(sys.argv[1:]))
