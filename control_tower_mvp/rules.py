"""1단계 규칙 R-01, R-01b, R-02, R-03, R-04, R-05, R-06, R-11. 순수 함수: 읽은 값 -> 색.
색: green / yellow / red / gray(판단 불가: 원본을 못 읽음). 입력이 없으면 추측하지 않고 gray 로 둔다."""
from __future__ import annotations

from datetime import datetime

from util import fmt_dur, fmt_ts, parse_ts

ORDER = {"gray": 0, "green": 1, "yellow": 2, "red": 3}
NOT_RUNNING = {"done", "failed", "error", "idle", "finished", "complete", "completed", "stopped", ""}


def _r(rid, title, color, detail):
    return {"id": rid, "title": title, "color": color, "detail": detail}


def r01(hb, thr):
    t = "워커 하트비트"
    if not hb:
        return _r("R-01", t, "gray", "하트비트 파일을 읽지 못함"), _r("R-01b", t + "(지연)", "gray", "하트비트 파일을 읽지 못함")
    age = hb.get("age_sec")
    if age is None:
        d = "last_beat 시각을 해석하지 못함"
        return _r("R-01", t, "gray", d), _r("R-01b", t + "(지연)", "gray", d)
    red, yel = thr["heartbeat_red_sec"], thr["heartbeat_yellow_sec"]
    d = f"마지막 박동 {hb.get('last_beat')} ({fmt_dur(age)} 전)"
    if age >= red:
        return _r("R-01", t, "red", d), _r("R-01b", t + "(지연)", "gray", "R-01 이 빨강이라 생략")
    if age >= yel:
        return _r("R-01", t, "green", d), _r("R-01b", t + "(지연)", "yellow", d)
    return _r("R-01", t, "green", d), _r("R-01b", t + "(지연)", "green", d)


def r02(hb, qs, thr):
    t = "연속 실패"
    n = None
    src = ""
    if hb and isinstance(hb.get("consecutive_failures"), int):
        n, src = hb["consecutive_failures"], "heartbeat"
    elif qs and isinstance(qs.get("consecutive_failures"), int):
        n, src = qs["consecutive_failures"], "queue/state.json"
    if n is None:
        return _r("R-02", t, "gray", "연속 실패 값을 읽지 못함")
    d = f"consecutive_failures={n} (출처 {src})"
    if n >= thr["fail_red"]:
        return _r("R-02", t, "red", d)
    if n >= thr["fail_yellow"]:
        return _r("R-02", t, "yellow", d)
    return _r("R-02", t, "green", d)


def r03(pr, thr):
    t = "실행 중 작업"
    if not pr:
        return _r("R-03", t, "gray", "progress.json 을 읽지 못함")
    status = str(pr.get("status") or "").lower()
    if status in NOT_RUNNING:
        return _r("R-03", t, "green", f"실행 중인 작업 없음 (status={pr.get('status')})")
    age = pr.get("age_sec")
    d = f"{pr.get('task')} / {pr.get('stage')} {pr.get('percent')}% / 마지막 갱신 {pr.get('updated_at')}"
    if age is None:
        return _r("R-03", t, "gray", d + " (갱신 시각을 해석하지 못함)")
    if age >= thr["hung_min"] * 60:
        return _r("R-03", t, "yellow", f"멈춤 의심: {fmt_dur(age)} 동안 갱신 없음. " + d)
    return _r("R-03", t, "green", "진행 중. " + d)


def r04(root, thr):
    t = "진짜 대기"
    if not root:
        return _r("R-04", t, "gray", "큐 폴더(G:) 를 읽지 못함")
    pend = root["pending"]
    extra = f" / 루트 잔여 복사본 {len(root['leftovers'])}건(처리됨), 오래된 미처리 {len(root['orphans'])}건(잔여 의심)"
    if not pend:
        return _r("R-04", t, "green", "진짜 대기 파일 없음" + extra)
    worst = max(pend, key=lambda x: x["age_min"])
    d = f"{len(pend)}건 대기, 가장 오래된 것 {worst['name']} ({fmt_dur(worst['age_min'] * 60)})" + extra
    if worst["age_min"] >= thr["pending_red_min"]:
        return _r("R-04", t, "red", d)
    return _r("R-04", t, "green", d)


def r05(dl_total, dl_new):
    t = "dead_letter"
    if dl_total is None:
        return _r("R-05", t, "gray", "dead_letter 를 읽지 못함")
    if dl_total == 0:
        return _r("R-05", t, "green", "확인 필요 항목 없음")
    if dl_new > 0:
        return _r("R-05", t, "red", f"새로 생긴 항목 {dl_new}건 포함, 확인 필요 {dl_total}건")
    return _r("R-05", t, "yellow", f"확인 필요 {dl_total}건 (이미 있던 항목)")


def r06(wd, r04_row):
    t = "워치독 로그"
    if not wd:
        return _r("R-06", t, "gray", "watchdog.log 를 읽지 못함")
    d = f"마지막 줄 {wd['last_ts']} {wd['last_kind']}: {wd['last_msg']} (최근 24시간 stall {wd['stall_24h']}회)"
    if wd["last_kind"] != "stall":
        return _r("R-06", t, "green", d)
    if r04_row["color"] == "red":
        return _r("R-06", t, "gray", "stall 이지만 R-04 가 빨강이라 R-04 를 따름. " + d)
    return _r("R-06", t, "yellow", "워치독 오탐 가능 (실제 대기 파일이 없는데 stall 로 기록됨). " + d)


def r11(state_ts, now: datetime, thr):
    t = "수집기"
    ts = parse_ts(state_ts)
    if ts is None:
        return _r("R-11", t, "red", "수집 기록이 없음. 수집이 멈췄습니다")
    age = (now - ts).total_seconds()
    d = f"마지막 수집 {state_ts} ({fmt_dur(age)} 전)"
    if age >= thr["collector_stale_min"] * 60:
        return _r("R-11", t, "red", "수집이 멈췄습니다. " + d)
    return _r("R-11", t, "green", d)


def evaluate(data: dict, thr: dict, now: datetime, dl_total, dl_new):
    """data: heartbeat, progress, queue_state, root, watchdog 의 읽기 결과(실패면 None). R-11 은 화면이 계산한다."""
    a, b = r01(data.get("heartbeat"), thr)
    row04 = r04(data.get("root"), thr)
    rules = [a, b, r02(data.get("heartbeat"), data.get("queue_state"), thr), r03(data.get("progress"), thr),
             row04, r05(dl_total, dl_new), r06(data.get("watchdog"), row04)]
    return rules


def worst(rules):
    best = "green"
    for r in rules:
        if r["color"] in ("yellow", "red") and ORDER[r["color"]] > ORDER[best]:
            best = r["color"]
    return best
