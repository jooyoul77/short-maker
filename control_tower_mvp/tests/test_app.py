"""A-02 의 화면 부분(Streamlit AppTest). 실제 포트 8501 확인은 윈도우에서 따로 한다."""
from datetime import datetime, timedelta

import collector
import db
from streamlit.testing.v1 import AppTest

APP = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "app.py")


def texts(at):
    out = []
    for kind in ("error", "warning", "success", "markdown", "code", "subheader", "caption"):
        out += [str(e.value) for e in getattr(at, kind)]
    return "\n".join(out)


def make_app(env, monkeypatch):
    monkeypatch.setenv("CT_CONFIG", str(env.cfg_path))
    return AppTest.from_file(APP, default_timeout=20)


def test_no_db_shows_stopped(env, monkeypatch):
    at = make_app(env, monkeypatch).run()
    assert not at.exception
    assert "수집이 멈췄습니다" in texts(at)


def test_healthy_screen(env, monkeypatch):
    collector.run_once(env.cfg(), env.db, datetime.now())
    at = make_app(env, monkeypatch).run()
    assert not at.exception
    t = texts(at)
    assert "모두 정상" in t and "R-01" in t and "R-11" in t


def test_stale_collection_banner(env, monkeypatch):
    collector.run_once(env.cfg(), env.db, datetime.now() - timedelta(minutes=30))
    at = make_app(env, monkeypatch).run()
    assert not at.exception
    assert "수집이 멈췄습니다" in texts(at)


def test_dead_letter_ack_button_writes_only_db(env, monkeypatch):
    for n in ("a.json", "b.json"):
        env.dead(n, '{"e":1}')
    collector.run_once(env.cfg(), env.db, datetime.now())
    before = sorted(p.name for p in (env.root / "queue/dead_letter").iterdir())
    at = make_app(env, monkeypatch).run()
    assert "R-05" in texts(at) and len(at.button) == 2
    at.button[0].click().run()
    assert not at.exception
    conn = db.connect(env.db)
    assert db.dead_letter_counts(conn)[0] == 1
    assert sorted(p.name for p in (env.root / "queue/dead_letter").iterdir()) == before  # 원본 그대로
    assert "확인 필요 1건" in texts(at)
