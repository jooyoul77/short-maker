"""#206 VoiceDesign 후보 3종 + 정규화 경제 3컷 STT 게이트 랩. LLM·네트워크 없음, 합성·STT 는 각 옵션을 줄 때만.

  python -m studio.tools.voice_design_lab --ensure-model            # 가중치 확인(없으면 tts_venv 로 내려받는다)
  python -m studio.tools.voice_design_lab --candidates [--upload] [--check-seed] [--force]
  python -m studio.tools.voice_design_lab --stt-test [--upload]
  python -m studio.tools.voice_design_lab --all [--upload]
  python -m studio.tools.voice_design_lab --selftest

모델: `Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign` (Apache-2.0, 상업 이용 가능). 글로 목소리를 설명해 새로 만든다 —
참조 오디오·화자 임베딩·복제는 쓰지 않는다. 실존 인물·서연 이름은 프롬프트에 넣지 않는다(#205: 서연 모델 CC BY-NC).

산출물
  · 후보 3개: `work/voice_design_lab/candidates/candidate_{1,2,3}_seed{101,202,303}.wav|mp3`
  · 설정: `docs/reviews/voice_design_config.json` (선택 전에는 locked=false)
  · STT 게이트: `docs/reviews/voice_design_stt_report.md` + `voice_design_stt.json`
  · `--upload`: `G:\\내 드라이브\\shorts-queue\\rendered\\voice_design_candidates\\`
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from array import array
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from studio.tools import voice_metrics as vm  # noqa: E402

SCHEMA = "voice_design_lab_v1"
STT_SCHEMA = "voice_design_stt_v1"
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
MODEL_LICENSE = "apache-2.0"
MODEL_DIR = ROOT / "models_audio" / "Qwen__Qwen3-TTS-12Hz-1.7B-VoiceDesign"
DEFAULT_WORK = ROOT / "work" / "voice_design_lab"
CONFIG_PATH = ROOT / "docs" / "reviews" / "voice_design_config.json"
STT_REPORT_PATH = ROOT / "docs" / "reviews" / "voice_design_stt_report.md"
STT_JSON_PATH = ROOT / "docs" / "reviews" / "voice_design_stt.json"
SEOYEON_TONE_PATH = ROOT / "docs" / "reviews" / "seoyeon_ref_tone.json"
DRIVE_SUBDIR = ("rendered", "voice_design_candidates")
STT_MODEL = "large-v3"

# 지시서(2026-12-11 '서연 음성 작업 지시서 - Voice Design 수정본' 2-1)의 고정 프롬프트. 실존 인물 이름 금지.
PROMPT_EN = ("A Korean woman in her late 20s, news anchor, mid-low timbre, calm and trustworthy, "
             "clear pronunciation, moderate natural pace, not sleepy, not breathy, "
             "no drawn-out vowels, no long pauses")
PROMPT_KO_NOTE = "20대 후반 한국 여성, 뉴스 앵커, 중저음, 차분하고 신뢰감, 또렷한 발음, 자연스러운 중간 속도"
TEST_LINE = "경제 소식입니다. 오전 국내 주요 지수는 안정적인 흐름으로 거래를 시작했습니다."
SAMPLING = {"do_sample": True, "temperature": 0.9, "top_k": 50, "top_p": 1.0, "repetition_penalty": 1.05}
CANDIDATES = (("candidate_1_seed101", 101), ("candidate_2_seed202", 202), ("candidate_3_seed303", 303))

# 경제 3컷: 2026-12-10 FOMC 편 소재(전체 11컷 재합성 금지, 숫자·경제용어 밀도 높은 3컷만).
# spoken 은 지시서의 구어체 매핑(4.00%→사 퍼센트, 금융위→금융위원회, S&P→에스 앤 피, 원·달러→원 달러)을 손으로 적은 문장이다.
STT_CUTS = (
    {"id": "cut1", "label": "금리 범위·%p",
     "orig": "기준금리는 연 4.00~4.25%, 0.25%포인트 인상입니다.",
     "spoken": "기준금리는 연 사 퍼센트에서 사 점 이오 퍼센트로, 영 점 이오 퍼센트포인트 인상입니다."},
    {"id": "cut2", "label": "지수·소수",
     "orig": "S&P 500은 0.01% 올랐고, 나스닥은 0.16% 상승했습니다.",
     "spoken": "에스 앤 피 오백은 영 점 영일 퍼센트 올랐고, 나스닥은 영 점 일육 퍼센트 상승했습니다."},
    {"id": "cut3", "label": "기관·환율",
     "orig": "금융위는 원·달러 환율 1,300원대 중반 흐름을 주시하고 있습니다.",
     "spoken": "금융위원회는 원 달러 환율 천삼백 원대 중반 흐름을 주시하고 있습니다."},
)
FORBIDDEN_PROMPT_WORDS = ("서연", "seoyeon", "조수빈", "김주하", "한민용")


# ------------------------------------------------------------------ 공통
def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def tts_python() -> Path:
    return ROOT / "tts_venv" / "Scripts" / "python.exe"


def weights_state(model_dir: Path = MODEL_DIR) -> dict:
    main = Path(model_dir) / "model.safetensors"
    tok = Path(model_dir) / "speech_tokenizer" / "model.safetensors"
    size = sum(p.stat().st_size for p in (main, tok) if p.is_file())
    return {"dir": str(model_dir), "weights": main.is_file() and tok.is_file(),
            "bytes": size, "gb": round(size / 2**30, 2)}


def ensure_model(download: bool = True) -> dict:
    """가중치가 있는지 보고, 없고 download 면 tts_venv 의 huggingface_hub 로 받는다(4.5GB)."""
    st = weights_state()
    if st["weights"]:
        return {**st, "ok": True, "downloaded": False}
    if not download:
        return {**st, "ok": False, "error": "가중치 없음(다운로드 생략)"}
    py = tts_python()
    if not py.exists():
        return {**st, "ok": False, "error": f"tts_venv 파이썬 없음: {py}"}
    code = ("from huggingface_hub import snapshot_download;"
            f"p=snapshot_download({MODEL_ID!r}, local_dir=r'{MODEL_DIR}',"
            " allow_patterns=['*.json','*.txt','*.safetensors']);print(p)")
    try:
        r = subprocess.run([str(py), "-c", code], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=3600)
    except (OSError, subprocess.SubprocessError) as e:
        return {**st, "ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
    st = weights_state()
    ok = r.returncode == 0 and st["weights"]
    return {**st, "ok": ok, "downloaded": ok, "print": (r.stdout or "").strip()[-300:],
            "error": None if ok else ((r.stdout or "") + (r.stderr or ""))[-400:].strip()}


def _ff(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def to_mp3(wav, bitrate: str = "192k") -> Path | None:
    wav = Path(wav)
    mp3 = wav.with_suffix(".mp3")
    try:
        r = _ff(["-i", str(wav), "-codec:a", "libmp3lame", "-b:a", bitrate, str(mp3)], timeout=180)
        return mp3 if r.returncode == 0 and mp3.is_file() and mp3.stat().st_size > 1000 else None
    except (OSError, subprocess.SubprocessError):
        return None


def probe(wav) -> dict:
    """길이·샘플레이트·피크·LUFS. 읽지 못하면 null."""
    wav = Path(wav)
    out = {"seconds": None, "sample_rate": None, "channels": None, "peak_dbfs": None, "lufs": None,
           "bytes": wav.stat().st_size if wav.is_file() else None}
    try:
        p = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                            "stream=sample_rate,channels,duration", "-of", "json", str(wav)],
                           capture_output=True, text=True, timeout=60)
        st = (json.loads(p.stdout or "{}").get("streams") or [{}])[0]
        out["sample_rate"] = int(st["sample_rate"]) if st.get("sample_rate") else None
        out["channels"] = int(st["channels"]) if st.get("channels") else None
        out["seconds"] = round(float(st["duration"]), 3) if st.get("duration") else None
    except Exception:  # noqa: BLE001
        pass
    try:                                        # 피크: s16le 로 풀어 max(|x|)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-f", "s16le", "-ac", "1", "-"],
                             capture_output=True, timeout=120).stdout
        pcm = array("h", raw)
        peak = max((abs(x) for x in pcm), default=0)
        out["peak_dbfs"] = round(20 * __import__("math").log10(peak / 32768), 2) if peak else None
    except Exception:  # noqa: BLE001
        pass
    try:                                        # LUFS: loudnorm 분석(1패스)
        p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav), "-af",
                            "loudnorm=I=-20:TP=-1.5:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=120)
        m = re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', p.stderr or "")
        out["lufs"] = round(float(m.group(1)), 1) if m else None
    except Exception:  # noqa: BLE001
        pass
    return out


def max_abs_diff(a, b) -> float | None:
    """두 wav 를 f32 로 풀어 최대 절대차(시드 재현성 확인). 길이가 다르면 긴 쪽 기준."""
    try:
        xs = []
        for f in (a, b):
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-f", "f32le", "-ac", "1", "-"],
                                 capture_output=True, timeout=120).stdout
            xs.append(array("f", raw))
        n = max(len(xs[0]), len(xs[1]))
        return round(max((abs((xs[0][i] if i < len(xs[0]) else 0.0) - (xs[1][i] if i < len(xs[1]) else 0.0))
                          for i in range(n)), default=0.0), 6)
    except Exception:  # noqa: BLE001
        return None


def sha256_of(path) -> str | None:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()[:16]
    except OSError:
        return None


# ------------------------------------------------------------------ 합성
def candidate_items(work: Path, check_seed: bool = False) -> list[dict]:
    d = Path(work) / "candidates"
    items = [{"text": TEST_LINE, "out": str(d / f"{name}.wav"), "seed": seed, "name": name}
             for name, seed in CANDIDATES]
    if check_seed:                              # 같은 시드 재현성 확인용 1회 추가
        items.append({"text": TEST_LINE, "out": str(d / "seed101_repeat.wav"), "seed": 101,
                      "name": "seed101_repeat", "repeat_of": "candidate_1_seed101"})
    return items


def write_jobs(work: Path, items: list[dict], name: str = "jobs.json") -> Path:
    d = Path(work)
    d.mkdir(parents=True, exist_ok=True)
    jobs = {"language": "Korean", "instruct": PROMPT_EN, "sampling": SAMPLING,
            "items": [{k: v for k, v in it.items() if k != "name"} for it in items]}
    path = d / name
    path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def synth(jobs_path, force: bool = False) -> tuple[bool, str]:
    py = tts_python()
    if not py.exists():
        return False, f"tts_venv 파이썬 없음: {py}"
    cmd = [str(py), str(ROOT / "tools" / "qwen3_tts_voice_design_worker.py"), "--jobs", str(jobs_path)]
    if force:
        cmd.append("--force")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"{type(e).__name__}: {str(e)[:200]}"
    log = ((r.stdout or "") + (r.stderr or "")).strip()
    return r.returncode == 0, log[-1500:]


def seoyeon_memo() -> dict:
    """#205 실측 톤 수치 → VoiceDesign 에 어떻게 반영했는지 기록(수치를 지어내지 않는다)."""
    memo = {"source": str(SEOYEON_TONE_PATH.relative_to(ROOT)) if SEOYEON_TONE_PATH.is_file() else None,
            "measured": {}, "applied": {}, "note": ""}
    try:
        d = json.loads(SEOYEON_TONE_PATH.read_text(encoding="utf-8"))
        memo["measured"] = {"sentence_end_pause_ms": (d.get("pause") or {}).get("sentence_end_mean_ms"),
                            "syllables_per_min": (d.get("rate") or {}).get("syllables_per_min_est"),
                            "f0_median_hz": (d.get("f0_hz") or {}).get("median")}
    except (OSError, ValueError):
        memo["note"] = "seoyeon_ref_tone.json 을 읽지 못했다 — 실측 수치 없음"
    memo["applied"] = {
        "gap_sec": 0.34, "rate": 1.16, "pitch_hz": 222.2, "preset": "seoyeon_style",
        "where": "studio/tools/anchor_voice_lab.py PRESETS(비교용)",
    }
    memo["note"] = (
        "서연 톤 수치는 #205 실측(문장 끝 쉼 790ms, 독립 재측정 750ms — 둘 다 표본 1개)을 lab 의 "
        "seoyeon_style 프리셋(gap 상한 0.34초·rate 1.16 = 우리 TTS 1.0≈280음절/분 전제·pitch 222.2Hz)에만 "
        "반영했다. VoiceDesign 합성 경로에는 피치 시프트·배속을 적용하지 않는다 — 속도·쉼은 instruct 문장"
        "(moderate natural pace, no long pauses, not sleepy)으로만 제어한다. 합성 뒤 잰 실제 음절/분·쉼은 "
        "candidates 항목의 pace 에 적는다."
    )
    return memo


