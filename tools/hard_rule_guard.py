"""PreToolUse 훅: 말로만 있던 하드 룰을 잠근다. exit 2 = 차단(사유는 stderr).

차단: --skip-qc/--skip-preview, 비밀 파일(.env·토큰) 셸 읽기, 락 없는 git push,
backup/pre-139 푸시, 외부 공개 업로더 직접 실행. (감사 보고서 §2 #2·3·4·5·11·13)
"""
from __future__ import annotations
import json, re, sys

RULES = [
    (r"--skip-(qc|preview)\b", "품질 게이트·미리보기 우회 금지(--skip-qc/--skip-preview)"),
    (r"(?i)\b(cat|type|get-content|gc|head|tail|more|less)\b[^|;&]*(\.env\b|token|credentials|secret)",
     "비밀 파일(.env·토큰) 내용 출력 금지"),
    (r"git\s+push\b[^|;&]*pre-139", "backup/pre-139 푸시 금지"),
    (r"git\s+push\b", "git push 는 python tools/git_push_locked.py 로만"),
    (r"(youtube_uploader|naver_clip_uploader|naver_blog_poster|littly_sync)", "외부 공개 발행은 주열님 1탭 컨펌 후 워커만 실행"),
]
ALLOW = re.compile(r"git_push_locked\.py")
READONLY_LITTLY = re.compile(r"littly_sync\S*\s+.*--(list|dry-run)")


UPLOADER = re.compile(r"(youtube_uploader|naver_clip_uploader|naver_blog_poster|littly_sync)")
# 업로더 단어가 인자(경로·검색어·답글 본문)로만 등장하는 읽기 전용 명령
READONLY_CMDS = {
    "ls", "dir", "find", "grep", "egrep", "rg", "cat", "type", "head", "tail", "wc", "stat",
    "test", "echo", "get-childitem", "gci", "get-content", "gc", "test-path", "select-string",
    "sls", "get-item", "resolve-path",
    "git",  # add/commit/diff/log 에 파일명이 인자로 등장. git push 는 위 RULES 가 따로 막는다
}
SAY_CMD = re.compile(r"^python\S*\s+(\S*[/\\])?github_chat_worker\.py\s+--say\s")
EXEC_FLAGS = re.compile(r"(?i)(^|\s)(-exec|-execdir|-delete|-ok)\b")


def _segments(cmd: str) -> list[str]:
    """따옴표 밖의 ; | & 개행 으로만 명령을 나눈다."""
    segs, buf, q = [], [], ""
    for ch in cmd:
        if q:
            buf.append(ch)
            if ch == q:
                q = ""
        elif ch in "'\"":
            q = ch
            buf.append(ch)
        elif ch in ";|&\n":
            segs.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    segs.append("".join(buf))
    return [x.strip() for x in segs if x.strip()]


# 공개 안전 모드(임시저장·폼 덤프·드라이런·비공개·pytest). 공개 플래그가 하나라도 있으면 무효.
SAFE_MODE = re.compile(
    r"(?i)(^|\s)(--draft|--dump-form|--dump-drafts|--dry-run|--login-check|--visibility[ =]+private)\b"
    r"|^((\S*[/\\])?python\S*\s+(-\S+\s+)*-m\s+pytest|(\S*[/\\])?pytest|(\S*[/\\])?py\.test)\b"
)
LIVE_FLAGS = re.compile(
    r"(?i)(^|\s)(--live|--public|--publish|--submit|--post|--go-live|--approve)\b"
    r"|--visibility[ =]+(public|unlisted)"
)

# 블로거 [TEST] 초안 전용 e2e(blogger_e2e_live / blogger_blog_ops, mode=draft). mode=live·공개 플래그가 있으면 무효.
BLOGGER_DRAFT = re.compile(r"blogger_(e2e_live|blog_ops)")
BLOGGER_DRAFT_OK = re.compile(r"""(?i)(^|[\s,(])(--mode[ =]+|mode\s*=\s*)['"]?draft\b""")
BLOGGER_LIVE_MODE = re.compile(r"""(?i)mode[ =]+['"]?live\b|do_publish\s*=\s*True""")


def _uploader_is_data_only(seg: str) -> bool:
    if "$(" in seg or "`" in seg or "<(" in seg:
        return False
    if SAY_CMD.match(seg):
        return True
    if (BLOGGER_DRAFT.search(seg) and BLOGGER_DRAFT_OK.search(seg)
            and not BLOGGER_LIVE_MODE.search(seg) and not LIVE_FLAGS.search(seg)):
        return True
    if SAFE_MODE.search(seg) and not LIVE_FLAGS.search(seg):
        return True
    first = seg.split(None, 1)[0].lower().rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    return first in READONLY_CMDS and not EXEC_FLAGS.search(seg)


def _uploader_blocked(cmd: str) -> bool:
    return any(UPLOADER.search(s) and not _uploader_is_data_only(s) for s in _segments(cmd))


def check(cmd: str) -> str | None:
    for pat, why in RULES:
        if re.search(pat, cmd):
            if "git push" in pat and ALLOW.search(cmd):
                continue
            if "littly_sync" in pat and (READONLY_LITTLY.search(cmd) or not _uploader_blocked(cmd)):
                continue
            return why
    return None


def main() -> int:
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except Exception:
        return 0
    cmd = (data.get("tool_input") or {}).get("command", "")
    why = check(cmd) if cmd else None
    if why:
        sys.stderr.write(f"하드 룰 차단: {why}\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
