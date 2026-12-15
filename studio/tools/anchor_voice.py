"""anchor_v2 참조 복제 TTS 를 이슈 쇼츠 운영 경로에 연결하는 얇은 어댑터 (작업 지시서 #212).

LLM·네트워크 없음. 합성은 `batch()` 를 부를 때만(= tts_venv 의 clone 워커 실행).
  python -m studio.tools.anchor_voice --selftest
롤백 스위치: ANCHOR_V2_TTS=0 (OS 환경변수 또는 studio/.env) 이면 항상 폴백(소희 CustomVoice)을 쓴다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK_SHA16 = "ebe21090fd5b6980"
SEED = 202
CONFIG_REL = "docs/reviews/voice_design_config.json"
MODEL_REL = "models_audio/Qwen__Qwen3-TTS-12Hz-1.7B-Base"
PY_REL = "tts_venv/Scripts/python.exe"


def _sha16(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def locked(root: Path | None = None) -> dict | None:
    root = Path(root or ROOT)
    try:
        cfg = json.loads((root / CONFIG_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    a = cfg.get("anchor_v2") if isinstance(cfg, dict) else None
    if cfg.get("locked") is not True or not isinstance(a, dict):
        return None
    ref = a.get("ref_audio_path")
    if not ref:
        return None
    p = Path(ref)
    p = p if p.is_absolute() else root / p
    if not p.is_file() or _sha16(p) != LOCK_SHA16:
        return None
    return {"ref_audio": str(p.resolve()), "ref_text": a.get("ref_text") or "", "seed": int(a.get("seed") or SEED),
            "sampling": dict(a.get("sampling") or {})}


ENV_FILES = ("studio/.env", ".env")


def dotenv_value(name: str, root: Path | None = None) -> str:
    """studio/.env 값(읽기 전용). os.environ 은 건드리지 않는다. 없거나 못 읽으면 ""."""
    try:
        from studio.env import parse
        base = Path(root or ROOT)
        for rel in ENV_FILES:
            p = base / rel
            if p.is_file():
                return str(parse(p.read_text(encoding="utf-8-sig", errors="replace")).get(name, "")).strip()
    except Exception:  # noqa: BLE001  운영을 막지 않는다
        return ""
    return ""


def rollback_off(root: Path | None = None) -> bool:
    """ANCHOR_V2_TTS=0 이면 True. OS 환경변수 우선, 없으면 studio/.env(작업 지시서 #213)."""
    v = os.environ.get("ANCHOR_V2_TTS", "").strip()
    if not v:
        v = dotenv_value("ANCHOR_V2_TTS", root)
    return v == "0"


def available(root: Path | None = None) -> bool:
    if rollback_off(root):
        return False
    root = Path(root or ROOT)
    return bool(locked(root)) and (root / PY_REL).exists() and (root / MODEL_REL).is_dir()


def _fallback(fallback, items, base: dict, log) -> dict:
    if fallback is None:
        return {**base, "engine": "none", "ok": False}
    r = fallback(items)
    return {**base, "engine": "fallback", "fallback_result": r, "emphasis": "skipped:fallback"}


def _emphasize(items: list[dict], log) -> list:
    """#236 B안: 성공(anchor_v2 복제)했을 때만 emphasis_word 컷을 후처리. 실패해도 렌더를 막지 않는다."""
    if not any(it.get("emphasis_word") for it in items):
        return []
    try:
        from studio.tools import anchor_emphasis
        res = anchor_emphasis.emphasize_items(items, log=log)
    except Exception as e:  # noqa: BLE001
        log(f"TTS 강조 실패(비강조로 통과): {type(e).__name__}: {str(e)[:120]}")
        return []
    ok = sum(1 for r in res if r.get("applied"))
    log(f"TTS 강조: 적용 {ok}·건너뜀 {len(res) - ok}/{len(items)}")
    return res


def build_jobs(items: list[dict], lk: dict) -> dict:
    """items 의 seed 가 있으면 그 값을 쓴다(#337: 블록 재합성은 시드만 바꿔 다시 뽑는다). 없으면 잠근 시드."""
    return {"language": "Korean", "ref_audio": lk["ref_audio"], "ref_text": lk["ref_text"],
            "x_vector_only_mode": False, "sampling": lk["sampling"],
            "items": [{"text": it["text"], "out": str(it["out"]),
                       "seed": int(it["seed"]) if it.get("seed") is not None else lk["seed"]} for it in items]}


def batch(items: list[dict], *, engine: str = "qwen", fallback=None, log=print, root: Path | None = None) -> dict:
    root = Path(root or ROOT)
    if not available(root):
        why = "ANCHOR_V2_TTS=0 (환경변수 또는 studio/.env)" if rollback_off(root) else "anchor_v2 잠금·환경 없음"
        log(f"anchor_v2 미사용 ({why}) → 폴백")
        return _fallback(fallback, items, {"reason": why}, log)
    lk = locked(root)
    jobs = root / "work" / "anchor_voice_jobs.json"
    jobs.parent.mkdir(parents=True, exist_ok=True)
    jobs.write_text(json.dumps(build_jobs(items, lk), ensure_ascii=False, indent=2), encoding="utf-8")
    try:                                   # 다른 GPU 사용자 정리(실패해도 계속)
        from ai_gateway.vram_guard import free_gpu
        free_gpu(comfy=False, log=lambda m: log("  " + m))
    except Exception:  # noqa: BLE001
        pass
    log(f"anchor_v2 복제 합성 {len(items)}문장")
    err = ""
    res = None
    try:
        r = subprocess.run([str(root / PY_REL), str(root / "tools" / "qwen3_tts_clone_worker.py"), "--jobs", str(jobs)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONUTF8": "1"})
        out = (r.stdout or "")
        last = [ln for ln in out.splitlines() if ln.startswith("RESULT ")]
        if last:
            try:
                res = json.loads(last[-1][7:])
            except ValueError:
                res = None
        if r.returncode == 0 and res and res.get("ok"):
            return {"engine": "qwen3_tts_clone", "worker": res, "emphasis": _emphasize(items, log)}
        err = ((res or {}).get("error") or (r.stderr or out))[-200:] or f"returncode {r.returncode}"
    except (OSError, subprocess.SubprocessError) as e:
        err = f"{type(e).__name__}: {str(e)[:200]}"
    log(f"  anchor_v2 합성 실패: {err[:200]}")
    if fallback is None:
        return {"engine": "none", "ok": False, "error": err, "worker": res}
    return {"engine": "fallback", "error": err, "fallback_result": fallback(items), "emphasis": "skipped:fallback"}


def selftest() -> bool:
    res: dict[str, bool] = {}
    old = os.environ.pop("ANCHOR_V2_TTS", None)
    try:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            res["설정 없음→None"] = locked(root) is None
            (root / "docs/reviews").mkdir(parents=True)
            (root / "voices").mkdir()
            wav = root / "voices" / "a.wav"
            wav.write_bytes(b"x" * 100)
            cfgp = root / CONFIG_REL

            def put(**kw):
                cfgp.write_text(json.dumps({"locked": kw.pop("locked", True), "anchor_v2": {
                    "ref_audio_path": "voices/a.wav", "ref_text": "t", "seed": 202,
                    "sampling": {"temperature": 0.9}, **kw}}), encoding="utf-8")
            put(locked=False)
            res["locked:false→None"] = locked(root) is None
            put()
            res["sha 불일치→None"] = locked(root) is None
            global LOCK_SHA16
            real = LOCK_SHA16
            LOCK_SHA16 = _sha16(wav)
            try:
                lk = locked(root)
                res["정상→dict"] = bool(lk) and set(lk) == {"ref_audio", "ref_text", "seed", "sampling"}
                res["환경 없으면 available False"] = available(root) is False
                (root / "tts_venv/Scripts").mkdir(parents=True)
                (root / PY_REL).write_bytes(b"")
                (root / MODEL_REL).mkdir(parents=True)
                res["환경 있으면 available True"] = available(root) is True
                os.environ["ANCHOR_V2_TTS"] = "0"
                res["ANCHOR_V2_TTS=0→False"] = available(root) is False
                calls = []
                r = batch([{"text": "a", "out": "o.wav"}], fallback=lambda it: calls.append(it) or "edge",
                          log=lambda m: None, root=root)
                res["폴백 1회 호출"] = len(calls) == 1 and r["engine"] == "fallback"
                res["폴백이면 강조 skipped"] = r.get("emphasis") == "skipped:fallback"
                res["강조 항목 없으면 emphasis 빈 리스트"] = _emphasize([{"text": "a", "out": "o.wav"}], lambda m: None) == []
                r2 = batch([{"text": "a", "out": "o.wav"}], log=lambda m: None, root=root)
                res["폴백 없으면 실패 그대로"] = r2.get("ok") is False and r2["engine"] == "none"
                os.environ.pop("ANCHOR_V2_TTS")
                (root / "studio").mkdir()
                (root / "studio/.env").write_text("ANCHOR_V2_TTS=0\n", encoding="utf-8")
                res["studio/.env 0→False"] = available(root) is False
                os.environ["ANCHOR_V2_TTS"] = "1"
                res["OS=1 + .env 0→True(OS 우선)"] = available(root) is True
                os.environ.pop("ANCHOR_V2_TTS")
                (root / "studio/.env").unlink()
                j = build_jobs([{"text": "a", "out": "o.wav"}], lk)
                res["jobs 키"] = (set(j) == {"language", "ref_audio", "ref_text", "x_vector_only_mode", "sampling", "items"}
                                 and j["items"][0] == {"text": "a", "out": "o.wav", "seed": 202}
                                 and j["x_vector_only_mode"] is False)
            finally:
                LOCK_SHA16 = real
    finally:
        os.environ.pop("ANCHOR_V2_TTS", None)
        if old is not None:
            os.environ["ANCHOR_V2_TTS"] = old
    for k, v in res.items():
        print(("OK   " if v else "FAIL ") + k)
    ok = all(res.values())
    print("SELFTEST 통과" if ok else "SELFTEST 실패")
    return ok


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    print(json.dumps({"locked": bool(locked()), "available": available()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