def pace(wav) -> dict:
    """합성된 목소리의 실제 속도·쉼(#205 실측과 같은 자: anchor_voice_lab.measure). 16bit wav 아니면 null."""
    try:
        from studio.tools.anchor_voice_lab import measure
        m = measure(wav, len(re.sub(r"\s", "", TEST_LINE)))
        return {"syllables_per_min": round(m["chars_per_sec"] * 60, 1), "seconds": m["seconds"],
                "pause_sec": m["pause_sec"], "pause_count": len(m["pauses"]),
                "silence_ratio": m["silence_ratio"]}
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {str(e)[:120]}"}


def candidates(work=None, upload: bool = False, check_seed: bool = False, force: bool = False) -> dict:
    work = Path(work or DEFAULT_WORK)
    rep = {"schema": SCHEMA, "generated_at": now(), "model": {"id": MODEL_ID, "license": MODEL_LICENSE,
                                                             **weights_state()},
           "prompt": {"instruct_en": PROMPT_EN, "instruct_ko_note": PROMPT_KO_NOTE,
                      "forbidden": "실존 인물·서연 이름 금지(#205 서연 모델 CC BY-NC)"},
           "test_line": TEST_LINE, "sampling": SAMPLING, "candidates": {}, "ok": False}
    ensure = ensure_model(download=True)
    rep["model"].update(ensure)
    if not ensure["ok"]:
        rep["error"] = ensure.get("error") or "모델 준비 실패"
        return rep
    items = candidate_items(work, check_seed)
    jobs = write_jobs(work, items)
    ok, log = synth(jobs, force)
    rep["synth_log"] = log[-800:]
    if not ok:
        rep["error"] = "합성 실패 — 로그 확인"
        return rep
    for it in items:
        wav = Path(it["out"])
        item = {"name": it["name"], "seed": it["seed"], "wav": str(wav) if wav.is_file() else None, "ok": False}
        if wav.is_file():
            mp3 = to_mp3(wav)
            item.update(ok=True, mp3=str(mp3) if mp3 else None, metrics=probe(wav),
                        pace=pace(wav), sha256=sha256_of(wav))
        rep["candidates"][it["name"]] = item
    first, again = rep["candidates"].get("candidate_1_seed101"), rep["candidates"].get("seed101_repeat")
    if check_seed and first and again and first.get("wav") and again.get("wav"):
        diff = max_abs_diff(first["wav"], again["wav"])
        rep["seed_check"] = {"seed": 101, "a": first["wav"], "b": again["wav"], "max_abs_diff": diff,
                             "reproducible": diff is not None and diff == 0.0}
    conf = {
        "schema": "voice_design_config_v1", "generated_at": rep["generated_at"],
        "model": {"id": MODEL_ID, "params": "1.7B", "license": MODEL_LICENSE,
                  "commercial_use": "가능(Apache-2.0)", "sample_rate": 24000,
                  "dir": str(MODEL_DIR), "weights_gb": rep["model"].get("gb"),
                  "run": "RTX 4070 12GB · bfloat16 · sdpa"},
        "prompt": rep["prompt"], "test_line": TEST_LINE, "sampling": SAMPLING,
        "candidates": [{"name": n, "seed": s, "wav": f"{n}.wav", "mp3": f"{n}.mp3",
                        "seconds": (rep["candidates"].get(n) or {}).get("metrics", {}).get("seconds"),
                        "peak_dbfs": (rep["candidates"].get(n) or {}).get("metrics", {}).get("peak_dbfs"),
                        "lufs": (rep["candidates"].get(n) or {}).get("metrics", {}).get("lufs"),
                        "sha256": (rep["candidates"].get(n) or {}).get("sha256"),
                        "pace": (rep["candidates"].get(n) or {}).get("pace")}
                       for n, s in CANDIDATES],
        "seed_check": rep.get("seed_check"),
        "seoyeon_tone": seoyeon_memo(),
        "locked": False,
        "locked_note": "주열님이 후보 3개를 듣고 1개를 고르기 전에는 잠그지 않는다(선택 뒤 그 seed 만 고정).",
        "note": "프롬프트는 영어 한 문장만 instruct 로 넣는다. 한국어 설명은 기록용 병기다.",
    }
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(conf, ensure_ascii=False, indent=2), encoding="utf-8")
    rep["config"] = str(CONFIG_PATH)
    work.mkdir(parents=True, exist_ok=True)
    (work / "candidates_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    if upload:
        files = [Path(v["wav"]) for v in rep["candidates"].values() if v.get("wav") and v["name"] != "seed101_repeat"]
        files += [Path(v["mp3"]) for v in rep["candidates"].values() if v.get("mp3") and v["name"] != "seed101_repeat"]
        files.append(CONFIG_PATH)
        rep["drive"] = publish(files)
    rep["ok"] = all(v.get("ok") for k, v in rep["candidates"].items() if k != "seed101_repeat")
    return rep


# ------------------------------------------------------------------ 드라이브
def queue_dir() -> Path | None:
    try:
        from studio.worker import find_queue
        q = find_queue(None)
        if q:
            return Path(q)
    except Exception:  # noqa: BLE001
        pass
    return next((Path(f"{c}:") / "내 드라이브" / "shorts-queue" for c in "GHIJK" if Path(f"{c}:/").is_dir()), None)


def publish(files, sub: tuple = DRIVE_SUBDIR) -> dict:
    q = queue_dir()
    if q is None:
        return {"ok": False, "error": "드라이브 shorts-queue 폴더를 찾지 못했습니다"}
    dst = q.joinpath(*sub)
    copied = []
    try:
        dst.mkdir(parents=True, exist_ok=True)
        for f in files:
            f = Path(f)
            if f.is_file():
                shutil.copy2(f, dst / f.name)
                copied.append(str(dst / f.name))
    except OSError as e:
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}", "files": copied}
    return {"ok": bool(copied), "dir": str(dst), "files": copied}


