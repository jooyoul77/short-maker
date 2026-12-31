import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import send_preview_tg as sp


def test_preview_goes_to_1174_room_first_then_preview_room():
    assert sp.preview_thread({"TG_TOPIC_PICKLE_CLAUDE": "77", "TG_TOPIC_PREVIEW": "4"}) == "77"
    assert sp.preview_thread({"TG_TOPIC_PREVIEW": "4"}) == "4"
    assert sp.preview_thread({"TG_TOPIC_PICKLE_CLAUDE": "abc", "TG_TOPIC_PREVIEW": "4"}) == "4"
    assert sp.preview_thread({}) == ""


def test_mailbox_summary_has_names_not_status_and_respects_off_switch(monkeypatch):
    s = sp.mail_summary("econ 시안", ["D:/x/index.html", "D:/x/cut01.png"])
    assert "index.html" in s and "cut01.png" in s and "D:/x" not in s and "OK 처리" not in s
    monkeypatch.setenv("MAILBOX", "0")
    assert sp.post_mailbox("c", ["a.png"]) is False
