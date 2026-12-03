"""0원 자동 이미지 검수 게이트 (Phase 18). FLUX 이미지 생성 직후, I2V 들어가기 전에 각 컷을 검사한다.

(a) OCR(RapidOCR → EasyOCR 순서로 있는 것 사용): 이미지 안에 글자가 2자 이상 읽히면 불합격
    (FLUX 가 간판·영어 문구·깨진 글자를 그려 넣는 사고 방지). OCR 패키지가 없으면 이 검사만 건너뛴다(경고).
(b) OpenCV(없으면 numpy 로 같은 계산): 평균 밝기 < 35(너무 어두움), 라플라시안 분산 < 10(심한 블러),
    명도 표준편차 < 8(단색/빈 화면) 이면 불합격.
불합격 컷만 seed 를 바꿔 최대 2회 재생성한다. 모두 로컬 CPU 연산이라 비용 0원.
끄기: `studio.cli image --no-gate` 또는 환경변수 SHORTS_IMAGE_GATE=0 (주문 JSON 의 "image_gate": false).
"""
from __future__ import annotations

import json
import os
import random
import re
import time
from pathlib import Path

import numpy as np

DARK_MEAN = 35.0       # 평균 밝기(0~255) 이 값 미만 = 너무 어두움
BLUR_VAR = 10.0        # 512px 폭으로 줄인 라플라시안 분산이 이 값 미만 = 블러
FLAT_STD = 8.0         # 명도 표준편차가 이 값 미만 = 단색/빈 화면
OCR_CONF = 0.5         # OCR 신뢰도 이 값 이상만 '글자'로 인정
OCR_MIN_CHARS = 2      # 글자(영문·숫자·한글) 2자 이상이면 불필요한 텍스트
MAX_RETRIES = 2

_OCR = {"engine": None, "name": None, "tried": False, "override": None}


# ------------------------------------------------------------------ 픽셀 검사
def _load_gray(path: Path) -> np.ndarray:
    try:
        import cv2
        g = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if g is not None:
            return g
    except ImportError:
        pass
    from PIL import Image
    return np.asarray(Image.open(path).convert("L"))


def _lap_var(g: np.ndarray) -> float:
    h, w = g.shape[:2]
    if w > 512:
        try:
            import cv2
            g = cv2.resize(g, (512, max(1, round(h * 512 / w))), interpolation=cv2.INTER_AREA)
        except ImportError:
            step = max(1, w // 512)
            g = g[::step, ::step]
    try:
        import cv2
        return float(cv2.Laplacian(g, cv2.CV_64F).var())
    except ImportError:
        a = g.astype(np.float64)
        lap = -4 * a[1:-1, 1:-1] + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:]
        return float(lap.var())


def pixel_check(path: Path) -> dict:
    g = _load_gray(Path(path))
    mean, std = float(g.mean()), float(g.std())
    lv = _lap_var(g)
    reasons = []
    if mean < DARK_MEAN:
        reasons.append(f"too_dark(mean={mean:.0f}<{DARK_MEAN:.0f})")
    if std < FLAT_STD:
        reasons.append(f"flat(std={std:.1f}<{FLAT_STD:.0f})")
    elif lv < BLUR_VAR:
        reasons.append(f"blurry(lap_var={lv:.1f}<{BLUR_VAR:.0f})")
    return {"mean": round(mean, 1), "std": round(std, 1), "lap_var": round(lv, 1), "reasons": reasons}


# ------------------------------------------------------------------ OCR
def set_ocr(fn) -> None:
    """테스트/교체용: fn(path) -> [(text, conf), ...] 또는 None(건너뜀). None 을 주면 원래대로."""
    _OCR["override"] = fn


def _init_ocr():
    if _OCR["tried"]:
        return
    _OCR["tried"] = True
    try:
        from rapidocr_onnxruntime import RapidOCR
        _OCR["engine"], _OCR["name"] = RapidOCR(), "rapidocr"
        return
    except Exception:
        pass
    try:
        import easyocr
        _OCR["engine"], _OCR["name"] = easyocr.Reader(["en", "ko"], gpu=False, verbose=False), "easyocr"
    except Exception:
        _OCR["engine"], _OCR["name"] = None, None


