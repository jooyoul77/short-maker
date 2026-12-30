"""뮤즈(S10+ 앱) 글쓰기 최후 폴백. 규격 docs/specs/muse_fallback.md. 함수 본문은 free_chain(gemini-3.5-flash-lite) 작성."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Test" / "ai_warroom"))
from muse_adb_bridge import BridgeStop, MuseBridge, live_runner  # noqa: E402

from Test.parallel_orch.locks import LockTimeout, ResourceLocks  # noqa: E402


def ask_muse(prompt: str, bridge=None) -> dict:
    """뮤즈 브릿지를 통해 프롬프트를 전송하고 응답 텍스트를 반환합니다."""
    try:
        if bridge is None:      # 실제 폰: 기기 주소는 MUSE_ADB_SERIAL, 폰은 한 번에 1건만(phone 락)
            with ResourceLocks().hold(["phone"], "blog_muse", timeout=300):
                return ask_muse(prompt, MuseBridge(live_runner(os.environ.get("MUSE_ADB_SERIAL", ""))))
        slot = bridge.ask(prompt)
        full = bridge.ask_full()
        text = (full.get("text") or "").strip() or (slot.get("text") or "").strip()
    except LockTimeout:
        return {"text": None, "error": "needs_human: 폰을 다른 작업이 쓰는 중(phone 락 대기 초과)", "provider": "muse", "model": "s10-muse"}
    except BridgeStop as e:
        return {"text": None, "error": f"needs_human: {e}", "provider": "muse", "model": "s10-muse"}

    if not text:
        return {"text": None, "error": "뮤즈 빈 응답", "provider": "muse", "model": "s10-muse"}

    return {"text": text, "error": None, "provider": "muse", "model": "s10-muse"}


def make_muse_fallback(gen, bridge=None, max_calls=None):
    """기본 생성 함수가 실패할 경우 뮤즈 브릿지를 대체재로 사용하는 래퍼 함수를 생성합니다."""
    if max_calls is None:
        max_calls = int(os.environ.get("BLOG_MUSE_MAX_CALLS", "3"))

    def gen2(prompt, config=None):
        r = gen(prompt, config=config)
        if r.get("text"):
            return r

        if os.environ.get("BLOG_MUSE_FALLBACK") != "1" or gen2.muse_calls >= max_calls:
            return r

        gen2.muse_calls += 1
        m = ask_muse(prompt, bridge)
        if m.get("error") and m["error"].startswith("needs_human:"):
            gen2.needs_human = m["error"][len("needs_human:"):].strip()
        return m

    gen2.muse_calls = 0
    gen2.needs_human = ""
    return gen2
