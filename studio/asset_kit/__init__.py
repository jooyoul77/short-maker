"""#393 bang-film 방식 고정 자산 공장 — 캐릭터·세트장·소품 바이블과 바인딩 검증.

    from studio.asset_kit import kit, bind
    k = kit.load_kit("assets/studio_kit")
    res = bind.validate_bindings(k, shots_doc, run_dir=run_dir, spec=spec)

CLI: `python scripts/asset_kit.py list|validate|new`.
"""
from . import bind, kit, scaffold  # noqa: F401

__all__ = ["kit", "bind", "scaffold"]
