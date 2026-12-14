"""#315 로파이 히트 분석 기반 새 코지 시안 3장(숲길·온실·천문도서관) — 로컬 ComfyUI 전용 (Gemini 호출 없음).

    python cozy_lofi/generate_cozy315_concepts.py --comfy-check
    python cozy_lofi/generate_cozy315_concepts.py --dry-run
    python cozy_lofi/generate_cozy315_concepts.py
    python cozy_lofi/generate_cozy315_concepts.py --theme greenhouse --force
    python cozy_lofi/generate_cozy315_concepts.py --selftest

종료 코드: 0 3장 확보 / 2 인자 오류·import 실패 / 3 부분 생성·ComfyUI 꺼짐·모델 없음 / 4 어댑터 반복 실패 / 5 저장 실패
영상·I2V·업로드는 하지 않는다(시안까지).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
try:
    import generate_library_concepts as base  # noqa: E402
except Exception as _e:  # pragma: no cover - import 실패는 rc=2
    print(f"generate_library_concepts import 실패: {type(_e).__name__}: {_e}")
    raise SystemExit(2)

OUT_DIR = HERE / "output" / "cozy315_concepts"
DRIVE_DIR = Path(r"G:\내 드라이브") / "shorts-queue" / "cozy_lofi_315"
COMFY_W, COMFY_H = 1344, 768          # 16:9, 16배수 → convert_1920 으로 1920x1080
SEED = 315
CHAIN = ("z_image_turbo", "flux2_klein_4b", "flux1_schnell")   # 1순위 z_image_turbo(강제 기본)
MAX_MODELS = 2                          # 1차 + 폴백 1

STYLE = (
    "Blocky voxel 3D art, sandbox block-building game look: everything built from small cubes\n"
    "with soft bevels and chunky pixel-textured surfaces, painterly cinematic lighting, poetic\n"
    "quiet fantasy mood, deep atmospheric layers of mist and visible light, cinematic 16:9\n"
    "widescreen composition, a fixed camera view of one calm scene with clear empty places where\n"
    "light, particles, rain or leaves can move in a very slow loop, one small voxel cat resting\n"
    "still in the middle foreground as an anchor, softly out-of-focus background, no people,\n"
    "no hands, no text, no letters, no watermark, no logo."
)
THEMES = {
    "forest": (
        "A misty forest path in a quiet fantasy land at daybreak: tall ancient trees built from\n"
        "stacked voxel trunks, a winding mossy stone path leading into soft white fog, long golden\n"
        "sunbeams falling through the canopy in visible shafts, tiny fireflies still drifting in\n"
        "the shade, dew on ferns and wildflowers, faint glowing mushrooms along the roots, layers\n"
        "of blue-grey mist between the tree rows, warm amber light on the path stones.\n"
        "In the middle foreground a small grey voxel cat sleeps curled on a flat mossy stone beside\n"
        "the path, tail wrapped around its body, a sunbeam falling across its fur."
    ),
    "greenhouse": (
        "A glass greenhouse on a rainy night at the edge of a forest: curved glass panels beaded\n"
        "with raindrops and thin rain streaks running down, warm hanging bulbs glowing amber above\n"
        "rows of ferns and potted plants, a small iron stove with an open fire glowing orange at\n"
        "the back, wooden shelves with clay pots and folded blankets, a worn armchair, rain-slick\n"
        "stone floor reflecting the light, cool deep blue night outside the glass against warm\n"
        "amber inside.\n"
        "In the middle foreground a small orange voxel cat sleeps curled on a wooden bench under\n"
        "the hanging bulbs, firelight flickering across its blocky fur."
    ),
    "observatory": (
        "An ancient stone observatory library at night: a tall round room with a great brass\n"
        "telescope pointed at an open dome window full of stars, spiral wooden bookshelves climbing\n"
        "the curved wall, ladders and stacked old books, a low reading desk with a candle and a\n"
        "star chart, floating dust and faint falling starlight in the air, deep indigo night with\n"
        "a faint band of the milky way beyond the dome opening, warm candlelight on the stone floor.\n"
        "In the middle foreground a small black voxel cat sleeps curled on the star chart beside\n"
        "the candle, its tail curled around its paws."
    ),
}
PROMPTS = {k: STYLE + "\n\n" + v for k, v in THEMES.items()}
THEME_ORDER = ("forest", "greenhouse", "observatory")
FORBIDDEN_RE = re.compile(r"(?<!no )\b(hands?|fingers?|palms?|wrists?)\b|손|minecraft|마인크래프트|kyoto|교토", re.I)

log = base.log


# ---------------------------------------------------------------- 테스트가 monkeypatch 하는 전역
def _comfy_adapter(url: str):
    return base._comfy_adapter(url)


def _installed_models() -> list[dict]:
    return base._installed_models()


def _comfy_url() -> str:
    return base._comfy_url()


def _ensure_comfy(adapter, wait_s: int = 120) -> bool:
    return base._ensure_comfy(adapter, wait_s)


# ---------------------------------------------------------------- 모델 선택
def _choose(models: list[dict], prefer: str | None = None, env: str | None = None) -> dict | None:
    """--comfy-model → COZY315_COMFY_MODEL → CHAIN 중 installed && commercial_ok 첫 모델."""
    imgs = {m["id"]: m for m in base.comfy_image_models(models)}
    for want in (prefer, env):
        if want and want.strip() and imgs.get(want.strip(), {}).get("installed"):
            return imgs[want.strip()]
    for mid in CHAIN:
        m = imgs.get(mid)
        if m and m.get("installed") and m.get("commercial_ok") is True:
            return m
    return None


def _candidates(models: list[dict], first: dict) -> list[dict]:
    imgs = {m["id"]: m for m in base.comfy_image_models(models)}
    out = [first]
    for mid in CHAIN:
        m = imgs.get(mid)
        if m and m["id"] != first["id"] and m.get("installed") and m.get("commercial_ok") is True:
            out.append(m)
    return out[:MAX_MODELS]


# ---------------------------------------------------------------- 경로·요청
def comfy_paths(n: int, theme: str, model_id: str, h12: str) -> tuple[Path, Path]:
    stem = f"cozy315_{n}_{theme}_{model_id}_{h12}"
    return OUT_DIR / f"{stem}_raw.png", OUT_DIR / f"{stem}_1920x1080.png"


def comfy_request(theme: str, n: int, model_id: str, h12: str):
    from ai_gateway.adapters.base import ImageRequest
    raw, _ = comfy_paths(n, theme, model_id, h12)
    return ImageRequest(model=model_id, prompt=PROMPTS[theme], seed=SEED, width=COMFY_W, height=COMFY_H,
                        steps=None, negative="", out_path=str(raw), timeout_sec=300)


def entry(n: int, theme: str, model_id: str, h12: str) -> dict:
    raw, final = comfy_paths(n, theme, model_id, h12)
    w, h = base.image_size(final)
    return {"n": n, "theme": theme, "prompt_sha256": hashlib.sha256(PROMPTS[theme].encode("utf-8")).hexdigest(),
            "model": model_id, "raw_path": str(raw) if raw.exists() else None, "final_path": str(final),
            "width": w, "height": h, "bytes": final.stat().st_size}


def drive_copy(files: list[Path]) -> dict:
    d = DRIVE_DIR
    try:
        if not d.parent.exists():
            return {"status": "skipped", "dir": str(d), "files": [], "reason": "경로 없음(드라이브/shorts-queue 미연결)"}
        d.mkdir(exist_ok=True)
        done = []
        for f in files:
            dst = d / f.name
            shutil.copy2(f, dst)
            if dst.stat().st_size != f.stat().st_size:
                return {"status": "skipped", "dir": str(d), "files": done, "reason": f"크기 불일치 {f.name}"}
            done.append(f.name)
        return {"status": "copied", "dir": str(d), "files": done, "reason": None}
    except OSError as e:
        return {"status": "skipped", "dir": str(d), "files": [], "reason": type(e).__name__}


# ---------------------------------------------------------------- 명령
def cmd_comfy_check() -> int:
    adapter = _comfy_adapter(_comfy_url())
    up = adapter.is_up()
    print(f"COMFY {_comfy_url()} up={up}")
    models = _installed_models()
    print(f"{'id':16} {'installed':9} {'license':22} {'commercial':10} missing")
    for r in base._inventory(models):
        print(f"{r['id']:16} {str(r['installed']):9} {str(r['license']):22} {str(r['commercial_ok']):10} {r['missing']}")
    m = _choose(models, None, os.environ.get("COZY315_COMFY_MODEL"))
    if not m:
        print("선택 모델: 없음 — 설치된 상업용 이미지 모델이 없음. docs/reports/294_comfy_models.md 참고")
        return 3
    print(f"선택 모델: {m['id']} (steps {m.get('default_steps') or 8}, license {m.get('license')})")
    if not up:
        print("ComfyUI 꺼짐 — 5_start_comfyui.bat 더블클릭 후 재실행")
        return 3
    return 0


def cmd_dry_run(args) -> int:
    models = _installed_models()
    m = _choose(models, args.comfy_model, os.environ.get("COZY315_COMFY_MODEL"))
    if not m:
        print("선택 모델 없음 — 설치된 상업용 이미지 모델이 없음")
        return 3
    themes = [args.theme] if args.theme else list(THEME_ORDER)
    print(f"모델: {m['id']} / 크기 {COMFY_W}x{COMFY_H} -> {base.W}x{base.H} / steps {m.get('default_steps') or 8} / seed {SEED}")
    cands = _candidates(models, m)
    print("폴백 후보: " + (", ".join(c["id"] for c in cands[1:]) if len(cands) > 1 else "없음"))
    for t in themes:
        print(f"{t}: prompt_sha256[:12]={base.prompt_hash(PROMPTS[t])}")
    print(f"예상 생성: {len(themes)}장 / 출력: {OUT_DIR}")
    return 0


def _gen_one(adapter, cands: list[dict], state: dict, theme: str, n: int, report: dict) -> bool:
    """state['idx'] 모델 → 실패 시 다음 모델로 1회 폴백(같은 모델 재시도 없음)."""
    h12 = base.prompt_hash(PROMPTS[theme])
    while state["idx"] < len(cands):
        model = cands[state["idx"]]
        try:
            res = adapter.generate(model, comfy_request(theme, n, model["id"], h12))
            ok, err = bool(res.ok and res.path), res.error
        except Exception as e:  # 어댑터 예외도 실패로 기록
            res, ok, err = None, False, f"{type(e).__name__}: {e}"
        att = {"theme": theme, "model": model["id"], "status": "ok" if ok else "fail",
               "steps": ((getattr(res, "extra", None) or {}).get("steps")) or model.get("default_steps") or 8,
               "elapsed_s": round(getattr(res, "elapsed_sec", 0) or 0, 1),
               "peak_vram_mb": getattr(res, "peak_vram_mb", None),
               "reason": None if ok else str(err)[:300]}
        report["attempts"].append(att)
        if ok:
            _, final = comfy_paths(n, theme, model["id"], h12)
            base.convert_1920(Path(res.path).read_bytes(), final)
            state["used"] = model["id"]
            return True
        state["idx"] += 1
        log(f"{theme}: {model['id']} 실패 — {att['reason']}")
    return False


def run(args) -> int:
    models = _installed_models()
    report = {"schema": "cozy315_concepts_v1", "created_at": datetime.now().isoformat(timespec="seconds"),
              "backend": "comfyui", "comfy": {"url": _comfy_url(), "up": False, "started_by_worker": False},
              "model_requested": None, "model_used": None, "inventory": base._inventory(models),
              "size": f"{COMFY_W}x{COMFY_H} -> {base.W}x{base.H}", "seed": SEED,
              "attempts": [], "concepts": [], "sheet": None,
              "drive": {"status": "skipped", "dir": str(DRIVE_DIR), "files": [], "reason": None}, "notes": []}
    rc = 0
    try:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        first = _choose(models, args.comfy_model, os.environ.get("COZY315_COMFY_MODEL"))
        if not first:
            report["notes"].append("설치된 상업용 이미지 모델 없음 — docs/reports/294_comfy_models.md 참고")
            return 3
        report["model_requested"] = first["id"]
        if first["id"] != CHAIN[0]:
            report["notes"].append(f"z_image_turbo 미사용 — {first['id']} 로 생성")
        if first.get("commercial_ok") is not True:
            report["notes"].append(f"경고: {first['id']} commercial_ok:false (강제 지정)")
        adapter = _comfy_adapter(_comfy_url())
        was_up = adapter.is_up()
        if not was_up and not _ensure_comfy(adapter):
            report["notes"].append("ComfyUI 꺼짐 — 5_start_comfyui.bat 더블클릭 후 재실행")
            return 3
        report["comfy"].update(up=True, started_by_worker=not was_up)
        cands = _candidates(models, first)
        state = {"idx": 0, "used": None}
        themes = [args.theme] if args.theme else list(THEME_ORDER)
        for n, theme in enumerate(THEME_ORDER, 1):
            h12 = base.prompt_hash(PROMPTS[theme])
            if theme not in themes:
                old = comfy_paths(n, theme, first["id"], h12)[1]
                if old.exists():
                    report["concepts"].append(entry(n, theme, first["id"], h12))
                continue
            if state["idx"] >= len(cands):
                report["notes"].append(f"{theme}: 건너뜀 — 모든 후보 모델 실패")
                continue
            mid = cands[state["idx"]]["id"]
            final = comfy_paths(n, theme, mid, h12)[1]
            if final.exists() and not args.force:
                log(f"{theme}: 기존 결과 재사용 {final.name}")
                state["used"] = mid
                report["notes"].append(f"{theme}: 재사용(GPU 0회)")
                report["concepts"].append(entry(n, theme, mid, h12))
                continue
            log(f"{theme}: 생성 {mid}")
            if _gen_one(adapter, cands, state, theme, n, report):
                report["concepts"].append(entry(n, theme, state["used"], h12))
            else:
                report["notes"].append(f"{theme}: 실패 — 후보 모델 소진")
        report["model_used"] = state["used"]
        finals = [Path(c["final_path"]) for c in sorted(report["concepts"], key=lambda c: c["n"])]
        if len(finals) == len(THEME_ORDER) or (args.theme and finals):
            sheet = OUT_DIR / "cozy315_sheet.png"
            try:
                ok = base.make_sheet(finals, sheet)
            except Exception as e:
                ok = False
                report["notes"].append(f"시트 실패: {type(e).__name__}")
            if ok:
                report["sheet"] = str(sheet)
            else:
                report["notes"].append("sheet: null — 시트 생성 실패(이미지 라이브러리 없음 등)")
        report["drive"] = drive_copy(finals + ([Path(report["sheet"])] if report["sheet"] else []))
        if len(report["concepts"]) < len(THEME_ORDER) and not args.theme:
            rc = 3 if report["concepts"] else 4
    except OSError as e:
        report["notes"].append(f"저장 실패: {type(e).__name__}")
        rc = 5
    finally:
        try:
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            body = json.dumps(report, ensure_ascii=False, indent=2)
            (OUT_DIR / f"cozy315_report_{datetime.now():%Y%m%d-%H%M%S}.json").write_text(body, encoding="utf-8")
            (OUT_DIR / "cozy315_report.json").write_text(body, encoding="utf-8")
        except OSError:
            rc = rc or 5
    log(f"rc={rc} 노트 {report['notes']}")
    return rc


# ---------------------------------------------------------------- 셀프테스트 / CLI
def selftest() -> int:
    errs = []

    def check(ok, what):
        if not ok:
            errs.append(what)

    check(tuple(PROMPTS) == THEME_ORDER, "테마 3개")
    for t, p in PROMPTS.items():
        check(p == STYLE + "\n\n" + THEMES[t], f"{t} 프롬프트 구성")
        check(all(s in p for s in ("16:9", "no text", "no hands", "no people")), f"{t} 필수 문구")
        check(not FORBIDDEN_RE.search(p), f"{t} 금지어")
    fake = [{"id": "z_image_turbo", "kind": "image", "installed": True, "commercial_ok": True},
            {"id": "flux2_klein_4b", "kind": "image", "installed": True, "commercial_ok": True}]
    check((_choose(fake) or {}).get("id") == "z_image_turbo", "모델 선택")
    check(_choose([]) is None, "모델 없음")
    check(comfy_paths(1, "forest", "m", "h")[1].name == "cozy315_1_forest_m_h_1920x1080.png", "파일명")
    r = comfy_request("forest", 1, "z_image_turbo", "abc123abc123")
    check((r.width, r.height, r.seed, r.steps) == (1344, 768, 315, None), "요청")
    print("selftest " + ("OK" if not errs else "FAIL: " + ", ".join(errs)))
    return 0 if not errs else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="로파이 히트 분석 기반 코지 시안 3장 (#315, 로컬 ComfyUI 전용)")
    ap.add_argument("--comfy-check", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--theme", choices=THEME_ORDER)
    ap.add_argument("--comfy-model")
    return ap


def parse_args(argv=None):
    return build_parser().parse_args(argv)


def main(argv=None) -> int:
    try:
        args = parse_args(argv)
    except SystemExit:
        return 2
    if args.selftest:
        return selftest()
    if args.comfy_check:
        return cmd_comfy_check()
    if args.dry_run:
        return cmd_dry_run(args)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