# ------------------------------------------------------------------ STT 게이트
def clean(text: str) -> str:
    """자모 비교용: 한글·영숫자만 남긴다(공백·문장부호 제거)."""
    return "".join(ch for ch in (text or "") if ch.isalnum())


def cut_cer(spoken: str, heard: str) -> float:
    """canon(한글 수사·아라비아 숫자 통일) → 자모 CER. 같은 숫자를 다르게 적어도 0 이 된다."""
    return round(vm.jamo_cer(clean(vm.canon(spoken)), clean(vm.canon(heard))), 3)


def number_terms(spoken: str) -> list[str]:
    """구어체 문장이 실제로 읽는 숫자 표기(단위 포함) — 게이트가 세는 값과 같다."""
    from ai_gateway.quality_gate import _fmt_num, native_items, number_items
    out = []
    for v, u in list(number_items(spoken or "")) + list(native_items(spoken or "")):
        if u:
            t = _fmt_num(v, u)
            if t and t not in out:
                out.append(t)
    return out


def strict_number_check(spoken: str, heard: str) -> list[dict]:
    """숫자 표기(canon)가 STT 결과에 그대로 있는지 본다. 소수 자릿수 하나가 빠진 경우를 CER 이 놓치므로 따로 센다."""
    h = clean(vm.canon(heard))
    bad = []
    for t in number_terms(spoken):
        c = clean(vm.canon(t))
        if c and c not in h:
            bad.append({"term": t, "canon": c})
    return bad


