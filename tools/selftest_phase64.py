"""Phase 64 스모크: 워커 진척률(progress.json) + Qwen4 API 어댑터 폴백.

네트워크·GPU 불필요 (Ollama 가 켜져 있으면 실제 폴백 1회 추가 확인, --live).
결과: output/phase64_report.json (+ 드라이브 shorts-queue/rendered/phase64_report.json, --no-upload 면 생략)
"""
from __future__ import annotations

import argparse
import io
import json
import py_compile
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CHECKS: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append({"name": name, "ok": bool(ok), "detail": detail})
    print(f"[{'OK' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


def t_syntax() -> None:
    files = ["studio/progress.py", "studio/worker.py", "ai_gateway/adapters/qwen4_api.py",
             "ai_gateway/adapters/__init__.py", "ai_gateway/registry.py", "ai_gateway/router.py"]
    bad = []
    for f in files:
        try:
            py_compile.compile(str(ROOT / f), doraise=True)
        except py_compile.PyCompileError as e:
            bad.append(f"{f}: {e}")
    check("문법(py_compile)", not bad, "; ".join(bad) or f"{len(files)}개 파일")
    json.loads((ROOT / "ai_gateway/routing_config.json").read_text(encoding="utf-8"))
    check("routing_config.json 파싱", True)


def t_imports() -> None:
    import studio.worker as w  # noqa: F401
    from ai_gateway import adapters
    from ai_gateway.adapters.qwen4_api import SUPPORTED, Qwen4APIAdapter
    check("임포트(worker·progress·qwen4_api)", isinstance(adapters.make("qwen4_api"), Qwen4APIAdapter),
          "지원 모델: " + ", ".join(SUPPORTED))


def t_progress() -> None:
    from studio.progress import Progress, read
    tmp = Path(tempfile.mkdtemp(prefix="p64_"))
    try:
        q = tmp / "shorts-queue"
        (q / "rendered").mkdir(parents=True)
        local = tmp / "local_progress.json"
        pg = Progress("demo_order", q, local=local)
        pg.update(0, "주문 접수")
        pg.update(42.4, "영상 클립 생성(I2V)")
        mid = read(q)
        pg.update(150, "범위 밖")
        clamp = json.loads(local.read_text(encoding="utf-8"))["percent"]
        pg.done("완료")
        end = read(q)
        keys = {"task", "percent", "stage", "updated_at"} <= set(end)
        check("progress.json 기록·갱신", mid["percent"] == 42 and mid["stage"].startswith("영상") and keys,
              f"중간 {mid['percent']}% → 끝 {end['percent']}% {end['status']}")
        check("진척률 0~100 범위 고정", clamp == 100 and end["percent"] == 100)
        pg2 = Progress("bad", tmp / "없는드라이브" / "x", local=None)   # 드라이브 쓰기 실패해도 예외 없음
        (tmp / "없는드라이브").write_text("파일이라 폴더 못 만듦", encoding="utf-8")
        pg2.update(10, "s")
        check("드라이브 쓰기 실패 시 워커 안 멈춤", True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_worker_hook() -> None:
    """Runner 가 단계마다 진척률을 올리는지 (GPU·CLI 없이 cli 를 가짜로)."""
    import inspect

    import studio.worker as w
    src = inspect.getsource(w)
    hooks = src.count("pg.update(")
    ends = src.count("pg.done(") + src.count("pg.fail(")
    default_null = w.Runner({"kit": "mop"}, None).pg is w.NULL_PROGRESS
    check("워커 진척률 훅 연결", hooks >= 10 and ends >= 4 and default_null,
          f"단계 갱신 {hooks}곳 + 완료/실패 {ends}곳 (주문·클로드 task)")


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def t_adapter() -> None:
    from ai_gateway.adapters.base import TextRequest
    from ai_gateway.adapters.qwen4_api import Qwen4APIAdapter, api_key
    m = {"id": "qwen4_api_plus", "api_model": "qwen3.5-plus", "commercial_ok": True, "license": "alibaba-cloud-api"}
    req = TextRequest.from_dict({"model": "qwen4_api_plus", "prompt": "안녕", "json_mode": True})
    seen = {}

    def opener(http, timeout=None):
        seen["url"], seen["auth"] = http.full_url, http.get_header("Authorization")
        seen["body"] = json.loads(http.data)
        return _Resp(json.dumps({"choices": [{"message": {"content": "반가워요"}}],
                                 "usage": {"completion_tokens": 3}}).encode())

    fake_key = "sk-test-" + "x" * 8
    r = Qwen4APIAdapter(api_key_value=fake_key, opener=opener).generate(m, req)
    check("OpenAI 호환 요청 형식", r.ok and r.text == "반가워요"
          and seen["url"].endswith("dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions")
          and seen["body"]["model"] == "qwen3.5-plus" and seen["body"]["response_format"]["type"] == "json_object",
          seen["url"])
    check("키를 헤더로만 전송(결과에 키 없음)", seen["auth"] == f"Bearer {fake_key}" and fake_key not in json.dumps(r.to_dict()))

    def boom(http, timeout=None):
        raise OSError(f"연결 실패 {fake_key}")
    r2 = Qwen4APIAdapter(api_key_value=fake_key, opener=boom).generate(m, req)
    check("API 오류 시 ok=False·키 가림", not r2.ok and fake_key not in (r2.error or ""), r2.error)

    import os
    saved = os.environ.pop("DASHSCOPE_API_KEY", None)
    try:
        r3 = Qwen4APIAdapter().generate(m, req)
        check("키 없음 → 호출 안 하고 폴백 신호", not r3.ok and "폴백" in (r3.error or ""), r3.error)
    finally:
        if saved is not None:
            os.environ["DASHSCOPE_API_KEY"] = saved
    hard = [p for p in (ROOT / "ai_gateway").rglob("*.py") if "sk-" in p.read_text(encoding="utf-8", errors="ignore")
            and "dashscope" in p.read_text(encoding="utf-8", errors="ignore").lower()]
    check("API 키 하드코딩 없음", not hard and api_key({}) is None, ", ".join(map(str, hard)))


def t_router() -> None:
    from ai_gateway import registry, router
    from ai_gateway.adapters.base import TextResult
    no_key = registry.detect_installed(comfy_files={}, tags=["gemma4:12b", "qwen3.5:9b"], environ={},
                                       include_unknown=False, tts_check=lambda m: (False, []))
    with_key = registry.detect_installed(comfy_files={}, tags=["gemma4:12b", "qwen3.5:9b"],
                                         environ={"DASHSCOPE_API_KEY": "dummy"}, include_unknown=False,
                                         tts_check=lambda m: (False, []))
    a, b = router.resolve("script_hook", no_key), router.resolve("script_hook", with_key)
    j = router.resolve("structured_json", with_key)
    check("키 없음 → 로컬 Ollama 배정", a["model"] == "gemma4_12b", f"script_hook={a['model']}")
    check("키 있음 → Qwen4 API 자동 활성화", b["model"] == "qwen4_api_plus" and b["order"][1] == "gemma4_12b"
          and j["model"] == "qwen4_api_35b", f"script_hook={b['order']}, structured_json={j['order']}")

    tried = []

    def fake_text(req, models):
        tried.append(req.model)
        if req.model.startswith("qwen4_api"):
            return TextResult(ok=False, model=req.model, error="HTTP 401")
        return TextResult(ok=True, model=req.model, text="오늘 딱 하나만 기억해요")
    out = router.route_and_run("script_hook", {"prompt": "훅"}, models=with_key, runners={"text": fake_text})
    check("API 실패 → Ollama 로 이어서 성공", out["ok"] and out["model"] == "gemma4_12b"
          and tried[:2] == ["qwen4_api_plus", "gemma4_12b"], " → ".join(tried))


def t_live() -> None:
    """Ollama 가 켜져 있고 키가 없으면 실제로 로컬 폴백 1회 (짧은 응답)."""
    import os
    from ai_gateway import registry, router
    if os.environ.get("DASHSCOPE_API_KEY"):
        check("실제 폴백(라이브)", True, "키가 설정돼 있어 건너뜀")
        return
    if registry.ollama_tags() is None:
        check("실제 폴백(라이브)", True, "Ollama 꺼짐 — 건너뜀")
        return
    out = router.route_and_run("structured_json", {"prompt": '{"ok": true} 를 그대로 JSON 으로 답해', "max_tokens": 32,
                                                   "timeout_sec": 180})
    check("실제 폴백(라이브, 키 없음 → Ollama)", out["ok"] and not str(out["model"]).startswith("qwen4_api"),
          f"모델={out['model']} 응답={((out.get('result') or {}).get('text') or out.get('error') or '')[:60]}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="Ollama 실제 폴백 1회 포함")
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args()
    for t in (t_syntax, t_imports, t_progress, t_worker_hook, t_adapter, t_router) + ((t_live,) if a.live else ()):
        try:
            t()
        except Exception as e:  # noqa: BLE001
            check(t.__name__, False, f"{type(e).__name__}: {e}")
    ok = all(c["ok"] for c in CHECKS)
    rep = {"phase": 64, "task": "작업 지시서 #57", "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
           "ok": ok, "passed": sum(c["ok"] for c in CHECKS), "total": len(CHECKS), "checks": CHECKS,
           "progress_json": "<shorts-queue>/rendered/progress.json (+ output/worker/progress.json), 조회 check_progress.bat",
           "qwen4_api": {"endpoint": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
                         "models": {"qwen4_api_plus": "qwen3.5-plus", "qwen4_api_35b": "qwen4-35b-a3b",
                                    "qwen4_api_max": "qwen-max"},
                         "activation": "환경변수 DASHSCOPE_API_KEY 설정 시 script_hook·structured_json upgrade 로 자동 사용",
                         "fallback": "키 없음·호출 실패 → gemma4:12b / qwen3.5:9b (Ollama)",
                         "key_present": bool(__import__("os").environ.get("DASHSCOPE_API_KEY"))}}
    out = ROOT / "output" / "phase64_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"리포트: {out}")
    if not a.no_upload:
        from studio.worker import find_queue
        q = find_queue()
        if q:
            (q / "rendered").mkdir(exist_ok=True)
            shutil.copy2(out, q / "rendered" / out.name)
            print(f"업로드: {q / 'rendered' / out.name}")
        else:
            print("드라이브 shorts-queue 를 찾지 못해 업로드 생략")
    print(f"결과: {rep['passed']}/{rep['total']} {'통과' if ok else '실패'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
