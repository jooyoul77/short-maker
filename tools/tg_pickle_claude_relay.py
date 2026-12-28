"""텔레그램 피클-클로 방(TG_TOPIC_PICKLE_CLAUDE) 실시간 중계. 공개 함수는 예외를 내지 않는다."""
import os
import re
import sys
from pathlib import Path
from typing import Optional, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import telegram_notify as tn  # noqa: E402


def _thread_id(tn_mod=tn) -> Optional[int]:
    try:
        val = os.environ.get("TG_TOPIC_PICKLE_CLAUDE")
        if not val:
            env = tn_mod._read_env()
            if isinstance(env, dict):
                val = env.get("TG_TOPIC_PICKLE_CLAUDE")
        if val is not None:
            return int(val)
    except Exception:
        pass
    return None


def _clean(text: str, limit: int = 1000) -> str:
    if not isinstance(text, str):
        try:
            text = str(text)
        except Exception:
            text = ""

    try:
        # Bot token: 8+ digits : 30+ alphanumeric/symbols
        text = re.sub(r'\b\d{7,}:[A-Za-z0-9_-]{30,}\b', '[MASKED_BOT_TOKEN]', text)
        # API keys like sk-, ghp_, AIza
        text = re.sub(r'\b(?:sk-|ghp_|AIza)[A-Za-z0-9_\-]{20,}\b', '[MASKED_API_KEY]', text)
        # Generic secrets/passwords/tokens
        text = re.sub(r'(?i)\b(token|secret|password|api[_-]?key)\s*[=:]\s*\S+', r'\1=[MASKED]', text)

        text = re.sub(r'\s+', ' ', text).strip()
        if len(text) > limit:
            text = text[:limit] + '…'
    except Exception:
        pass

    return text


def key_lines(text: str, max_lines: int, width: int = 120) -> str:
    if not isinstance(text, str):
        try:
            text = str(text)
        except Exception:
            text = ""

    collected = []
    try:
        lines = text.splitlines()
        count = 0
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith('#'):
                continue
            cleaned_line = _clean(stripped, width)
            if cleaned_line:
                collected.append(cleaned_line)
                count += 1
                if count >= max_lines:
                    break
    except Exception:
        pass

    return "\n".join(collected)


def format_enqueue(title: str, body: str) -> str:
    try:
        safe_title = str(title)[:60] if title else "No Title"
    except Exception:
        safe_title = "No Title"

    try:
        kl = key_lines(body, 2)
        body_part = f"\n{kl}" if kl else ""
    except Exception:
        body_part = ""

    return f"🥒 [피클 → 클로] {safe_title}{body_part}"


def format_done(label: str, rc: any, elapsed: float, out_text: str) -> str:
    try:
        safe_label = str(label)[:60] if label else "No Label"
    except Exception:
        safe_label = "No Label"

    try:
        if rc == 0 or rc == "0":
            status = "✅ rc=0"
        else:
            status = f"❌ rc={rc}"
    except Exception:
        status = "❌ rc=?"

    try:
        sec = int(elapsed)
    except Exception:
        sec = 0

    try:
        kl = key_lines(out_text, 4)
        out_part = f"\n{kl}" if kl else ""
    except Exception:
        out_part = ""

    return f"🛠️ [클로 → 피클] {safe_label} ({status}, {sec}s){out_part}"


def relay(text: str, sender: Optional[Callable[[str, int], bool]] = None) -> bool:
    try:
        tid = _thread_id()
        if tid is None:
            return False

        if not text:
            return False

        send_func = sender if sender is not None else tn.send_text
        result = send_func(text, thread_id=tid)
        return bool(result)
    except Exception:
        return False


def relay_enqueue(title: str, body: str, sender: Optional[Callable[[str, int], bool]] = None) -> bool:
    try:
        msg = format_enqueue(title, body)
        return relay(msg, sender=sender)
    except Exception:
        return False


def relay_done(label: str, rc: any, elapsed: float, out_text: str, sender: Optional[Callable[[str, int], bool]] = None) -> bool:
    try:
        msg = format_done(label, rc, elapsed, out_text)
        return relay(msg, sender=sender)
    except Exception:
        return False
