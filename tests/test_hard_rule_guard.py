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
