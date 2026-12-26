import json
from datetime import datetime, timedelta

from tools import tg_status


def test_title_and_status(tmp_path, monkeypatch):
    o, pr = tmp_path / "o", tmp_path / "p"
    o.mkdir(); pr.mkdir()
    (o / "claude_task_chat_1.txt").write_text(
        "# 작업 (GitHub 채팅방 댓글 #1에서 접수)\n\n[최우선]  [10년물 8컷 v3 폴리시] # lane: side\n", encoding="utf-8")
    (pr / "claude_task_chat_2.txt").write_text("# 작업 (x)\n\n[통계 롱폼 렌더] # lane: code\n", encoding="utf-8")
    assert tg_status.title_of(o / "claude_task_chat_1.txt") == "10년물 8컷 v3 폴리시"
    st = tmp_path / "s.json"
    st.write_text(json.dumps({"worker": {"current": {
        "name": "claude_task_chat_2.txt",
        "started_at": (datetime.now() - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")}}}), encoding="utf-8")
    monkeypatch.setattr(tg_status, "_eta_min", lambda n: 20)
    t = tg_status.status_text(st, o, pr)
    assert "[통계 롱폼 렌더]" in t and "경과 5분" in t and "남은 약 15분" in t
    assert "1. [10년물 8컷 v3 폴리시] · 접수 " in t and "(예상 20분)" in t and "전체 완료 예상 ~" in t


def test_stale_processing_not_shown_as_running(tmp_path):
    import os
    import time
    o, pr = tmp_path / "o", tmp_path / "p"
    o.mkdir(); pr.mkdir()
    old = pr / "claude_task_337_old.txt"
    old.write_text("[방송국 시범편 v3]\n", encoding="utf-8")
    t = time.time() - 30 * 3600
    os.utime(old, (t, t))
    new = pr / "bridge_20261226_1.txt"
    new.write_text("[실제 작업]\n", encoding="utf-8")
    txt = tg_status.status_text(tmp_path / "none.json", o, pr)
    assert "▶ 실행 중: [실제 작업]" in txt
    assert "stale" in txt and "30시간 경과" in txt
    new.unlink()
    txt = tg_status.status_text(tmp_path / "none.json", o, pr)
    assert "▶ 실행 중: 없음" in txt and "stale" in txt


def test_title_of_prefers_title_line(tmp_path):
    from tools.tg_status import title_of
    p = tmp_path / "a.txt"
    p.write_text("# route: claude\n# title: [관제 정리] 제목 # lane: side\n본문\n", encoding="utf-8")
    assert "route" not in title_of(p) and "제목" in title_of(p)
