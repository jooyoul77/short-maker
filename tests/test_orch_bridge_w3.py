"""W3: worker↔parallel_orch 연결 폴백·동적 한도 테스트."""
import json
from studio import orch_bridge, worker


def test_locks_wrapped_and_reentrant_semantics():
    assert worker.lane_lock("code") is worker.CODE_LOCK
    with worker.HEAVY_LOCK:
        assert worker.HEAVY_LOCK.locked()
    assert not worker.HEAVY_LOCK.locked()


def test_fallback_when_orch_missing(tmp_path, monkeypatch):
    monkeypatch.setitem(orch_bridge._state, "orch", None)
    legacy = object()
    assert orch_bridge.wrap(legacy, "gpu") is legacy
    assert orch_bridge.route("code_draft") == ("claude", ("cpu_io",))
    assert orch_bridge.free_chain_order() == ["claude"]


def test_side_limit_dynamic(tmp_path):
    orch_bridge.init(tmp_path)
    assert orch_bridge.side_limit(2) == 2          # 설정 파일 없음 → default
    (tmp_path / "runtime_config.json").write_text(json.dumps({"side_max": 6}))
    v1 = orch_bridge.side_limit(2)
    assert v1 in (2, 3, 4, 5, 6) and v1 >= 1       # 상향은 1슬롯씩
    (tmp_path / "runtime_config.json").write_text(json.dumps({"side_max": 1}))
    assert orch_bridge.side_limit(2) == 1          # 하향 즉시
    orch_bridge.init(worker.LOG_DIR)               # 원복


def test_bounded_side_respects_limit():
    lock = worker._BoundedSide(4, limit=lambda d: 1)
    with lock:
        assert lock._active == 1
