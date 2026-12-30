"""테스트가 실제 운영 상태 폴더(state/approved_publish)를 건드리지 않는다.
(2026-12-30 14:19 Prod 전체 테스트가 failures.jsonl 에 6건을 남긴 사례)"""
from pathlib import Path

from scripts import approved_publish as ap

REAL = Path(__file__).resolve().parents[1] / "state" / "approved_publish"


def test_base_is_redirected_away_from_real_state():
    assert Path(ap.BASE).resolve() != REAL.resolve()
    assert "approved_state_base" in str(ap.BASE)
