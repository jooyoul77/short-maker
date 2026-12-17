"""#393 고정 자산 킷 — 폴더 규격·바이블 읽기·잠금(lock) 만들기.

`bangtutorial/bang-film` 의 locked bible 규칙을 우리 shotkit(1.3 `locks`)에 그대로 옮긴다.

- 자산마다 `bible.json` 하나. 고정 문구 `sentence` 는 어디서든 **글자 그대로** 복사된다.
- 이미지 토큰 `[gambar_<id>]`, 이미지 파일 이름은 폴더 안에서 고정
  (`characters/<id>/sheet.png` · `sets/<id>/plate.png` · `props/<id>/product.png`).
- 잠금 id: `lock_{character|place|prop}_{asset_id}` — shotkit 1.3 의 `locks[]` id 규격.

이 모듈은 읽기·해석만 한다(검증 규칙은 `bind.py`, 자리 만들기는 `scaffold.py`).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_KIT = ROOT / "assets" / "studio_kit"

KINDS = ("character", "set", "prop")
FOLDER = {"character": "characters", "set": "sets", "prop": "props"}
#: shotkit 1.3 `locks[].kind` enum(character|place|prop|vehicle|look)에 맞춘다.
LOCK_KIND = {"character": "character", "set": "place", "prop": "prop"}
IMAGE_NAME = {"character": "sheet.png", "set": "plate.png", "prop": "product.png"}
IMAGE_SLOT = {
    "character": "3면 기준 시트 — 왼쪽 클로즈업, 오른쪽 전신 정면·후면. 그림 위에 이름을 인쇄한다.",
    "set": "빈 세트장 plate — 가장 중요한 와이드 컷 앵글로 찍은 배경 한 장(사람·소품 없음).",
    "prop": "실제 제품 사진 — 라벨을 읽을 수 있는 정면, 쿠팡 대표 이미지 그대로.",
}
REQUIRED = {
    "character": ("name", "sentence", "short", "fixed"),
    "set": ("name", "sentence", "short", "fixed", "lighting"),
    "prop": ("name", "sentence", "short", "fixed", "product"),
}
PRODUCT_KEYS = ("name", "spec", "littly_no")


class KitError(ValueError):
    """바이블·킷이 규격을 어겼을 때. 메시지 여러 줄을 담는다."""


# --------------------------------------------------------------- 경로·이름
def kit_root(path=None) -> Path:
    """킷 루트. 상대 경로는 리포 루트 기준."""
    if path is None or path == "":
        return DEFAULT_KIT
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def rel(path: Path) -> str:
    """리포 밖 경로도 안전하게 표시하는 상대 경로(POSIX 구분자)."""
    try:
        return Path(os.path.relpath(Path(path).resolve(), ROOT)).as_posix()
    except (ValueError, OSError):
        return Path(path).as_posix()


def token(asset_id: str) -> str:
    return f"[gambar_{asset_id}]"


def lock_id(kind: str, asset_id: str) -> str:
    return f"lock_{LOCK_KIND[kind]}_{asset_id}"


def parse_lock_id(lock: str) -> tuple[str, str] | None:
    """`lock_place_kr_bathroom_01` → (`set`, `kr_bathroom_01`). 규격 밖이면 None."""
    if not isinstance(lock, str) or not lock.startswith("lock_"):
        return None
    body = lock[len("lock_"):]
    for kind, prefix in (("character", "character_"), ("set", "place_"), ("prop", "prop_")):
        if body.startswith(prefix):
            return kind, body[len(prefix):]
    return None


def bible_path(root: Path, kind: str, asset_id: str) -> Path:
    return Path(root) / FOLDER[kind] / asset_id / "bible.json"


def image_path(root: Path, kind: str, asset_id: str) -> Path:
    return Path(root) / FOLDER[kind] / asset_id / IMAGE_NAME[kind]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    try:
        return sha256_bytes(Path(path).read_bytes())
    except OSError:
        return ""


# --------------------------------------------------------------- 바이블 검사
def check_bible(kind: str, asset_id: str, data) -> list[str]:
    """바이블 한 개의 자기모순을 잡는다. 반환값이 비면 통과."""
    errors: list[str] = []
    where = f"{FOLDER[kind]}/{asset_id}/bible.json"
    if kind not in KINDS:
        return [f"{where}: 알 수 없는 자산 종류 '{kind}'"]
    if not isinstance(data, dict):
        return [f"{where}: 최상위가 JSON 객체가 아니다"]
    if str(data.get("id") or "") != asset_id:
        errors.append(f"{where}: id '{data.get('id')}' 가 폴더 이름 '{asset_id}' 과 다르다")
    if not re.fullmatch(r"[a-z0-9_]+", str(asset_id)):
        errors.append(f"{where}: id '{asset_id}' 는 소문자·숫자·밑줄만 쓴다(잠금 id 규격)")
    elif len(lock_id(kind, asset_id)) - len("lock_") > 40:
        errors.append(f"{where}: id '{asset_id}' 가 길어 잠금 id 가 shotkit 규격(40자)을 넘는다")
    if str(data.get("kind") or "") != kind:
        errors.append(f"{where}: kind '{data.get('kind')}' 가 '{kind}' 가 아니다")
    for key in REQUIRED[kind]:
        value = data.get(key)
        if value in (None, "", [], {}):
            errors.append(f"{where}: '{key}' 가 비었다")
    token_value = str(data.get("token") or "")
    if token_value and token_value != token(asset_id):
        errors.append(f"{where}: token '{token_value}' 는 '{token(asset_id)}' 여야 한다")

    sentence = str(data.get("sentence") or "")
    if sentence and "\n" in sentence.strip():
        errors.append(f"{where}: sentence 는 한 문단(줄바꿈 없이)으로 쓴다")

    fixed = data.get("fixed")
    if fixed is not None and not isinstance(fixed, list):
        errors.append(f"{where}: fixed 는 문자열 배열이어야 한다")
        fixed = []
    for item in fixed or []:
        text = str(item or "")
        if not text.strip():
            errors.append(f"{where}: fixed 에 빈 문자열이 있다")
        elif sentence and text not in sentence:
            errors.append(f"{where}: 고정 문구 '{text}' 가 sentence 에 글자 그대로 없다")

    forbidden = data.get("forbidden")
    if forbidden is not None and not isinstance(forbidden, list):
        errors.append(f"{where}: forbidden 은 문자열 배열이어야 한다")
        forbidden = []
    for item in forbidden or []:
        text = str(item or "")
        if text and sentence and text in sentence:
            errors.append(f"{where}: 금지어 '{text}' 가 sentence 안에 있다(자기모순)")

    image = data.get("image")
    if image is not None:
        if not isinstance(image, dict):
            errors.append(f"{where}: image 는 객체여야 한다")
        else:
            declared = str(image.get("path") or "")
            if declared and declared != IMAGE_NAME[kind]:
                errors.append(f"{where}: image.path '{declared}' 는 '{IMAGE_NAME[kind]}' 여야 한다")
            status = str(image.get("status") or "placeholder")
            if status not in ("placeholder", "approved"):
                errors.append(f"{where}: image.status '{status}' 는 placeholder|approved 만 쓴다")

    if kind == "prop":
        product = data.get("product")
        if not isinstance(product, dict):
            errors.append(f"{where}: product 는 객체여야 한다")
        else:
            for key in PRODUCT_KEYS:
                if str(product.get(key) or "") == "":
                    errors.append(f"{where}: product.{key} 가 비었다")
    if kind == "set":
        text = str(data.get("lighting") or "")
        if text and len(text) < 10:
            errors.append(f"{where}: lighting 이 너무 짧다(조명 고정 문구를 한 문장으로 쓴다)")
    return errors


# --------------------------------------------------------------- 읽기
def load_bible(root, kind: str, asset_id: str) -> dict:
    """바이블 하나를 읽어 해석된 필드를 붙여 돌려준다. 규격 위반은 KitError."""
    root = Path(root)
    path = bible_path(root, kind, asset_id)
    if not path.exists():
        raise KitError(f"바이블이 없다: {rel(path)}")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise KitError(f"{rel(path)}: JSON 해석 실패 — {exc}") from exc
    errors = check_bible(kind, asset_id, data)
    if errors:
        raise KitError("\n".join(errors))
    return _annotate(data, root, kind, asset_id)


def _annotate(data: dict, root: Path, kind: str, asset_id: str) -> dict:
    item = dict(data)
    item["kind"] = kind
    item["id"] = asset_id
    item.setdefault("token", token(asset_id))
    item.setdefault("image", {})
    item["image"] = dict(item["image"] or {})
    item["image"].setdefault("path", IMAGE_NAME[kind])
    item["image"].setdefault("status", "placeholder")
    item["image"].setdefault("slot", IMAGE_SLOT[kind])
    item["fixed"] = [str(x) for x in (item.get("fixed") or [])]
    item["forbidden"] = [str(x) for x in (item.get("forbidden") or [])]
    item["dir"] = Path(root) / FOLDER[kind] / asset_id
    item["image_path"] = Path(root) / FOLDER[kind] / asset_id / item["image"]["path"]
    item["lock_id"] = lock_id(kind, asset_id)
    return item


def load_kit(path=None) -> dict:
    """킷 전체를 읽는다. 깨진 바이블은 `errors` 에 모으고 인덱스에서 뺀다.

    반환: {root, root_rel, assets: {kind: {id: bible}}, locks: {lock_id: bible},
           errors: [str], warnings: [str]}
    """
    root = kit_root(path)
    errors: list[str] = []
    warnings: list[str] = []
    assets: dict[str, dict[str, dict]] = {kind: {} for kind in KINDS}
    locks: dict[str, dict] = {}

    if not root.exists():
        return {"root": root, "root_rel": rel(root), "assets": assets, "locks": locks,
                "errors": [f"킷 폴더가 없다: {rel(root)} (python scripts/asset_kit.py new ... 로 만든다)"],
                "warnings": warnings}
    for kind in KINDS:
        folder = root / FOLDER[kind]
        if not folder.is_dir():
            errors.append(f"킷 구역이 없다: {rel(folder)}")
            continue
        for child in sorted(p for p in folder.iterdir() if p.is_dir()):
            try:
                bible = load_bible(root, kind, child.name)
            except KitError as exc:
                errors.extend(str(exc).splitlines())
                continue
            assets[kind][child.name] = bible
            locks[bible["lock_id"]] = bible
            if not bible["image_path"].exists():
                warnings.append(f"{rel(bible['image_path'])}: 이미지 자리가 비어 있다"
                                f" — {bible['image']['slot']}")
            elif bible["image"]["status"] != "approved":
                warnings.append(f"{rel(bible['image_path'])}: 자리(placeholder) 이미지다"
                                " — 승인한 시트/plate/제품 사진으로 바꾸고 status 를 approved 로 둔다")
    return {"root": root, "root_rel": rel(root), "assets": assets, "locks": locks,
            "errors": errors, "warnings": warnings}


def asset_ids(kit: dict, kind: str) -> list[str]:
    return sorted((kit.get("assets") or {}).get(kind, {}).keys())


def lock_payload(bible: dict, run_dir=None) -> dict:
    """바이블 → shotkit 1.3 `locks[]` 한 항목. `image` 는 실행 폴더 기준 상대경로."""
    payload = {
        "id": bible["lock_id"],
        "kind": LOCK_KIND[bible["kind"]],
        "name": bible["name"],
        "sentence": bible["sentence"],
    }
    image = Path(bible["image_path"])
    if run_dir is not None:
        try:
            payload["image"] = Path(os.path.relpath(image, Path(run_dir))).as_posix()
        except (ValueError, OSError):
            payload["image"] = image.as_posix()
    else:
        payload["image"] = rel(image)
    return payload


def describe(bible: dict) -> dict:
    """`scripts/asset_kit.py list` 한 줄 요약."""
    return {
        "kind": bible["kind"], "id": bible["id"], "name": bible["name"],
        "lock": bible["lock_id"], "token": bible["token"],
        "image": rel(bible["image_path"]),
        "image_status": bible["image"]["status"],
        "image_sha256": sha256_file(bible["image_path"])[:16],
        "fixed": len(bible["fixed"]),
    }
