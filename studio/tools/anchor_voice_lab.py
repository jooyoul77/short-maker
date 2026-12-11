"""앵커 톤 보이스 프리셋 A/B 샘플 랩 (작업 지시서 #198 D). LLM·네트워크 없음, 합성은 --run 일 때만.

  python -m studio.tools.anchor_voice_lab [--presets all|이름,이름] [--work 폴더] [--run|--dry-run|--selftest]

비교용이다. 운영 파이프라인의 instruct·속도는 바꾸지 않는다.
"""
from __future__ import annotations

import argparse
import array
import importlib.util
import json
import math
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from stats_longform.common import ECON_TTS_SPEED, tts_text  # noqa: E402
from stats_longform.longform_render import VOICE_INSTRUCT  # noqa: E402

SCHEMA = "anchor_voice_lab_v1"
DEFAULT_WORK = ROOT / "work" / "anchor_voice_lab"
CPS = 6.5
RATE_HZ = 48000
SILENCE_DB, FRAME_SEC, MIN_PAUSE_SEC = -45.0, 0.008, 0.12

PRESETS = {
    "anchor_default": {"label": "현재 운영값(기준선)", "instruct": VOICE_INSTRUCT,
                       "gap": 0.28, "rate": ECON_TTS_SPEED, "lead": 0.2, "tail": 0.4},
    "anchor_news_calm": {"label": "차분한 뉴스 앵커",
                         "instruct": "저녁 뉴스 앵커처럼 차분하고 낮은 톤으로, 문장 끝을 단정하게 내려서",
                         "gap": 0.32, "rate": 1.08, "lead": 0.2, "tail": 0.4},
    "anchor_news_firm": {"label": "단호한 뉴스 앵커",
                         "instruct": "속보를 전하는 뉴스 앵커처럼 또렷하고 단호하게, 핵심 숫자에 힘을 주어",
                         "gap": 0.20, "rate": 1.15, "lead": 0.15, "tail": 0.35},
    "anchor_explain": {"label": "해설하는 앵커",
                       "instruct": "뉴스 해설 앵커처럼 신뢰감 있게, 시청자에게 설명하듯 자연스럽게",
                       "gap": 0.26, "rate": 1.12, "lead": 0.2, "tail": 0.4},
}
SAMPLE_LINES = (
    "밤사이 미국 증시는 기술주 중심으로 올랐습니다.",
    "기준금리는 연 3.75퍼센트로 유지됐습니다.",
    "다음 편에서는 미 셧다운 시한을 짚어 보겠습니다.",
)


def _spoken_chars() -> int:
    return sum(len(re.sub(r"\s", "", tts_text(s))) for s in SAMPLE_LINES)


def expected_sec(preset: str) -> float:
    p = PRESETS[preset]
    return round(_spoken_chars() / CPS / p["rate"] + p["lead"] + p["tail"] + p["gap"] * (len(SAMPLE_LINES) - 1), 1)


def sample_jobs(preset: str, out_dir) -> dict:
    """배치 워커용 jobs JSON 을 쓰고 {"path", "jobs"} 를 돌려준다."""
    p = PRESETS[preset]
    d = Path(out_dir).resolve()
    d.mkdir(parents=True, exist_ok=True)
    jobs = {"speaker": "Sohee", "language": "Korean", "instruct": p["instruct"],
            "items": [{"text": tts_text(s), "out": str(d / f"line_{i}.wav")} for i, s in enumerate(SAMPLE_LINES)]}
    path = d / "jobs.json"
    path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"path": str(path), "jobs": jobs}