def ocr_texts(path: Path):
    """[(text, conf)] 또는 None(OCR 엔진 없음)."""
    if _OCR["override"]:
        return _OCR["override"](path)
    _init_ocr()
    eng = _OCR["engine"]
    if eng is None:
        return None
    if _OCR["name"] == "rapidocr":
        res, _ = eng(str(path))
        return [(str(t), float(c)) for _, t, c in (res or [])]
    return [(str(t), float(c)) for _, t, c in eng.readtext(str(path))]


def ocr_name() -> str:
    if _OCR["override"]:
        return "override"
    _init_ocr()
    return _OCR["name"] or "none"


def _char_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9가-힣]", text))


def check_image(path: Path, ocr: bool = True) -> dict:
    """{ok, reasons[], mean, std, lap_var, texts[], ocr}"""
    r = pixel_check(path)
    texts: list[str] = []
    ocr_used = "skipped"
    if ocr:
        found = ocr_texts(path)
        if found is not None:
            ocr_used = ocr_name()
            texts = [t.strip() for t, c in found if c >= OCR_CONF and _char_count(t) >= OCR_MIN_CHARS]
            if texts:
                r["reasons"].append("text(" + " | ".join(texts[:3])[:60] + ")")
    r.update({"ok": not r["reasons"], "texts": texts, "ocr": ocr_used})
    return r


# ------------------------------------------------------------------ 재생성 루프
def new_seed(kit: str, scene_id: str, attempt: int) -> int:
    return random.Random(f"{kit}:{scene_id}:{attempt}").randrange(1, 2**31 - 1)


def enabled(flag: bool | None = None) -> bool:
    if flag is not None:
        return flag
    return os.environ.get("SHORTS_IMAGE_GATE", "1").strip().lower() not in ("0", "false", "off", "no")


def ensure_scene(kit: str, scene_id: str, max_retries: int = MAX_RETRIES, log=print, generate=None, check=None) -> dict:
    """생성된 씬 이미지를 검사하고, 불합격이면 seed 를 바꿔 최대 max_retries 회 재생성한다.
    끝내 불합격이어도 마지막 이미지를 그대로 두고(경고 로그) 파이프라인은 계속 진행한다."""
    from studio.core import project as proj
    from studio.core.paths import KitPaths
    if generate is None:
        from studio.pipeline import image as _img
        generate = _img.generate
    check = check or check_image
    kp = KitPaths(kit)
    history = []
    ok = False
    for attempt in range(max_retries + 1):
        res = check(kp.scene_image(scene_id))
        history.append({"attempt": attempt, **{k: res[k] for k in ("ok", "reasons", "mean", "std", "lap_var", "ocr")}})
        if res["ok"]:
            ok = True
            break
        log(f"  [gate] {scene_id} 불합격({attempt + 1}/{max_retries + 1}): {', '.join(res['reasons'])}")
        if attempt == max_retries:
            log(f"  [gate] {scene_id} 재생성 한도({max_retries}회) 소진 - 마지막 이미지로 진행합니다. 직접 확인하세요.")
            break
        p = proj.load(kit)
        sc = next(s for s in p["scenes"] if s["id"] == scene_id)
        sc["seed"] = new_seed(kit, scene_id, attempt + 1)
        proj.save(kit, p)
        log(f"  [gate] {scene_id} seed -> {sc['seed']} 로 재생성")
        generate(kit, scene_id)
    summary = {"scene": scene_id, "ok": ok, "retries": len(history) - 1, "history": history}
    _record(kit, summary)
    return summary


def _record(kit: str, summary: dict) -> None:
    from studio.core.paths import KitPaths
    f = KitPaths(kit).out / "image_gate.json"
    try:
        data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, json.JSONDecodeError):
        data = {}
    data[summary["scene"]] = {**summary, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
