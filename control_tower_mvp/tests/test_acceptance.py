"""합격 기준 A-01~A-07, A-11(코드 부분), A-12, A-13 의 단위 테스트. 가짜 환경만 쓴다."""
import json
import sqlite3
import time
from datetime import timedelta

import collector
import db
import rules
from conftest import NOW, ts


def run(env, now=NOW):
    return collector.run_once(env.cfg(), env.db, now)


def rule(state, rid):
    return next(r for r in state["rules"] if r["id"] == rid)


def test_A01_once_fast_and_exit0(env):
    t0 = time.time()
    assert collector.main(["--once", "--config", str(env.cfg_path), "--db", str(env.db), "--now", ts(NOW)]) == 0
    assert time.time() - t0 < 10
    assert db.latest_state(sqlite3.connect(env.db)) is not None


def test_healthy_all_green(env):
    s = run(env)
    assert s["worst"] == "green", [r for r in s["rules"] if r["color"] != "green"]


def test_A03_stale_heartbeat_red(env):
    env.heartbeat(NOW - timedelta(minutes=10))
    s = run(env)
    assert rule(s, "R-01")["color"] == "red"


def test_R01b_yellow_between(env):
    env.heartbeat(NOW - timedelta(seconds=200))
    s = run(env)
    assert rule(s, "R-01")["color"] == "green" and rule(s, "R-01b")["color"] == "yellow"


def test_A04_consecutive_failures(env):
    env.heartbeat(NOW - timedelta(seconds=5), fails=3)
    assert rule(run(env), "R-02")["color"] == "red"
    env.heartbeat(NOW - timedelta(seconds=5), fails=2)
    assert rule(run(env), "R-02")["color"] == "yellow"


def test_R03_hung(env):
    env.progress("running", NOW - timedelta(minutes=25))
    assert rule(run(env), "R-03")["color"] == "yellow"
    env.progress("running", NOW - timedelta(minutes=5))
    assert rule(run(env), "R-03")["color"] == "green"


def test_A05_dead_letter_baseline_then_new(env):
    for n in ("a.json", "b.json", "c.json"):
        env.dead(n, '{"error": "boom"}')
    s = run(env)
    r = rule(s, "R-05")
    assert r["color"] == "yellow" and "3건" in r["detail"]  # 이미 있던 3건은 신규가 아님
    env.dead("d.json")
    s = run(env, NOW + timedelta(minutes=1))
    assert rule(s, "R-05")["color"] == "red"  # 새로 생긴 것은 빨강
    conn = db.connect(env.db)
    db.ack(conn, "dead_letter:d.json", NOW)
    total, new = db.dead_letter_counts(conn)
    assert (total, new) == (3, 0)


def test_dead_letter_error_files_not_counted_and_masked(env):
    env.dead("x.json", '{"error": "api_key=AIzaSyA1234567890abcdefghijklmnop failed"}')
    s = run(env)
    assert s["dead_letter"]["count"] == 1
    blob = json.dumps(s, ensure_ascii=False)
    assert "AIzaSy" not in blob


def test_A06_root_leftover_is_handled_not_red(env):
    env.root_task("claude_task_258_x.txt", 600, done_as="20261212-010101_claude_task_258_x.txt")
    env.root_task("claude_task_299_y.txt", 300, done_as="20261213-010101_claude_task_299_y.txt")
    s = run(env)
    r = rule(s, "R-04")
    assert r["color"] == "green" and "잔여 복사본 2건" in r["detail"]


def test_R04_real_pending_red_and_orphan_yellowless(env):
    env.root_task("claude_task_400_z.txt", 45)
    assert rule(run(env), "R-04")["color"] == "red"
    env.root_task("claude_task_400_z.txt", 5)
    assert rule(run(env), "R-04")["color"] == "green"
    env.root_task("claude_task_v4.txt", 60 * 24 * 12)  # 12일 전 미처리 -> 잔여 의심
    s = run(env)
    assert rule(s, "R-04")["color"] == "green" and "잔여 의심" in rule(s, "R-04")["detail"]


def test_A07_watchdog_stall_yellow_with_false_positive_text(env):
    env.watchdog("stall: 대기 작업이 안 집혀 갑니다: claude_task_258_x.txt")
    s = run(env)
    r = rule(s, "R-06")
    assert r["color"] == "yellow" and "오탐 가능" in r["detail"]


def test_R06_follows_R04_when_red(env):
    env.watchdog("stall: 대기 작업이 안 집혀 갑니다")
    env.root_task("claude_task_401_q.txt", 90)
    s = run(env)
    assert rule(s, "R-04")["color"] == "red" and rule(s, "R-06")["color"] == "gray"


def test_R11_collector_stale():
    thr = {"collector_stale_min": 15}
    assert rules.r11(ts(NOW - timedelta(minutes=20)), NOW, thr)["color"] == "red"
    assert rules.r11(ts(NOW - timedelta(minutes=2)), NOW, thr)["color"] == "green"
    assert rules.r11(None, NOW, thr)["color"] == "red"


