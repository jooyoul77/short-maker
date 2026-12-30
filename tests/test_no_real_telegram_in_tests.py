"""테스트 중 profile_lock 알림이 실제 텔레그램으로 나가지 않는다(2026-12-30 오경보 사건).

가짜 pid(999999)로 대기 시간 초과를 만들던 테스트가 실제 '브라우저 대기 시간 초과' 경고를 보냈다.
tests/conftest.py 의 자동 적용 설정이 profile_lock.notify 를 막아야 한다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_profile_lock_notify_is_blocked_in_tests(monkeypatch):
    from tools import profile_lock as pl
    from tools import tg_publish_approval as tg

    called = []
    monkeypatch.setattr(tg, "send_text", lambda *a, **k: called.append(a))
    pl.notify("⚠️ 테스트 경고 — 실제로 나가면 안 된다")
    assert called == []
