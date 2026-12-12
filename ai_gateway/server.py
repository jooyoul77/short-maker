"""로컬 AI 게이트웨이 서버 (Phase 39) — 표준 http.server, 추가 설치 없음.

  studio\\.venv\\Scripts\\python.exe -m ai_gateway.server [--port 8765]

  GET  /v1/models            설치 여부·상업 가능 여부 포함 모델 목록 (?kind=image|text|bgm)
  POST /v1/image/generate    {"model","prompt","seed","width","height","steps"} → ImageResult
  POST /v1/text/generate     {"model","prompt","system","temperature","seed","json_mode"} → TextResult
  POST /v1/bench/run         {"suite"?, "models"?: [...], "only"?: "image"|"text"} → 벤치 요약 + 결과 경로
  POST /v1/route             {"task_type", "payload": {...}, "dry_run"?: true} → 역할별 모델 자동 배정·실행 (Phase 40)
  POST /v1/script/check      {"text", "full_script"?, "reference"?} → 대본 AI 티 검수 (Phase 42, anti_ai_check)
  POST /v1/tts/generate      {"text", "speaker"?, "instruct"?, "out_path"?, "model"?} → qwen3_tts(Sohee)→edge_tts 폴백 (Phase 58)
GPU 작업은 잠금 1개로 한 번에 하나만 돈다. 127.0.0.1 에만 열린다.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai_gateway import generate_image, generate_text, registry, router  # noqa: E402
from ai_gateway.adapters.base import ImageRequest, TextRequest  # noqa: E402

GPU_LOCK = threading.Lock()


class Gateway:
    """요청 처리 로직 (HTTP 와 분리 — 테스트에서 detect/실행 함수를 바꿔 끼운다)."""

    def __init__(self, detect=registry.detect_installed, image_fn=generate_image, text_fn=generate_text, bench_fn=None,
                 route_runners=None):
        self.detect, self.image_fn, self.text_fn, self.bench_fn = detect, image_fn, text_fn, bench_fn
        self.route_runners = route_runners

    def handle(self, method: str, path: str, body: dict | None) -> tuple[int, dict]:
        u = urlparse(path)
        try:
            if method == "GET" and u.path == "/v1/models":
                kind = (parse_qs(u.query).get("kind") or [None])[0]
                ms = registry.public_view(self.detect())
                return 200, {"models": [m for m in ms if not kind or m["kind"] == kind]}
            if method == "GET" and u.path in ("/", "/health"):
                return 200, {"ok": True, "endpoints": ["/v1/models", "/v1/image/generate", "/v1/text/generate", "/v1/bench/run", "/v1/route", "/v1/script/check", "/v1/tts/generate"]}
            if method == "POST" and u.path == "/v1/image/generate":
                req = ImageRequest.from_dict(body or {})
                if not req.model or not req.prompt:
                    return 400, {"error": "model·prompt 필수"}
                with GPU_LOCK:
                    return 200, self.image_fn(req, self.detect()).to_dict()
            if method == "POST" and u.path == "/v1/text/generate":
                req = TextRequest.from_dict(body or {})
                if not req.model or not req.prompt:
                    return 400, {"error": "model·prompt 필수"}
                with GPU_LOCK:
                    return 200, self.text_fn(req, self.detect()).to_dict()
            if method == "POST" and u.path == "/v1/tts/generate":   # Phase 58: qwen3_tts → edge_tts 폴백
                b = dict(body or {})
                if not str(b.get("text") or "").strip():
                    return 400, {"error": "text 필수"}
                with GPU_LOCK:
                    return 200, router.route_and_run("tts_voice", b, models=self.detect(), runners=self.route_runners)
            if method == "POST" and u.path == "/v1/script/check":
                b = body or {}
                if not str(b.get("text") or "").strip():
                    return 400, {"error": "text 필수"}
                from ai_gateway import anti_ai_check
                return 200, anti_ai_check.check(b["text"], b.get("full_script"), b.get("reference"))
            if method == "POST" and u.path == "/v1/route":
                b = body or {}
                if not b.get("task_type"):
                    return 400, {"error": "task_type 필수", "task_types": list(router.load_config()["routes"])}
                if b.get("dry_run"):
                    return 200, router.resolve(b["task_type"], self.detect())
                with GPU_LOCK:
                    return 200, router.route_and_run(b["task_type"], b.get("payload") or {}, models=self.detect(),
                                                     runners=self.route_runners)
            if method == "POST" and u.path == "/v1/bench/run":
                with GPU_LOCK:
                    return 200, (self.bench_fn or _bench)(body or {})
            return 404, {"error": f"없는 경로: {method} {u.path}"}
        except router.RouteError as e:
            return 400, {"error": str(e)}
        except KeyError as e:
            return 404, {"error": str(e)}
        except Exception as e:  # noqa: BLE001
            return 500, {"error": f"{type(e).__name__}: {e}"}


def _bench(body: dict) -> dict:
    from ai_gateway import bench
    suite = json.loads(Path(body.get("suite") or bench.DEFAULT_SUITE).read_text(encoding="utf-8"))
    report = bench.run_suite(suite, registry.detect_installed(), body.get("only"), body.get("models"))
    rp, gp = bench.OUT / "bench_report.json", bench.OUT / "bench_grid.png"
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    bench.build_grid(report, gp)
    return {"summary": report["summary"], "report": str(rp), "grid": str(gp)}


def make_handler(gw: Gateway):
    class H(BaseHTTPRequestHandler):
        def _send(self, code: int, obj: dict) -> None:
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            self._send(*gw.handle("GET", self.path, None))

        def do_POST(self):  # noqa: N802
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
            except json.JSONDecodeError as e:
                return self._send(400, {"error": f"JSON 오류: {e}"})
            self._send(*gw.handle("POST", self.path, body))

        def log_message(self, fmt, *args):  # 조용히
            sys.stderr.write("[ai_gateway] " + fmt % args + "\n")
    return H


def serve(port: int = 8765, gw: Gateway | None = None) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler(gw or Gateway()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    srv = serve(a.port)
    print(f"ai_gateway: http://127.0.0.1:{a.port}/v1/models", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