def test_A13_unknown_formats_do_not_crash(env):
    (env.root / "output/worker/heartbeat.json").write_text("{not json", encoding="utf-8")
    (env.root / "queue/state.json").write_text(json.dumps({"schema": "queue_state_v9"}), encoding="utf-8")
    (env.root / "output/worker/progress.json").write_text("[]", encoding="utf-8")
    (env.root / "output/worker/watchdog.log").write_bytes("[2026-12-14 00:00:00] stall: \xff\xfe 깨짐".encode("latin-1", "replace") + b"\n\x80\x81")
    (env.root / "output/worker/alerts.jsonl").write_text("not json\n{\"at\":\"x\"}\n", encoding="utf-8")
    s = run(env)
    assert set(s["errors"]) >= {"heartbeat", "queue_state", "progress"}
    assert rule(s, "R-01")["color"] == "gray" and rule(s, "R-03")["color"] == "gray"
    assert s["worst"] in ("green", "yellow", "red")


def test_missing_sources_isolated(env):
    (env.root / "output/worker/worker.log").unlink()
    (env.root / "output/worker/heartbeat.json").unlink()
    s = run(env)
    assert "worker_log" in s["errors"] and "heartbeat" in s["errors"]
    assert rule(s, "R-04")["color"] == "green"  # 다른 원본은 계속 동작


def test_worker_log_incremental_and_partial_line(env):
    env.wlog("[%s] === 클로드 task 시작: t1 ===\n[%s] === 클로드 task 완료: t1 (68s) -> done\\x ===\n" % (ts(NOW), ts(NOW)))
    s = run(env)
    assert s["worker_log"]["today_started"] == 1 and s["worker_log"]["today_done"] == 1
    env.wlog("[%s] === 클로드 task 시작: t2 ===\n[%s] === 클로드 task 완" % (ts(NOW), ts(NOW)), "a")  # 줄이 덜 쓰인 상태
    s = run(env)
    assert s["worker_log"]["today_started"] == 2 and s["worker_log"]["today_done"] == 1
    env.wlog("료: t2 (5s) -> d ===\n", "a")
    s = run(env)
    assert s["worker_log"]["today_done"] == 2
    s = run(env)  # 새 줄 없음: 중복 집계 없음
    assert s["worker_log"]["today_started"] == 2 and s["worker_log"]["today_done"] == 2


def test_worker_log_rotation_resets(env):
    env.wlog("[%s] === 클로드 task 시작: aaaaaaaaaaaaaaaaaaaaaaaaaa ===\n" % ts(NOW))
    run(env)
    env.wlog("[%s] === 클로드 task 시작: b ===\n" % ts(NOW + timedelta(minutes=1)))  # 더 짧아진 새 파일
    s = run(env, NOW + timedelta(minutes=2))
    assert s["worker_log"]["today_started"] == 2


def test_worker_log_failure_candidate_raw(env):
    env.wlog("[%s] task 실행 실패: code=1 api_key=SECRETVALUE12345\n" % ts(NOW))
    s = run(env)
    assert s["worker_log"]["today_failed_candidates"] == 1
    assert "SECRETVALUE12345" not in json.dumps(s, ensure_ascii=False)


def test_A12_no_secret_values_in_db(env):
    env.wlog("[%s] token=abcdefghijklmnop1234 Authorization: Bearer abcdefghijkl\n" % ts(NOW))
    env.dead("s.json", "password: hunter2hunter2")
    run(env)
    conn = sqlite3.connect(env.db)
    dump = "\n".join(str(r) for t in ("snapshots", "events", "alerts") for r in conn.execute(f"select * from {t}"))
    for bad in ("abcdefghijklmnop1234", "hunter2hunter2", "abcdefghijkl"):
        assert bad not in dump


def test_stored_state_has_no_unmasked_log_tail(env):
    env.wlog("[%s] GEMINI_API_KEY=AIzaSyDUMMYDUMMYDUMMYDUMMY1234\n" % ts(NOW))
    s = run(env)
    assert "AIzaSyDUMMY" not in json.dumps(s, ensure_ascii=False)


def test_failure_candidate_ignores_unprefixed_git_lines(env):
    env.wlog(" create mode 100644 .venv/lib/torch/utils/_traceback.py\n[%s] task 실행 실패: code=1\n" % ts(NOW))
    s = run(env)
    assert s["worker_log"]["today_failed_candidates"] == 1


def test_task_file_names_not_masked(env):
    from util import mask_secrets
    n = "claude_task_299_extract_sub_sunCx-MmhNk.txt"
    assert mask_secrets(n) == n
    assert mask_secrets("key AbCdEfGh1234AbCdEfGh1234AbCdEfGh1234") .endswith("***")
