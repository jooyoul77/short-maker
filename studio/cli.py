"""short-maker studio — Phase 1 CLI.   실행:  python -m studio.cli <명령> --kit mop

명령: doctor init prompts image clip tts align proxy build render validate all
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from studio.core.paths import DEFAULT_SCRIPT, ROOT, STUDIO, KitPaths

FONT_WIN = Path(r"C:\Windows\Fonts\malgun.ttf")
FONT_ALT = ["/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/System/Library/Fonts/AppleSDGothicNeo.ttc"]


# --------------------------------------------------------------------- doctor
def _ok(name, detail): return (name, "OK", detail, False)
def _warn(name, detail): return (name, "WARN", detail, False)
def _fail(name, detail, comfy=False): return (name, "FAIL", detail, comfy)


def check_python():
    v = sys.version_info
    in_venv = Path(sys.prefix).resolve() == (STUDIO / ".venv").resolve()
    ver = f"{v.major}.{v.minor}.{v.micro}"
    if not (v.major == 3 and 11 <= v.minor <= 12):
        return _fail("Python / venv", f"Python {ver} (필요: 3.11~3.12), venv={'예' if in_venv else '아니오'}")
    if not in_venv:
        return _fail("Python / venv", f"Python {ver}, sys.prefix={sys.prefix} (studio\\.venv 아님: "
                                      f"`py -3.12 -m venv studio\\.venv` 후 활성화)")
    return _ok("Python / venv", f"Python {ver}, studio\\.venv")


def check_ffmpeg():
    from studio.pipeline import ffmpeg as ff
    try:
        ff.ensure_tools()
    except ff.FFmpegError as e:
        return _fail("FFmpeg", str(e))
    ver = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, encoding="utf-8",
                         errors="replace").stdout.splitlines()[0]
    flt = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stdout
    has_ass = any(" ass " in l for l in flt.splitlines())
    has_sub = any(" subtitles " in l for l in flt.splitlines())
    if not (has_ass and has_sub):
        return _fail("FFmpeg", f"{ver[:40]} — ass/subtitles 필터 없음 (essentials 빌드). gyan.dev full 빌드로 재설치")
    return _ok("FFmpeg", f"{ver[:48]} · ass,subtitles 필터 OK")


def check_font():
    if FONT_WIN.exists():
        return _ok("폰트", str(FONT_WIN))
    alt = next((f for f in FONT_ALT if Path(f).exists()), None)
    if alt:
        return _fail("폰트", f"{FONT_WIN} 없음 (이 PC는 Windows가 아님 — 대체 폰트 {Path(alt).name} 만 있음)")
    return _fail("폰트", f"{FONT_WIN} 없음")


def _comfy_get(path):
    import urllib.request
    with urllib.request.urlopen("http://127.0.0.1:8188" + path, timeout=4) as r:
        return json.loads(r.read())


def check_comfy():
    try:
        s = _comfy_get("/system_stats")
    except Exception as e:
        return _fail("ComfyUI", f"127.0.0.1:8188 연결 실패 ({type(e).__name__}) — run_nvidia_gpu.bat 로 띄우세요", True)
    gpu = ", ".join(d.get("name", "?") for d in s.get("devices", []))
    if "4070" not in gpu:
        return _warn("ComfyUI", f"연결 OK, GPU={gpu or '알 수 없음'} (RTX 4070 아님)")
    return _ok("ComfyUI", f"연결 OK, GPU={gpu}")


def check_comfy_models():
    try:
        info = json.dumps(_comfy_get("/object_info/CheckpointLoaderSimple")) + json.dumps(
            _comfy_get("/object_info/UNETLoader"))
    except Exception as e:
        return _fail("ComfyUI 모델", f"ComfyUI 응답 없음 ({type(e).__name__})", True)
    low = info.lower()
    flux, ltx = "flux1-schnell" in low, "ltx" in low
    if flux and ltx:
        return _ok("ComfyUI 모델", "FLUX schnell + LTX 확인")
    miss = [n for n, ok in (("FLUX schnell", flux), ("LTX-Video", ltx)) if not ok]
    return _fail("ComfyUI 모델", "없음: " + ", ".join(miss), True)


def check_whisper():
    try:
        from studio.core.cuda_dlls import enable_nvidia_dlls
        enable_nvidia_dlls()
        import ctranslate2
        import faster_whisper  # noqa: F401
    except ImportError as e:
        return _fail("faster-whisper", f"import 실패: {e} (pip install -r studio\\requirements.txt)")
    n = ctranslate2.get_cuda_device_count()
    if n > 0:
        return _ok("faster-whisper", f"CUDA 장치 {n}개 인식 (large-v3 int8_float16 사용)")
    return _warn("faster-whisper", "CUDA 인식 실패 -> CPU(int8) 폴백으로 동작 (느리지만 파이프라인은 돈다)")


def check_edge_tts():
    try:
        import asyncio
        import edge_tts
        voices = asyncio.run(edge_tts.list_voices())
    except ImportError:
        return _fail("edge-tts", "pip install -U edge-tts (>=7.3.1)")
    except Exception as e:
        return _fail("edge-tts", f"목소리 목록 조회 실패: {type(e).__name__}: {str(e)[:90]}")
    ko = [v["ShortName"] for v in voices if v.get("Locale") == "ko-KR"]
    want = {"ko-KR-SunHiNeural", "ko-KR-InJoonNeural", "ko-KR-HyunsuMultilingualNeural"}
    have = want & set(ko)
    if len(have) >= 3:
        return _ok("edge-tts", f"ko-KR 3종 확인 ({len(ko)}개 중)")
    return _fail("edge-tts", f"ko-KR 목소리 {len(ko)}개, 기대 3종 중 {len(have)}개만 확인")


def check_disk():
    free = shutil.disk_usage(ROOT).free / 1024**3
    if free >= 40:
        return _ok("디스크", f"여유 {free:.0f}GB (≥40GB)")
    return _fail("디스크", f"여유 {free:.1f}GB (<40GB)")


def check_path():
    if str(ROOT).isascii():
        return _ok("경로", str(ROOT))
    return _warn("경로", f"비ASCII 문자가 있습니다: {ROOT}")


def cmd_doctor(args) -> int:
    checks = [check_python, check_ffmpeg, check_font, check_comfy, check_comfy_models, check_whisper,
              check_edge_tts, check_disk, check_path]
    rows = [c() for c in checks]
    w = max(len(r[0]) for r in rows)
    lines = [f"{'검사':<{w}}  결과  상세", "-" * (w + 60)]
    for name, st, detail, _ in rows:
        lines.append(f"{name:<{w}}  {st:<4}  {detail}")
    fails = [r for r in rows if r[1] == "FAIL"]
    hard = [r for r in fails if not r[3]]
    lines.append("-" * (w + 60))
    lines.append(f"합계: OK {sum(r[1]=='OK' for r in rows)} / WARN {sum(r[1]=='WARN' for r in rows)} / "
                 f"FAIL {len(fails)} (그중 ComfyUI가 꺼져서 생긴 실패 {len(fails)-len(hard)})")
    text = "\n".join(lines)
    print(text)
    out = ROOT / "output"
    out.mkdir(exist_ok=True)
    (out / "doctor.txt").write_text(text + "\n", encoding="utf-8")
    return 1 if hard else 0


# --------------------------------------------------------------------- 단계 명령
def _probe_len(rel: str):
    from studio.pipeline import ffmpeg as ff
    p = ROOT / rel
    try:
        return ff.probe_duration(p) if p.exists() else None
    except ff.FFmpegError:
        return None


def _apply_presets(p: dict, a):
    """--preset-subtitle/--preset-export/--preset-bgm 이 있으면 project dict 에 적용한다."""
    from studio import presets
    return presets.apply_many(p, getattr(a, "preset_subtitle", None), getattr(a, "preset_export", None),
                              getattr(a, "preset_bgm", None))


def _persist_presets(a) -> None:
    """이미 있는 project.json 에 프리셋을 적용해 저장한다 (build/render/export/all/preset 용)."""
    if not any(getattr(a, k, None) for k in ("preset_subtitle", "preset_export", "preset_bgm")):
        return
    from studio.core import project as proj
    p = proj.load(a.kit)
    p, warns = _apply_presets(p, a)
    for w in warns:
        print("[경고]", w)
    proj.save(a.kit, p)
    print("프리셋 적용:", ", ".join(f"{k.split('_',1)[1]}={getattr(a,k)}" for k in
                                  ("preset_subtitle", "preset_export", "preset_bgm") if getattr(a, k, None)))


def cmd_preset(a) -> int:
    from studio import presets
    if a.list:
        for kind, items in presets.list_presets().items():
            for it in items:
                print(f"  {kind:<8} {it['id']:<20} {it['name']}")
        return 0
    try:
        _persist_presets(a)
    except presets.PresetError as e:
        print("[오류]", e)
        return 2
    return 0


def cmd_init(a) -> int:
    from studio.core import project as proj
    from studio.pipeline import scenes
    kp = KitPaths(a.kit)
    script = Path(a.script) if a.script else DEFAULT_SCRIPT
    if not script.is_absolute():
        script = ROOT / script
    tpl = getattr(a, "template", None)
    if not script.exists() and not (tpl and a.title):
        print(f"[오류] 대본 파일이 없습니다: {script}\n  (템플릿 마법사: --template product_short --title \"상품명\")")
        return 2
    beats = {}
    for b in getattr(a, "beat", None) or []:
        k, _, v = b.partition("=")
        beats[k.strip()] = v.strip()
    kp.ensure_dirs()
    existed = kp.project.exists()
    try:
        p, warns = scenes.init_project(a.kit, script, a.scenes, force=a.force, probe_len=_probe_len,
                                       template=tpl, title=a.title, beats=beats or None, product_en=a.product_en)
        p, pw = _apply_presets(p, a)
        warns += pw
        if tpl:   # Phase 23: 템플릿 기본 내보내기(앞 2.4초 컷·오버레이·효과음) — 킷에 없는 키만 채운다
            for k, v in (scenes.load_template(tpl).get("export_defaults") or {}).items():
                if k.startswith("_") or not isinstance(v, dict):
                    continue
                cur = p["export"].setdefault(k, {})
                for kk, vv in v.items():
                    cur.setdefault(kk, vv)
    except FileExistsError as e:
        print(f"[오류] {e}")
        return 2
    if existed:  # --force: 기존 파일은 .bak 으로 보관 (save가 처리)
        p["revision"] = proj.load(a.kit).get("revision", 0)
    proj.save(a.kit, p)
    if getattr(a, "template", None):
        tp = scenes.load_template(a.template)
        for sc, b in zip(p["scenes"], tp["beats"]):
            print(f"  [{b['label']}] {sc['id']} 권장 {b['seconds']}s")
    for w in warns:
        print("[경고]", w)
    print(f"kits/{a.kit}/project.json 생성: 씬 {len(p['scenes'])}개, 클립 {len(p['clips'])}개, "
          f"예상 길이 {p['meta']['duration']}s")
    for s in p["scenes"]:
        print(f"  {s['id']} ({s['est_seconds']:>4}s) {s['narration']}")
    print("다음: python -m studio.cli prompts --kit", a.kit)
    return 0


def cmd_prompts(a) -> int:
    from studio.core import project as proj
    p = proj.load(a.kit)
    drafts = [s for s in p["scenes"] if s["prompt_source"] == "draft"]
    if not drafts:
        print("draft 프롬프트가 없습니다. 모두 사람이 확정했습니다.")
        return 0
    print(f"사람이 고쳐야 하는 씬 {len(drafts)}개 (project.json의 prompt_image/prompt_i2v 를 고치고 "
          f"prompt_source 를 \"human\" 으로 바꾸세요):\n")
    for s in drafts:
        print(f"[{s['id']}] {s['narration']}\n  image: {s['prompt_image']}\n  i2v  : {s['prompt_i2v']}\n  seed : {s['seed']}\n")
    return 0


def cmd_validate(a) -> int:
    from studio.core import project as proj
    p = proj.load(a.kit)
    errs, warns = proj.validate(p, a.kit)
    for m in warns + errs:
        print(m)
    print(f"검증 결과: 오류 {len(errs)}, 경고 {len(warns)}")
    return 1 if errs else 0


def cmd_before_after(a) -> int:
    """Phase 24: 씬을 비포->애프터 빠른 컷으로 표시/해제 (이미지는 image --scene 으로 만든다)."""
    from studio.core import project as proj
    from studio.pipeline import before_after as ba
    p = proj.load(a.kit)
    if not a.scene:
        for s in p["scenes"]:
            mark = "before_after" if ba.is_ba(s) else "-"
            print(f"  {s['id']} [{mark:12}] {s['narration']}"
                  + (f"\n      before: {s.get('image_before') or '(없음)'}  after: {s.get('image_after') or '(없음)'}" if ba.is_ba(s) else ""))
        return 0
    entry = {"scene": a.scene, "mode": "off" if a.off else "before_after"}
    if a.before:
        entry["before"] = a.before
    if a.after:
        entry["after"] = a.after
    if a.cut:
        entry["cut"] = a.cut
    ids, warns = ba.apply_order(p, [entry], a.product_en)
    for w in warns:
        print("[경고]", w)
    if not ids and not a.off:
        return 2
    proj.save(a.kit, p)
    print(("해제: " if a.off else "비포->애프터 지정: ") + a.scene
          + ("" if a.off else f" -> 다음: python -m studio.cli image --kit {a.kit} --scene {a.scene}"))
    return 0


def cmd_image(a) -> int:
    from studio.pipeline import image
    from studio.pipeline import before_after as ba
    p0 = __import__("studio.core.project", fromlist=["x"]).load(a.kit)
    from studio.pipeline import real_photo as rp
    ids = [a.scene] if a.scene else [s["id"] for s in p0["scenes"]]
    rp_ids = {s["id"] for s in p0["scenes"] if rp.is_rp(s)}
    if rp_ids & set(ids):   # Phase 66: 실제 상품 사진 씬은 AI 가상 제품을 그리지 않는다
        print(f"[real_photo] 이미지 생성 건너뜀(실제 사진 씬): {', '.join(sorted(rp_ids & set(ids)))}", flush=True)
        ids = [i for i in ids if i not in rp_ids]
    ba_ids = {s["id"] for s in p0["scenes"] if ba.is_ba(s)}
    try:
        from studio.pipeline import image_gate
        gate = image_gate.enabled(False if getattr(a, "no_gate", False) else None)
        for sid in ids:
            print("생성:", image.generate(a.kit, sid), flush=True)   # before_after 씬은 before 이미지
            if gate:   # Phase 18: I2V 들어가기 전 0원 자동 검수 (OCR 글자·어두움·블러·단색) -> 불합격 컷만 seed 바꿔 재생성
                try:
                    r = image_gate.ensure_scene(a.kit, sid, max_retries=getattr(a, "gate_retries", image_gate.MAX_RETRIES),
                                                log=lambda m: print(m, flush=True))
                    print(f"  [gate] {sid} {'합격' if r['ok'] else '불합격(경고)'} (재생성 {r['retries']}회)", flush=True)
                except Exception as e:   # 검수기 오류가 파이프라인을 막지 않게
                    print(f"  [gate] 검수 건너뜀({sid}): {e}", flush=True)
            if sid in ba_ids:   # Phase 24: after 결과 이미지 (before 와 같은 seed — 검수로 seed 가 바뀌었으면 바뀐 seed)
                print("생성(after):", image.generate(a.kit, sid, variant="after"), flush=True)
    except image.ImageError as e:
        print("[오류]", e)
        return 2
    return 0


def _clip_ids(a, p0) -> list[str] | None:
    # Phase 24: before_after(물리 작동) 씬은 I2V 를 만들지 않는다 (렌더에서 비포->애프터 정지 컷으로 처리)
    from studio.pipeline import before_after as ba
    from studio.pipeline import real_photo as rp
    skip = {s["id"] for s in p0["scenes"] if ba.is_ba(s) or rp.is_rp(s)}   # Phase 66: 실사진 씬도 I2V 안 함
    if getattr(a, "all_stills", False):  # 정지컷(still) 씬만 순차 I2V — "모든 씬 I2V 일괄 생성"
        ids = []
        for c in p0["clips"]:
            if c["kind"] == "still" and c["scene_id"] not in ids:
                ids.append(c["scene_id"])
    else:
        ids = [a.scene] if a.scene else [s["id"] for s in p0["scenes"]]
    if skip & set(ids):
        print(f"[before_after/real_photo] I2V 건너뜀(비포->애프터·실사진 컷 씬):{', '.join(sorted(skip & set(ids)))}", flush=True)
    return [i for i in ids if i not in skip]


def _clip_plan(a, p0, ids, up, ch) -> None:
    """--plan: ComfyUI·GPU·파일 생성 없이 chain 매핑과 업스케일 설정만 출력한다."""
    from studio.pipeline import upscale
    from studio.core.paths import KitPaths
    kp = KitPaths(a.kit)
    tw, th = upscale.parse_target(up["target"] or f"{p0['meta']['width']}x{p0['meta']['height']}")
    if up["enabled"]:
        st = upscale.model_status(up["model"])
        dec, why = upscale.decide_engine(up["engine"], st["found"], st["comfy_ok"])
        where = f"모델 {'O(' + (st['path'] or 'ComfyUI 목록') + ')' if st['found'] else 'X'} · ComfyUI {'O' if st['comfy_ok'] else 'X(연결 실패)'}"
        up_s = f"on(engine={up['engine']}→{dec}, model={up['model']}, target={tw}x{th}, when={up['when']})"
        print(f"[plan] kit={a.kit} chain={'on(scenes: ' + (','.join(ch['scenes']) or 'all') + ')' if ch['enabled'] else 'off'} upscale={up_s}")
        print(f"[plan] esrgan 가능: {where} -> {why}")
    else:
        print(f"[plan] kit={a.kit} chain={'on(scenes: ' + (','.join(ch['scenes']) or 'all') + ')' if ch['enabled'] else 'off'} upscale=off")
    order = [c["scene_id"] for c in p0["clips"]]
    kinds = {c["scene_id"]: c["kind"] for c in p0["clips"]}
    n_chain = 0
    for sid in ids:
        i = order.index(sid) if sid in order else 0
        prev = order[i - 1] if i > 0 else None
        scope = ch["enabled"] and (not ch["scenes"] or sid in ch["scenes"])
        if not scope or prev is None:
            why = "자체 이미지 (chain 꺼짐)" if not ch["enabled"] else ("자체 이미지 (첫 컷)" if prev is None else "자체 이미지 (chain 대상 아님)")
            print(f"[plan] {sid} 입력={why}")
        elif prev in ids or (kinds.get(prev) == "video" and kp.scene_clip(prev).exists()):
            n_chain += 1
            print(f"[plan] {sid} 입력=chain:from_{prev} ({prev} 생성 후 output/{a.kit}/i2v/chain/from_{prev}.png 로 만든다)")
        else:
            print(f"[plan] {sid} 입력=자체 이미지 (chain 대상이지만 앞 클립 {prev} 이 still)")
    n_up = sum(1 for c in p0["clips"] if c["scene_id"] in ids) if up["enabled"] else 0
    print(f"[plan] 요약: 대상 {len(ids)}씬, chain 입력 {n_chain}씬, 업스케일 대상 {n_up}클립")


def cmd_clip(a) -> int:
    from studio.pipeline import i2v, upscale
    from studio.core import project as proj
    from studio.core.paths import KitPaths
    p0 = proj.load(a.kit)
    ids = _clip_ids(a, p0)
    if not ids:
        print("I2V 대상이 없습니다 (모든 씬이 이미 영상이거나 비포->애프터 씬).")
        return 0
    up = upscale.settings(p0, a.upscale_engine, a.upscale_model, a.upscale)
    ch = upscale.chain_settings(p0, a.chain, a.chain_scenes.split(",") if a.chain_scenes else None)
    if getattr(a, "plan", False):
        _clip_plan(a, p0, ids, up, ch)
        return 0
    from studio.pipeline import interp
    use_rife = getattr(a, "rife", None)
    if use_rife is None:
        use_rife = interp.settings(p0).get("enabled", False)
    kp = KitPaths(a.kit)
    order = [c["scene_id"] for c in p0["clips"]]
    chain_dir = kp.i2v / "chain"
    if ch["enabled"]:
        print("[chain] 주의: 앞 컷 마지막 프레임을 그대로 쓰므로 그 프레임이 흐리면 오염이 전파되고, 여러 컷을 잇으면 드리프트가 생깁니다. "
              "같은 공간·같은 피사체인 컷에만 --chain-scenes 로 거는 것을 권장합니다.", flush=True)
    done, failed, fresh = [], [], set()
    for n, sid in enumerate(ids, 1):
        print(f"[{n}/{len(ids)}] {sid} I2V 생성 중...", flush=True)
        print(f"@@PROGRESS {(n - 1) / len(ids):.3f}", flush=True)
        try:
            chain_img = None
            i = order.index(sid) if sid in order else 0
            prev = order[i - 1] if i > 0 else None
            if ch["enabled"] and prev and (not ch["scenes"] or sid in ch["scenes"]):
                pc = next((c for c in proj.load(a.kit)["clips"] if c["scene_id"] == prev), None)
                pf = kp.scene_clip(prev)
                if not pc or pc["kind"] != "video" or not pf.exists():
                    print(f"[chain] {sid}: 앞 클립이 still 이라 건너뜀", flush=True)
                else:
                    fr = chain_dir / f"from_{prev}.png"
                    try:
                        if prev not in fresh:    # 이번 실행에서 prev 를 만들었다면 업스케일 전 프레임이 이미 있다. 아니면 기존 클립에서 뽑는다
                            upscale.last_frame(KitPaths.rel(pf), KitPaths.rel(fr))
                        chain_img = KitPaths.rel(fr)
                        print(f"[chain] {sid} ← {chain_img}", flush=True)
                    except Exception as e:
                        print(f"[chain] {sid}: 마지막 프레임 사용 불가({e}) -> 자체 이미지", flush=True)
            print("생성:", i2v.generate(a.kit, sid, a.width, a.height, a.length, a.strength, image=chain_img), flush=True)
            upscale.invalidate(a.kit, sid)          # 새 클립이므로 옛 업스케일 태그 무효화
            if ch["enabled"]:                       # 다음 컷용 마지막 프레임: 업스케일·보간 '전' 결과에서 뽑는다
                try:
                    fr = chain_dir / f"from_{sid}.png"
                    fr.unlink(missing_ok=True)
                    upscale.last_frame(KitPaths.rel(kp.scene_clip(sid)), KitPaths.rel(fr))
                    fresh.add(sid)
                except Exception as e:
                    print(f"[chain] {sid}: 마지막 프레임 추출 실패({e})", flush=True)
            if up["enabled"]:
                try:
                    r = upscale.run(a.kit, [sid], up["engine"], up["model"], up["target"], log=lambda m: print(m, flush=True))
                    for s_, why in r["failed"]:
                        print(f"  [upscale] {s_} 실패(원본 유지): {why}", flush=True)
                except Exception as e:             # 업스케일 실패가 I2V 전체를 막지 않는다
                    print(f"  [경고] 업스케일 실패(원본 유지): {type(e).__name__}: {e}", flush=True)
            if use_rife:
                r = interp.run(a.kit, [sid], log=lambda m: print(m, flush=True))
                if r["skipped"] and not r["done"]:
                    print("  [interp] 건너뜀:", r["skipped"], flush=True)
            done.append(sid)
        except i2v.I2VError as e:
            print(f"[오류] {sid}: {e}", flush=True)
            failed.append(sid)
            if not getattr(a, "all_stills", False):
                return 2
    print(f"@@PROGRESS 1.000", flush=True)
    if getattr(a, "all_stills", False):
        print(f"일괄 I2V 완료: 성공 {len(done)} ({', '.join(done) or '-'}), 실패 {len(failed)} ({', '.join(failed) or '-'})")
    return 2 if failed else 0


def cmd_upscale(a) -> int:
    from studio.pipeline import upscale
    if a.selftest:
        return upscale.selftest()
    log = lambda m: print(m, flush=True)
    if a.ensure_model:
        path = upscale.ensure_model(a.model, a.comfy_dir, not a.no_download, log)
        if not path:
            return 1
        sz = os.path.getsize(path)
        sha = upscale._sha256(Path(path))
        print(f"모델 OK: {path} size={sz} sha256={sha}")
        return 0
    if a.file:
        if not a.out:
            print("[오류] --file 에는 --out 이 필요합니다"); return 2
    elif not a.kit:
        print("[오류] --kit 또는 --file 이 필요합니다"); return 2
    scenes = a.scene.split(",") if a.scene else None
    try:
        if a.dry_run:
            return _upscale_dry(a, scenes)
        r = upscale.run(a.kit, scenes, a.engine, a.model, a.target, a.max_frames, a.force, not a.no_download,
                        a.keep_frames, a.file, a.out, log, a.comfy_dir)
    except upscale.UpscaleError as e:
        print("[오류]", e); return 2
    except Exception as e:
        print(f"[오류] {type(e).__name__}: {e}"); return 2
    for sid, why in r["skipped"]:
        print(f"  건너뜀 {sid}: {why}")
    for sid, why in r["failed"]:
        print(f"  실패 {sid}: {why}")
    print(f"업스케일 완료: {', '.join(r['done']) or '-'} ({r['seconds']:.1f}s) 엔진 {r['engine']} 목표 {r['target']} 실패 {len(r['failed'])}개")
    return 1 if r["failed"] else 0


def _upscale_dry(a, scenes) -> int:
    """--dry-run: 모델/폴더/ComfyUI/대상 클립/예상 프레임/엔진 결정만 출력. 아무것도 쓰지 않는다."""
    from studio.pipeline import upscale, ffmpeg as ff
    from studio.core import project as proj
    p = proj.load(a.kit) if a.kit else None
    tw, th = upscale.parse_target(a.target or (f"{p['meta']['width']}x{p['meta']['height']}" if p else None))
    st = upscale.model_status(a.model, a.comfy_dir)
    print(f"[dry-run] 모델 {a.model}: {'있음(' + str(st['path'] or 'ComfyUI 목록') + ')' if st['found'] else '없음'}"
          + (f" size={os.path.getsize(st['path'])}" if st["path"] else ""))
    print(f"[dry-run] ComfyUI 폴더: {st['dir'] or '못 찾음'} · 연결: {'O' if st['comfy_ok'] else 'X'} {st['error'] or ''}")
    targets = upscale._targets(a.kit, scenes) if a.kit else []
    total = 0
    for sid, src in targets:
        try:
            vi = ff.probe_video(src)
            fr = int(round(vi["duration"] * upscale.fps_of(vi["r_frame_rate"])))
            tag = upscale.read_tag(upscale.tag_path(src))
            note = "태그 있음(건너뜀)" if tag and not a.force else ""
            print(f"[dry-run] {sid}: {vi['width']}x{vi['height']} {vi['r_frame_rate']} 약 {fr}프레임 -> {tw}x{th} {note}")
            total += fr
        except Exception as e:
            print(f"[dry-run] {sid}: 조사 실패 {type(e).__name__}: {e}")
    dec, why = upscale.decide_engine(a.engine, st["found"], st["comfy_ok"], total, a.max_frames)
    print(f"[dry-run] 대상 클립 {len(targets)}개, 예상 프레임 합계 {total}")
    print(f"[dry-run] 최종 엔진 결정: {dec} — {why}")
    return 0


def cmd_interp(a) -> int:
    from studio.pipeline import interp
    try:
        r = interp.run(a.kit, a.scene.split(",") if a.scene else None, a.fps, a.engine, a.force, strict=a.strict)
    except interp.InterpError as e:
        print("[오류]", e)
        return 2
    for sid, why in r["skipped"]:
        print(f"  건너뜀 {sid}: {why}")
    print(f"보간 완료: {', '.join(r['done']) or '-'} ({r['seconds']:.1f}s) 엔진 {r['engines']}")
    return 0


def cmd_tts(a) -> int:
    from studio.pipeline import tts
    try:
        r = tts.run(a.kit, a.voice, a.rate, a.scenes.split(",") if a.scenes else None,
                    silence_trim=False if getattr(a, "no_silence_trim", False) else None)
    except tts.TTSError as e:
        print("[오류]", e)
        return 1
    for w in r["warnings"]:
        print("[경고]", w)
    print(f"나레이션 {r['scenes']}개 완료, 영상 길이 {r['duration']}s ({r['seconds']:.1f}s 소요)")
    return 0


def cmd_align(a) -> int:
    from studio.pipeline import align
    try:
        r = align.run(a.kit, a.model, a.report, aligner=a.aligner)
    except FileNotFoundError as e:
        print("[오류]", e)
        return 2
    print(f"자막 {r['subtitles']}개 ({r['engine']}, {r['seconds']:.1f}s)" + ("  ← 폴백(비례 타이밍)!" if r["fallback"] else ""))
    return 0


def cmd_proxy(a) -> int:
    from studio.pipeline import proxy
    r = proxy.run(a.kit)
    print(f"프록시 생성 {r['made']}, 재사용 {r['reused']}, 건너뜀 {r['skipped']} ({r['seconds']:.1f}s)")
    return 0


def cmd_build(a) -> int:
    _persist_presets(a)
    from studio.pipeline import render
    r = render.build(a.kit)
    print(f"세그먼트 {r['segments']}개 (새로 {r['rebuilt']}, 재사용 {r['reused']}), "
          f"base.mp4 {r['base_duration']:.3f}s ({r['seconds']:.1f}s)")
    return 0


def _post_render(a) -> None:
    """--cover 커버 PNG, 그리고 운영 리포트(summary.csv) 갱신."""
    from studio import report
    if getattr(a, "cover", None) is not None:
        from studio.pipeline import cover
        cover.make_cover(a.kit, a.cover or None)
    print("리포트:", report.update([a.kit]))


def cmd_render(a) -> int:
    _persist_presets(a)
    from studio.pipeline import render
    r = render.render(a.kit)
    v = r["verify"]
    for k, x in v.items():
        if isinstance(x, dict):
            print(f"  {'OK ' if x['ok'] else 'NG '} {k}: {x['actual']} (기대 {x['expected']})")
    print(("완료: " if v["all_ok"] else "수용 기준 미달: ") + r["final"] + f"  ({r['seconds']:.1f}s)")
    _post_render(a)
    return 0 if v["all_ok"] else 3


def cmd_export(a) -> int:
    _persist_presets(a)
    """웹 스튜디오의 [내보내기]: 검증 -> 나레이션 재조립 -> build(세그먼트·디졸브) -> render(자막·믹스).
    진행률은 '@@PROGRESS 0.42' 줄로 서버(jobs.py)에 알린다."""
    from studio.core import project as proj
    from studio.pipeline import render, tts

    def emit(x):
        print(f"@@PROGRESS {max(0.0, min(1.0, x)):.3f}", flush=True)

    project = proj.load(a.kit)
    errs, warns = proj.validate(project, a.kit)
    for m in warns + errs:
        print(m, flush=True)
    if errs:
        print("[오류] 검증 실패 - 내보내지 않았습니다.")
        return 1
    emit(0.02)
    if project["narration"] and all((ROOT / n["audio"]).exists() for n in project["narration"]):
        tts.assemble_narration(a.kit, project)   # A1에서 옮기거나 자른 나레이션을 반영
        print("[export] 나레이션 재조립", flush=True)
    else:
        print("[export] 씬별 나레이션 파일이 없어 기존 narration.wav 를 그대로 씁니다.", flush=True)
    emit(0.06)
    r = render.build(a.kit, progress=lambda x: emit(0.06 + 0.5 * x))
    print(f"[export] 세그먼트 {r['segments']}개 (새로 {r['rebuilt']}, 재사용 {r['reused']})", flush=True)
    emit(0.58)
    override = {}
    if a.crf is not None:
        override["crf"] = a.crf
    if a.preset:
        override["encoder_preset"] = a.preset
    res = render.render(a.kit, progress=lambda x: emit(0.58 + 0.42 * x), export_override=override or None)
    v = res["verify"]
    for k, x in v.items():
        if isinstance(x, dict):
            print(f"  {'OK ' if x['ok'] else 'NG '} {k}: {x['actual']} (기대 {x['expected']})", flush=True)
    print(("완료: " if v["all_ok"] else "수용 기준 미달: ") + res["final"], flush=True)
    emit(1.0)
    return 0 if v["all_ok"] else 3


# --------------------------------------------------------------------- all
def _stamp_get(kit, stage):
    from studio.pipeline.render import load_cache
    return load_cache().get(kit, {}).get("stamps", {}).get(stage)


def _stamp_set(kit, stage, value):
    from studio.pipeline.render import load_cache, save_cache
    c = load_cache()
    c.setdefault(kit, {}).setdefault("stamps", {})[stage] = value
    save_cache(c)


def cmd_all(a) -> int:
    _persist_presets(a)
    """tts -> align -> proxy -> build -> render. image/clip(GPU)은 포함하지 않는다."""
    from studio.core import project as proj
    from studio.pipeline import align, proxy, render, tts
    kp = KitPaths(a.kit)
    if not kp.project.exists():
        print(f"[건너뜀] project.json 이 없습니다 -> 먼저 init 을 실행하세요:\n"
              f"  python -m studio.cli init --kit {a.kit} --from script.json --scenes 7")
        return 2
    t0 = time.time()
    p = proj.load(a.kit)

    # 1) tts — 대본/목소리/속도가 같고 wav가 모두 있으면 재사용
    eff_rate = a.rate or ((p.get("export") or {}).get("narration") or {}).get("rate")   # tts.run 이 실제로 쓸 속도
    eff_engine = (((p.get("export") or {}).get("narration") or {}).get("engine") or "edge") if not a.voice else "edge"
    sig = hashlib.sha1(json.dumps([[n["text"], n["voice"], eff_rate or n["rate"]] for n in p["narration"]]
                                  + ([eff_engine] if eff_engine != "edge" else []),
                                  ensure_ascii=False).encode()).hexdigest()
    have = kp.narration_wav.exists() and all((ROOT / n["audio"]).exists() for n in p["narration"])
    if have and not a.force and _stamp_get(a.kit, "tts") == sig:
        print("[1/5] tts  재사용 (대본·목소리 변화 없음)")
    else:
        print(f"[1/5] tts  {'Gemini TTS(실패 시 edge-tts)' if eff_engine == 'gemini' else 'edge-tts'} 로 나레이션 생성")
        try:
            tr = tts.run(a.kit, a.voice, a.rate)
        except tts.TTSError as e:
            print("[중단] tts 실패 — 나레이션 없이는 길이·자막을 만들 수 없습니다.\n", e)
            return 1
        p = proj.load(a.kit)
        # 실제로 쓴 엔진으로 서명 (gemini 가 edge 로 폴백했으면 다음 실행에서 gemini 를 다시 시도한다)
        sig = hashlib.sha1(json.dumps([[n["text"], n["voice"], n["rate"]] for n in p["narration"]]
                                      + ([tr.get("engine")] if tr.get("engine") != "edge" else
                                         (["edge-fallback"] if eff_engine != "edge" else [])),
                                      ensure_ascii=False).encode()).hexdigest()
        _stamp_set(a.kit, "tts", sig)
        _stamp_set(a.kit, "align", None)

    # 2) align — narration.wav 가 같으면 재사용
    wav_sig = (f"{kp.narration_wav.stat().st_size}:{kp.narration_wav.stat().st_mtime_ns}:{a.model}"
               f":{a.aligner or os.environ.get('SHORTS_ALIGNER') or 'auto'}")
    if p["subtitles"] and not a.force and _stamp_get(a.kit, "align") == wav_sig:
        print("[2/5] align  재사용")
    else:
        print(f"[2/5] align  자막 타이밍(정렬기 {a.aligner or os.environ.get('SHORTS_ALIGNER') or 'auto'})")
        r = align.run(a.kit, a.model, report=True, aligner=a.aligner)
        print(f"      자막 {r['subtitles']}개 ({r['engine']})")
        if r["fallback"]:
            print("      [주의] whisper 폴백이라 완료 표시를 하지 않습니다 -> 다음 실행 때 align을 다시 시도합니다.")
        else:
            _stamp_set(a.kit, "align", wav_sig)

    print("[3/5] proxy")
    proxy.run(a.kit)
    print("[4/5] build")
    b = render.build(a.kit)
    print(f"      세그먼트 {b['segments']}개 (새로 {b['rebuilt']}, 재사용 {b['reused']}), base {b['base_duration']:.3f}s")
    print("[5/5] render")
    r = render.render(a.kit)
    v = r["verify"]
    for k, x in v.items():
        if isinstance(x, dict):
            print(f"  {'OK ' if x['ok'] else 'NG '} {k}: {x['actual']} (기대 {x['expected']})")
    print(f"\n총 {time.time()-t0:.1f}s — {r['final']}")
    _post_render(a)
    return 0 if v["all_ok"] else 3


# --------------------------------------------------------------------- main
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m studio.cli", description="short-maker studio (Phase 1 CLI)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def kit(p, req=True):
        p.add_argument("--kit", required=req, default="mop")

    def presets_args(p):
        p.add_argument("--preset-subtitle", default=None, help="presets/subtitle_*.json (예: big_bold)")
        p.add_argument("--preset-export", default=None, help="presets/export_*.json (예: 1080x1920)")
        p.add_argument("--preset-bgm", default=None, help="presets/bgm_*.json (예: calm)")

    sub.add_parser("doctor", help="환경 검증 (9개 항목)").set_defaults(fn=cmd_doctor)

    p = sub.add_parser("init", help="대본 -> project.json"); kit(p)
    p.add_argument("--from", dest="script", default=None, help="대본 json (기본 script.json)")
    p.add_argument("--scenes", type=int, default=7)
    p.add_argument("--force", action="store_true")
    p.add_argument("--template", default=None, help="씬 템플릿 (예: product_short = 훅·문제·해결·구성·가격·신뢰·CTA)")
    p.add_argument("--title", default=None, help="상품명 (템플릿 마법사용; script.json 없이 시작 가능)")
    p.add_argument("--product-en", dest="product_en", default=None, help="프롬프트에 쓸 영어 상품명 (예: 'spray mop')")
    p.add_argument("--beat", action="append", default=[], metavar="ID=문장", help="템플릿 단계별 대본 덮어쓰기 (예: hook=...)")
    presets_args(p)
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("preset", help="프리셋 적용/목록 (project.json 에 저장)"); kit(p, False)
    p.add_argument("--list", action="store_true"); presets_args(p); p.set_defaults(fn=cmd_preset)

    p = sub.add_parser("prompts", help="사람이 고쳐야 할 draft 프롬프트 목록"); kit(p); p.set_defaults(fn=cmd_prompts)
    p = sub.add_parser("validate", help="project.json 검증"); kit(p); p.set_defaults(fn=cmd_validate)

    p = sub.add_parser("image", help="FLUX 이미지 (ComfyUI 필요)"); kit(p); p.add_argument("--scene")
    p.add_argument("--no-gate", action="store_true", help="자동 이미지 검수 게이트 끄기")
    p.add_argument("--gate-retries", type=int, default=2, help="불합격 컷 최대 재생성 횟수(기본 2)")
    p.set_defaults(fn=cmd_image)
    p = sub.add_parser("before-after", help="(Phase 24) 물리 작동 씬을 비포->애프터 빠른 컷으로 지정/목록"); kit(p)
    p.add_argument("--scene", help="s05 또는 번호. 생략하면 목록")
    p.add_argument("--before", help="before 이미지 영문 프롬프트 (생략=초안)")
    p.add_argument("--after", help="after 이미지 영문 프롬프트 (생략=초안)")
    p.add_argument("--cut", type=float, help="컷 길이 0.7~0.9초 (기본 0.8)")
    p.add_argument("--product-en", default=None, help="초안용 제품 영문명")
    p.add_argument("--off", action="store_true", help="해제")
    p.set_defaults(fn=cmd_before_after)
    p = sub.add_parser("clip", help="I2V 클립 (ComfyUI 필요)"); kit(p); p.add_argument("--scene")
    p.add_argument("--width", type=int, default=704); p.add_argument("--height", type=int, default=1248)
    p.add_argument("--length", type=int, default=None, help="프레임 수(8n+1). 생략하면 씬 길이에 맞춤"); p.add_argument("--strength", type=float, default=1.0)
    p.add_argument("--all-stills", action="store_true", help="정지컷(still) 씬 전부를 순차 I2V (GPU)")
    p.add_argument("--rife", dest="rife", action="store_true", default=None, help="생성 직후 RIFE 보간 (기본: project.json export.interp.enabled)")
    p.add_argument("--no-rife", dest="rife", action="store_false")
    p.add_argument("--upscale", dest="upscale", action="store_true", default=None, help="I2V 직후 화질 업스케일 (기본: project.json export.upscale.enabled)")
    p.add_argument("--no-upscale", dest="upscale", action="store_false")
    p.add_argument("--upscale-engine", choices=["auto", "esrgan", "ffmpeg"], default=None)
    p.add_argument("--upscale-model", default=None)
    p.add_argument("--chain", dest="chain", action="store_true", default=None, help="앞 컷의 마지막 프레임을 다음 컷 입력으로 (기본 꺼짐)")
    p.add_argument("--no-chain", dest="chain", action="store_false")
    p.add_argument("--chain-scenes", default=None, help="쉼표로 구분한 씬 ID — 이 씬들만 chain 입력 사용")
    p.add_argument("--plan", action="store_true", help="ComfyUI·GPU·파일 생성 없이 계획만 출력")
    p.set_defaults(fn=cmd_clip)

    p = sub.add_parser("upscale", help="I2V 클립 화질 업스케일 (4x-UltraSharp / ffmpeg 폴백)"); p.add_argument("--kit", default=None)
    p.add_argument("--scene", default=None, help="쉼표로 구분한 씬 ID (생략=모든 I2V 클립)")
    p.add_argument("--engine", choices=["auto", "esrgan", "ffmpeg"], default="auto")
    p.add_argument("--model", default="4x-UltraSharp.pth")
    p.add_argument("--target", default=None, help="예: 1080x1920 (기본: project meta)")
    p.add_argument("--max-frames", type=int, default=400)
    p.add_argument("--force", action="store_true")
    p.add_argument("--no-download", action="store_true")
    p.add_argument("--keep-frames", action="store_true")
    p.add_argument("--comfy-dir", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--ensure-model", action="store_true")
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--file", default=None, help="단독 테스트용 입력 mp4"); p.add_argument("--out", default=None)
    p.set_defaults(fn=cmd_upscale)

    p = sub.add_parser("interp", help="I2V 클립 프레임 보간 (RIFE, 24→60fps)"); kit(p)
    p.add_argument("--scene", default=None, help="쉼표로 구분한 씬 ID (생략=모든 I2V 클립)")
    p.add_argument("--fps", type=int, default=None, help="클립 목표 fps (기본 60)")
    p.add_argument("--engine", choices=["rife", "minterpolate"], default=None)
    p.add_argument("--force", action="store_true")
    p.add_argument("--strict", action="store_true", help="RIFE 가 안 되면 ffmpeg 로 대체하지 않고 실패 처리")
    p.set_defaults(fn=cmd_interp)

    p = sub.add_parser("tts", help="edge-tts 나레이션"); kit(p)
    p.add_argument("--voice", default=None); p.add_argument("--rate", default=None)
    p.add_argument("--no-silence-trim", dest="no_silence_trim", action="store_true", help="문장 사이 무음 정리(0.25s 상한)를 끈다")
    p.add_argument("--scenes", default=None, help="쉼표로 구분한 씬 ID만 다시 생성")
    p.set_defaults(fn=cmd_tts)
    def aligner_arg(p):
        p.add_argument("--aligner", choices=["auto", "qwen", "whisper"], default=None,
                       help="자막 정렬기(auto: Qwen3 강제정렬 우선, 안 되면 faster-whisper)")

    p = sub.add_parser("align", help="자막 타이밍 (Qwen3 강제정렬 / faster-whisper)"); kit(p); aligner_arg(p)
    p.add_argument("--model", default="large-v3"); p.add_argument("--report", action="store_true")
    p.set_defaults(fn=cmd_align)
    p = sub.add_parser("proxy", help="미리보기 프록시·썸네일"); kit(p); p.set_defaults(fn=cmd_proxy)
    p = sub.add_parser("build", help="세그먼트 + base.mp4"); kit(p); presets_args(p); p.set_defaults(fn=cmd_build)
    p = sub.add_parser("render", help="자막·오디오 믹스 -> final.mp4"); kit(p); presets_args(p); p.add_argument("--cover", default=None, nargs="?", const="", help="커버 PNG 생성 (제목 생략=meta.title)"); p.set_defaults(fn=cmd_render)

    p = sub.add_parser("export", help="웹 스튜디오 내보내기: build + render"); kit(p); presets_args(p)
    p.add_argument("--crf", type=int, default=None); p.add_argument("--preset", default=None)
    p.set_defaults(fn=cmd_export)

    p = sub.add_parser("all", help="tts -> align -> proxy -> build -> render"); kit(p); presets_args(p)
    p.add_argument("--cover", default=None, nargs="?", const="", help="커버 PNG 생성")
    p.add_argument("--voice", default=None); p.add_argument("--rate", default=None)
    p.add_argument("--model", default="large-v3"); p.add_argument("--force", action="store_true")
    aligner_arg(p)
    p.set_defaults(fn=cmd_all)
    return ap


def main(argv=None) -> int:
    from studio.env import load_env
    load_env()
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # Windows cp949 콘솔에서도 한글 출력
    except Exception:
        pass
    a = build_parser().parse_args(argv)
    try:
        return a.fn(a)
    except Exception as e:  # 사용자에게는 원인만 보여 준다
        from studio.core.project import ProjectError
        from studio.pipeline.ffmpeg import FFmpegError
        if isinstance(e, (ProjectError, FFmpegError, FileNotFoundError, RuntimeError, ValueError)):
            print("[오류]", e)
            return 1
        raise


if __name__ == "__main__":
    sys.exit(main())
