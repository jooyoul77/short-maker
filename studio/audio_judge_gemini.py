"""제미나이 무료 티어 음성 청취 감수 (작업 지시서 #298) — 완성된 내레이션을 영상 1편당 1콜 듣고 10점 + 한 줄 피드백.

감수는 없어도 되는 단계다. 어떤 실패(키 없음·429·네트워크·ffmpeg 없음·응답 깨짐)도 예외로 새지 않고
status="skipped"|"warn" 으로 돌려준다. 유료 금지: 재시도 루프·429 sleep 없음, 하루 상한 GEMINI_AUDIO_DAILY_MAX(기본 20).
키 원문·오디오 원문·대본 전문은 로그·리포트에 남기지 않는다.

  python -m studio.audio_judge_gemini --audio work/ep/narration.wav [--script-file 대본.txt] [--profile longform] [--max-sec 90]
종료코드(enforce): 0 ok / 6 점수 5 미만 / 5 skipped·warn / 4 입력 오류(오디오 없음).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from studio import gemini_text as gt
from studio.core.paths import ROOT

SCHEMA = "audio_judge_v1"
AUDIO_MODELS = ("gemini-3.8-flash", "gemini-3.5-flash", "gemini-2.5-flash")   # GEMINI_AUDIO_MODEL 로 덮어쓰기
MAX_SEC_DEFAULT = 60.0
DAILY_MAX = 20                                                                   # GEMINI_AUDIO_DAILY_MAX
RAW_MAX_BYTES = 3 * 1024 * 1024
TIMEOUT = 90
STATE_PATH = ROOT / "studio" / "state" / "gemini_audio_judge.json"   # TTS 의 gemini_quota.json 과 다른 버킷
QC_LOG = ROOT / "output" / "qc" / "audio_judge.jsonl"
MIMES = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".flac": "audio/flac"}

PROMPT = ("이 오디오는 한국어 경제 쇼츠 내레이션이다. ① 보고서·뉴스 낭독처럼 딱딱한가 ② 발음이 뭉개지거나 잘못 읽은 단어가 있는가 "
          "③ 훅→원인→반전→마무리 호흡이 끊기거나 처지는가 ④ 문장 끝 억양이 같은 패턴으로 반복되는가. 아래 JSON 하나만 출력: "
          "{\"score\":0~10,\"stiff_news_read\":\"...\",\"mumbled\":[\"...\"],\"breath_break\":\"...\",\"ending_monotone\":\"...\",\"one_line\":\"한 줄\"}. "
          "점수 기준: 9~10 사람이 말하듯 자연스럽고 흐름이 살아 있음 / 6~8 들을 만하나 딱딱한 구간 있음 / "
          "3~5 보고서 낭독체·호흡 끊김 / 0~2 알아듣기 어려움.")


def log(msg: str) -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------ 스위치·상태
def enabled(order: dict | None = None) -> bool:
    if (os.environ.get("SHORTS_AUDIO_JUDGE") or "").strip() == "0":
        return False
    return not (isinstance(order, dict) and order.get("audio_judge") is False)


def _daily_max() -> int:
    try:
        return int((os.environ.get("GEMINI_AUDIO_DAILY_MAX") or "").strip() or DAILY_MAX)
    except ValueError:
        return DAILY_MAX


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _state_load() -> dict:
    try:
        d = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if isinstance(d, dict) and d.get("date") == _today():
            return d
    except Exception:
        pass
    return {"date": _today(), "calls": 0}


def _state_save(d: dict) -> None:
    _write_json(STATE_PATH, d, indent=None)


def _write_json(path: Path, obj, indent=2) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=indent) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        pass


def _quota_blocked(st: dict) -> bool:
    if not st.get("quota_hit"):
        return False
    return bool(st.get("per_day")) or time.time() < float(st.get("quota_until") or 0)


def _quota_info(body: str) -> tuple[bool, float | None]:
    return ("PerDay" in body), gt._retry_delay(body)


# ------------------------------------------------------------------ 오디오 준비
def _sha1_file(p: Path) -> str:
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _default_runner(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True, timeout=300)


def _default_prober(path: Path) -> float:
    from studio.pipeline.ffmpeg import probe_duration
    return probe_duration(path)


def prepare(audio: Path, out_dir: Path, *, max_sec: float = MAX_SEC_DEFAULT, runner=None, prober=None) -> dict:
    """전송용 오디오. 이미 max_sec 이하·3MB 미만이면 원본 그대로(변환 0회). FileNotFoundError 는 ffmpeg 없음."""
    audio, out_dir = Path(audio), Path(out_dir)
    total = float((prober or _default_prober)(audio))
    raw_bytes = audio.stat().st_size
    sampled = total > max_sec + 0.05
    if not sampled and raw_bytes < RAW_MAX_BYTES and audio.suffix.lower() in MIMES:
        path, mime = audio, MIMES[audio.suffix.lower()]
    else:
        out_dir.mkdir(parents=True, exist_ok=True)
        path, mime = out_dir / (audio.stem + "_judge.mp3"), "audio/mpeg"
        cmd = ["ffmpeg", "-y", "-hide_banner", "-nostdin", "-i", str(audio), "-t", f"{max_sec:g}", "-ac", "1", "-ar", "16000",
               "-c:a", "libmp3lame", "-b:a", "48k", str(path)]
        (runner or _default_runner)(cmd)
    size = path.stat().st_size if path.exists() else 0
    return {"path": path, "mime": mime, "bytes": size, "sec": round(min(total, max_sec), 1), "sampled": sampled,
            "whole": not sampled, "sha1": _sha1_file(path) if size else ""}


# ------------------------------------------------------------------ 결과 조립
def _result(status, reason=None, **kw) -> dict:
    r = {"schema": SCHEMA, "status": status, "score": None, "verdict": "unknown",
         "findings": {"stiff_news_read": None, "mumbled": [], "breath_break": None, "ending_monotone": None},
         "one_line": None, "model": None, "calls": 0, "elapsed_sec": 0.0,
         "audio": {"path": None, "sec": 0.0, "bytes": 0, "mime": None, "sampled": False},
         "reason": reason, "report_path": None, "key": ""}
    r.update(kw)
    return r


def _meaningful(v) -> str | None:
    s = str(v or "").strip()
    return None if not s or s.lower() in ("none", "null", "없음", "없다", "해당 없음", "n/a", "-") else s[:200]


def _parse_answer(text: str) -> dict:
    j = gt_parse_json(text)
    score = max(0, min(10, int(round(float(j["score"])))))
    mumbled = j.get("mumbled") if isinstance(j.get("mumbled"), list) else [j.get("mumbled")]
    f = {"stiff_news_read": _meaningful(j.get("stiff_news_read")),
         "mumbled": [m for m in (_meaningful(x) for x in mumbled) if m][:5],
         "breath_break": _meaningful(j.get("breath_break")), "ending_monotone": _meaningful(j.get("ending_monotone"))}
    flags = [k for k, on in (("stiff", f["stiff_news_read"]), ("mumble", f["mumbled"]),
                             ("breath", f["breath_break"] or f["ending_monotone"])) if on]
    verdict = "mixed" if len(flags) > 1 else (flags[0] if flags else ("ok" if score >= 6 else "unknown"))
    return {"score": score, "findings": f, "verdict": verdict, "one_line": _meaningful(j.get("one_line"))}


def gt_parse_json(text: str):
    t = (text or "").strip()
    t = re.sub(r"^```[A-Za-z]*\s*", "", t)
    t = re.sub(r"\s*```\s*$", "", t).strip()
    try:
        return json.loads(t)
    except ValueError:
        a, b = t.find("{"), t.rfind("}")
        if a != -1 and b > a:
            return json.loads(t[a:b + 1])
        raise


def _models(model: str | None) -> tuple[str, ...]:
    if model:
        return (model,)
    forced = [m.strip() for m in (os.environ.get("GEMINI_AUDIO_MODEL") or "").split(",") if m.strip()]
    return tuple(forced[:3]) or AUDIO_MODELS


def _log_line(res: dict) -> None:
    if res["status"] == "ok":
        a = res["audio"]
        log(f"[audio-judge] {res['score']}/10 · {a['sec']}초({'전문' if not a['sampled'] else '앞부분'}) · \"{res['one_line'] or ''}\"")
    else:
        log(f"[audio-judge] {res['status']} · {res['reason']}")


def _append_qc(res: dict, name: str | None, profile: str) -> None:
    try:
        QC_LOG.parent.mkdir(parents=True, exist_ok=True)
        row = {"at": datetime.now().isoformat(timespec="seconds"), "name": name, "profile": profile, "status": res["status"],
               "score": res["score"], "one_line": res["one_line"], "model": res["model"], "sec": res["audio"]["sec"],
               "sampled": res["audio"]["sampled"]}
        with open(QC_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass


# ------------------------------------------------------------------ 감수 본체
def judge(audio: Path, *, script: str | None = None, profile: str = "shorts", model: str | None = None, transport=None,
          max_sec: float | None = None, work: Path | None = None, name: str | None = None,
          runner=None, prober=None, order: dict | None = None) -> dict:
    """절대 raise 하지 않는다. status: ok|skipped|warn."""
    t0 = time.time()
    try:
        res = _judge(Path(audio), script, profile, model, transport, max_sec, work, runner, prober, order, name)
    except Exception as e:
        res = _result("warn", f"internal:{type(e).__name__}")
    res["elapsed_sec"] = round(time.time() - t0, 2)
    try:
        _log_line(res)
        if res["status"] == "ok" or res.get("calls"):
            _append_qc(res, name, profile)
    except Exception:
        pass
    return res


def _judge(audio: Path, script, profile, model, transport, max_sec, work, runner, prober, order, name) -> dict:
    if not enabled(order):
        return _result("skipped", "disabled")
    key = gt.api_key()
    if not key:
        return _result("skipped", "no_key")
    if not audio.is_file() or audio.stat().st_size == 0:
        return _result("skipped", "no_audio")
    max_sec = float(max_sec if max_sec is not None else MAX_SEC_DEFAULT)
    ck = hashlib.sha1((_sha1_file(audio) + hashlib.sha1((script or "")[:600].encode("utf-8")).hexdigest()).encode()).hexdigest()
    report = (Path(work) / "audio_judge.json") if work else None
    if report and report.is_file():
        try:
            old = json.loads(report.read_text(encoding="utf-8"))
            if old.get("key") == ck and old.get("status") == "ok":
                return _result("skipped", "cached", score=old.get("score"), one_line=old.get("one_line"), key=ck,
                               report_path=str(report), model=old.get("model"))
        except Exception:
            pass
    st = _state_load()
    if _quota_blocked(st):
        return _result("skipped", "quota", key=ck)
    if int(st.get("calls") or 0) >= _daily_max():
        return _result("skipped", "daily_cap", key=ck)
    tmp_dir = (Path(work) if work else ROOT / "work" / "_audio_judge") / "_judge_tmp"
    try:
        prep = prepare(audio, tmp_dir, max_sec=max_sec, runner=runner, prober=prober)
    except FileNotFoundError:
        return _result("skipped", "no_ffmpeg", key=ck)
    except Exception as e:
        return _result("warn", f"prepare:{type(e).__name__}", key=ck)
    info = {"path": str(prep["path"]), "sec": prep["sec"], "bytes": prep["bytes"], "mime": prep["mime"], "sampled": prep["sampled"]}
    prompt = PROMPT + (("\n\n[대본 앞부분]\n" + script[:600]) if script else "")
    b64 = base64.b64encode(Path(prep["path"]).read_bytes()).decode("ascii")
    tr = transport or gt.default_transport
    calls, last, used_model, thinking = 0, "model_unavailable", None, True
    out: dict | None = None
    for m in _models(model)[:3]:
        thinking = True
        while True:
            cfg = {"temperature": 0.1, "maxOutputTokens": 400, "responseMimeType": "application/json"}
            if thinking:
                cfg["thinkingConfig"] = {"thinkingBudget": 0}
            body = {"contents": [{"role": "user", "parts": [{"text": prompt}, {"inline_data": {"mime_type": prep["mime"], "data": b64}}]}],
                    "generationConfig": cfg}
            req = urllib.request.Request(gt.GEMINI_API.format(model=m), data=json.dumps(body).encode("utf-8"), method="POST",
                                         headers={"Content-Type": "application/json", "x-goog-api-key": key})
            calls += 1
            used_model = m
            st["calls"] = int(st.get("calls") or 0) + 1
            _state_save(st)
            try:
                resp = tr(req)
            except urllib.error.HTTPError as e:
                raw = gt._redact(e.read().decode("utf-8", "replace"), key)
                if e.code == 400 and thinking and "thinking" in raw.lower():
                    thinking = False
                    continue
                if e.code == 404 or (e.code == 400 and "model" in raw.lower()):
                    last = "model_unavailable"
                    break
                if e.code == 429:
                    per_day, delay = _quota_info(raw)
                    st.update({"quota_hit": True, "per_day": per_day, "quota_until": time.time() + (delay or 3600)})
                    _state_save(st)
                    return _result("skipped", "quota", key=ck, calls=calls, model=m, audio=info)
                return _result("warn", f"HTTP {e.code}", key=ck, calls=calls, model=m, audio=info,
                               findings=_result("warn")["findings"])
            except (urllib.error.URLError, TimeoutError, OSError):
                return _result("skipped", "network", key=ck, calls=calls, model=m, audio=info)
            text, _err = gt._parse(resp) if isinstance(resp, dict) else (None, "bad_response")
            try:
                out = _parse_answer(text or "")
            except Exception:
                return _result("warn", "parse", key=ck, calls=calls, model=m, audio=info)
            break
        if out is not None:
            break
    if out is None:
        return _result("warn", last, key=ck, calls=calls, model=used_model, audio=info)
    res = _result("ok", None, key=ck, calls=calls, model=used_model, audio=info, **out)
    if report:
        res["report_path"] = str(report)
        _write_json(report, res)
    return res


def enforce(*a, **kw) -> tuple[int, dict]:
    res = judge(*a, **kw)
    if res["reason"] == "no_audio":
        return 4, res
    if res["status"] != "ok":
        return 5, res
    return (6 if (res["score"] or 0) < 5 else 0), res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="제미나이 무료 티어 음성 청취 감수(1콜)")
    ap.add_argument("--audio", required=True)
    ap.add_argument("--script-file")
    ap.add_argument("--profile", default="shorts")
    ap.add_argument("--max-sec", type=float)
    ap.add_argument("--work")
    ap.add_argument("--name")
    a = ap.parse_args(argv)
    script = None
    if a.script_file:
        try:
            script = Path(a.script_file).read_text(encoding="utf-8-sig")
        except OSError:
            script = None
    code, res = enforce(Path(a.audio), script=script, profile=a.profile, max_sec=a.max_sec,
                        work=Path(a.work) if a.work else None, name=a.name)
    print(json.dumps({k: res[k] for k in ("status", "score", "verdict", "one_line", "model", "calls", "elapsed_sec", "reason")},
                     ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
