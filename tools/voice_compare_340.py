"""#340 음성 엔진 비교 샘플 — Gemini TTS vs 로컬 CosyVoice 2 (같은 앵커 대본 2블록). 영상 렌더 없음.

  python tools/voice_compare_340.py --selftest | --gemini | --cosy | --export | --verify | --upload | --all
--cosy 는 D:\\tools\\CosyVoice\\.venv 파이썬으로 자동 재실행한다(studio venv 오염 금지).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BLOCKS = [
    ("b1", "원엔 환율이 백엔당 팔백십육 원까지 내려왔습니다. 십구 년 만에 가장 낮은 값이에요."),
    ("b2", "다만 십일일에는 팔백이십이 원으로 육 원 가까이 되돌렸습니다. 다음 주 일본은행 결정, 팔백십육 원 선이 지켜지는지 함께 보시죠."),
]
WANT_NUMBERS = [816, 19, 822, 6, 11]
WORK = ROOT / "rendered" / "voice_compare_340"
GAP_S = 0.60
LUFS_TARGET = -16.0
PEAK_TP = -1.5
LRA = 11
REF_WAV = ROOT / "studio" / "assets" / "voices" / "anchor_v2_seed202_pause.wav"
REF_TEXT = "경제 소식입니다. 오전 국내 주요지수는 안정적인 흐름으로 거래를 시작했습니다."
COSY_HOME = Path(r"D:\tools\CosyVoice")
COSY_REPO = COSY_HOME / "repo"
COSY_MODEL = COSY_HOME / "pretrained_models" / "CosyVoice2-0.5B"
COSY_PY = COSY_HOME / ".venv" / "Scripts" / "python.exe"
DRIVE_DIR = Path(r"G:\내 드라이브") / "shorts-queue" / "voice_compare_340"
REPORT = ROOT / "docs" / "reports" / "340_voice_engine_compare_report.md"
ENGINES = {"gemini": "sample_340_gemini_tts", "cosy": "sample_340_cosyvoice2"}
DRIVE_NAME = {"gemini": "sample_340_gemini", "cosy": "sample_340_cosyvoice2"}


def log(*a):
    print(*a, flush=True)


def loudnorm_filter(m: dict | None = None) -> str:
    base = f"loudnorm=I={LUFS_TARGET}:TP={PEAK_TP}:LRA={LRA}"
    if not m:
        return base + ":print_format=json"
    return (base + f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
            f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true:print_format=summary")


def delta_f0(f1: float | None, f2: float | None) -> float | None:
    return None if f1 is None or f2 is None else round(f2 - f1, 1)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


# ------------------------------------------------------------------ 1. gemini
def do_gemini() -> dict:
    from studio.pipeline import gemini_tts
    WORK.mkdir(parents=True, exist_ok=True)
    order = gemini_tts.models()
    ok, skipped = gemini_tts.available_models(order)
    res: dict = {"skipped_quota": skipped, "blocks": {}}
    if not ok:
        res["error"] = "세 모델 모두 오늘 한도 소진 — 중단"
        log(res["error"])
        return res
    fixed = None
    for bid, text in BLOCKS:
        info: dict = {}
        ml = [fixed] if fixed else ok
        model = gemini_tts.synth(text, WORK / f"{bid}.gemini.wav", style="차분한 뉴스 앵커", model_list=ml, info=info)
        fixed = fixed or model
        res["blocks"][bid] = {k: info.get(k) for k in ("model", "tag", "prompt_head", "audio_sec", "style_dropped")}
        res["blocks"][bid]["model"] = model
        log(bid, res["blocks"][bid])
    res["model"] = fixed
    return res


# ------------------------------------------------------------------ 2. cosy
def do_cosy() -> dict:
    if "CosyVoice" not in sys.prefix and "cosyvoice" not in sys.prefix.lower():
        r = subprocess.run([str(COSY_PY), str(Path(__file__).resolve()), "--cosy"])
        return {"rc": r.returncode, "seconds": None}
    import time
    t0 = time.time()
    sys.path.insert(0, str(COSY_REPO))
    sys.path.insert(0, str(COSY_REPO / "third_party" / "Matcha-TTS"))
    import torchaudio
    from cosyvoice.cli.cosyvoice import CosyVoice2
    from cosyvoice.utils.file_utils import load_wav
    WORK.mkdir(parents=True, exist_ok=True)
    p16 = WORK / "anchor_ref_16k.wav"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(REF_WAV), "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", str(p16)])
    cv = CosyVoice2(str(COSY_MODEL), load_jit=False, load_trt=False, fp16=False)
    prompt = str(p16)   # 이 repo 버전은 경로를 받는다(텐서면 Invalid file)
    smoke = list(cv.inference_zero_shot("안녕하세요, 목소리 시험입니다.", REF_TEXT, prompt, stream=False, text_frontend=False))
    sm = smoke[0]["tts_speech"]
    torchaudio.save(str(WORK / "cosy_smoke.wav"), sm, cv.sample_rate)
    sec = sm.shape[1] / cv.sample_rate
    log("smoke sec", sec)
    if sec < 3:
        # 3초 미만이어도 짧은 문장일 수 있으니 기록만 하고 진행
        log("WARN smoke <3s")
    import torch
    for bid, text in BLOCKS:
        outs = [o["tts_speech"] for o in cv.inference_zero_shot(text, REF_TEXT, prompt, stream=False, text_frontend=False)]
        sp = torch.cat(outs, dim=1)
        torchaudio.save(str(WORK / f"{bid}.cosy.wav"), sp, cv.sample_rate)
        log(bid, "sec", round(sp.shape[1] / cv.sample_rate, 2))
    INSTR = "핵심 숫자는 조금 강하게, 문장 끝은 내려서 차분한 뉴스 앵커처럼 읽어줘<|endofprompt|>"
    inst_err = None
    for bid, text in BLOCKS:
        try:
            outs = [o["tts_speech"] for o in cv.inference_instruct2(text, INSTR, prompt, stream=False, text_frontend=False)]
            sp = torch.cat(outs, dim=1)
            torchaudio.save(str(WORK / f"{bid}.cosyinst.wav"), sp, cv.sample_rate)
            log(bid, "instruct sec", round(sp.shape[1] / cv.sample_rate, 2))
        except Exception as ex:  # noqa: BLE001
            inst_err = f"{type(ex).__name__}: {str(ex)[:200]}"
            log("instruct FAIL", inst_err)
            break
    (WORK / "cosy_instruct_error.txt").write_text(inst_err or "", encoding="utf-8")
    (WORK / "cosy_run.json").write_text(json.dumps({"seconds": round(time.time() - t0, 1), "sr": cv.sample_rate}), encoding="utf-8")
    return {"rc": 0}


# ------------------------------------------------------------------ 3. export
def _norm_wav(src: Path, dst: Path):
    r = run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ar", "48000", "-ac", "1", "-sample_fmt", "s16", str(dst)])
    if r.returncode:
        raise RuntimeError(r.stderr[-400:])


def _silence(dst: Path, sec: float):
    n = int(48000 * sec)
    with wave.open(str(dst), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
        w.writeframes(b"\0\0" * n)


def _measure(path: Path) -> dict:
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", loudnorm_filter(), "-f", "null", "-"])
    got = {}
    for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset"):
        m = re.search(rf'"{k}"\s*:\s*"?(-?[\d.inf]+)"?', r.stderr)
        got[k] = m.group(1) if m else None
    return got


def do_export(eng: str) -> dict | None:
    tag = {"gemini": "gemini", "cosy": "cosy"}[eng]
    srcs = [WORK / f"{b}.{tag}.wav" for b, _ in BLOCKS]
    if not all(s.is_file() for s in srcs):
        return None
    parts = []
    gap = WORK / "gap.wav"
    _silence(gap, GAP_S)
    for i, s in enumerate(srcs):
        d = WORK / f"{BLOCKS[i][0]}.{tag}.48k.wav"
        _norm_wav(s, d)
        parts.append(d)
    lst = WORK / f"concat_{tag}.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\nfile '{gap.as_posix()}'\n" for p in parts[:-1]) + f"file '{parts[-1].as_posix()}'\n", encoding="utf-8")
    joined = WORK / f"joined_{tag}.wav"
    r = run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
    if r.returncode:
        raise RuntimeError(r.stderr[-400:])
    m = _measure(joined)
    mp3 = WORK / f"{ENGINES[eng]}.mp3"
    r = run(["ffmpeg", "-y", "-v", "error", "-i", str(joined), "-af", loudnorm_filter(m), "-ar", "48000", "-ac", "1",
             "-c:a", "libmp3lame", "-b:a", "192k", str(mp3)])
    if r.returncode:
        raise RuntimeError(r.stderr[-400:])
    # 블록별 48kHz wav(합본과 같은 이득을 적용해 F0 재검증용으로 둔다)
    for i, (bid, _) in enumerate(BLOCKS):
        run(["ffmpeg", "-y", "-v", "error", "-i", str(parts[i]), "-af", loudnorm_filter(m), "-ar", "48000", "-ac", "1",
             "-sample_fmt", "s16", str(WORK / f"{DRIVE_NAME[eng]}_{bid}.wav")])
    log("export", eng, mp3.name, mp3.stat().st_size)
    return {"mp3": str(mp3), "bytes": mp3.stat().st_size, "pre_measure": m}


# ------------------------------------------------------------------ 4. verify
def _lufs(path: Path):
    m = _measure(path)
    try:
        return round(float(m["input_i"]), 2)
    except (TypeError, ValueError):
        return None


def _dur(path: Path) -> float:
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)])
    return round(float(r.stdout.strip()), 2)


def do_verify() -> dict:
    from studio.pipeline.align import transcribe
    from studio.tools.anchor_tone_v2_lab import measure_voice
    from studio.tools.voice_metrics import jamo_cer, missing_values
    from studio.tools import voice_metrics
    summary: dict = {"engines": {}}
    for eng in ENGINES:
        tag = {"gemini": "gemini", "cosy": "cosy"}[eng]
        e: dict = {"blocks": {}}
        files = {bid: WORK / f"{DRIVE_NAME[eng]}_{bid}.wav" for bid, _ in BLOCKS}
        if not all(f.is_file() for f in files.values()):
            e["status"] = "missing"
            summary["engines"][eng] = e
            continue
        for bid, text in BLOCKS:
            f = files[bid]
            mv = measure_voice(f, text)
            segs, _eng = transcribe(str(f), "small", log=lambda *a, **k: None)
            full = " ".join(t for t, _s, _e in segs).strip()
            f0 = mv.get("f0", {})
            try:
                heard_nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", voice_metrics.canon(full))]
            except Exception:
                heard_nums = []
            want = {"b1": [816, 19], "b2": [822, 6, 11, 816]}[bid]
            try:
                miss = missing_values(want, heard_nums)
            except Exception as ex:  # noqa: BLE001
                miss = f"error:{ex}"
            e["blocks"][bid] = {
                "seconds": _dur(f), "lufs": _lufs(f),
                "f0_median": f0.get("median"), "f0_iqr": f0.get("iqr"), "f0_p05": f0.get("p05"), "f0_p95": f0.get("p95"),
                "voiced_ratio": f0.get("voiced_ratio"), "syl_per_min": (mv.get("pace") or {}).get("syllables_per_min"),
                "stt": full, "cer_raw": round(jamo_cer(text, full), 4),
                "cer": round(jamo_cer(voice_metrics.canon(text), voice_metrics.canon(full)), 4), "missing_numbers": miss,
            }
            log(eng, bid, e["blocks"][bid])
        mp3 = WORK / f"{ENGINES[eng]}.mp3"
        if mp3.is_file():
            e["joined"] = {"seconds": _dur(mp3), "bytes": mp3.stat().st_size, "lufs": _lufs(mp3),
                           "lufs_error": None}
            if e["joined"]["lufs"] is not None:
                e["joined"]["lufs_error"] = round(e["joined"]["lufs"] - LUFS_TARGET, 2)
        b = e["blocks"]
        e["delta_f0"] = delta_f0(b["b1"]["f0_median"], b["b2"]["f0_median"])
        summary["engines"][eng] = e
    prev = WORK / "summary_340.json"
    old = json.loads(prev.read_text(encoding="utf-8")) if prev.is_file() else {}
    for k in ("gemini_info", "cosy_error", "cosy_seconds"):
        if k in old:
            summary[k] = old[k]
    prev.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


# ------------------------------------------------------------------ 5. upload
def do_upload() -> list[str]:
    if not DRIVE_DIR.parent.parent.exists():
        raise RuntimeError("드라이브 미마운트")
    DRIVE_DIR.mkdir(parents=True, exist_ok=True)
    names = [f"{ENGINES[e]}.mp3" for e in ENGINES] + [f"{DRIVE_NAME[e]}_{b}.wav" for e in ENGINES for b, _ in BLOCKS] + ["summary_340.json"]
    done = []
    for n in names:
        s = WORK / n
        if s.is_file():
            shutil.copy2(s, DRIVE_DIR / n)
            done.append(n)
    if REPORT.is_file():
        shutil.copy2(REPORT, DRIVE_DIR / REPORT.name)
        done.append(REPORT.name)
    log("uploaded", done)
    return done


def selftest() -> int:
    bad = []
    if [b for b, _ in BLOCKS] != ["b1", "b2"]:
        bad.append("blocks")
    if any("·" in t for _, t in BLOCKS):
        bad.append("middle dot")
    if "I=-16.0:TP=-1.5:LRA=11" not in loudnorm_filter():
        bad.append("loudnorm")
    if "measured_I=-20" not in loudnorm_filter({"input_i": "-20", "input_tp": "-3", "input_lra": "5", "input_thresh": "-30", "target_offset": "0"}):
        bad.append("loudnorm2")
    if delta_f0(188.0, 197.0) != 9.0 or delta_f0(None, 1) is not None:
        bad.append("delta")
    if ENGINES["gemini"] != "sample_340_gemini_tts" or ENGINES["cosy"] != "sample_340_cosyvoice2":
        bad.append("names")
    log("selftest", "FAIL " + ",".join(bad) if bad else "OK")
    return 2 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    for f in ("selftest", "gemini", "cosy", "export", "verify", "upload", "all"):
        ap.add_argument("--" + f, action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    WORK.mkdir(parents=True, exist_ok=True)
    sp = WORK / "summary_340.json"
    meta = json.loads(sp.read_text(encoding="utf-8")) if sp.is_file() else {}
    if a.gemini or a.all:
        try:
            meta["gemini_info"] = do_gemini()
        except Exception as e:  # noqa: BLE001
            meta["gemini_info"] = {"error": str(e)[:400]}
            log("gemini FAIL", e)
        sp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.cosy or a.all:
        try:
            r = do_cosy()
            if r.get("rc"):
                raise RuntimeError(f"cosy rc={r['rc']}")
            meta.pop("cosy_error", None)
            cr = WORK / "cosy_run.json"
            if cr.is_file():
                meta["cosy_seconds"] = json.loads(cr.read_text(encoding="utf-8")).get("seconds")
        except Exception as e:  # noqa: BLE001
            meta["cosy_error"] = str(e)[:400]
            log("cosy FAIL", e)
        sp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.export or a.all:
        for eng in ENGINES:
            try:
                do_export(eng)
            except Exception as e:  # noqa: BLE001
                log("export FAIL", eng, e)
    if a.verify or a.all:
        do_verify()
    if a.upload or a.all:
        do_upload()
    return 0


if __name__ == "__main__":
    sys.exit(main())
