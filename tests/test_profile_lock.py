import os

import pytest

from tools import profile_lock as pl


def test_lock_blocks_other_owner_and_reclaims_stale(tmp_path, monkeypatch):
    p = tmp_path / "x.lock"
    monkeypatch.setattr(pl, "_held", 0)
    # 살아 있는 다른 소유자(부모 프로세스 pid 대신 현재 pid+1 은 불확실 → _alive 를 고정)
    p.write_text("999999 1")
    monkeypatch.setattr(pl, "_alive", lambda pid: True)
    with pytest.raises(TimeoutError):
        pl.acquire(0.1, path=p, poll_s=0.05)
    monkeypatch.setattr(pl, "_alive", lambda pid: False)   # 소유 프로세스 종료 → 회수
    pl.acquire(1, path=p, poll_s=0.05)
    assert p.read_text().split()[0] == str(os.getpid())
    pl.acquire(1, path=p)          # 재진입
    pl.release(path=p)
    assert p.exists()              # 아직 한 번 더 잡고 있음
    pl.release(path=p)
    assert not p.exists()


def test_context_manager_releases(monkeypatch, tmp_path):
    p = tmp_path / "c.lock"
    monkeypatch.setattr(pl, "_held", 0)
    monkeypatch.setattr(pl, "LOCK", p)
    monkeypatch.setattr(pl.acquire, "__kwdefaults__", {"path": p, "poll_s": 2.0})
    monkeypatch.setattr(pl.release, "__kwdefaults__", {"path": p})
    with pl.profile_lock(1):
        assert p.exists()
    assert not p.exists()


def test_child_inherits_parent_lock(monkeypatch, tmp_path):
    p = tmp_path / "i.lock"
    p.write_text("4242 1")                       # 부모가 잡은 잠금
    monkeypatch.setattr(pl, "_held", 0)
    monkeypatch.setattr(pl, "_inherited", False)
    monkeypatch.setattr(pl, "_alive", lambda pid: True)
    monkeypatch.setenv("PROFILE_LOCK_HOLDER", "4242")
    pl.acquire(0.1, path=p)                      # 교착 없이 통과
    pl.release(path=p)
    assert p.exists()                            # 자식은 부모 잠금을 지우지 않는다


def test_status_and_wait_notice(monkeypatch, tmp_path):
    p = tmp_path / "s.lock"
    monkeypatch.setattr(pl, "_held", 0)
    monkeypatch.setattr(pl, "_inherited", False)
    sent = []
    monkeypatch.setattr(pl, "notify", lambda t: sent.append(t))
    monkeypatch.setattr(pl, "WAIT_NOTICE_S", 0.0)
    p.write_text(f"{os.getpid() + 0} 1 앞작업", encoding="utf-8")           # 같은 pid → 회수되므로 다른 살아있는 소유자로 가정
    monkeypatch.setattr(pl, "_alive", lambda pid: True)
    p.write_text("999999 1 앞작업", encoding="utf-8")
    with pytest.raises(TimeoutError):
        pl.acquire(0.3, path=p, poll_s=0.05, label="내작업")
    assert any("대기 중" in m for m in sent) and any("초과" in m for m in sent)
    st = pl.status(path=p)
    assert "앞작업" in st["holder"]["text"] and st["waiters"] == []   # 타임아웃 후 대기자 파일 정리
