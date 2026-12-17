#!/usr/bin/env python3
"""#393 고정 자산 킷 CLI — 목록·검증·새 자산 자리 만들기.

    python scripts/asset_kit.py list  [--kit assets/studio_kit]
    python scripts/asset_kit.py validate [--kit assets/studio_kit] [--strict]
    python scripts/asset_kit.py new character --id mini_rabbit --name "미니토끼" \
        --sentence "..." --fixed "하얀 2.5D 치비 토끼" --forbidden "사람 얼굴"
    python scripts/asset_kit.py new set --id kr_bathroom_01 --name "한국 가정식 욕실" \
        --sentence "..." --lighting "따뜻한 전구색 간접광" --fixed "회색 줄눈"
    python scripts/asset_kit.py new prop --id homsuta_mold_gel_26 --name "홈스타 ..." \
        --sentence "..." --fixed "120ml 튜브 2개" \
        --product-name "홈스타 ..." --product-spec "120ml × 2개" --littly-no 26 --price "5,600원"

마지막 줄 `RESULT {...}` 1줄. 종료코드 0 성공 / 1 실패 / 2 인자 오류.
이미지는 만들지 않는다 — 빈 슬롯 PLACEHOLDER PNG 만 만든다(bang-film 과 같은 경계).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio.asset_kit import kit as kitmod  # noqa: E402
from studio.asset_kit import scaffold  # noqa: E402


def _print(obj: dict, code: int) -> int:
    print("RESULT " + json.dumps(obj, ensure_ascii=False))
    return code


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="#393 고정 자산 킷 (캐릭터·세트장·소품)")
    ap.add_argument("command", choices=("list", "validate", "new"))
    ap.add_argument("kind", nargs="?", choices=kitmod.KINDS, help="new 일 때 자산 종류")
    ap.add_argument("--kit", default="", help="킷 폴더(기본 assets/studio_kit)")
    ap.add_argument("--strict", action="store_true", help="자리(placeholder) 이미지도 실패로 본다")
    ap.add_argument("--id")
    ap.add_argument("--name")
    ap.add_argument("--sentence")
    ap.add_argument("--short", default="")
    ap.add_argument("--fixed", action="append", default=[], help="고정 문구(sentence 안에 글자 그대로)")
    ap.add_argument("--forbidden", action="append", default=[], help="프롬프트에 나오면 실패하는 금지어")
    ap.add_argument("--lighting", default="", help="set: 조명 고정 문구")
    ap.add_argument("--color-grade", default="", help="set: 색보정 고정 문구")
    ap.add_argument("--product-name", default="")
    ap.add_argument("--product-spec", default="")
    ap.add_argument("--price", default="")
    ap.add_argument("--littly-no", default="")
    ap.add_argument("--notes", default="")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)

    if a.command == "list":
        kit = kitmod.load_kit(a.kit)
        rows = [kitmod.describe(b) for kind in kitmod.KINDS
                for _, b in sorted(kit["assets"][kind].items())]
        return _print({"ok": not kit["errors"], "kit": kit["root_rel"], "assets": rows,
                       "count": len(rows), "errors": kit["errors"], "warnings": kit["warnings"]},
                      0 if not kit["errors"] else 1)

    if a.command == "validate":
        kit = kitmod.load_kit(a.kit)
        errors = list(kit["errors"])
        if a.strict:
            errors += [w for w in kit["warnings"] if "자리(placeholder)" in w or "비어 있다" in w]
        return _print({"ok": not errors, "kit": kit["root_rel"], "strict": a.strict,
                       "count": sum(len(v) for v in kit["assets"].values()),
                       "errors": errors, "warnings": kit["warnings"]}, 0 if not errors else 1)

    if not a.kind:
        return _print({"ok": False, "error": "new 에는 자산 종류가 필요하다(character|set|prop)"}, 2)
    missing = [flag for flag, value in (("--id", a.id), ("--name", a.name), ("--sentence", a.sentence))
               if not value]
    if missing:
        return _print({"ok": False, "error": "필수 인자 없음: " + ", ".join(missing)}, 2)
    product = None
    if a.kind == "prop":
        product = {"name": a.product_name, "spec": a.product_spec,
                   "price": a.price, "littly_no": a.littly_no}
        if not a.product_name or not a.product_spec or not a.littly_no:
            return _print({"ok": False, "error": "prop 은 --product-name/--product-spec/--littly-no 가 필요하다"}, 2)
    try:
        made = scaffold.new_asset(kitmod.kit_root(a.kit), a.kind, a.id, a.name, a.sentence,
                                  short=a.short, fixed=a.fixed, forbidden=a.forbidden,
                                  lighting=a.lighting, color_grade=a.color_grade,
                                  product=product, notes=a.notes, force=a.force)
    except kitmod.KitError as exc:
        return _print({"ok": False, "error": str(exc)}, 1)
    return _print({"ok": True, **made}, 0)


if __name__ == "__main__":
    sys.exit(main())
