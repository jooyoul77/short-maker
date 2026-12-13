from datetime import datetime

from blog_auto import config, inventory, ledger


def rows(*counts):
    return [{"date": f"2026-12-{10 + i}", "slot": "naver_1030", "state": "published", "image_count": c} for i, c in enumerate(counts)]


def test_image_count_varies_and_in_range():
    for last in range(4, 9):
        for day in ("2026-12-14", "2026-12-15", "2026-12-16"):
            n = ledger.pick_image_count("naver_1500", day, rows(last))
            assert 4 <= n <= 8 and n != last


def test_layout_differs_from_last():
    r = rows(5)
    r[0]["layout"] = ledger.layout_signature(ledger.pick_layout("2026-12-14", "naver_1030", []))
    assert ledger.layout_signature(ledger.pick_layout("2026-12-14", "naver_1030", r)) != r[0]["layout"]


def test_ledger_roundtrip_and_idempotent(tmp_path):
    p = tmp_path / "l.jsonl"
    ledger.append({"date": "2026-12-14", "slot": "a", "state": "published"}, p)
    assert ledger.is_published("2026-12-14", "a", ledger.read(p))
    assert not ledger.is_published("2026-12-14", "b", ledger.read(p))


def test_status_schema():
    entry = {"state": "published", "title": "t"}
    st = ledger.build_status(None, "2026-12-14", "naver_1030", entry, [], "2026-12-14 10:31:00")
    assert st["schema"] == "blog_auto_status_v1" and st["slots"]["naver_1030"]["state"] == "published"
    assert st["last_ok"]["slot"] == "naver_1030"
    st2 = ledger.build_status(st, "2026-12-15", "naver_1500", {"state": "failed"}, [{"code": "needs_login"}], "x")
    assert list(st2["slots"]) == ["naver_1500"] and st2["open_errors"][0]["code"] == "needs_login"
    assert st2["last_ok"]["slot"] == "naver_1030"


def test_inventory_degrade():
    now = datetime(2026, 12, 14, 19, 30)
    inv = inventory.empty()
    assert inventory.pick(inv, "청소", now) == ([], "inventory_stale")
    items = [{"name": str(i), "shortlink": f"https://link.coupang.com/a/{i}"} for i in range(3)]
    inv["themes"]["청소"], inv["updated_at"] = items, "2026-12-12T10:00:00"
    got, warn = inventory.pick(inv, "청소", now)
    assert len(got) == 3 and warn is None
    inv["updated_at"] = "2026-12-01T10:00:00"
    assert inventory.pick(inv, "청소", now)[1] == "inventory_stale"


def test_alert_once_per_day(tmp_path):
    from blog_auto import alert
    sent = []
    kw = dict(sender=lambda k, t: sent.append(t), sent_path=tmp_path / "s.json", open_path=tmp_path / "o.json",
              drive_dir=tmp_path / "drive", now_s="t")
    assert alert.raise_error("needs_login", "naver_1030", "2026-12-14", **kw) is True
    assert alert.raise_error("needs_login", "naver_1500", "2026-12-14", **kw) is False
    assert alert.raise_error("needs_login", "naver_1500", "2026-12-15", **kw) is True
    assert len(sent) == 2
    assert alert.open_errors(tmp_path / "o.json")[0]["code"] == "needs_login"
    assert list((tmp_path / "drive").glob("*.json"))
    alert.clear_hard_blocks(tmp_path / "o.json")
    assert alert.open_errors(tmp_path / "o.json") == []
