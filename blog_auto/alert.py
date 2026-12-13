"""알림: 같은 오류코드는 하루 1회, 성공은 조용히. 하드블록은 open.json, 드라이브에 오류 파일."""
from __future__ import annotations

from pathlib import Path

from . import config

SENT = config.STATE_DIR / "alert_sent.json"
OPEN = config.STATE_DIR / "errors" / "open.json"
NEEDS = {
    "needs_login": "사람: 집 PC 크롬에서 네이버 1회 로그인",
    "captcha_detected": "사람: 집 PC 크롬에서 네이버 보안 인증을 직접 통과",
    "blogger_needs_login": "사람: 집 PC 크롬에서 구글(블로거) 1회 로그인",
    "blogger_needs_setup": "사람: 블로거 preflight 통과 후 blogger_0800 enabled=true",
    "coupang_blocked": "대기: 쿠팡 IP 차단은 약 10분 뒤 회복",
    "fact_check_failed": "사람: 원고의 숫자 출처 확인",
    "review_failed": "사람: 피드백 룰·원고 확인",
    "publish_failed": "사람: 발행 화면 직접 확인",
    "llm_unavailable": "사람: GEMINI_API_KEY·Ollama 확인",
    "index_drop": "정보: 블로그 노출 누락 → 안전모드(하루 1편) 자동 전환",
    "inventory_stale": "사람: 00_inventory_refresh.bat 실행",
}


def open_errors(path: Path | None = None) -> list[dict]:
    return config.read_json(path or OPEN, []) or []


def _sender(kind, text):
    from studio.queue import notify
    return notify.send(kind, text)


def raise_error(code: str, slot: str, day: str, detail: str = "", *, sender=None, sent_path=None, open_path=None,
                drive_dir=None, now_s: str = "", screenshot: str = "") -> bool:
    """오류 기록 + (오늘 처음이면) 알림. 알림을 보냈으면 True."""
    sent_path = sent_path or SENT
    sent = config.read_json(sent_path, {}) or {}
    key = f"{day}:{code}"
    need = NEEDS.get(code, "사람: 로그 확인")
    if code in config.HARD_BLOCKS:
        cur = [e for e in open_errors(open_path) if e.get("code") != code]
        cur.append({"code": code, "since": now_s, "needs": need, "slot": slot})
        config.write_json(open_path or OPEN, cur)
    _drive_error(drive_dir, day, slot, code, need, screenshot, detail)
    if sent.get(key):
        return False
    sent[key] = now_s or True
    config.write_json(sent_path, sent)
    try:
        (sender or _sender)("blog_auto", f"[blog_auto] {slot} {code}\n{need}")
    except Exception:
        pass
    return True


def _drive_error(drive_dir, day, slot, code, need, screenshot, detail) -> None:
    d = Path(drive_dir) if drive_dir else config.DRIVE_REPORTS / "errors"
    try:
        if drive_dir is None and not config.DRIVE_REPORTS.parent.parent.exists():
            return                      # 드라이브 없음 → 로컬만
        config.write_json(d / f"{day.replace('-', '')}_{slot}_{code}.json",
                          {"code": code, "slot": slot, "day": day, "screenshot": screenshot, "next": need,
                           "detail": detail[:300]})
    except OSError:
        pass


def clear_hard_blocks(path: Path | None = None) -> None:
    if open_errors(path):
        config.write_json(path or OPEN, [])
