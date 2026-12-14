"""Cozy Block Lofi 「세계의 비현실적인 도서관 + 살아있는 동물」 Gemini 시안 3장 생성기 (작업 지시서 #292).

  studio\\.venv\\Scripts\\python.exe cozy_lofi\\generate_library_concepts.py --probe      # 모델 목록·선택될 모델 (이미지 생성 0회)
  studio\\.venv\\Scripts\\python.exe cozy_lofi\\generate_library_concepts.py --dry-run    # 프롬프트·모델·예상 호출 수만 (API 0회)
  studio\\.venv\\Scripts\\python.exe cozy_lofi\\generate_library_concepts.py              # 3장 생성(같은 프롬프트·모델 결과가 있으면 재사용)
  studio\\.venv\\Scripts\\python.exe cozy_lofi\\generate_library_concepts.py --theme spiral --force
  studio\\.venv\\Scripts\\python.exe cozy_lofi\\generate_library_concepts.py --selftest   # 키·네트워크 없이 점검

ComfyUI 로컬(#294): --backend comfyui [--comfy-check|--dry-run|--compare-models|--comfy-model ID]
종료 코드: 0 정상(3장 확보) / 2 인자·키 없음 / 3 일부만 생성 / 4 API 실패·한도 초과 / 5 저장 실패.
렌더·업로드·큐 투입 없음. 무료 한도 내 1회 실행(이미지 생성 호출 최대 6회). 키는 헤더로만 보내고 출력은 mask() 만 쓴다.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from studio.gemini_text import api_key, mask  # noqa: E402

OUT_DIR = HERE / "output" / "concepts"
DRIVE_ROOT = Path(r"G:\내 드라이브")
DRIVE_DIR = DRIVE_ROOT / "shorts-queue" / "cozy_concepts"
LIST_URL = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200"
GEN_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
UA = "cozy-concepts/1.0"
TIMEOUT = 180
MAX_CALLS = 6
DEFAULT_CHAIN = ("gemini-2.5-flash-image", "gemini-2.5-flash-image-preview",
                 "gemini-2.0-flash-preview-image-generation")
W, H = 1920, 1080

STYLE = (
    "Cozy lo-fi anime illustration, soft painterly 2D artwork with subtle blocky voxel-like\n"
    "texture on shelves, stone and wood, warm amber lamp light balanced with cool blue night\n"
    "tones, gentle dust motes in the air, calm and focused mood, cinematic 16:9 widescreen\n"
    "composition, plenty of quiet empty space in the middle for a timer overlay,\n"
    "no people, no hands, no text, no letters, no watermark, no logo."
)
THEMES = {
    "spiral": (
        "An impossibly tall spiral library inside a vast round stone tower: bookshelves curl upward\n"
        "in concentric spirals far beyond the frame, narrow wooden ladders and small floating\n"
        "staircases link the floors, huge arched windows with moonlight and faint stars, warm\n"
        "reading lamps on brass stands, a sleeping orange tabby cat curled on a stack of old books\n"
        "by the window, a small snowy owl perched quietly on a ladder rung."
    ),
    "greenhouse": (
        "A glass greenhouse library in a quiet forest at dusk: raindrops on curved glass panels,\n"
        "ivy and ferns growing between wooden bookshelves, hanging warm bulbs, mossy stone floor,\n"
        "potted plants on reading tables, a small red fox curled up asleep on a wooden desk beside\n"
        "a glowing lamp, fireflies outside the glass, cool teal dusk outside and warm amber inside."
    ),
    "nordic": (
        "A small Nordic cabin library on a snowy night: a huge window showing snowy pine forest and\n"
        "a faint aurora, a stone fireplace glowing, wool blankets over a worn armchair, stacked books\n"
        "and a steaming mug on a side table, a golden retriever puppy asleep in front of the fire,\n"
        "a grey cat sitting on the windowsill watching the snowfall, warm firelight against deep blue\n"
        "snow light."
    ),
}
PROMPTS = {name: STYLE + "\n\n" + theme for name, theme in THEMES.items()}
THEME_ORDER = tuple(THEMES)
FORBIDDEN_RE = re.compile(r"(?<!no )\b(hands?|fingers?|palms?|wrists?)\b|손", re.I)

_sleep = time.sleep


def log(m: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] [concepts] {m}", flush=True)


# ---------------------------------------------------------------- transport (테스트가 monkeypatch)
def _request(req: urllib.request.Request, timeout: int) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, json.load(res)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8", "replace"))
        except (ValueError, OSError):
            return e.code, {}
    except Exception as e:  # 네트워크·타임아웃 — 키가 섞일 수 있는 메시지는 버리고 형식만 남긴다
        return 0, {"error": {"message": type(e).__name__}}


def _post(url: str, headers: dict, body: dict, timeout: int) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8")
    return _request(urllib.request.Request(url, data=data, headers=headers, method="POST"), timeout)


def _get(url: str, headers: dict, timeout: int) -> tuple[int, dict]:
    return _request(urllib.request.Request(url, headers=headers, method="GET"), timeout)


def _headers(key: str) -> dict:
    return {"Content-Type": "application/json", "x-goog-api-key": key, "User-Agent": UA}


# ---------------------------------------------------------------- 순수 함수
def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]


def model_tag(model: str) -> str:
    return re.sub(r"[^0-9a-z]", "", re.sub(r"^gemini-", "", model.lower()))


def build_body(prompt: str, image_config: bool = True) -> dict:
    cfg: dict = {"responseModalities": ["TEXT", "IMAGE"]}
    if image_config:
        cfg["imageConfig"] = {"aspectRatio": "16:9"}
    return {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": cfg}


def image_models(models_json: dict | None) -> list[str]:
    out = []
    for m in (models_json or {}).get("models") or []:
        name = str(m.get("name") or "").removeprefix("models/")
        if "image" in name and "generateContent" in (m.get("supportedGenerationMethods") or []):
            out.append(name)
    return out


def _rank(name: str):
    tier = 0 if "flash" in name else (2 if "pro" in name else 1)
    nums = tuple(-int(x) for x in re.findall(r"\d+", name)[:3])
    return tier, nums, name


def choose_model(models_json: dict | None, env: str | None = None, arg: str | None = None) -> list[str]:
    """시도 순서 목록. env > arg > 프로브 최선 > 기본 체인."""
    chain: list[str] = []
    for m in (env, arg):
        if m and m.strip():
            chain.append(m.strip().removeprefix("models/"))
    chain += sorted(image_models(models_json), key=_rank)[:1]
    chain += DEFAULT_CHAIN
    return list(dict.fromkeys(chain))


def parse_image(resp: dict) -> tuple[tuple[bytes, str] | None, str]:
    """→ ((bytes, mime) | None, 사유). 예외를 던지지 않는다."""
    try:
        block = (resp.get("promptFeedback") or {}).get("blockReason")
        cand = (resp.get("candidates") or [{}])[0]
        texts = []
        for p in (cand.get("content") or {}).get("parts") or []:
            d = p.get("inlineData") or p.get("inline_data")
            if d and d.get("data"):
                mime = d.get("mimeType") or d.get("mime_type") or "image/png"
                return (base64.b64decode(d["data"]), mime), ""
            if p.get("text"):
                texts.append(p["text"])
        why = []
        if block:
            why.append(f"blockReason={block}")
        if cand.get("finishReason"):
            why.append(f"finishReason={cand['finishReason']}")
        if texts:
            why.append("text=" + "".join(texts)[:200])
        return None, "; ".join(why) or "이미지 없음"
    except Exception as e:
        return None, f"파싱 실패 {type(e).__name__}"


def fit_1920x1080(size: tuple[int, int]) -> tuple[tuple[int, int, int, int], tuple[int, int]]:
    """(w,h) → (가운데 16:9 크롭 박스 l,t,r,b, 목표 크기)."""
    w, h = size
    if w * 9 > h * 16:          # 너무 가로로 김 → 좌우 자름
        nw = h * 16 // 9
        l = (w - nw) // 2
        return (l, 0, l + nw, h), (W, H)
    nh = w * 9 // 16
    t = (h - nh) // 2
    return (0, t, w, t + nh), (W, H)


EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


def _err_msg(j: dict) -> str:
    return str((j.get("error") or {}).get("message") or (j.get("error") or {}).get("status") or "").lower()


def _clean(text: str, key: str | None) -> str:
    return text.replace(key, mask(key)) if key else text


# ---------------------------------------------------------------- 이미지 처리 (PIL → cv2 → 없음)
def _lib():
    try:
        from PIL import Image
        return "pil", Image
    except ImportError:
        pass
    try:
        import cv2
        import numpy as np
        return "cv2", (cv2, np)
    except ImportError:
        return None, None


def convert_1920(raw: bytes, out: Path) -> dict:
    kind, lib = _lib()
    if kind == "pil":
        import io
        im = lib.open(io.BytesIO(raw)).convert("RGB")
        box, size = fit_1920x1080(im.size)
        if im.size != size:
            im = im.crop(box).resize(size, lib.LANCZOS)
        im.save(out, "PNG")
        return {"resized": True, "width": im.size[0], "height": im.size[1]}
    if kind == "cv2":
        cv2, np = lib
        im = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if im is None:
            raise ValueError("decode_failed")
        box, size = fit_1920x1080((im.shape[1], im.shape[0]))
        if (im.shape[1], im.shape[0]) != size:
            l, t, r, b = box
            im = cv2.resize(im[t:b, l:r], size, interpolation=cv2.INTER_LANCZOS4)
        if not cv2.imwrite(str(out), im):
            raise OSError("imwrite_failed")
        return {"resized": True, "width": im.shape[1], "height": im.shape[0]}
    out.write_bytes(raw)
    return {"resized": False, "reason": "no_imaging_lib", "width": None, "height": None}


def image_size(path: Path) -> tuple[int | None, int | None]:
    kind, lib = _lib()
    try:
        if kind == "pil":
            with lib.open(path) as im:
                return im.size
        if kind == "cv2":
            im = lib[0].imread(str(path))
            return (im.shape[1], im.shape[0]) if im is not None else (None, None)
    except Exception:
        pass
    return None, None


def make_sheet(finals: list[Path], out: Path) -> bool:
    """세로로 이어 붙인 640x(360*n) 시트. 라벨 없음. 라이브러리 없으면 False."""
    kind, lib = _lib()
    if not finals or kind is None:
        return False
    if kind == "pil":
        sheet = lib.new("RGB", (640, 360 * len(finals)))
        for i, p in enumerate(finals):
            with lib.open(p) as im:
                sheet.paste(im.convert("RGB").resize((640, 360), lib.LANCZOS), (0, 360 * i))
        sheet.save(out, "PNG")
        return True
    cv2, np = lib
    tiles = []
    for p in finals:
        im = cv2.imread(str(p))
        if im is None:
            return False
        tiles.append(cv2.resize(im, (640, 360), interpolation=cv2.INTER_AREA))
    return bool(cv2.imwrite(str(out), np.vstack(tiles)))


# ---------------------------------------------------------------- 생성
def generate_theme(prompt: str, theme: str, chain: list[str], ctx: dict) -> dict:
    """→ {"outcome": ok|fail|quota, image, mime, model, reason}. ctx: key·calls·idx·attempts."""
    use_cfg, r429, r503, noimg = True, 0, 0, 0
    while True:
        idx = ctx["idx"]
        if idx >= len(chain):
            return {"outcome": "fail", "reason": "후보 모델이 모두 거부함"}
        if ctx["calls"] >= MAX_CALLS:
            return {"outcome": "fail", "reason": f"이미지 생성 호출 상한 {MAX_CALLS}회 도달"}
        model = chain[idx]
        ctx["calls"] += 1
        t0 = time.time()
        status, j = _post(GEN_URL.format(model=model), _headers(ctx["key"]),
                          build_body(prompt, use_cfg), TIMEOUT)
        msg = _err_msg(j)
        att = {"theme": theme, "model": model, "status": status,
               "elapsed_s": round(time.time() - t0, 1), "reason": ""}
        ctx["attempts"].append(att)
        if status == 200:
            img, why = parse_image(j)
            if img:
                att["status"] = "ok"
                return {"outcome": "ok", "image": img[0], "mime": img[1], "model": model, "reason": ""}
            att["status"], att["reason"] = "no_image", _clean(why, ctx["key"])
            if "SAFETY" in why or "blockReason" in why or noimg >= 1:
                return {"outcome": "fail", "reason": att["reason"]}
            noimg += 1
            continue
        att["reason"] = _clean(msg[:200], ctx["key"])
        if status == 429:
            if r429 >= 1:
                return {"outcome": "quota", "reason": "429 RESOURCE_EXHAUSTED (무료 한도 초과)"}
            r429 += 1
            _sleep(5)
        elif status == 503 or status == 0:
            if r503 >= 2:
                return {"outcome": "fail", "reason": f"status={status} 재시도 소진"}
            _sleep((5, 15)[r503])
            r503 += 1
        elif status in (400, 404):
            if status == 400 and use_cfg and re.search(r"imageconfig|image_config|aspect", msg):
                use_cfg = False
            elif status == 404 or re.search(r"not found|not supported|is not supported", msg):
                ctx["idx"] += 1
                use_cfg = True
            elif status == 400 and use_cfg:
                use_cfg = False
            else:
                return {"outcome": "fail", "reason": f"400 {att['reason']}"}
        else:
            return {"outcome": "fail", "reason": f"status={status} {att['reason']}"}


def _find(pattern: str) -> Path | None:
    hits = sorted(OUT_DIR.glob(pattern)) if OUT_DIR.exists() else []
    return hits[0] if hits else None


def drive_copy(files: list[Path]) -> dict:
    try:
        if not DRIVE_ROOT.exists():
            return {"status": "skipped", "dir": str(DRIVE_DIR), "files": [], "reason": "경로 없음(드라이브 미연결)"}
        if not DRIVE_DIR.exists():
            return {"status": "skipped", "dir": str(DRIVE_DIR), "files": [], "reason": "경로 없음(cozy_concepts 폴더 없음)"}
        done = []
        for f in files:
            dst = DRIVE_DIR / f.name
            shutil.copy2(f, dst)
            if dst.stat().st_size != f.stat().st_size:
                return {"status": "skipped", "dir": str(DRIVE_DIR), "files": done, "reason": f"크기 불일치 {f.name}"}
            done.append(f.name)
        return {"status": "copied", "dir": str(DRIVE_DIR), "files": done}
    except OSError as e:
        return {"status": "skipped", "dir": str(DRIVE_DIR), "files": [], "reason": type(e).__name__}


def cmd_probe(key: str, arg_model: str | None) -> int:
    status, j = _get(LIST_URL, _headers(key), 60)
    print(f"키: {mask(key)}")
    if status != 200:
        print(f"모델 목록 실패: status={status}")
        return 4
    names = image_models(j)
    chain = choose_model(j, os.environ.get("GEMINI_IMAGE_MODEL"), arg_model)
    print(f"모델 총 수: {len(j.get('models') or [])}")
    print("이미지 모델: " + (", ".join(sorted(names, key=_rank)) or "(없음)"))
    print(f"선택될 모델: {chain[0]}  (시도 순서: {', '.join(chain)})")
    return 0


def cmd_dry_run(args) -> int:
    chain = choose_model(None, os.environ.get("GEMINI_IMAGE_MODEL"), args.model)
    themes = [args.theme] if args.theme else list(THEME_ORDER)
    print(f"모델(프로브 생략, 첫 후보): {chain[0]}  / 후보: {', '.join(chain)}")
    for t in themes:
        print(f"--- {t} (sha256 {prompt_hash(PROMPTS[t])})\n{PROMPTS[t]}")
    print(f"예상 이미지 생성 호출: {len(themes)}회 (상한 {MAX_CALLS}회) / 출력: {OUT_DIR}")
    return 0


def run(args) -> int:
    key = api_key()
    if not key:
        print("GEMINI_API_KEY 없음 — studio\\.env 확인")
        return 2
    themes = [args.theme] if args.theme else list(THEME_ORDER)
    report = {"schema": "cozy_concepts_v1", "created_at": datetime.now().isoformat(timespec="seconds"),
              "key": {"present": True, "masked": mask(key)}, "model_requested": None, "model_used": None,
              "attempts": [], "concepts": [], "sheet": None,
              "drive": {"status": "skipped", "dir": str(DRIVE_DIR), "files": []}, "resized": None, "notes": []}
    rc = 0
    try:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        status, lj = _get(LIST_URL, _headers(key), 60)
        if status != 200:
            lj = {}
            report["notes"].append(f"모델 목록 조회 실패 status={status} → 기본 체인 사용")
        chain = choose_model(lj, os.environ.get("GEMINI_IMAGE_MODEL"), args.model)
        report["model_requested"] = chain[0]
        log(f"키 {mask(key)} / 모델 후보 {chain}")
        ctx = {"key": key, "calls": 0, "idx": 0, "attempts": report["attempts"]}
        stopped = None
        for n, theme in enumerate(THEME_ORDER, 1):
            if theme not in themes:
                # 선택 안 한 테마라도 이미 만든 결과는 시트에 포함
                prompt = PROMPTS[theme]
                old = _find(f"cozy_library_{n}_{theme}_*_{prompt_hash(prompt)}_1920x1080.png")
                if old:
                    report["concepts"].append(_entry(n, theme, prompt, None, old, None))
                continue
            prompt, h = PROMPTS[theme], prompt_hash(PROMPTS[theme])
            if stopped:
                report["notes"].append(f"{theme}: 건너뜀 — {stopped}")
                continue
            tag = model_tag(chain[ctx["idx"]])
            old = None if args.force else _find(f"cozy_library_{n}_{theme}_{tag}_{h}_1920x1080.png")
            if old:
                log(f"{theme}: 기존 결과 재사용 {old.name}")
                report["concepts"].append(_entry(n, theme, prompt, chain[ctx["idx"]], old, _find(f"cozy_library_{n}_{theme}_{tag}_{h}_raw.*")))
                report["notes"].append(f"{theme}: 재사용(API 호출 0회)")
                continue
            log(f"{theme}: 생성 호출")
            res = generate_theme(prompt, theme, chain, ctx)
            if res["outcome"] != "ok":
                report["notes"].append(f"{theme}: 실패 — {res['reason']}")
                if res["outcome"] == "quota":
                    report["notes"].append("quota: 무료 한도 초과 — 멈춤. 다음에 필요한 것: 한도 리셋 대기(결제 전환 금지)")
                    rc = 4
                    stopped = "quota 로 전체 중단"
                continue
            model = res["model"]
            tag, ext = model_tag(model), EXT.get(res["mime"], ".png")
            raw = OUT_DIR / f"cozy_library_{n}_{theme}_{tag}_{h}_raw{ext}"
            final = OUT_DIR / f"cozy_library_{n}_{theme}_{tag}_{h}_1920x1080.png"
            raw.write_bytes(res["image"])
            info = convert_1920(res["image"], final)
            report["resized"] = info["resized"]
            if not info["resized"]:
                report["notes"].append(f"{theme}: 변환 생략 ({info.get('reason')})")
            report["model_used"] = model
            e = _entry(n, theme, prompt, model, final, raw)
            e["mime"] = res["mime"]
            report["concepts"].append(e)
            log(f"{theme}: 저장 {final.name} {e['width']}x{e['height']} {e['bytes']}B")
        got = [c for c in report["concepts"] if c["final_path"]]
        finals = [Path(c["final_path"]) for c in sorted(got, key=lambda c: c["n"]) if str(c["final_path"]).endswith("_1920x1080.png")]
        if len(finals) == len(THEME_ORDER) or (args.theme and finals):
            sheet = OUT_DIR / "concepts_sheet.png"
            if make_sheet(finals, sheet):
                report["sheet"] = str(sheet)
            else:
                report["notes"].append("시트 생략: 이미지 라이브러리 없음")
        report["drive"] = drive_copy(finals + ([Path(report["sheet"])] if report["sheet"] else []))
        if rc == 0:
            fresh = sum(1 for c in report["concepts"] if c["final_path"])
            if fresh < len(THEME_ORDER) and not args.theme:
                rc = 3 if fresh else 4
    except OSError as e:
        report["notes"].append(f"저장 실패: {type(e).__name__}")
        rc = 5
    finally:
        try:
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            body = json.dumps(report, ensure_ascii=False, indent=2)
            (OUT_DIR / f"concepts_report_{datetime.now():%Y%m%d-%H%M%S}.json").write_text(body, encoding="utf-8")
            (OUT_DIR / "concepts_report.json").write_text(body, encoding="utf-8")
        except OSError:
            rc = rc or 5
    log(f"rc={rc} 호출 {ctx['calls'] if 'ctx' in locals() else 0}회 노트 {report['notes']}")
    return rc


def _entry(n, theme, prompt, model, final: Path, raw: Path | None) -> dict:
    w, h = image_size(final)
    return {"n": n, "theme": theme, "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            "model": model, "raw_path": str(raw) if raw else None, "final_path": str(final),
            "width": w, "height": h, "bytes": final.stat().st_size, "mime": "image/png"}


# ================================================================ ComfyUI 백엔드 (#294) — 위 Gemini 경로는 그대로
OUT_COMFY_DIR = HERE / "output" / "concepts_comfy"
DRIVE_COMFY_DIR = DRIVE_ROOT / "shorts-queue" / "cozy_concepts_comfy"
GEMINI_DIR = OUT_DIR                      # #292 결과(비교용, 읽기만)
COMFY_W, COMFY_H = 1344, 768              # 16:9, 16배수 → fit_1920x1080 으로 1920x1080
COMFY_SEED = 294
COMFY_CHAIN = ("z_image_turbo", "flux2_klein_4b", "flux1_schnell", "illustrious_xl")
COMFY_BAT = HERE.parent / "5_start_comfyui.bat"
COMFY_MAX_MODELS = 2                      # 한 번 실행에서 시도할 모델 수(1차 + 폴백 1)


def _comfy_adapter(url: str):
    """어댑터 팩토리 — 테스트가 monkeypatch."""
    from ai_gateway.adapters.comfyui_image import ComfyImageAdapter
    return ComfyImageAdapter(base_url=url)


def _installed_models() -> list[dict]:
    """registry.detect_installed() — 테스트가 monkeypatch."""
    from ai_gateway import registry
    return registry.detect_installed()


def _comfy_url() -> str:
    from ai_gateway import registry
    return registry.COMFY_URL


def _ensure_comfy(adapter, wait_s: int = 120) -> bool:
    """꺼져 있으면 5_start_comfyui.bat 를 1회만 띄우고 최대 wait_s 초 기다린다. 테스트가 monkeypatch."""
    if adapter.is_up():
        return True
    import subprocess
    try:
        subprocess.Popen(["cmd", "/c", "start", "", "/min", str(COMFY_BAT)], cwd=str(COMFY_BAT.parent))
    except OSError:
        return False
    end = time.time() + wait_s
    while time.time() < end:
        time.sleep(5)
        if adapter.is_up():
            return True
    return False


def comfy_image_models(models: list[dict]) -> list[dict]:
    return [m for m in models if m.get("kind") == "image"]


def choose_comfy_model(models: list[dict], prefer: str | None = None, env: str | None = None) -> dict | None:
    """prefer → env → COMFY_CHAIN 중 installed && commercial_ok 첫 모델. 없으면 None.
    prefer/env 로 강제한 모델은 commercial_ok 가 아니어도 쓴다(경고는 호출자가 남김). 미설치는 항상 제외."""
    imgs = {m["id"]: m for m in comfy_image_models(models)}
    for want in (prefer, env):
        if want and want.strip() and imgs.get(want.strip(), {}).get("installed"):
            return imgs[want.strip()]
    for mid in COMFY_CHAIN:
        m = imgs.get(mid)
        if m and m.get("installed") and m.get("commercial_ok") is True:
            return m
    return None


def comfy_candidates(models: list[dict], first: dict) -> list[dict]:
    """first 다음에 시도할 폴백(체인 순서, 설치+상업 OK)까지 최대 COMFY_MAX_MODELS 개."""
    imgs = {m["id"]: m for m in comfy_image_models(models)}
    out = [first]
    for mid in COMFY_CHAIN:
        m = imgs.get(mid)
        if m and m["id"] != first["id"] and m.get("installed") and m.get("commercial_ok") is True:
            out.append(m)
    return out[:COMFY_MAX_MODELS]


def comfy_paths(n: int, theme: str, model_id: str, h12: str) -> tuple[Path, Path]:
    base = f"cozy_library_{n}_{theme}_{model_id}_{h12}"
    return OUT_COMFY_DIR / f"{base}_raw.png", OUT_COMFY_DIR / f"{base}_1920x1080.png"


def comfy_request(theme: str, n: int, model_id: str, h12: str):
    from ai_gateway.adapters.base import ImageRequest
    raw, _ = comfy_paths(n, theme, model_id, h12)
    return ImageRequest(model=model_id, prompt=PROMPTS[theme], seed=COMFY_SEED, width=COMFY_W, height=COMFY_H,
                        steps=None, negative="", out_path=str(raw), timeout_sec=300)


def _inventory(models: list[dict]) -> list[dict]:
    return [{"id": m["id"], "installed": bool(m.get("installed")), "license": m.get("license"),
             "commercial_ok": m.get("commercial_ok"), "missing": m.get("missing") or []}
            for m in comfy_image_models(models)]


def cmd_comfy_check() -> int:
    adapter = _comfy_adapter(_comfy_url())
    up = adapter.is_up()
    print(f"COMFY {_comfy_url()} up={up}")
    models = _installed_models()
    print(f"{'id':16} {'installed':9} {'license':22} {'commercial':10} missing")
    for r in _inventory(models):
        print(f"{r['id']:16} {str(r['installed']):9} {str(r['license']):22} {str(r['commercial_ok']):10} {r['missing']}")
    m = choose_comfy_model(models, None, os.environ.get("COZY_COMFY_MODEL"))
    if not m:
        print("선택 모델: 없음 — 설치된 상업용 이미지 모델이 없음. docs/reports/294_comfy_models.md 의 설치 명령 참고")
        return 3
    print(f"선택 모델: {m['id']} (steps {m.get('default_steps') or 8}, license {m.get('license')})")
    if not up:
        print("ComfyUI 꺼짐 — 5_start_comfyui.bat 더블클릭 후 재실행")
        return 3
    return 0


def cmd_comfy_dry_run(args) -> int:
    models = _installed_models()
    m = choose_comfy_model(models, args.comfy_model, os.environ.get("COZY_COMFY_MODEL"))
    if not m:
        print("선택 모델 없음 — 설치된 상업용 이미지 모델이 없음")
        return 3
    themes = [args.theme] if args.theme else list(THEME_ORDER)
    steps = m.get("default_steps") or 8
    print(f"모델: {m['id']} / 크기 {COMFY_W}x{COMFY_H} -> {W}x{H} / steps {steps} / seed {COMFY_SEED}")
    cands = comfy_candidates(models, m)
    print("폴백 후보: " + ", ".join(c["id"] for c in cands[1:]) if len(cands) > 1 else "폴백 후보: 없음")
    n_gen = len(themes) + (1 if args.compare_models and len(cands) > 1 else 0)
    print(f"예상 생성: {n_gen}장 (소요 시간은 실측 전 — 리포트에 기록) / 출력: {OUT_COMFY_DIR}")
    return 0


def _theme_n(theme: str) -> int:
    return THEME_ORDER.index(theme) + 1


def _read_img(p: Path):
    import cv2
    import numpy as np
    return cv2.imdecode(np.fromfile(str(p), np.uint8), cv2.IMREAD_COLOR)


def make_compare(pairs: list[tuple[Path, Path]], labels: list[tuple[str, str]], out: Path) -> bool:
    """좌/우 960x540 타일을 행으로 쌓는다. 라벨은 cv2 ASCII 만(없으면 라벨 생략)."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return False
    rows = []
    for (a, b), (la, lb) in zip(pairs, labels):
        tiles = []
        for p, lab in ((a, la), (b, lb)):
            im = _read_img(p)
            if im is None:
                return False
            t = cv2.resize(im, (960, 540), interpolation=cv2.INTER_AREA)
            band = t.copy()
            cv2.rectangle(band, (0, 0), (960, 34), (0, 0, 0), -1)
            t = cv2.addWeighted(band, 0.55, t, 0.45, 0)
            cv2.putText(t, lab, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
            tiles.append(t)
        rows.append(np.hstack(tiles))
    ok, buf = cv2.imencode(".png", np.vstack(rows))
    if not ok:
        return False
    out.write_bytes(buf.tobytes())
    return True


def _drive_copy_comfy(files: list[Path]) -> dict:
    d = DRIVE_COMFY_DIR
    try:
        if not DRIVE_ROOT.exists() or not d.parent.exists():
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


def _gen_one(adapter, cands: list[dict], state: dict, theme: str, n: int, report: dict) -> Path | None:
    """한 장 생성. state['idx'] 모델 → 실패 시 다음 모델로 1회 폴백(같은 모델 재시도 없음)."""
    h12 = prompt_hash(PROMPTS[theme])
    while state["idx"] < len(cands):
        model = cands[state["idx"]]
        req = comfy_request(theme, n, model["id"], h12)
        res = adapter.generate(model, req)
        att = {"theme": theme, "model": model["id"], "status": "ok" if res.ok else "fail",
               "steps": (res.extra or {}).get("steps") or model.get("default_steps") or 8,
               "elapsed_s": round(res.elapsed_sec or 0, 1), "peak_vram_mb": res.peak_vram_mb,
               "reason": None if res.ok else str(res.error)[:300]}
        report["attempts"].append(att)
        if res.ok and res.path:
            _, final = comfy_paths(n, theme, model["id"], h12)
            convert_1920(Path(res.path).read_bytes(), final)
            state["used"] = model["id"]
            return final
        state["idx"] += 1
        log(f"{theme}: {model['id']} 실패 — {att['reason']}")
    return None


def run_comfy(args) -> int:
    models = _installed_models()
    env = os.environ.get("COZY_COMFY_MODEL")
    report = {"schema": "cozy_concepts_comfy_v1", "created_at": datetime.now().isoformat(timespec="seconds"),
              "backend": "comfyui", "comfy": {"url": _comfy_url(), "up": False, "started_by_worker": False},
              "model_requested": None, "model_used": None, "inventory": _inventory(models),
              "size": f"{COMFY_W}x{COMFY_H} -> {W}x{H}", "seed": COMFY_SEED, "attempts": [], "concepts": [],
              "sheet": None, "compare_sheet": None, "compare_models": None,
              "drive": {"status": "skipped", "dir": str(DRIVE_COMFY_DIR), "files": [], "reason": None}, "notes": []}
    rc = 0
    try:
        OUT_COMFY_DIR.mkdir(parents=True, exist_ok=True)
        first = choose_comfy_model(models, args.comfy_model, env)
        if not first:
            report["notes"].append("설치된 상업용 이미지 모델 없음 — docs/reports/294_comfy_models.md 참고")
            return 3
        report["model_requested"] = first["id"]
        if first.get("commercial_ok") is not True:
            report["notes"].append(f"경고: {first['id']} commercial_ok:false (강제 지정)")
        adapter = _comfy_adapter(_comfy_url())
        was_up = adapter.is_up()
        if not _ensure_comfy(adapter):
            report["notes"].append("ComfyUI 꺼짐 — 5_start_comfyui.bat 더블클릭 후 재실행")
            return 3
        report["comfy"].update(up=True, started_by_worker=not was_up)
        cands = comfy_candidates(models, first)
        state = {"idx": 0, "used": None}
        themes = [args.theme] if args.theme else list(THEME_ORDER)
        for n, theme in enumerate(THEME_ORDER, 1):
            h12 = prompt_hash(PROMPTS[theme])
            if theme not in themes:
                old = comfy_paths(n, theme, first["id"], h12)[1]
                if old.exists():
                    report["concepts"].append(_comfy_entry(n, theme, first["id"], h12))
                continue
            if state["idx"] >= len(cands):
                report["notes"].append(f"{theme}: 건너뜀 — 모든 후보 모델 실패")
                continue
            mid = cands[state["idx"]]["id"]
            raw, final = comfy_paths(n, theme, mid, h12)
            if final.exists() and not args.force:
                log(f"{theme}: 기존 결과 재사용 {final.name}")
                state["used"] = mid
                report["notes"].append(f"{theme}: 재사용(GPU 0회)")
                report["concepts"].append(_comfy_entry(n, theme, mid, h12))
                continue
            log(f"{theme}: 생성 {mid}")
            if _gen_one(adapter, cands, state, theme, n, report):
                report["concepts"].append(_comfy_entry(n, theme, state["used"], h12))
            else:
                report["notes"].append(f"{theme}: 실패 — 후보 모델 소진")
        report["model_used"] = state["used"]
        finals = [Path(c["final_path"]) for c in sorted(report["concepts"], key=lambda c: c["n"])]
        if len(finals) == len(THEME_ORDER) or (args.theme and finals):
            sheet = OUT_COMFY_DIR / "concepts_sheet.png"
            if make_sheet(finals, sheet):
                report["sheet"] = str(sheet)
            else:
                report["notes"].append("시트 생략: 이미지 라이브러리 없음")
        _comfy_compare(args, report, models, cands, state, adapter, finals)
        extra = [Path(report[k]) for k in ("compare_sheet", "compare_models") if report[k]]
        extra += [Path(report["sheet"])] if report["sheet"] else []
        report["drive"] = _drive_copy_comfy(finals + extra)
        if len(report["concepts"]) < len(THEME_ORDER) and not args.theme:
            rc = 3 if report["concepts"] else 4
    except OSError as e:
        report["notes"].append(f"저장 실패: {type(e).__name__}")
        rc = 5
    finally:
        try:
            OUT_COMFY_DIR.mkdir(parents=True, exist_ok=True)
            body = json.dumps(report, ensure_ascii=False, indent=2)
            (OUT_COMFY_DIR / f"concepts_report_{datetime.now():%Y%m%d-%H%M%S}.json").write_text(body, encoding="utf-8")
            (OUT_COMFY_DIR / "concepts_report.json").write_text(body, encoding="utf-8")
        except OSError:
            rc = rc or 5
    log(f"rc={rc} 노트 {report['notes']}")
    return rc


def _comfy_entry(n: int, theme: str, model_id: str, h12: str) -> dict:
    raw, final = comfy_paths(n, theme, model_id, h12)
    e = _entry(n, theme, PROMPTS[theme], model_id, final, raw if raw.exists() else None)
    e.pop("mime", None)
    return e


def _comfy_compare(args, report: dict, models, cands, state, adapter, finals: list[Path]) -> None:
    # ① Gemini 비교
    gem = []
    for n, theme in enumerate(THEME_ORDER, 1):
        hits = sorted(GEMINI_DIR.glob(f"cozy_library_{n}_*_1920x1080.png")) if GEMINI_DIR.exists() else []
        gem.append(hits[0] if hits else None)
    if all(gem) and len(finals) == len(THEME_ORDER):
        out = OUT_COMFY_DIR / "compare_sheet.png"
        labs = [(f"{n} GEMINI", f"{n} COMFY") for n in range(1, 4)]
        if make_compare(list(zip(gem, finals)), labs, out):
            report["compare_sheet"] = str(out)
        else:
            report["notes"].append("compare_sheet: null — cv2 없음")
    else:
        report["notes"].append("compare_sheet: null — Gemini 시안 파일 없음(output/concepts/)")
    # ② 모델 비교
    if not args.compare_models:
        return
    used = state["used"]
    others = [m for m in comfy_candidates(models, next(m for m in models if m["id"] == used)) if m["id"] != used] \
        if used else []
    spiral = next((c for c in report["concepts"] if c["theme"] == "spiral"), None)
    if not others or not spiral:
        report["notes"].append("compare_models: null — 설치된 상업용 모델이 2개 미만이거나 spiral 결과 없음")
        return
    b = others[0]
    h12 = prompt_hash(PROMPTS["spiral"])
    _, bfinal = comfy_paths(1, "spiral", b["id"], h12)
    if not bfinal.exists() or args.force:
        sub = {"idx": 0, "used": None}
        if not _gen_one(adapter, [b], sub, "spiral", 1, report):
            report["notes"].append(f"compare_models: null — {b['id']} 생성 실패")
            return
    out = OUT_COMFY_DIR / "compare_models.png"
    if make_compare([(Path(spiral["final_path"]), bfinal)], [(f"A {used}", f"B {b['id']}")], out):
        report["compare_models"] = str(out)
    else:
        report["notes"].append("compare_models: null — cv2 없음")


# ---------------------------------------------------------------- 셀프테스트
def selftest() -> int:
    errs = []

    def check(ok, what):
        if not ok:
            errs.append(what)

    check(len(PROMPTS) == 3, "프롬프트 3개")
    for t, p in PROMPTS.items():
        check(all(s in p for s in ("16:9", "no text", "no hands", "no people")), f"{t} 필수 문구")
        check(not FORBIDDEN_RE.search(p), f"{t} 금지어")
    b = build_body("x")
    check(b["generationConfig"]["imageConfig"]["aspectRatio"] == "16:9", "body")
    check("imageConfig" not in build_body("x", False)["generationConfig"], "body 무 imageConfig")
    png = b"\x89PNG-fake"
    r = {"candidates": [{"content": {"parts": [{"inline_data": {"mime_type": "image/png",
                                                               "data": base64.b64encode(png).decode()}}]}}]}
    check(parse_image(r)[0] == (png, "image/png"), "parse snake")
    check(parse_image({"candidates": [{"finishReason": "IMAGE_SAFETY"}]})[0] is None, "parse safety")
    check(fit_1920x1080((1024, 1024))[0] == (0, 224, 1024, 800), "fit 1024")
    check(fit_1920x1080((1344, 768))[1] == (W, H), "fit 1344")
    check(choose_model({})[0] == DEFAULT_CHAIN[0], "기본 체인")
    check(model_tag("gemini-2.5-flash-image") == "25flashimage", "model_tag")
    # comfyui 경로 (네트워크 0)
    check(parse_args([]).backend == "gemini", "기본 backend")
    fake = [{"id": "anima", "kind": "image", "installed": True, "commercial_ok": False},
            {"id": "flux1_schnell", "kind": "image", "installed": True, "commercial_ok": True}]
    check((choose_comfy_model(fake) or {}).get("id") == "flux1_schnell", "comfy 모델 선택")
    check(choose_comfy_model([]) is None, "comfy 모델 없음")
    check(comfy_paths(1, "spiral", "m", "h")[1].name == "cozy_library_1_spiral_m_h_1920x1080.png", "comfy 파일명")
    print("selftest " + ("OK" if not errs else "FAIL: " + ", ".join(errs)))
    return 0 if not errs else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Cozy 도서관+동물 시안 3장 (#292 Gemini / #294 ComfyUI)")
    ap.add_argument("--backend", choices=("gemini", "comfyui"), default="gemini")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--theme", choices=THEME_ORDER)
    ap.add_argument("--model")
    ap.add_argument("--comfy-check", action="store_true")
    ap.add_argument("--comfy-model")
    ap.add_argument("--allow-download", action="store_true", help="이번 작업에서는 쓰지 않음(무시)")
    ap.add_argument("--compare-models", action="store_true")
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
    if args.backend == "comfyui":
        return cmd_comfy_dry_run(args) if args.dry_run else run_comfy(args)
    if args.dry_run:
        return cmd_dry_run(args)
    if args.probe:
        key = api_key()
        if not key:
            print("GEMINI_API_KEY 없음 — studio\\.env 확인")
            return 2
        return cmd_probe(key, args.model)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
