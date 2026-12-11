"""GPU 작업 직전 VRAM 비우기 (#196 B): Ollama 모델을 keep_alive 0 으로 내린다. 표준 라이브러리만.

python -m ai_gateway.vram_guard --selftest | --status
SHORTS_SKIP_VRAM_FREE=1 이면 free_gpu 는 아무것도 하지 않는다. 어떤 실패도 렌더·TTS 를 막지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:11434"
SKIP_ENV = "SHORTS_SKIP_VRAM_FREE"


def _base_url(base_url: str | None) -> str:
    return (base_url or os.environ.get("AI_GATEWAY_OLLAMA", DEFAULT_URL)).rstrip("/")


def _call(opener, url: str, data: dict | None, timeout: float) -> dict:
    req = urllib.request.Request(url, method="POST" if data is not None else "GET",
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
        body = r.read()
    return json.loads(body) if body else {}


def _loaded(base_url: str | None, opener, timeout: float) -> list[str]:
    models = _call(opener, _base_url(base_url) + "/api/ps", None, timeout).get("models") or []
    return [n for n in (m.get("name") or m.get("model") for m in models) if n]


def running(base_url: str | None = None, opener=None) -> list[str]:
    try:
        return _loaded(base_url, opener, 5.0)
    except Exception:  # noqa: BLE001
        return []


def _is_down(e: Exception) -> bool:
    if isinstance(e, urllib.error.HTTPError):       # 서버는 살아 있음
        return False
    return isinstance(e, (urllib.error.URLError, ConnectionError))


def unload(base_url: str | None = None, opener=None, timeout: float = 5.0) -> dict:
    res = {"ok": True, "unloaded": [], "skipped": False, "error": None}
    try:
        names = _loaded(base_url, opener, timeout)
        res["skipped"] = not names
        for name in names:
            _call(opener, _base_url(base_url) + "/api/generate", {"model": name, "keep_alive": 0}, timeout)
            res["unloaded"].append(name)
    except Exception as e:  # noqa: BLE001
        if _is_down(e):
            res["skipped"] = True
            res["down"] = True
        else:
            res.update(ok=False, error=f"{type(e).__name__}: {e}"[:200])
    return res


def _free_comfy() -> bool:
    try:
        from . import registry
        from .adapters.comfyui_image import ComfyImageAdapter
        ComfyImageAdapter(registry.COMFY_URL).free()
        return True
    except Exception:  # noqa: BLE001 — ComfyUI 미기동·import 실패는 무시
        return False


def _line(res: dict) -> str:
    if res.get("error"):
        return f"VRAM unload: 경고 실패 ({res['error']})"
    if res.get("unloaded"):
        return "VRAM unload: " + ", ".join(res["unloaded"])
    return "VRAM unload: Ollama 미실행(통과)" if res.get("down") else "VRAM unload: 모델 없음"


def free_gpu(comfy: bool = True, ollama: bool = True, log=print) -> dict:
    """ComfyUI free → Ollama unload. 절대 raise 하지 않는다."""
    if os.environ.get(SKIP_ENV) == "1":
        return {"skipped": True, "reason": "env"}
    res: dict = {"ok": True, "unloaded": [], "skipped": True, "error": None}
    try:
        comfy_done = _free_comfy() if comfy else False
        if ollama:
            res = unload()
            log(_line(res))
        res["comfy"] = comfy_done
    except Exception as e:  # noqa: BLE001
        res.update(ok=False, error=f"{type(e).__name__}: {e}"[:200])
    return res


# --------------------------------------------------------------------------- selftest (네트워크 없음)
class _Resp:
    def __init__(self, body: dict):
        self.body = json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self) -> bytes:
        return self.body


def selftest() -> int:
    ok = True

    def check(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(f"{'OK ' if cond else 'FAIL'} {name}")

    def fake(models, calls):
        def opener(req, timeout=None):
            calls.append((req.get_method(), json.loads(req.data) if req.data else None))
            return _Resp({"models": [{"name": m} for m in models]} if req.get_method() == "GET" else {})
        return opener

    calls: list = []
    r = unload(opener=fake(["a", "b"], calls))
    posts = [d for m, d in calls if m == "POST"]
    check("모델 2개 → POST 2회 keep_alive 0", r["unloaded"] == ["a", "b"] and [p["keep_alive"] for p in posts] == [0, 0])
    calls = []
    r = unload(opener=fake([], calls))
    check("모델 0개 → POST 0회", r["skipped"] and [m for m, _ in calls] == ["GET"])

    def refused(req, timeout=None):
        raise urllib.error.URLError(ConnectionRefusedError())

    r = unload(opener=refused)
    check("연결 거부 → skipped·예외 없음", r["skipped"] and r["error"] is None)
    old, orig = os.environ.get(SKIP_ENV), urllib.request.urlopen
    calls = []
    try:
        os.environ[SKIP_ENV] = "1"
        urllib.request.urlopen = fake(["a"], calls)
        r = free_gpu()
    finally:
        urllib.request.urlopen = orig
        if old is None:
            os.environ.pop(SKIP_ENV, None)
        else:
            os.environ[SKIP_ENV] = old
    check(f"{SKIP_ENV}=1 → 호출 0회", r == {"skipped": True, "reason": "env"} and not calls)
    print("SELFTEST", "통과" if ok else "실패")
    return 0 if ok else 1


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="python -m ai_gateway.vram_guard")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.status:
        print("Ollama 로드 모델: " + (", ".join(running()) or "없음"))
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
