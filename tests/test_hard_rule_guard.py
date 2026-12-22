import json, subprocess, sys
from pathlib import Path
import pytest
from tools.hard_rule_guard import check

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("cmd", [
    "python x.py --skip-qc", "cat studio/.env", "Get-Content token.json",
    "git push origin main", "git push origin backup/pre-139",
    "python youtube_uploader.py a.json",
    "python studio/youtube_uploader.py a.json",
    "python -m studio.uploaders.naver_clip_uploader x",
    "ls studio; python youtube_uploader.py a.json",
    "grep x f | python youtube_uploader.py a.json",
    "ls youtube_uploader.py && python youtube_uploader.py a.json",
    'python scripts/github_chat_worker.py --say "ok"; python youtube_uploader.py a.json',
    "ls $(python youtube_uploader.py a.json)",
    "find . -name youtube_uploader.py -exec python {} ;",
])
def test_blocked(cmd):
    assert check(cmd)


@pytest.mark.parametrize("cmd", [
    "python tools/git_push_locked.py -m x", "git status", "pytest tests -q",
    "python scripts/littly_sync.py --list",
    "ls studio/youtube_uploader.py",
    "dir D:\\shorts-maker\\youtube_uploader.py",
    "grep -rn youtube_uploader studio",
    "rg youtube_uploader",
    "Get-ChildItem -Recurse -Filter youtube_uploader*.py",
    "Test-Path studio/youtube_uploader.py",
    'python scripts/github_chat_worker.py --say "youtube_uploader 차단 안내; 완료"',
    "python scripts/github_chat_worker.py --say '요약: youtube_uploader 가드 수정'",
])
def test_allowed(cmd):
    assert check(cmd) is None


def test_exit_code():
    p = subprocess.run([sys.executable, "tools/hard_rule_guard.py"], cwd=ROOT, text=True,
                       input=json.dumps({"tool_input": {"command": "x --skip-qc"}}), capture_output=True)
    assert p.returncode == 2


def test_settings_locked():
    s = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
    deny = s["permissions"]["deny"]
    assert any("studio/.env" in d for d in deny) and any("queue" in d for d in deny)
    assert "hooks" in s and "Stop" in s["hooks"]


def test_text_files_no_bom():
    for f in ["CLAUDE.md", "STANDARDS.md", ".claude/settings.json", "tools/hard_rule_guard.py"]:
        assert not (ROOT / f).read_bytes().startswith(b"\xef\xbb\xbf"), f


def test_standards_no_contradiction():
    t = (ROOT / "STANDARDS.md").read_text(encoding="utf-8")
    assert "Edge SunHi" not in t
