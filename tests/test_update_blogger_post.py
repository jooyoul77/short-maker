import json

from blog_auto import dedup
from tools import update_blogger_post as u

H = "<p>본문</p>"
ROWS = [{"title": "다른 글", "url": "https://x/111111111111"}, {"title": "내 글", "url": "https://x/222222222222"}]
ME = "222222222222"


def test_dry_run_default_never_calls_driver():
    def boom(*a):
        raise AssertionError("driver 호출 금지")
    r = u.update_post(ME, "새 제목", H, driver=boom, rows=ROWS)
    assert r["state"] == "dry_run" and r["dry_run"] and r["edit_url"].endswith("/" + ME)


def test_apply_needs_matching_confirm():
    calls = []
    r = u.update_post(ME, "새 제목", H, apply=True, confirm="999", driver=lambda *a: calls.append(a), rows=ROWS)
    assert r["state"] == "failed" and not calls
    r = u.update_post(ME, "새 제목", H, apply=True, confirm=ME,
                      driver=lambda *a: calls.append(a) or {"state": "updated", "url": "u"}, rows=ROWS)
    assert r["state"] == "updated" and len(calls) == 1


def test_needs_login_no_retry():
    n = []
    r = u.update_post(ME, "t", H, apply=True, confirm=ME,
                      driver=lambda *a: n.append(1) or {"state": "needs_login", "url": "l"}, rows=ROWS)
    assert r["state"] == "needs_login" and len(n) == 1


def test_rejects_bad_input_and_duplicate_title():
    assert u.update_post("abc", "t", H, rows=ROWS)["state"] == "failed"
    assert u.update_post(ME, "t", "텍스트", rows=ROWS)["state"] == "failed"
    assert u.update_post(ME, "다른  글!", H, rows=ROWS)["state"] == "failed"   # 다른 글과 제목 중복
    assert u.update_post(ME, "내 글", H, rows=ROWS)["state"] == "dry_run"      # 자기 자신은 허용


def test_main_missing_file_guard(tmp_path, capsys):
    rc = u.main(["--post-id", ME, "--title-file", str(tmp_path / "no.txt"), "--html-file", str(tmp_path / "no.html")])
    assert rc == 2 and "입력 파일 없음" in capsys.readouterr().out


def test_main_dry_run_end_to_end(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(u.ledger, "read", lambda *a, **k: [])
    t, h = tmp_path / "t.txt", tmp_path / "b.html"
    t.write_text("제목", encoding="utf-8")
    h.write_text(H, encoding="utf-8")
    assert u.main(["--post-id", ME, "--title-file", str(t), "--html-file", str(h)]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "dry_run"


def test_dedup_naver_same_title_two_logno():
    rows = [{"title": "김장 양념, 이렇게!", "url": "https://blog.naver.com/a/224531936749"},
            {"title": "김장 양념 이렇게", "url": "https://blog.naver.com/a/224531945507"}]
    d = dedup.find_duplicates(rows)
    assert d and d[0]["by"] == "title"
    assert dedup.find_duplicates(rows[:1]) == []
    assert dedup.source_key("https://blog.naver.com/PostView.naver?blogId=a&logNo=224531936749") == "224531936749"


def test_would_duplicate_source_and_file_guard(tmp_path):
    rows = [{"title": "a", "url": "u1", "source": "https://n.com/x?utm=1"}]
    assert dedup.would_duplicate("b", rows, source="https://n.com/x/")["by"] == "source"
    f = tmp_path / "r.md"
    assert dedup.missing_files([f]) == [str(f)]
    f.write_text("x")
    dedup.assert_files_exist([f])
