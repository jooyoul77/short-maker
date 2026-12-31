import os
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Wake:
    ok: bool
    reason: str
    gpu_lock: bool = False

def should_wake(text, *, now, last_wake_ts=None, last_worker_msg_ts=None, gpu_busy=False) -> Wake:
    if os.environ.get("WORKER_WAKE") == "0":
        return Wake(False, "off")
    
    if not isinstance(text, str) or not text.strip():
        return Wake(False, "empty")
    
    stripped = text.lstrip()
    
    if stripped.startswith("/"):
        return Wake(False, "command")
    
    if stripped.startswith("@클로"):
        return Wake(False, "already_routed")
    
    if "@피클" in text or re.match(r"^ㅍ\s", stripped):
        return Wake(False, "to_pickle")
    
    sensitive_words = ["발행", "결제", "로그인", "삭제", "푸시", "업로드"]
    if any(word in text for word in sensitive_words):
        return Wake(False, "needs_tap")
    
    if last_wake_ts is not None and (now - last_wake_ts) < 20:
        return Wake(False, "cooldown")
    
    has_name = "클로" in text or "워커" in text
    in_reply_window = last_worker_msg_ts is not None and 0 <= (now - last_worker_msg_ts) <= 300
    
    if has_name or in_reply_window:
        return Wake(True, "ok", gpu_busy)
    
    return Wake(False, "no_trigger")

def wake_body(text, *, gpu_lock=False) -> str:
    prefix = "[GPU 사용 중: 음성·렌더 새로 시작 금지] " if gpu_lock else ""
    return f"{prefix}[우체통 owner] {text}"


def last_worker_msg_ts(path, *, kinds=("status", "question", "answer")):
    """우체통에서 워커 클로가 남긴 마지막 status/question/answer 의 시각(t). 없으면 None. 파일 끝쪽 200줄만 본다."""
    import json
    from pathlib import Path
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()[-200:]
    except OSError:
        return None
    for line in reversed(lines):
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("from") == "worker_claude" and m.get("type") in kinds and isinstance(m.get("t"), (int, float)):
            return float(m["t"])
    return None


def gpu_busy(threshold_mb=6000):
    """nvidia-smi 사용 메모리가 threshold_mb 를 넘으면 True. 실패하면 False.
    shortcut: 메모리 기준 근사치, 업그레이드 시점은 워커가 GPU 작업 상태 파일을 남기게 될 때."""
    import subprocess
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=3,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return max(int(x) for x in out.split()) > threshold_mb
    except Exception:  # noqa: BLE001
        return False