def compose(wavs, gap: float, rate: float, lead: float, tail: float, out_wav) -> dict:
    """앞뒤 무음 제거 + atempo → 문장 사이 무음을 넣어 48k 모노 16bit 로 잇는다."""
    try:
        wavs = [Path(w) for w in wavs]
        missing = [w.name for w in wavs if not w.is_file()]
        if not wavs or missing:
            raise FileNotFoundError(f"입력 wav 없음: {', '.join(missing) or '(목록이 빔)'}")
        out = Path(out_wav)
        out.parent.mkdir(parents=True, exist_ok=True)
        trim = ("silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.03,areverse,"
                "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.05,areverse,")
        silence = lambda s: b"\x00\x00" * int(RATE_HZ * s)  # noqa: E731
        frames = [silence(lead)]
        with tempfile.TemporaryDirectory(dir=out.parent) as td:
            for i, w in enumerate(wavs):
                part = Path(td) / f"p{i}.wav"
                subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(w),
                                "-af", f"{trim}atempo={rate:.2f}", "-ar", str(RATE_HZ), "-ac", "1",
                                "-sample_fmt", "s16", str(part)], check=True, capture_output=True, timeout=120)
                with wave.open(str(part)) as r:
                    data = r.readframes(r.getnframes())
                frames += [silence(gap), data] if i else [data]
        frames.append(silence(tail))
        with wave.open(str(out), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(RATE_HZ)
            f.writeframes(b"".join(frames))
        return {"ok": True, "out": str(out)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}


def measure(wav) -> dict:
    """16bit PCM wav 를 8ms RMS 로 재서 쉼·속도·피크를 낸다."""
    with wave.open(str(wav)) as r:
        if r.getsampwidth() != 2:
            raise ValueError("16bit wav 만 잽니다")
        hz, ch = r.getframerate(), r.getnchannels()
        pcm = array.array("h", r.readframes(r.getnframes()))
    if ch > 1:
        pcm = pcm[::ch]
    seconds = len(pcm) / hz
    step = max(1, int(hz * FRAME_SEC))
    limit = 32768 * 10 ** (SILENCE_DB / 20)
    pauses, start = [], None
    for at in range(0, len(pcm) + step, step):
        block = pcm[at:at + step]
        quiet = bool(block) and math.sqrt(sum(x * x for x in block) / len(block)) < limit
        if quiet and start is None:
            start = at / hz
        elif not quiet and start is not None:
            end = min(at, len(pcm)) / hz
            if end - start >= MIN_PAUSE_SEC:
                pauses.append({"start": round(start, 3), "end": round(end, 3)})
            start = None
    pause_sec = sum(p["end"] - p["start"] for p in pauses)
    peak = max((abs(x) for x in pcm), default=0)
    chars = _spoken_chars()
    return {"seconds": round(seconds, 3), "speech_chars": chars,
            "chars_per_sec": round(chars / seconds, 2) if seconds else 0.0,
            "pauses": pauses, "pause_sec": round(pause_sec, 3),
            "silence_ratio": round(pause_sec / seconds, 3) if seconds else 0.0,
            "peak_dbfs": round(20 * math.log10(peak / 32768), 2) if peak else None}


def probe_cosyvoice(root: Path = ROOT) -> dict:
    """가중치 + cosyvoice·hyperpyyaml import 가능 여부만 본다(모델은 올리지 않음)."""
    weights = (Path(root) / "models_audio" / "FunAudioLLM__CosyVoice2-0.5B").is_dir()
    mods = ("cosyvoice", "hyperpyyaml")
    ready = all(importlib.util.find_spec(m) is not None for m in mods)
    py = Path(root) / "tts_venv" / "Scripts" / "python.exe"
    if not ready and py.exists():
        try:
            ready = subprocess.run([str(py), "-c", "import " + ", ".join(mods)], capture_output=True,
                                   timeout=60).returncode == 0
        except (OSError, subprocess.SubprocessError):
            ready = False
    status = "weights_missing" if not weights else "ready" if ready else "env_missing"
    return {"status": status, "weights": weights, "code": ready}


def _synth(jobs_path: str, force: bool) -> str | None:
    """배치 워커 1회. 성공 None, 실패 이유 문자열."""
    py = ROOT / "tts_venv" / "Scripts" / "python.exe"
    if not py.exists():
        return "tts_venv 파이썬 없음"
    cmd = [str(py), str(ROOT / "tools" / "qwen3_tts_batch_worker.py"), "--jobs", jobs_path]
    try:
        r = subprocess.run(cmd + (["--force"] if force else []), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=1200)
    except (OSError, subprocess.SubprocessError) as e:
        return f"{type(e).__name__}: {str(e)[:200]}"
    return None if r.returncode == 0 else ((r.stdout or "") + (r.stderr or ""))[-300:].strip()


def run(presets="all", work=None, force=False, dry_run=False) -> dict:
    names = list(PRESETS) if presets == "all" else (
        [x.strip() for x in presets.split(",") if x.strip()] if isinstance(presets, str) else list(presets))
    unknown = [n for n in names if n not in PRESETS]
    if unknown:
        raise ValueError(f"모르는 프리셋: {unknown[0]} (가능: {', '.join(PRESETS)})")
    work = Path(work or DEFAULT_WORK)
    rep = {"schema": SCHEMA, "dry_run": dry_run, "presets": {}, "cosyvoice": probe_cosyvoice()}
    for name in names:
        p = PRESETS[name]
        item = {"instruct": p["instruct"], "gap": p["gap"], "rate": p["rate"], "ok": False}
        try:
            made = sample_jobs(name, work / name)
            if dry_run:
                item.update(ok=True, jobs=made["path"], expected_sec=expected_sec(name))
            else:
                error = _synth(made["path"], force)
                if error is None:
                    out = work / name / "sample_10s.wav"
                    res = compose([i["out"] for i in made["jobs"]["items"]], p["gap"], p["rate"], p["lead"],
                                  p["tail"], out)
                    error = res.get("error")
                    if res["ok"]:
                        item.update(ok=True, wav=str(out), metrics=measure(out))
                if error:
                    item["error"] = error
        except Exception as e:  # noqa: BLE001 — 한 프리셋이 실패해도 계속
            item["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        rep["presets"][name] = item
    if not dry_run:
        work.mkdir(parents=True, exist_ok=True)
        (work / "anchor_voice_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def selftest() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        jobs = sample_jobs("anchor_news_calm", tmp / "j")["jobs"]
        tone = array.array("h", (int(8000 * math.sin(i / 5)) for i in range(16000))).tobytes()
        with wave.open(str(tmp / "t.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(tone + b"\x00\x00" * 8000 + tone)
        m = measure(tmp / "t.wav")
        results = {
            "프리셋 4개": len(PRESETS) == 4,
            "jobs 구조": jobs["speaker"] == "Sohee" and len(jobs["items"]) == len(SAMPLE_LINES),
            "쉼 측정": len(m["pauses"]) == 1 and abs(m["pause_sec"] - 0.5) < 0.03 and abs(m["seconds"] - 2.5) < 0.01,
            "입력 없는 compose": compose([tmp / "none.wav"], 0.2, 1.1, 0.2, 0.4, tmp / "o.wav")["ok"] is False,
        }
    for name, ok in results.items():
        print(f"  {'OK' if ok else 'NG'} {name}")
    ok = all(results.values())
    print("SELFTEST 통과" if ok else "SELFTEST 실패")
    return ok


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="python -m studio.tools.anchor_voice_lab")
    ap.add_argument("--presets", default="all")
    ap.add_argument("--work", default=None)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true", help="로컬 Qwen3-TTS 로 실제 합성")
    mode.add_argument("--dry-run", action="store_true", help="jobs·예상 길이만 (기본)")
    mode.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    try:
        rep = run(a.presets, a.work, dry_run=not a.run)
    except ValueError as e:
        print(f"[오류] {e}")
        return 2
    for name, item in rep["presets"].items():
        if not item["ok"]:
            print(f"{name}: 실패 {item.get('error')}")
        elif rep["dry_run"]:
            print(f"{name}: 예상 {item['expected_sec']}초 · jobs {item['jobs']}")
        else:
            m = item["metrics"]
            print(f"{name}: {m['seconds']}초 · {m['chars_per_sec']}자/초 · 쉼 {m['pause_sec']}초 · "
                  f"피크 {m['peak_dbfs']}dBFS · {item['wav']}")
    print(f"cosyvoice: {rep['cosyvoice']['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