def transcribe(wav, model_size: str = STT_MODEL) -> dict:
    """faster-whisper 1회. CUDA(int8_float16) 실패 시 CPU(int8)."""
    try:
        from studio.core.cuda_dlls import enable_nvidia_dlls
        enable_nvidia_dlls()
    except Exception:  # noqa: BLE001
        pass
    last = None
    for device, ctype in (("cuda", "int8_float16"), ("cpu", "int8")):
        try:
            from faster_whisper import WhisperModel
            from studio.pipeline.align import _load_16k   # PyAV 디코더를 거치지 않는다(av 19 충돌 회피)
            m = WhisperModel(model_size, device=device, compute_type=ctype)
            segs, info = m.transcribe(_load_16k(str(wav)),language="ko", beam_size=5, vad_filter=False,
                                      condition_on_previous_text=False)
            text = " ".join(s.text.strip() for s in segs).strip()
            return {"ok": True, "engine": f"{device}/{ctype}/{model_size}", "text": text}
        except Exception as e:  # noqa: BLE001
            last = f"{device}: {type(e).__name__}: {str(e)[:160]}"
    return {"ok": False, "engine": None, "text": "", "error": last}


def judge(cut: dict, heard: str) -> dict:
    """판정: 전체 CER ≤ 0.18 · 숫자 누락 0 · 핵심어(CER 임계) 위반 0 · 숫자 표기 일치."""
    viol = vm.critical_violations(cut["orig"], cut["spoken"], heard) if heard else []
    nums_missing = [v for v in viol if v.get("kind") == "number"]
    terms = [v for v in viol if v.get("kind") != "number"]
    strict = strict_number_check(cut["spoken"], heard) if heard else [{"term": t} for t in number_terms(cut["spoken"])]
    cer = cut_cer(cut["spoken"], heard) if heard else None
    passed = bool(heard) and cer is not None and cer <= vm.CUT_CER_MAX and not nums_missing and not terms and not strict
    return {"cer": cer, "cer_max": vm.CUT_CER_MAX, "number_violations": nums_missing,
            "term_violations": terms, "strict_number_missing": strict, "pass": passed}


