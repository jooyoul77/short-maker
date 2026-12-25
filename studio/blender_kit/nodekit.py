"""nodekit 공용 임포트 경로·프리셋. `use()` 한 번 호출 후 `from library.shapes import ...`, `import nodekit`."""
from __future__ import annotations
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).parent / "vendor" / "nodekit_skill"

def use() -> Path:
    """sys.path 에 nodekit 스킬 경로를 1회 추가하고 경로를 돌려준다."""
    p = str(SKILL_DIR)
    if p not in sys.path:
        sys.path.insert(0, p)
    return SKILL_DIR

def preset(name: str):
    """library.shapes 의 프리셋 함수(예: 'grass_tuft')를 이름으로 꺼낸다."""
    use()
    import importlib
    for mod in ("shapes", "materials", "scatter", "curve", "motion", "post"):
        m = importlib.import_module(f"library.{mod}")
        if hasattr(m, name):
            return getattr(m, name)
    raise KeyError(f"nodekit 프리셋 없음: {name}")
