"""생존 신호등 화면 (1단계). 실행: run_app.bat  ->  http://127.0.0.1:8501
DB(data\\system.db)만 읽는다. 원본 파일은 열지 않는다. 쓰는 것은 '확인함' 버튼이 DB 에 남기는 기록뿐이다."""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st  # noqa: E402

import db  # noqa: E402
import rules  # noqa: E402
import settings  # noqa: E402
from util import fmt_dur, parse_ts  # noqa: E402

ICON = {"green": "🟢", "yellow": "🟡", "red": "🔴", "gray": "⚪"}
LABEL = {"green": "정상", "yellow": "주의", "red": "문제", "gray": "판단 불가"}


def apply_dead_letter(state: dict, conn) -> dict:
    """확인함 처리 뒤 저장된 상태의 R-05 와 전체 색을 다시 맞춘다."""
    total, new = db.dead_letter_counts(conn)
    row = rules.r05(total, new)
    state["rules"] = [row if r["id"] == "R-05" else r for r in state["rules"]]
    state["worst"] = rules.worst(state["rules"])
    if state.get("dead_letter"):
        state["dead_letter"]["open"] = [
            {"key": r[0], "name": r[0].split(":", 1)[1], "first_seen": r[1], "level": r[2], "text": r[3]}
            for r in db.unacked(conn, "dead_letter:")]
    return state


def build_view(cfg, now: datetime):
    """화면에 쓸 값을 만든다(테스트에서도 호출). 반환: (state 또는 None, ts, r11 행)."""
    try:
        conn = db.open_existing(cfg["_db"])
    except FileNotFoundError:
        return None, None, rules.r11(None, now, cfg["thresholds"])
    try:
        got = db.latest_state(conn)
    finally:
        conn.close()
    if not got:
        return None, None, rules.r11(None, now, cfg["thresholds"])
    ts, state = got
    return state, ts, rules.r11(ts, now, cfg["thresholds"])


def render(cfg):
    now = datetime.now()
    state, ts, r11 = build_view(cfg, now)
    if state is None:
        st.error("🔴 수집 기록이 없습니다. 수집이 멈췄습니다. run_collector.bat 을 먼저 실행하세요.")
        return
    rows = list(state["rules"]) + [r11]
    worst = rules.worst(rows)
    stale = r11["color"] == "red"
    errs = state.get("errors") or {}
    if stale:
        st.error("🔴 수집이 멈췄습니다. 아래 값은 오래된 것입니다. " + r11["detail"])
    head = {"green": "🟢 모두 정상", "yellow": "🟡 주의할 것이 있습니다", "red": "🔴 문제가 있습니다"}[worst]
    (st.error if worst == "red" else st.warning if worst == "yellow" else st.success)(head)
    if errs:
        st.warning(f"읽지 못한 원본 {len(errs)}개: " + ", ".join(errs))
    st.caption(f"마지막 수집 {ts}")

    hb, pr, ql, rt = state.get("heartbeat"), state.get("progress"), state.get("worker_log"), state.get("root")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown("**워커**")
        if hb:
            st.write(f"박동 {fmt_dur(hb['age_sec'])} 전")
            st.write(f"연속 실패 {hb['consecutive_failures']}")
        else:
            st.write("읽지 못함")
    with c2:
        st.markdown("**지금 작업**")
        if pr:
            st.write(f"{pr.get('task') or '-'}")
            st.write(f"{pr.get('stage') or '-'} {pr.get('percent') if pr.get('percent') is not None else ''}% ({pr.get('status')})")
        else:
            st.write("읽지 못함")
    with c3:
        st.markdown("**대기**")
        if rt:
            st.write(f"진짜 대기 {len(rt['pending'])}건")
            st.write(f"루트 잔여 {len(rt['leftovers'])}건 (처리됨)")
        else:
            st.write("읽지 못함")
    with c4:
        st.markdown("**오늘**")
        if ql:
            st.write(f"시작 {ql['today_started']} / 완료 {ql['today_done']}")
            st.write(f"실패 후보 {ql['today_failed_candidates']} / 재시작 {ql['today_restarts']}")
        else:
            st.write("읽지 못함")

    st.subheader("규칙")
    for r in rows:
        st.write(f"{ICON[r['color']]} **{r['id']} {r['title']}** · {LABEL[r['color']]} — {r['detail']}")

    conn = None
    dl = state.get("dead_letter")
    if dl and dl.get("open"):
        st.subheader("dead_letter 확인 필요")
        try:
            conn = db.connect(cfg["_db"])
        except Exception as e:  # noqa: BLE001
            st.warning(f"DB 를 열지 못해 확인함 버튼을 쓸 수 없습니다: {type(e).__name__}")
        for it in dl["open"]:
            a, b = st.columns([5, 1])
            a.write(f"{ICON[it['level']]} `{it['name']}` (처음 본 시각 {it['first_seen']}) {it['text'] if it['text'] != it['name'] else ''}")
            if conn is not None and b.button("확인함", key="ack_" + it["key"]):
                db.ack(conn, it["key"], now)
                db.update_state(conn, ts, apply_dead_letter(state, conn))
                st.rerun()
        if conn is not None:
            conn.close()

    al = state.get("alerts")
    st.subheader("최근 알림 20건")
    if al and al["items"]:
        for x in al["items"][:20]:
            st.write(f"`{x['at']}` {x['kind']} — {x['text']}")
    else:
        st.write("없음" if al else "읽지 못함")

    st.subheader("worker.log 마지막 20줄")
    st.code("\n".join(ql["tail"]) if ql else "읽지 못함", language=None)
    if ql and ql.get("failed_samples"):
        with st.expander("오늘 실패 후보 줄 (문구를 추측하지 않고 원문 그대로)"):
            st.code("\n".join(ql["failed_samples"]), language=None)
    if errs:
        with st.expander("읽지 못한 원본의 사유"):
            for k, v in errs.items():
                st.write(f"**{k}**: {v}")


def main():
    st.set_page_config(page_title="생존 신호등", layout="wide")
    cfg = settings.load()
    st.title("생존 신호등")
    sec = int(cfg["ui"].get("refresh_sec", 30))

    @st.fragment(run_every=sec)
    def live():
        render(cfg)

    live()


if __name__ == "__main__":
    main()
