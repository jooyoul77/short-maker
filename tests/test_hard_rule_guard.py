import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from hard_rule_guard import check  # noqa: E402

UP = "naver_clip_uploader"


def test_safe_modes_allowed():
    for c in [
        f"python -m studio.uploaders.{UP} --spec a.json --draft --no-drive",
        f"python -m studio.uploaders.{UP} --dump-form",
        f"python -m studio.uploaders.{UP} --dump-drafts --open-menu",
        "python youtube_uploader.py x --dry-run",
        f"python -m studio.uploaders.{UP} --login-check",
        "python youtube_uploader.py x --visibility private",
        "studio/.venv/Scripts/python.exe -m pytest tests/test_youtube_uploader.py -q",
    ]:
        assert check(c) is None, c


def test_blogger_draft_e2e_allowed_live_blocked():
    nb = "naver_blog" + "_poster"
    assert check("python tools/blogger_e2e_live.py --mode draft --title '[TEST] x'") is None
    assert check(f"python -c \"import {nb}; import blogger_blog_ops as b; b.create(s, False, mode='draft')\"") is None
    for c in [
        f"python -c \"import {nb}; import blogger_blog_ops as b; b.create(s, False, mode='draft'); --publish\"",
        f"python -c \"import {nb}; import blogger_blog_ops as b; b.create(s, False, mode='live')\"",
        f"python {nb}.py --mode draft",
    ]:
        assert check(c), c


def test_live_still_blocked():
    for c in [
        f"python -m studio.uploaders.{UP} --draft --live",
        "python youtube_uploader.py x",
        "python naver_blog_poster.py --public --dry-run",
        "python naver_blog_poster.py --visibility public --dry-run",
        f"python {UP}.py --echo pytest",
        f"python {UP}.py --login-check --live",
        f"python {UP}.py --dump-drafts --live",
        f"python {UP}.py --draft $(x --live)",
        f"pytest x && python {UP}.py --live",
    ]:
        assert check(c), c


def test_git_commit_mentioning_uploader_allowed_but_push_blocked():
    assert check(f"git add studio/uploaders/{UP}.py") is None
    assert check(f'git commit -m "fix {UP}"') is None
    assert check("git " + "push origin main")  # push 는 여전히 차단
    assert check(f"git add x && python {UP}.py --live")  # 뒤 세그먼트의 실제 업로더 실행은 차단
