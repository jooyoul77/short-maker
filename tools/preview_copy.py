"""검수용 완성본을 D:\\shorts_preview\\ 에 복사한다 (quality_gate PASS 후 호출).
사용: python tools/preview_copy.py 파일1 [파일2 ...]
"""
import shutil
import sys
from pathlib import Path

PREVIEW_DIR = Path(r"D:\shorts_preview")


def copy_to_preview(*paths) -> list[Path]:
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for p in paths:
        p = Path(p)
        if p.is_file():
            dst = PREVIEW_DIR / p.name
            shutil.copy2(p, dst)
            out.append(dst)
            _notify(dst)
    return out


def _notify(dst: Path) -> None:
    """텔레그램 푸시(토큰·chat_id 설정 시). 실패해도 복사를 막지 않는다."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from telegram_notify import send_video
        send_video(dst)
    except Exception:
        pass


if __name__ == "__main__":
    for d in copy_to_preview(*sys.argv[1:]):
        print(d)
