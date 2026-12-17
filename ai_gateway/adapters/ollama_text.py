"""Ollama(127.0.0.1:11434) 텍스트 어댑터 — 표준 TextRequest → TextResult (+ tokens/sec, 피크 VRAM).

tokens_per_sec = eval_count / eval_duration (Ollama 가 돌려주는 생성 토큰 수·시간, 프롬프트 처리 시간 제외).
생각 모드(think)는 끈다 — 대본·JSON 은 바로 답만 받는다.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.request
from pathlib import Path

from .base import Stopwatch, TextRequest, TextResult, VramMonitor


def _wants_no_think(name: str) -> bool:
    """#407: qwen3 계열(+qwen3-vl)만. `OLLAMA_NO_THINK=0` 이면 끈다."""
    if (os.environ.get("OLLAMA_NO_THINK") or "").strip().lower() in ("0", "false", "off", "no"):
        return False
    return str(name or "").split(":", 1)[0].lower().startswith("qwen3")


class OllamaTextAdapter:
    def __init__(self, base_url: str = "http://127.0.0.1:11434", vram_probe=None):
        self.base = base_url.rstrip("/")
        self.vram_probe = vram_probe

    def _post(self, path: str, body: dict, timeout: float = 900) -> dict:
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def is_up(self) -> bool:
        try:
            with urllib.request.urlopen(self.base + "/api/tags", timeout=4):
                return True
        except Exception:
            return False

    def unload(self, name: str) -> None:
        """keep_alive 0 으로 VRAM 에서 내린다 (다음 모델 측정이 섞이지 않게)."""
        try:
            self._post("/api/generate", {"model": name, "keep_alive": 0}, timeout=60)
        except Exception:
            pass

    def generate(self, model: dict, req: TextRequest) -> TextResult:
        name = model.get("ollama_name") or model["id"]
        res = TextResult(ok=False, model=model["id"], commercial_ok=bool(model.get("commercial_ok")),
                         license=model.get("license", "unknown"))
        # #407: qwen3 는 think:false 로도 생각을 먼저 쓴다 → 프롬프트 앞 `/no_think` 로 답부터 받는다
        prompt = req.prompt
        if _wants_no_think(name) and not prompt.lstrip().startswith("/no_think"):
            prompt = "/no_think\n" + prompt
        user = {"role": "user", "content": prompt}
        if req.images:   # Phase 67: 비전 입력 — 경로를 base64 로 실어 보낸다
            user["images"] = [base64.b64encode(Path(p).read_bytes()).decode("ascii") for p in req.images]
        msgs = ([{"role": "system", "content": req.system}] if req.system else []) + [user]
        body = {"model": name, "messages": msgs, "stream": False, "think": False,
                "options": {"temperature": req.temperature, "seed": int(req.seed), "num_predict": req.max_tokens,
                            "num_ctx": 8192}}
        if req.json_mode:
            body["format"] = "json"
        mon = VramMonitor(probe=self.vram_probe) if self.vram_probe else VramMonitor()
        try:
            with Stopwatch() as sw, mon:
                j = self._post("/api/chat", body, timeout=req.timeout_sec)
            res.text = ((j.get("message") or {}).get("content") or j.get("response") or "").strip()
            ec, ed = j.get("eval_count"), j.get("eval_duration")
            res.tokens_per_sec = round(ec / (ed / 1e9), 1) if ec and ed else None
            res.elapsed_sec, res.ok = sw.sec, bool(res.text)
            res.extra = {"eval_count": ec, "load_sec": round(j.get("load_duration", 0) / 1e9, 2),
                         "baseline_vram_mb": mon.baseline_mb}
            if not res.ok:
                res.error = "빈 응답"
        except Exception as e:  # noqa: BLE001
            res.error = f"{type(e).__name__}: {e}"
            res.elapsed_sec = getattr(locals().get("sw"), "sec", 0.0) or 0.0
        res.peak_vram_mb = mon.peak_mb
        return res
