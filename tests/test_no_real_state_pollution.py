"""테스트가 실제 운영 상태 폴더(state/approved_publish)를 건드리지 않는다 — 모듈을 어떤 이름으로 불러도.
(2026-12-30 14:19 Prod 전체 테스트가 failures.jsonl 에 6건을 남긴 사례)"""
import sys
from pathlib import Path

from scripts import approved_publish as ap

ROOT = Path(__file__).resolve().parents[1]
REAL = (ROOT / "state" / "approved_publish").resolve()


def test_base_is_redirected_away_from_real_state():
    assert Path(ap.BASE).resolve() != REAL
    assert "sm_approved_base_" in str(ap.BASE)


def test_plain_module_name_is_redirected_too():
    """tools/·일부 테스트는 `import approved_publish`(최상위 이름)로 같은 파일을 또 불러온다."""
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import approved_publish as plain
    finally:
        sys.path.remove(str(ROOT / "scripts"))
    assert Path(plain.BASE).resolve() != REAL
