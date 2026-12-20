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


def check(cmd: str) -> str | None:
    for pat, why in RULES:
        if re.search(pat, cmd):
            if "git push" in pat and ALLOW.search(cmd):
                continue
            if "littly_sync" in pat and READONLY_LITTLY.search(cmd):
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