def stt_test(work=None, upload: bool = False, force: bool = False) -> dict:
    work = Path(work or DEFAULT_WORK)
    rep = {"schema": STT_SCHEMA, "generated_at": now(), "stt_model": STT_MODEL,
           "model": {"id": MODEL_ID, "license": MODEL_LICENSE}, "prompt": PROMPT_EN,
           "cuts": [dict(c) for c in STT_CUTS], "results": [], "summary": {}, "ok": False}
    ensure = ensure_model(download=True)
    rep["model"].update(ensure)
    if not ensure["ok"]:
        rep["error"] = ensure.get("error") or "모델 준비 실패"
        return rep
    base = work / "stt_cuts"
    items = []
    for cut in STT_CUTS:
        for name, seed in CANDIDATES:
            items.append({"text": cut["spoken"], "out": str(base / f"{cut['id']}_{name}.wav"),
                          "seed": seed, "name": f"{cut['id']}_{name}"})
    jobs = write_jobs(work, items, name="jobs_stt.json")
    ok, log = synth(jobs, force)
    rep["synth_log"] = log[-1200:]
    if not ok:
        rep["error"] = "합성 실패 — 로그 확인"
        return rep
    heard_cache: dict[str, dict] = {}
    for it in items:
        wav = Path(it["out"])
        cut = next(c for c in STT_CUTS if it["name"].startswith(c["id"] + "_"))
        name, seed = it["name"][len(cut["id"]) + 1:], dict(CANDIDATES)[it["name"][len(cut["id"]) + 1:]]
        row = {"cut": cut["id"], "label": cut["label"], "candidate": name, "seed": seed,
               "wav": str(wav) if wav.is_file() else None}
        if not wav.is_file():
            row.update(heard=None, pass_=False, error="wav 없음")
            rep["results"].append(row)
            continue
        mp3 = to_mp3(wav)                        # 드라이브에서 바로 들을 수 있게
        st = transcribe(wav)
        row.update(heard=st["text"], stt_engine=st["engine"], metrics=probe(wav), stt_error=st.get("error"),
                   mp3=str(mp3) if mp3 else None)
        row["gate"] = judge(cut, st["text"]) if st["ok"] else {"pass": False, "cer": None,
                                                              "skipped": True, "why": st.get("error")}
        rep["results"].append(row)
        heard_cache.setdefault(it["name"], st.get("text") or "")
    for name, _seed in CANDIDATES:
        rows = [r for r in rep["results"] if r["candidate"] == name]
        cers = [r["gate"]["cer"] for r in rows if r["gate"].get("cer") is not None]
        rep["summary"][name] = {"cuts": len(rows), "passed": sum(1 for r in rows if r["gate"].get("pass")),
                                "mean_cer": round(sum(cers) / len(cers), 3) if cers else None,
                                "stt_ok": sum(1 for r in rows if r.get("heard"))}
    rep["rule_chain"] = {c["id"]: rule_chain(c["orig"]) for c in STT_CUTS}
    rep["ok"] = all(r["gate"].get("pass") for r in rep["results"]) and len(rep["results"]) == len(items)
    STT_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    STT_JSON_PATH.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    STT_REPORT_PATH.write_text(stt_report_md(rep), encoding="utf-8")
    (work / "stt_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    if upload:
        rep["drive"] = publish(sorted(base.glob("*.mp3")) + sorted(base.glob("*.wav")),
                               sub=DRIVE_SUBDIR + ("stt_cuts",))
    return rep


def rule_chain(orig: str) -> str | None:
    """현재 저장소 규칙 체인(발음 사전 → number_ko → guard)이 이 원문을 어떻게 읽는지. 지시서의 normalize_and_lock.py 는 없다."""
    try:
        from studio.tools import voice_plan as vp
        return vp.rule_spoken(orig)
    except Exception as e:  # noqa: BLE001
        return f"(규칙 체인 실행 실패: {type(e).__name__})"


# ------------------------------------------------------------------ 리포트
def _sampling_text(s: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in (s or {}).items())


def _pct(v) -> str:
    return "-" if v is None else f"{v:.3f}"


def stt_report_md(rep: dict) -> str:
    cuts = {c["id"]: c for c in rep["cuts"]}
    L = [f"# VoiceDesign 후보 × 정규화 경제 3컷 STT 게이트 (#206, {rep['generated_at'][:10]})", ""]
    tot = len(rep["results"])
    passed = sum(1 for r in rep["results"] if r["gate"].get("pass"))
    L += ["## 1) 결론", ""]
    L.append(f"- 후보 3개 × 경제 3컷 = **{tot}개 컷 중 {passed}개 통과**(전체 CER ≤ {vm.CUT_CER_MAX:.2f}, 숫자 누락 0).")
    for name, _s in CANDIDATES:
        sm = rep["summary"].get(name) or {}
        L.append(f"- `{name}`: {sm.get('passed', 0)}/{sm.get('cuts', 0)} 통과 · 평균 CER {_pct(sm.get('mean_cer'))}")
    L.append("- 통과/실패는 **이번 후보 목소리 + 이번 구어체 대본**의 결과다. 후보를 고르면 고른 seed 로 11컷 전체를 다시 검증한다.")
    L += ["", "## 2) 조건", "", "| 항목 | 값 |", "| --- | --- |",
          f"| 모델 | `{MODEL_ID}` ({MODEL_LICENSE}, 상업 이용 가능) |",
          f"| 합성 | RTX 4070 12GB · bfloat16 · sdpa · {_sampling_text(rep.get('sampling') or SAMPLING)} |",
          f"| 프롬프트 | {rep['prompt']} |",
          f"| STT | faster-whisper `{rep.get('stt_model')}` (CUDA int8_float16, 실패 시 CPU int8) |",
          f"| 판정 | 전체 자모 CER ≤ {vm.CUT_CER_MAX:.2f} · 숫자 누락 0% · 핵심어 위반 0 · 숫자 표기(자릿수) 일치 |",
          "| CER 계산 | `voice_metrics.jamo_cer` + `canon`(한글 수사↔아라비아 숫자 통일) |", ""]
    L += ["## 3) 컷별 원문·구어체", "",
          "| 컷 | 원문(대본) | 구어체(합성에 쓴 문장) | 현재 규칙 체인 출력 |", "| --- | --- | --- | --- |"]
    for c in rep["cuts"]:
        L.append(f"| {c['id']} {c['label']} | {c['orig']} | {c['spoken']} | {(rep.get('rule_chain') or {}).get(c['id']) or '-'} |")
    L += ["", "## 4) STT 결과", "",
          "| 컷 | 후보(seed) | STT 결과 | 전체 CER | 숫자 누락 | 숫자 표기 불일치 | 핵심어 위반 | 판정 |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rep["results"]:
        g = r["gate"]
        num = ", ".join(f"{v['term']}({_pct(v.get('cer'))})" for v in g.get("number_violations") or []) or "-"
        strict = ", ".join(v["term"] for v in g.get("strict_number_missing") or []) or "-"
        term = ", ".join(f"{v['term']}({_pct(v.get('cer'))}>{v.get('threshold')})" for v in g.get("term_violations") or []) or "-"
        verdict = "통과" if g.get("pass") else ("STT 실패" if g.get("skipped") else "실패")
        heard = (r.get("heard") or "").replace("|", "/") or "-"
        idx = r["candidate"].replace("candidate_", "").split("_")[0]
        L.append(f"| {r['cut']} | {idx}({r['seed']}) | {heard} | "
                 f"{_pct(g.get('cer'))} | {num} | {strict} | {term} | **{verdict}** |")
    L += ["", "## 5) 후보별 요약", "", "| 후보 | seed | 통과 컷 | 평균 CER | STT 성공 |", "| --- | --- | --- | --- | --- |"]
    for name, seed in CANDIDATES:
        sm = rep["summary"].get(name) or {}
        L.append(f"| {name} | {seed} | {sm.get('passed', 0)}/{sm.get('cuts', 0)} | {_pct(sm.get('mean_cer'))} | {sm.get('stt_ok', 0)}/{sm.get('cuts', 0)} |")
    L += ["", "## 6) 판정 규칙과 한계", "",
          "1. 숫자 검사는 운영 게이트와 같은 코드(`voice_metrics.critical_violations`)를 쓴다 — 숫자·단위는 CER 임계 0, "
          "도메인 명사는 0.15~0.25.",
          "2. CER 만으로는 소수 자릿수 하나가 빠진 경우(예: `4.25`→`4이`)가 0.02 안팎이라 통과한다. 그래서 숫자 표기를 canon 으로 "
          "직접 대조하는 열을 따로 넣었다(숫자 표기 불일치).",
          "3. 지시서의 `tts-cut-lock/normalize_and_lock.py` 는 이 저장소에 없다. 구어체는 지시서 매핑대로 손으로 적었고, "
          "현재 규칙 체인 출력(3항)과 다르면 그 차이를 그대로 남겼다 — 규칙 체인을 고치는 일은 이번 범위 밖이다.",
          "4. 실패한 컷은 재합성하지 않았다. 이 리포트의 목적은 '정규화 구어체가 게이트를 통과하는 비율'을 재는 것이고, "
          "재합성은 실패율을 가린다. 운영 파이프라인의 '실패 컷 최대 2회 재합성'은 후보 선택 뒤 11컷 검증에서 적용한다.",
          "5. 11컷 전체 재합성은 하지 않았다(지시서 금지).", "",
          "## 7) 파일", ""]
    for r in rep["results"]:
        if r.get("wav"):
            L.append(f"- `{r['cut']}_{r['candidate']}`: `{Path(r['wav']).name}` ({_pct(r.get('metrics', {}).get('seconds'))}s)"
                     if False else f"- {r['cut']} × {r['candidate']}: `{Path(r['wav']).name}` "
                     f"{(r.get('metrics') or {}).get('seconds')}s")
    L.append("")
    return "\n".join(L)


# ------------------------------------------------------------------ selftest
def selftest() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        items = candidate_items(tmp, check_seed=True)
        jobs = write_jobs(tmp, items)
        jd = json.loads(jobs.read_text(encoding="utf-8"))
        wav = tmp / "t.wav"
        tone = array("h", (int(8000 * __import__("math").sin(i / 5)) for i in range(24000))).tobytes()
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes(tone)
        good = judge(STT_CUTS[0], STT_CUTS[0]["spoken"])
        bad = judge(STT_CUTS[0], STT_CUTS[0]["spoken"].replace("연 사 퍼센트", "연 오 퍼센트"))
        broken = judge(STT_CUTS[0], "")
        rep = {"generated_at": now(), "prompt": PROMPT_EN, "cuts": [dict(c) for c in STT_CUTS],
               "rule_chain": {c["id"]: "x" for c in STT_CUTS},
               "results": [{"cut": "cut1", "label": "금리 범위·%p", "candidate": "candidate_1_seed101", "seed": 101,
                            "heard": STT_CUTS[0]["spoken"], "gate": good, "wav": str(wav),
                            "metrics": {"seconds": 1.0}}],
               "summary": {"candidate_1_seed101": {"cuts": 1, "passed": 1, "mean_cer": good["cer"], "stt_ok": 1}}}
        md = stt_report_md(rep)
        mp3 = to_mp3(wav)
        results = {
            "후보 3개·seed": [s for _n, s in CANDIDATES] == [101, 202, 303] and len(CANDIDATES) == 3,
            "프롬프트 고정": PROMPT_EN in jd["instruct"] and jd["instruct"].count("Korean woman") == 1,
            "금지어 없음": not any(w.lower() in PROMPT_EN.lower() for w in FORBIDDEN_PROMPT_WORDS),
            "jobs 구조": jd["instruct"] == PROMPT_EN and len(jd["items"]) == len(items) and all("seed" in i for i in jd["items"]),
            "구어체에 숫자 없음": all(not re.search(r"\d", c["spoken"]) for c in STT_CUTS),
            "동일 문장 CER 0": good["cer"] == 0.0 and good["pass"] is True,
            "숫자 바꾼 문장 실패": bad["pass"] is False and bad["number_violations"],
            "빈 STT 실패": broken["pass"] is False and broken["cer"] is None,
            "리포트 표": md.count("| cut1 |") == 1 and "## 4) STT 결과" in md and "판정" in md,
            "mp3 변환": mp3 is None or mp3.is_file(),
            "시드 비교 함수": max_abs_diff(wav, wav) in (0.0, None),
        }
    for name, ok in results.items():
        print(f"  {'OK' if ok else 'NG'} {name}")
    ok = all(results.values())
    print("SELFTEST 통과" if ok else "SELFTEST 실패")
    return ok


# ------------------------------------------------------------------ CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--ensure-model", action="store_true")
    ap.add_argument("--no-download", action="store_true", help="가중치가 없어도 내려받지 않는다")
    ap.add_argument("--candidates", action="store_true", help="후보 3개 생성 + 설정 JSON")
    ap.add_argument("--stt-test", action="store_true", help="경제 3컷 × 후보 3개 STT 게이트")
    ap.add_argument("--all", action="store_true", help="--candidates + --stt-test")
    ap.add_argument("--check-seed", action="store_true", help="seed 101 재현성 1회 확인")
    ap.add_argument("--upload", action="store_true", help="드라이브 voice_design_candidates 로 복사")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--work", default=None)
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    if a.ensure_model:
        st = ensure_model(download=not a.no_download)
        print(json.dumps(st, ensure_ascii=False))
        return 0 if st.get("ok") else 1
    rc = 0
    if a.candidates or a.all:
        rep = candidates(a.work, a.upload, a.check_seed, a.force)
        print(json.dumps({k: rep.get(k) for k in ("ok", "error", "config", "seed_check", "drive")}, ensure_ascii=False, indent=1))
        for n, v in rep.get("candidates", {}).items():
            m = v.get("metrics") or {}
            pc = v.get("pace") or {}
            print(f"  {'OK' if v.get('ok') else 'NG'} {n}: {m.get('seconds')}s {m.get('sample_rate')}Hz peak {m.get('peak_dbfs')}dBFS "
                  f"LUFS {m.get('lufs')} · {pc.get('syllables_per_min')}음절/분·쉼 {pc.get('pause_sec')}s")
        rc |= 0 if rep.get("ok") else 1
    if a.stt_test or a.all:
        rep = stt_test(a.work, a.upload, a.force)
        print(json.dumps({"ok": rep.get("ok"), "error": rep.get("error"), "summary": rep.get("summary"),
                          "report": str(STT_REPORT_PATH), "drive": rep.get("drive")}, ensure_ascii=False, indent=1))
        for r in rep.get("results", []):
            print(f"  {'PASS' if r['gate'].get('pass') else 'FAIL'} {r['cut']} × {r['candidate']}: "
                  f"CER {r['gate'].get('cer')} · heard={r.get('heard')}")
        rc |= 0 if rep.get("results") else 1
    if not (a.candidates or a.stt_test or a.all):
        ap.print_help()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
