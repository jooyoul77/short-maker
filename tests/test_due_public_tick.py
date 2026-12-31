"""계약 테스트: docs/specs/due_public_tick.md. 구현자는 이 파일을 수정하지 않는다."""
import json

from tools import due_public_tick as dpt


OUT = ("a_1: public_done \n"
       "b_2: public_failed \n"
       "c_3: unlisted_done 아직 1시간 전\n"
       "잡음 줄\n"
       "d_4: 이미 처리됨(public_done)\n")


def test_parse_output():
    r = dpt.parse_output(OUT)
    assert r == {"done": ["a_1"], "failed": ["b_2"], "waiting": ["c_3"]}
    assert dpt.parse_output("") == {"done": [], "failed": [], "waiting": []}


def test_run_tick_notifies_only_on_change(tmp_path):
    sent = []
    log = tmp_path / "l" / "due.log"
    r = dpt.run_tick(runner=lambda: (0, OUT), log_path=log, notify=sent.append, now=lambda: "2026-12-31T23:00:00")
    assert r["rc"] == 0 and r["done"] == ["a_1"] and r["failed"] == ["b_2"]
    assert len(sent) == 1 and sent[0].splitlines()[0] == "🌐 자동 공개 전환: 완료 1 · 실패 1"
    assert "✅ a_1" in sent[0] and "❌ b_2" in sent[0]
    rec = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
    assert rec["ts"] == "2026-12-31T23:00:00" and rec["rc"] == 0 and rec["done"] == 1 and rec["failed"] == 1 and rec["waiting"] == 1
    sent.clear()
    dpt.run_tick(runner=lambda: (0, "c_3: unlisted_done 아직 1시간 전\n"), log_path=log, notify=sent.append)
    assert sent == []                                                     # 기다리는 것뿐이면 알리지 않음


def test_run_tick_runner_failure_and_notify_error(tmp_path):
    sent = []
    r = dpt.run_tick(runner=lambda: (-1, ""), notify=sent.append)
    assert r["rc"] == -1 and sent and "실행 실패" in sent[0]

    def boom(_t):
        raise RuntimeError("tg down")
    assert dpt.run_tick(runner=lambda: (0, OUT), notify=boom)["done"] == ["a_1"]   # 알림 실패는 삼킨다
