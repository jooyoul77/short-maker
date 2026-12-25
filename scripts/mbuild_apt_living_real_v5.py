"""거실 3D v5 — 주열님 아트 디렉팅 3대 수정 (로컬 전용·업로드 금지). v4 위에 얹는다.

 1) 안락의자: 카펫 위로 완전히 올리고(다리 4개 모두 카펫 윗면 z 밀착) 창 쪽 커튼·테이블에 안 가리게 각도·위치·카메라 미세 조정
 2) 카펫: 실제 두께 22mm + 모서리 라운드 + 다리 밑/카펫 가장자리용 2차 접촉 AO(Distance 0.10)
 3) 전등: 갓 발광은 '실제 광원'과 짝 — 2700K 포인트+위/아래 스폿(벽·천장에 번짐·감쇠), 갓 그림자 차단 해제. 빛 없는 가짜 발광 금지
런처: python scripts/mbuild_apt_living_real_v5.py still [--samples 256] [--light afternoon] [--telegram]
산출: D:\\shorts_preview\\apt_living_v5\\ {living_v5_hero.png, apt_living_v4_vs_v5.jpg, _report.json}
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mbuild_apt_living_real_v4 as P  # noqa: E402
import mbuild_apt_living_real_v2 as V  # noqa: E402
import mbuild_studio_rooms_v1 as R  # noqa: E402

INSIDE = P.INSIDE
ROOT = P.ROOT
OUT = r"D:\shorts_preview\apt_living_v5"
V4_HERO = r"D:\shorts_preview\apt_living_v4\living_v4_hero.png"
RUG_T = 0.022                      # 카펫 두께 22mm
RUG_BOX = ((-0.6, 0.85), (3.7, 2.0))   # (cx, cy), (w, d) — 안락의자·커피테이블 다리 전부 포함, 소파(y≥1.95)는 밖
LAMP_K = (1.0, 0.66, 0.36)         # 2700K 부근
AO2_DIST, AO2_MIX = 0.10, 0.85
DL_CONE_DEG, DL_BLEND, DL_GAIN = 50, 0.45, 4.0
SCONCES = ((-2.0, 2.77, 1), (-0.4, 2.77, 1), (0.9, 2.77, 1))   # (x, y, _) 북벽 스콘스 3개
SCONCE_Z, SCONCE_W, SCONCE_CONE_DEG, SCONCE_BLEND = 1.75, 450, 55, 0.5
PLACE_FIX = {"ArmChair_01": (-1.8, 0.42, RUG_T, 64, 1.0), "coffee_table_round_01": (-0.2, 0.95, RUG_T, 0, 0.68)}
V.CAM.update(pos=(1.55, -1.75, 1.35), tgt=(-0.35, 1.5, 0.62))


def patch_place():
    V.PLACE[:] = [(a, PLACE_FIX.get(a, p)) for a, p in V.PLACE]
    # potted_plant_04 는 TOP:coffee 로 자동 추종, 화분 위치 x/y 만 테이블 중심으로
    V.PLACE[:] = [(a, ((-0.2, 0.95) + tuple(p[2:])) if a == "potted_plant_04" else p) for a, p in V.PLACE]


def room_v5(k, light, tone, props):
    import bpy
    patch_place()
    for o in list(bpy.data.objects):                       # v2 의 14mm 러그 제거(두께·크기 교체)
        if o.type == 'MESH' and any(ms and ms.name.startswith("rug2") for ms in o.data.materials): bpy.data.objects.remove(o, do_unlink=True)
    info = _orig_room(k, light, tone, props)
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and any(ms and ms.name.startswith("rug2") for ms in o.data.materials) and o.name != "rug_v5":
            bpy.data.objects.remove(o, do_unlink=True)
    (cx, cy), (w, d) = RUG_BOX
    rug = k.box((cx, cy, RUG_T / 2), (w, d, RUG_T), bpy.data.materials["rug2"], 0.009); rug.name = "rug_v5"
    # 전등: 갓 발광 + 실제 광원(그림자 차단 해제) + 위/아래 스폿으로 벽·천장 번짐
    lamp_xy = (-1.1, 2.1)
    for o in bpy.data.objects:
        if o.type == 'MESH' and any(ms and ms.name == "shade" for ms in o.data.materials):
            o.visible_shadow = False
            for ms in o.data.materials:
                if ms.name == "shade":
                    bs = ms.node_tree.nodes["Principled BSDF"]; bs.inputs["Emission Color"].default_value = (*LAMP_K, 1)
                    bs.inputs["Emission Strength"].default_value = 2.2
        if o.type == 'LIGHT' and o.data.type == 'POINT' and abs(o.location.x + 1.1) < 0.01 and abs(o.location.y - 2.1) < 0.01:
            o.data.color = LAMP_K; o.data.energy = 160; o.data.shadow_soft_size = 0.12
    for sgn, name in ((1, "up"), (-1, "down")):
        sp = k.light('SPOT', (lamp_xy[0], lamp_xy[1], 1.5 + sgn * 0.14), 100, LAMP_K)
        sp.rotation_euler = (0 if sgn > 0 else math.pi, 0, 0); sp.data.spot_size = math.radians(110); sp.data.spot_blend = 1.0; sp.data.shadow_soft_size = 0.1
    ceiling_wall_cones(k, bpy)
    return info


def ceiling_wall_cones(k, bpy):
    """천장 매입등·벽 스콘스 = 아래로 향한 실제 SPOT(2700K). 부채꼴 빛줄기·벽/바닥 스캘럽·감쇠가 보이게.
    무방향 포인트 대신 원뿔(spot_size)+부드러운 가장자리(blend)+역제곱 감쇠. 발광 메시는 보조일 뿐, 빛은 SPOT 이 낸다."""
    for o in bpy.data.objects:                                   # v2 다운라이트(z≈2.37) → 좁은 원뿔로 재조정
        if o.type == 'LIGHT' and o.data.type == 'SPOT' and abs(o.location.z - 2.37) < 0.01:
            o.data.color = LAMP_K; o.data.spot_size = math.radians(DL_CONE_DEG); o.data.spot_blend = DL_BLEND
            o.data.energy *= DL_GAIN; o.data.shadow_soft_size = 0.03; o.rotation_euler = (0, 0, 0)   # 정확히 아래(-Z)
    mat = k.mat("sconce_v5", (0.92, 0.9, 0.86), 0.45)
    glow = k.mat("sconce_glow_v5", (1, 1, 1), 1, emit=LAMP_K, st=3.0)
    for (x, y, wy) in SCONCES:                                   # 벽(y=±2.8)에 붙은 스콘스: 몸통+하향 개구부
        sgn = 1 if y > 0 else -1
        k.box((x, y, SCONCE_Z), (0.10, 0.05, 0.22), mat, 0.01)                  # 벽 마운트 몸통
        k.cyl((x, y - sgn * 0.075, SCONCE_Z - 0.105), 0.045, 0.012, glow, v=24)     # 아래 개구부(발광 원판)
        sp = k.light('SPOT', (x, y - sgn * 0.075, SCONCE_Z - 0.115), SCONCE_W, LAMP_K)
        sp.rotation_euler = (0, 0, 0)                                           # 아래로
        sp.data.spot_size = math.radians(SCONCE_CONE_DEG); sp.data.spot_blend = SCONCE_BLEND; sp.data.shadow_soft_size = 0.03
        sp.data.use_custom_distance = False


def apply_v5(sc):
    import bpy
    P._apply_v4(sc)
    n = 0
    for m in bpy.data.materials:
        if not m.use_nodes or not (m.name.startswith("floor2") or m.name.startswith("rug2")): continue
        nt = m.node_tree; bs = next((x for x in nt.nodes if x.type == 'BSDF_PRINCIPLED'), None)
        if bs is None or not bs.inputs["Base Color"].links: continue
        src = bs.inputs["Base Color"].links[0].from_socket
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = AO2_DIST; ao.samples = 16
        nt.links.new(src, ao.inputs["Color"])
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = 'RGBA'; mx.inputs["Factor"].default_value = AO2_MIX
        nt.links.new(src, mx.inputs["A"]); nt.links.new(ao.outputs["Color"], mx.inputs["B"]); nt.links.new(mx.outputs["Result"], bs.inputs["Base Color"]); n += 1
    print("V5 contact AO materials", n)


_orig_room = V.room_living_v2
P._apply_v4 = P.apply_v4_tweaks
P.apply_v4_tweaks = apply_v5
V.room_living_v2 = room_v5


def launcher(argv):
    import shutil
    import subprocess
    samples = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 256
    light = argv[argv.index("--light") + 1] if "--light" in argv else "afternoon"
    res = argv[argv.index("--res") + 1] if "--res" in argv else "2560x1440"
    R.K.ASSETS = R.ASSETS
    cfg = json.load(open(os.path.join(HERE, "configs", "studio_rooms_v1.json"), encoding="utf-8")); cfg["assets"] = R.K.fetch_assets()
    os.makedirs(OUT, exist_ok=True); tmp = os.path.join(OUT, "_tmp"); os.makedirs(tmp, exist_ok=True)
    run_cfg = os.path.join(tmp, "_run_cfg.json"); json.dump(cfg, open(run_cfg, "w", encoding="utf-8"), ensure_ascii=False)
    p = os.path.join(tmp, "v5_hero.png")
    r = subprocess.run([R.BLENDER, "-b", "-P", os.path.abspath(__file__), "--", run_cfg, p, str(samples), light, res], capture_output=True, text=True)
    print((r.stdout[-1800:] + r.stderr[-600:]).strip())
    if r.returncode != 0 or not os.path.exists(p): print("FAIL"); return 1
    rep = json.load(open(p + ".rep.json", encoding="utf-8")); rep["models"] = json.load(open(p + ".models.json", encoding="utf-8"))
    hero = os.path.join(OUT, "living_v5_hero.png"); shutil.copy(p, hero)
    if not str(rep.get("compositor")).startswith("compositor"): P.curve_pil(hero)
    rep["gap_max_mm"] = max(abs(m["gap_to_support_mm"]) for m in rep["models"]); rep.update(samples=samples, light=light, res=res, rug_mm=RUG_T * 1000)
    json.dump(rep, open(os.path.join(OUT, "_report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    from PIL import Image, ImageDraw, ImageFont
    try: ft = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 44)
    except Exception: ft = ImageFont.load_default()
    W, H = 1600, 900; im = Image.new("RGB", (W * 2, H), (15, 15, 15))
    if os.path.exists(V4_HERO): im.paste(Image.open(V4_HERO).convert("RGB").resize((W, H)), (0, 0))
    im.paste(Image.open(hero).convert("RGB").resize((W, H)), (W, 0)); dr = ImageDraw.Draw(im)
    for x, tx in ((24, "v4 (의자 떠 보임·가짜 발광)"), (W + 24, "v5 (카펫 22mm·접촉AO·2700K 실광원)")):
        dr.text((x, 20), tx, font=ft, fill=(255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0))
    cmp_ = os.path.join(OUT, "apt_living_v4_vs_v5.jpg"); im.save(cmp_, quality=90)
    shutil.rmtree(tmp, ignore_errors=True); print("OUT", hero, cmp_, "gap_max_mm", rep["gap_max_mm"])
    if "--telegram" in argv:
        sys.path.insert(0, os.path.join(ROOT, "tools")); import telegram_notify as tn, urllib.request
        from pathlib import Path
        tok, cid = tn._creds()
        cap = f"apt_living v4 vs v5 (로컬 전용·업로드 없음)\n카펫 22mm·접촉AO·2700K 실광원 / 지지면 최대 간극 {rep['gap_max_mm']}mm"
        body, ct = tn._multipart({"chat_id": cid, "caption": cap}, "photo", Path(cmp_))
        rq = urllib.request.Request(tn.API.format(token=tok, method="sendPhoto"), data=body, headers={"Content-Type": ct})
        print("telegram", urllib.request.urlopen(rq, timeout=60).status)
    return 0


if __name__ == "__main__":
    if INSIDE:
        a = sys.argv[sys.argv.index("--") + 1:]; w, h = a[4].split("x")
        P.render_v3(json.load(open(a[0], encoding="utf-8")), a[1], int(a[2]), a[3], (int(w), int(h)))
    else:
        sys.exit(launcher(sys.argv[1:] or ["still"]))
