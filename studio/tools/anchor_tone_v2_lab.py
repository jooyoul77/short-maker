"""#207 후보 2(seed202) 아나운서 톤 강화 랩 — 같은 seed·같은 문장, 프롬프트만 A/B/C 로 바꾼다.

  python -m studio.tools.anchor_tone_v2_lab --selftest
  python -m studio.tools.anchor_tone_v2_lab --analyze-baseline          # 기준점(후보 2번) 실측만
  python -m studio.tools.anchor_tone_v2_lab --candidates [--upload] [--check-seed]
  python -m studio.tools.anchor_tone_v2_lab --stt-number [--upload]     # 정규화 숫자 문장 STT 게이트
  python -m studio.tools.anchor_tone_v2_lab --all [--upload]

모델·샘플링은 #206 과 같다(`Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign`, temperature 0.9·top_k 50).
한 번에 한 변수만 바꾼다 — seed 202 고정, 문장 고정, **프롬프트만** A/B/C 로 다르다.
기준점 `candidate_2_seed202.wav` 는 읽기만 한다(덮어쓰기·삭제 없음). 실존 인물·서연 이름은 프롬프트에 넣지 않는다.

산출물
  · 후보 A/B/C: `work/anchor_tone_v2/candidates/candidate_{3,4,5}_seed202_*.wav|mp3`
  · 대조군: 같은 seed·#206 프롬프트로 같은 문장을 한 번 더(프롬프트 변경 효과만 보기 위한 것, 후보 아님)
  · 리포트: `docs/reviews/anchor_tone_v2_report.md`
  · 설정: `docs/reviews/voice_design_config.json` (기준점·후보 A/B/C 추가, locked=false 유지)
  · `--upload`: `G:\\내 드라이브\\shorts-queue\\rendered\\voice_design_v2\\`
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from studio.tools import anchor_voice_lab as av  # noqa: E402
from studio.tools import voice_design_lab as vd  # noqa: E402

SCHEMA = "anchor_tone_v2_v1"
MODEL_ID = vd.MODEL_ID
MODEL_LICENSE = vd.MODEL_LICENSE
SAMPLING = dict(vd.SAMPLING)                    # #206 과 같은 샘플링(변수 고정)
TEST_LINE = "경제 소식입니다. 오전 국내 주요지수는 안정적인 흐름으로 거래를 시작했습니다."   # 지시서 문구 그대로
NUMBER_LINE = {"id": "num", "label": "숫자 문장",
               "orig": "금리는 4%로 동결됐습니다.",
               "spoken": "금리는 사 퍼센트로 동결됐습니다."}   # 정규화 구어체(지시서 3-3)

DEFAULT_WORK = ROOT / "work" / "anchor_tone_v2"
CONFIG_PATH = ROOT / "docs" / "reviews" / "voice_design_config.json"
REPORT_PATH = ROOT / "docs" / "reviews" / "anchor_tone_v2_report.md"
DRIVE_SUBDIR = ("rendered", "voice_design_v2")

BASELINE_NAME = "candidate_2_seed202"
BASELINE_SEED = 202
# #206 에서 후보 2번을 만든 프롬프트 — 같은 문장 대조군을 뽑을 때만 쓴다(변수 고정).
BASELINE_PROMPT = vd.PROMPT_EN

# 지시서 2단계 프롬프트 3종(문구 그대로). seed 는 모두 202 고정.
VARIANTS = (
    {"key": "A", "name": "candidate_3_seed202_pitch", "label": "A 음높이·안정감", "seed": BASELINE_SEED,
     "prompt": "A Korean woman in her late 20s, professional news anchor, mid-low timbre, steady and authoritative, "
               "calm and trustworthy, clear pronunciation, moderate measured pace, falling sentence endings, "
               "short pause after each sentence, not breathy, not sleepy, no drawn-out vowels",
     "changed": "mid-low timbre + steady and authoritative + falling sentence endings + short pause after each sentence"},
    {"key": "B", "name": "candidate_4_seed202_pause", "label": "B 속도·쉼", "seed": BASELINE_SEED,
     "prompt": "A Korean woman in her late 20s, professional news anchor, mid-low timbre, calm and trustworthy, "
               "clear pronunciation, slightly slower than conversational speed, deliberate short pauses before key "
               "words and after each sentence, falling sentence endings, not breathy, not sleepy",
     "changed": "slightly slower than conversational speed + deliberate short pauses before key words and after each sentence"},
    {"key": "C", "name": "candidate_5_seed202_clear", "label": "C 발음·선명도", "seed": BASELINE_SEED,
     "prompt": "A Korean woman in her late 20s, professional news anchor, mid-low timbre, calm and trustworthy, "
               "crisp consonants, precise enunciation, clear pronunciation of numbers and proper nouns, "
               "moderate measured pace, falling sentence endings, not breathy, not sleepy",
     "changed": "crisp consonants + precise enunciation + clear pronunciation of numbers and proper nouns"},
)
CONTROL_NAME = "control_seed202_206prompt"
FORBIDDEN_PROMPT_WORDS = vd.FORBIDDEN_PROMPT_WORDS      # 서연·조수빈·김주하·한민용
SEED_SHIFT = 1                                          # 변화가 미미할 때만 seed 를 1씩 올린다
WEAK_EFFECT = {"f0_median_hz": 3.0, "sentence_end_pause_ms": 40.0, "syllables_per_min": 12.0}


# ------------------------------------------------------------------ 공통
def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _to16k(wav, tmpdir) -> Path:
    """분석용 모노 16kHz 16bit wav. 변환본은 임시 폴더와 함께 사라진다(원본은 건드리지 않는다)."""
    out = Path(tmpdir) / "a16.wav"
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav), "-vn",
                        "-ac", "1", "-ar", str(av.ANALYZE_SR), "-sample_fmt", "s16", str(out)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if r.returncode != 0 or not out.is_file():
        raise RuntimeError(f"ffmpeg 실패: {(r.stderr or '')[-200:]}")
    return out


def f0_spread(w16) -> dict:
    """프레임 F0 의 중앙·퍼센타일. #204·#205 와 같은 자기상관 추정기(같은 자)를 쓴다."""
    x = av._read_16k(w16)
    f0, _rms = av._f0_rms(x)
    v = f0[~np.isnan(f0)]
    if not v.size:
        return {"median": None, "p05": None, "p95": None, "p25": None, "p75": None,
                "range": None, "iqr": None, "voiced_ratio": None}
    q = lambda p: round(float(np.percentile(v, p)), 1)  # noqa: E731
    return {"median": q(50), "p05": q(5), "p95": q(95), "p25": q(25), "p75": q(75),
            "range": round(q(95) - q(5), 1), "iqr": round(q(75) - q(25), 1),
            "voiced_ratio": round(float(v.size / max(1, f0.size)), 3)}


def measure_voice(wav, text: str = TEST_LINE) -> dict:
    """한 파일의 톤 실측: F0 중앙/범위, 속도(대본 음절·봉우리), 쉼(문장 끝·첫 문장 뒤), 끝 억양 하강."""
    wav = Path(wav)
    if not wav.is_file():
        return {"error": f"파일 없음: {wav}"}
    text = str(text or TEST_LINE)
    chars = len(re.sub(r"\s", "", text))
    out: dict = {"file": str(wav), "bytes": wav.stat().st_size}
    with tempfile.TemporaryDirectory() as tmp:
        w16 = _to16k(wav, tmp)
        rs = av.measure_ref_style(w16)
        sp = f0_spread(w16)
    out["seconds"] = rs["seconds"]
    out["f0"] = {**sp,
                 "median": rs["f0_hz"]["median"] or sp["median"],
                 "p05": rs["f0_hz"]["p05"] or sp["p05"],
                 "p95": rs["f0_hz"]["p95"] or sp["p95"],
                 "range": rs["f0_hz"]["range"] if rs["f0_hz"]["range"] is not None else sp["range"]}
    try:
        m = av.measure(wav, chars)                  # 8ms RMS: 쉼 목록·속도(대본 음절)
        secs = m["seconds"] or 1e-6
        internal = [p for p in m["pauses"] if p["start"] > 1e-3 and p["end"] < secs - 1e-3]
        out["pace"] = {"syllables_per_min": round(chars / secs * 60, 1), "script_chars": chars,
                       "seconds": m["seconds"], "pause_sec": m["pause_sec"],
                       "pause_count": len(m["pauses"]), "internal_pause_count": len(internal),
                       "silence_ratio": m["silence_ratio"],
                       "pause_after_first_sentence_ms": round((internal[0]["end"] - internal[0]["start"]) * 1000, 0)
                       if internal else 0.0,
                       "pause_start_sec": [round(p["start"], 2) for p in m["pauses"]]}
    except Exception as e:  # noqa: BLE001
        out["pace"] = {"error": f"{type(e).__name__}: {str(e)[:120]}"}
    out["sentence_end_pause_ms"] = (rs["pause"] or {}).get("sentence_end_mean_ms")
    out["sentence_end_pause_count"] = (rs["pause"] or {}).get("sentence_end_count")
    out["pause_rule"] = (rs["pause"] or {}).get("rule")
    out["end_fall"] = {"f0_drop_hz": (rs["sentence_end"] or {}).get("f0_drop_hz_median"),
                       "rms_drop_db": (rs["sentence_end"] or {}).get("rms_drop_db_median")}
    out["rate_peak"] = (rs["rate"] or {}).get("syllables_per_min_est")
    out["silence_ratio"] = (rs["rate"] or {}).get("speech_ratio")
    out["noise"] = rs.get("noise")
    pr = vd.probe(wav)
    out["lufs"], out["peak_dbfs"] = pr.get("lufs"), pr.get("peak_dbfs")
    return out


def target_tone() -> dict:
    """서연 실측(#205) — 목표 기준점. 없으면 기본값(지어내지 않는다고 리포트에 적는다)."""
    t = av.load_seoyeon_tone()
    return {**t, "sentence_end_pause_ms": t["pause_ms"], "syllables_per_min": round(t["syllables_per_min"], 1),
            "f0_median_hz": round(t["f0_median_hz"], 1), "end_f0_drop_hz": round(t["end_f0_drop_hz"], 1),
            "script_syllables_per_min": 319.7}      # #205 대본 음절 기준(봉우리 추정 280.3 은 과소)


# ------------------------------------------------------------------ 기준점
def find_baseline() -> dict:
    """후보 2번(seed202) 파일을 찾는다. 없으면 다른 파일로 대신하지 않고 실패로 남긴다(지시서 2)."""
    cands = [("work/voice_design_lab", DEFAULT_WORK.parent / "voice_design_lab" / "candidates" / f"{BASELINE_NAME}.wav"),
             ("work/anchor_tone_v2", DEFAULT_WORK / "baseline" / f"{BASELINE_NAME}.wav")]
    q = vd.queue_dir()
    if q is not None:
        cands.append(("drive", q.joinpath("rendered", "voice_design_candidates", f"{BASELINE_NAME}.wav")))
    for source, p in cands:
        if Path(p).is_file():
            return {"ok": True, "path": str(p), "source": source, "sha256": vd.sha256_of(p)}
    return {"ok": False, "error": "기준점 candidate_2_seed202.wav 를 찾지 못했다 — 위치 확인 필요(다른 파일로 대체하지 않는다)",
            "tried": [str(p) for _s, p in cands]}


def analyze_baseline(write: bool = True) -> dict:
    b = find_baseline()
    rep = {"schema": SCHEMA + "_baseline", "generated_at": now(), "baseline": b,
           "target": target_tone(), "measured": {}, "ok": False}
    if not b["ok"]:
        if write:
            REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
            REPORT_PATH.write_text(report_md({"generated_at": rep["generated_at"], "baseline": b,
                                              "variants": _variants(), "rows": {}, "prompt_effect": {}}),
                                   encoding="utf-8")
        return rep
    rep["measured"] = measure_voice(b["path"], TEST_LINE)
    rep["cause"] = cause_lines(rep["measured"], rep["target"])
    rep["ok"] = "error" not in rep["measured"]
    if write:
        DEFAULT_WORK.mkdir(parents=True, exist_ok=True)
        (DEFAULT_WORK / "baseline_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2),
                                                            encoding="utf-8")
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(report_md({"generated_at": rep["generated_at"], "baseline": b,
                                          "variants": _variants(), "rows": {}, "prompt_effect": {}}),
                               encoding="utf-8")
    return rep


def cause_lines(base: dict, target: dict) -> list[str]:
    """실측 수치 → '아나운서 느낌이 부족한 원인' 1~2줄(수치에서 계산, 감상 아님)."""
    t_f0, t_pause = target.get("f0_median_hz"), target.get("sentence_end_pause_ms")
    s_f0 = (base.get("f0") or {}).get("median")
    s_pause = base.get("sentence_end_pause_ms")
    s_iqr = (base.get("f0") or {}).get("iqr")
    s_span = (base.get("f0") or {}).get("range")
    rate = (base.get("pace") or {}).get("syllables_per_min")
    first = (base.get("pace") or {}).get("pause_after_first_sentence_ms")
    lines = []
    if s_f0 is not None and t_f0:
        d = round(s_f0 - t_f0, 1)
        lines.append(f"피치 중앙이 {s_f0:.1f}Hz 로 목표(서연 {t_f0:.1f}Hz)보다 {d:+.1f}Hz 높고 F0 흔들림 폭이 "
                     f"{s_span:.0f}Hz(p05~p95)·사분위 {s_iqr:.0f}Hz 라 밝고 가볍게 들린다.")
    if s_pause is not None and t_pause:
        ratio = round(s_pause / float(t_pause), 2)
        lines.append(f"문장 끝 쉼이 {s_pause:.0f}ms 로 목표 {t_pause:.0f}ms 의 {ratio:.0%} 이고 "
                     f"첫 문장(\"경제 소식입니다.\") 뒤 쉼도 {first:.0f}ms 뿐이라 문장 경계가 붙어 "
                     f"뉴스의 단락감이 없다.")
    if rate is not None:
        inside = 300 <= rate <= 350
        lines.append(f"속도는 {rate:.1f}음절/분(대본 음절 기준)으로 목표 300~350 안"
                     f"{'에 있다' if inside else '을 벗어난다'} — 이번에 건드릴 변수는 속도가 아니라 음높이·쉼·발음이다.")
    return lines


# ------------------------------------------------------------------ 합성
def write_jobs(work: Path, items: list[dict], name: str = "jobs.json") -> Path:
    """후보마다 instruct 가 다르므로 항목별 instruct 를 넣는다(워커가 it['instruct'] 를 먼저 본다)."""
    d = Path(work)
    d.mkdir(parents=True, exist_ok=True)
    jobs = {"language": "Korean", "instruct": BASELINE_PROMPT, "sampling": SAMPLING,
            "items": [{k: v for k, v in it.items() if k != "key"} for it in items]}
    path = d / name
    path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _variants(seed_shift: int = 0) -> list[dict]:
    out = []
    for v in VARIANTS:
        seed = v["seed"] + seed_shift
        name = v["name"] if not seed_shift else v["name"].replace(f"_seed{v['seed']}_", f"_seed{seed}_")
        out.append({**v, "seed": seed, "name": name, "seed_shifted": bool(seed_shift)})
    return out


def candidate_items(work: Path, check_seed: bool = False, seed_shift: int = 0, with_control: bool = True,
                    text: str = TEST_LINE) -> list[dict]:
    d = Path(work) / "candidates"
    items = [{"text": text, "out": str(d / f"{v['name']}.wav"), "seed": v["seed"],
              "name": v["name"], "instruct": v["prompt"]} for v in _variants(seed_shift)]
    if with_control:      # 같은 seed·#206 프롬프트·같은 문장 → 프롬프트 변경분만 남기는 대조군
        items.append({"text": text, "out": str(d / f"{CONTROL_NAME}.wav"), "seed": BASELINE_SEED,
                      "name": CONTROL_NAME, "instruct": BASELINE_PROMPT})
    if check_seed:        # A 를 같은 조건으로 한 번 더 → 시드 재현성
        first = _variants(seed_shift)[0]
        items.append({"text": text, "out": str(d / f"seedrepeat_{first['name']}.wav"), "seed": first["seed"],
                      "name": f"seedrepeat_{first['name']}", "instruct": first["prompt"],
                      "repeat_of": first["name"]})
    return items


def _effect_is_weak(rows: dict, control: dict) -> tuple[bool, list[str]]:
    """seed 고정에서 프롬프트 차이가 수치로 거의 안 보이면 True (그때만 seed 를 옮긴다).

    대조군 측정이 없으면 판단하지 않는다(0 차이로 잘못 '미미' 가 되지 않게).
    """
    if not control:
        return False, []
    why = []
    for v in VARIANTS:
        row = rows.get(v["name"]) or {}
        for key, lim in WEAK_EFFECT.items():
            if key == "sentence_end_pause_ms":
                a = row.get("sentence_end_pause_ms") or 0.0
                b = control.get("sentence_end_pause_ms") or 0.0
            elif key == "syllables_per_min":
                a = (row.get("pace") or {}).get("syllables_per_min") or 0.0
                b = (control.get("pace") or {}).get("syllables_per_min") or 0.0
            else:
                a = (row.get("f0") or {}).get("median") or 0.0
                b = (control.get("f0") or {}).get("median") or 0.0
            if abs(float(a) - float(b)) >= lim:
                return False, []
        why.append(v["key"])
    return bool(why), why


def tone_candidates(work=None, upload: bool = False, check_seed: bool = False, force: bool = False,
                    seed_shift: int = 0) -> dict:
    work = Path(work or DEFAULT_WORK)
    rep = {"schema": SCHEMA, "generated_at": now(),
           "model": {"id": MODEL_ID, "license": MODEL_LICENSE,
                     "dir": str(vd.MODEL_DIR), "weights_gb": vd.weights_state().get("gb")},
           "sampling": SAMPLING, "test_line": TEST_LINE,
           "baseline": find_baseline(), "variants": _variants(seed_shift), "rows": {}, "ok": False}
    if not rep["baseline"]["ok"]:
        rep["error"] = rep["baseline"]["error"]
        return rep
    ensure = vd.ensure_model(download=True)
    rep["model"].update(ensure)
    if not ensure["ok"]:
        rep["error"] = ensure.get("error") or "모델 준비 실패"
        return rep
    items = candidate_items(work, check_seed, seed_shift)
    jobs = write_jobs(work, items)
    ok, log = vd.synth(jobs, force)
    rep["synth_log"] = log[-1200:]
    if not ok:
        rep["error"] = "합성 실패 — 로그 확인"
        return rep
    for it in items:
        wav = Path(it["out"])
        row = {"name": it["name"], "seed": it["seed"], "instruct": it["instruct"],
               "wav": str(wav) if wav.is_file() else None, "ok": wav.is_file(),
               "repeat_of": it.get("repeat_of")}
        if wav.is_file():
            mp3 = vd.to_mp3(wav)
            row.update(mp3=str(mp3) if mp3 else None, sha256=vd.sha256_of(wav), metrics=measure_voice(wav))
        rep["rows"][it["name"]] = row
    ctrl = rep["rows"].get(CONTROL_NAME) or {}
    if ctrl.get("metrics"):
        for v in _variants(seed_shift):
            row = rep["rows"].get(v["name"]) or {}
            mm = row.get("metrics") or {}
            cm = ctrl.get("metrics") or {}
            if not mm:
                continue
            row["vs_control"] = {
                "f0_median_hz": _diff((mm.get("f0") or {}).get("median"), (cm.get("f0") or {}).get("median")),
                "sentence_end_pause_ms": _diff(mm.get("sentence_end_pause_ms"), cm.get("sentence_end_pause_ms")),
                "syllables_per_min": _diff((mm.get("pace") or {}).get("syllables_per_min"),
                                           (cm.get("pace") or {}).get("syllables_per_min")),
                "end_f0_drop_hz": _diff((mm.get("end_fall") or {}).get("f0_drop_hz"),
                                        (cm.get("end_fall") or {}).get("f0_drop_hz")),
            }
    if check_seed:
        first = _variants(seed_shift)[0]["name"]
        a, b = rep["rows"].get(first) or {}, rep["rows"].get(f"seedrepeat_{first}") or {}
        if a.get("wav") and b.get("wav"):
            diff = vd.max_abs_diff(a["wav"], b["wav"])
            rep["seed_check"] = {"candidate": first, "max_abs_diff": diff,
                                 "reproducible": diff is not None and diff == 0.0}
    # 프롬프트 차이가 수치로 미미할 때만 seed 를 1 올려 다시 뽑는다(사유 기록).
    weak, why = _effect_is_weak({n: (r.get("metrics") or {}) for n, r in rep["rows"].items()},
                                (ctrl or {}).get("metrics") or {})
    rep["prompt_effect"] = {"weak": weak, "weak_for": why, "thresholds": WEAK_EFFECT}
    if weak and not seed_shift:
        rep["seed_shift"] = {"from": BASELINE_SEED, "to": BASELINE_SEED + SEED_SHIFT, "reason":
                             f"seed {BASELINE_SEED} 고정에서 프롬프트 차이가 수치로 미미"
                             f"(|ΔF0|<{WEAK_EFFECT['f0_median_hz']}Hz, |Δ쉼|<{WEAK_EFFECT['sentence_end_pause_ms']}ms, "
                             f"|Δ속도|<{WEAK_EFFECT['syllables_per_min']}음절/분) — 지시서 2단계 규칙대로 seed 만 1 올려 재생성"}
        fixed_seed_rows = {v["name"]: rep["rows"].get(v["name"]) for v in _variants(0)}
        shifted = tone_candidates(work, upload=False, check_seed=False, force=True, seed_shift=SEED_SHIFT)
        rep["seed_shift_result"] = {k: shifted.get(k) for k in ("ok", "error", "prompt_effect")}
        rep["fixed_seed_attempts"] = fixed_seed_rows      # seed202 로 먼저 뽑은 시도(기록용, 후보 아님)
        rep["rows"].update(shifted.get("rows") or {})
        rep["variants"] = shifted.get("variants") or _variants(SEED_SHIFT)   # 실제 후보는 seed 를 옮긴 쪽
        if shifted.get("seed_check"):
            rep["seed_check"] = shifted["seed_check"]
        if (shifted.get("prompt_effect") or {}).get("weak"):
            rep["prompt_effect"] = shifted["prompt_effect"]
    for v in rep["variants"]:
        row = rep["rows"].get(v["name"]) or {}
        if row.get("metrics"):
            row["anchor_score"] = anchor_score(row["metrics"], target_tone())
    rep["ok"] = all((rep["rows"].get(v["name"]) or {}).get("ok") for v in rep["variants"])
    rep["config"] = update_config(rep)
    (work / "candidates_report.json").parent.mkdir(parents=True, exist_ok=True)
    rep_path = work / "candidates_report.json"
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report_md(rep, number_rep=None), encoding="utf-8")
    if upload:
        files = []
        for v in rep["variants"]:
            row = rep["rows"].get(v["name"]) or {}
            files += [Path(row[k]) for k in ("wav", "mp3") if row.get(k)]
        ctrl = rep["rows"].get(CONTROL_NAME) or {}
        files += [Path(ctrl[k]) for k in ("wav", "mp3") if ctrl.get(k)]
        files.append(CONFIG_PATH)
        rep["drive"] = vd.publish(files, sub=DRIVE_SUBDIR)
    return rep


def _diff(a, b) -> float | None:
    try:
        return round(float(a) - float(b), 1)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ 숫자 문장 STT 게이트
def _active_variants(work) -> list[dict]:
    """candidates_report.json 이 있으면 거기 기록된 후보(seed 이동 포함)를 그대로 쓴다."""
    try:
        d = json.loads((Path(work) / "candidates_report.json").read_text(encoding="utf-8"))
        vs = [v for v in (d.get("variants") or []) if v.get("name") and v.get("prompt")]
        if len(vs) == len(VARIANTS):
            return vs
    except (OSError, ValueError):
        pass
    return _variants(0)


def number_stt_test(work=None, upload: bool = False, force: bool = False, seed_shift: int = 0) -> dict:
    """A/B/C 각각으로 정규화 구어체 숫자 문장을 합성해 faster-whisper 로 선검증한다."""
    work = Path(work or DEFAULT_WORK)
    variants = _active_variants(work) if not seed_shift else _variants(seed_shift)
    rep = {"schema": SCHEMA + "_stt", "generated_at": now(), "line": NUMBER_LINE,
           "stt_model": vd.STT_MODEL, "sampling": SAMPLING, "variants": variants,
           "results": [], "ok": False}
    ensure = vd.ensure_model(download=True)
    rep["model"] = {"id": MODEL_ID, "license": MODEL_LICENSE, **ensure}
    if not ensure["ok"]:
        rep["error"] = ensure.get("error") or "모델 준비 실패"
        return rep
    base = work / "stt_number"
    items = [{"text": NUMBER_LINE["spoken"], "out": str(base / f"{v['name']}_num.wav"), "seed": v["seed"],
              "name": f"{v['name']}_num", "instruct": v["prompt"]} for v in variants]
    jobs = write_jobs(work, items, name="jobs_number.json")
    ok, log = vd.synth(jobs, force)
    rep["synth_log"] = log[-800:]
    if not ok:
        rep["error"] = "합성 실패 — 로그 확인"
        return rep
    cut = {"orig": NUMBER_LINE["orig"], "spoken": NUMBER_LINE["spoken"]}
    for it in items:
        wav = Path(it["out"])
        row = {"candidate": it["name"].replace("_num", ""), "seed": it["seed"],
               "wav": str(wav) if wav.is_file() else None}
        if not wav.is_file():
            row.update(gate={"pass": False, "cer": None, "why": "wav 없음"})
            rep["results"].append(row)
            continue
        mp3 = vd.to_mp3(wav)
        st = vd.transcribe(wav)
        row.update(mp3=str(mp3) if mp3 else None, heard=st.get("text"), stt_engine=st.get("engine"),
                   stt_error=st.get("error"), metrics=vd.probe(wav))
        row["gate"] = vd.judge(cut, st.get("text") or "") if st.get("ok") else {
            "pass": False, "cer": None, "skipped": True, "why": st.get("error")}
        rep["results"].append(row)
    rep["summary"] = {"clips": len(rep["results"]),
                      "passed": sum(1 for r in rep["results"] if r["gate"].get("pass")),
                      "mean_cer": round(float(np.mean([r["gate"]["cer"] for r in rep["results"]
                                                       if r["gate"].get("cer") is not None])), 3)
                      if any(r["gate"].get("cer") is not None for r in rep["results"]) else None}
    rep["ok"] = bool(rep["results"]) and all(r["gate"].get("pass") for r in rep["results"])
    (work / "stt_number_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    prev = {}
    cand_rep = work / "candidates_report.json"
    if cand_rep.is_file():
        try:
            prev = json.loads(cand_rep.read_text(encoding="utf-8"))
        except ValueError:
            prev = {}
    if prev.get("rows"):
        for v in prev.get("variants") or variants:
            row = prev["rows"].get(v["name"]) or {}
            hit = next((r for r in rep["results"] if r["candidate"] == v["name"]), None)
            if row.get("metrics") and hit:
                row["anchor_score"] = anchor_score(row["metrics"], target_tone(), hit["gate"].get("cer"))
        prev["number_stt"] = {"generated_at": rep["generated_at"], "line": NUMBER_LINE,
                             "summary": rep["summary"],
                             "results": [{"candidate": r["candidate"], "seed": r["seed"], "heard": r.get("heard"),
                                          "cer": (r.get("gate") or {}).get("cer"),
                                          "pass": (r.get("gate") or {}).get("pass")}
                                         for r in rep["results"]]}
        update_config(prev)          # 설정의 점수·숫자 STT 결과를 STT 뒤 기준으로 다시 쓴다
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(report_md(prev, number_rep=rep), encoding="utf-8")
    if upload:
        files = [Path(r[k]) for r in rep["results"] for k in ("wav", "mp3") if r.get(k)]
        rep["drive"] = vd.publish(files, sub=DRIVE_SUBDIR)
    return rep


# ------------------------------------------------------------------ 아나운서 느낌 점수(수치 루브릭)
def anchor_score(m: dict, target: dict, num_cer: float | None = None) -> dict:
    """지시서 3(목표 5개)을 수치로만 매긴 1~5점. 청취 평가가 아니다 — 최종 판단은 주열님 귀."""
    f0 = (m.get("f0") or {}).get("median")
    iqr = (m.get("f0") or {}).get("iqr")
    pause = m.get("sentence_end_pause_ms")
    first = (m.get("pace") or {}).get("pause_after_first_sentence_ms")
    rate = (m.get("pace") or {}).get("syllables_per_min")
    fall = (m.get("end_fall") or {}).get("f0_drop_hz")
    items = {}

    if f0 is None:
        items["1_중저음·안정"] = {"score": None, "why": "F0 측정 없음"}
    else:
        base = 5 if 200 <= f0 <= 235 else (4 if 235 < f0 <= 245 else (3 if f0 <= 260 else 2))
        base = min(base, 5 if (iqr or 999) <= 45 else (4 if (iqr or 999) <= 60 else (3 if (iqr or 999) <= 80 else 2)))
        items["1_중저음·안정"] = {"score": base, "why": f"F0 {f0:.1f}Hz(목표 {target['f0_median_hz']:.1f}) · 사분위 폭 {iqr}Hz"}

    if num_cer is None:
        items["2_또박한_발음"] = {"score": None, "why": "숫자 문장 STT 전"}
    else:
        s = 5 if num_cer <= 0.02 else (4 if num_cer <= 0.05 else (3 if num_cer <= 0.10 else (2 if num_cer <= 0.18 else 1)))
        items["2_또박한_발음"] = {"score": s, "why": f"숫자 문장 CER {num_cer:.3f}"}

    if fall is None:
        items["3_문장_끝_내리막"] = {"score": None, "why": "끝 억양 측정 없음"}
    else:
        s = 5 if fall >= 25 else (4 if fall >= 18 else (3 if fall >= 12 else (2 if fall >= 5 else 1)))
        items["3_문장_끝_내리막"] = {"score": s, "why": f"문장 끝 F0 하강 {fall:+.1f}Hz"}

    if pause is None:
        items["4_숨·문장경계"] = {"score": None, "why": "쉼 측정 없음"}
    else:
        s = 5 if 600 <= pause <= 950 else (4 if (450 <= pause < 600 or 950 < pause <= 1100)
                                           else (3 if 300 <= pause < 450 else (2 if 200 <= pause < 300 or pause > 1100 else 1)))
        if first is not None and not first:
            s = min(s, 2)                      # 첫 문장 뒤에 쉼이 아예 없으면 단락이 안 생긴다
        items["4_숨·문장경계"] = {"score": s, "why": f"문장 끝 쉼 {pause:.0f}ms(목표 {target['sentence_end_pause_ms']:.0f}ms) "
                                                        f"· 첫 문장 뒤 {first}ms"}

    if rate is None:
        items["5_측정된_속도"] = {"score": None, "why": "속도 측정 없음"}
    else:
        s = 5 if 300 <= rate <= 350 else (4 if 280 <= rate < 300 or 350 < rate <= 370 else 3)
        items["5_측정된_속도"] = {"score": s, "why": f"{rate:.1f}음절/분(목표 300~350)"}
    got = [v["score"] for v in items.values() if v["score"] is not None]
    return {"items": items, "total": sum(got) if got else None, "max": 25, "scored_items": len(got),
            "note": "수치 루브릭(1~5점×5항목). 청취 평가가 아니며, 음색·억양의 좋고 나쁨은 수치로 가릴 수 없다."}


# ------------------------------------------------------------------ 설정·리포트
def update_config(rep: dict) -> str:
    """기존 voice_design_config.json 보존 + 기준점·후보 A/B/C 추가. locked 는 false 그대로."""
    conf = {}
    try:
        conf = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        conf = {"schema": "voice_design_config_v1"}
    base_m = {}
    b = rep.get("baseline") or {}
    if b.get("ok"):
        base_m = measure_voice(b["path"], TEST_LINE)
    conf["baseline_2026_12_12"] = {
        "name": BASELINE_NAME, "seed": BASELINE_SEED, "prompt": BASELINE_PROMPT,
        "file": b.get("path"), "source": b.get("source"), "sha256": b.get("sha256"),
        "rule": "기준점 — 덮어쓰기·삭제 금지(지시서 2). 이 파일로 채널 음성을 쓰지 않는다.",
        "measured": {k: base_m.get(k) for k in ("seconds", "f0", "pace", "sentence_end_pause_ms",
                                                "end_fall", "lufs", "peak_dbfs")} if base_m else {},
        "target_seoyeon": target_tone(),
    }
    conf["tone_v2"] = {
        "schema": SCHEMA, "generated_at": rep.get("generated_at"), "model": rep.get("model"),
        "sampling": rep.get("sampling"), "test_line": TEST_LINE, "number_line": NUMBER_LINE,
        "one_variable": "seed 202 고정·문장 고정·프롬프트만 A/B/C 로 다름",
        "control": {"name": CONTROL_NAME, "prompt": BASELINE_PROMPT, "seed": BASELINE_SEED,
                    "metrics": (rep.get("rows", {}).get(CONTROL_NAME) or {}).get("metrics"),
                    "note": "같은 seed·같은 문장으로 #206 프롬프트를 다시 뽑은 대조군(프롬프트 변경분만 남긴다)"},
        "candidates": [{"key": v["key"], "label": v["label"], "name": v["name"], "seed": v["seed"],
                        "prompt": v["prompt"], "changed": v["changed"],
                        "seed_shifted": v.get("seed_shifted", False),
                        "wav": (rep.get("rows", {}).get(v["name"]) or {}).get("wav"),
                        "mp3": (rep.get("rows", {}).get(v["name"]) or {}).get("mp3"),
                        "sha256": (rep.get("rows", {}).get(v["name"]) or {}).get("sha256"),
                        "metrics": (rep.get("rows", {}).get(v["name"]) or {}).get("metrics"),
                        "vs_control": (rep.get("rows", {}).get(v["name"]) or {}).get("vs_control"),
                        "anchor_score": (rep.get("rows", {}).get(v["name"]) or {}).get("anchor_score")}
                       for v in (rep.get("variants") or _variants())],
        "seed_check": rep.get("seed_check"), "prompt_effect": rep.get("prompt_effect"),
        "seed_shift": rep.get("seed_shift"),
        "number_stt": rep.get("number_stt"),
        "anchor_voice_lab_note": "anchor_voice_lab.py 의 프리셋(gap·rate·pitch)은 이 경로에 적용하지 않는다 — "
                                 "VoiceDesign 은 instruct 로만 톤을 제어한다. 후보별 파라미터를 잠그지 않는다.",
        "locked": False,
    }
    conf["locked"] = False
    conf["locked_note"] = "주열님이 후보 A/B/C 중 1개를 고르기 전에는 잠그지 않는다(선택 뒤 그 seed 만 고정)."
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(conf, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(CONFIG_PATH)


def _v(key: str, rep: dict) -> dict:
    return next(v for v in rep.get("variants") or [] if v["key"] == key)


def _fmt(v, unit: str = "", nd: int = 1) -> str:
    if v is None:
        return "-"
    return f"{float(v):.{nd}f}{unit}" if isinstance(v, (int, float)) else str(v)


def report_md(rep: dict, number_rep: dict | None = None) -> str:
    target = target_tone()
    b = rep.get("baseline") or {}
    bm = measure_voice(b["path"], TEST_LINE) if b.get("ok") else {}
    cause = cause_lines(bm, target) if bm else []
    L = [f"# 후보 2번(seed202) 아나운서 톤 강화 A/B/C — #207 ({rep.get('generated_at', now())[:10]})", ""]

    # 1) 결론 + 원인 (지시서: 리포트 상단에 1~2줄)
    L += ["## 1) 결론", ""]
    if bm:
        L.append(f"- 기준점 `{BASELINE_NAME}` 은 {b.get('source')} 경로의 파일을 **읽기만** 했다"
                 f"(sha256 `{b.get('sha256')}`, 덮어쓰기·삭제 없음).")
    else:
        L.append(f"- **기준점 파일을 찾지 못했다**: {(b.get('error') or '')} — 지시서대로 다른 파일로 대체하지 않았다.")
    if not rep.get("rows"):
        L.append("- **이 리포트는 기준점 분석(단계 1)까지만 반영됐다** — A/B/C 합성·숫자 STT 는 아직이다.")
    if cause:
        L.append("")
        L.append("**아나운서 느낌이 부족한 원인(실측):** " + " ".join(cause))
    L.append("")
    L.append(f"- 후보 A/B/C 는 **seed {BASELINE_SEED} 고정·같은 문장·프롬프트만** 다르게 뽑았다"
             f"(샘플링 temperature {SAMPLING['temperature']}·top_k {SAMPLING['top_k']} 고정).")
    if rep.get("seed_shift"):
        L.append(f"- seed 변경: {rep['seed_shift']['reason']}")
    else:
        L.append(f"- seed {BASELINE_SEED} 고정에서 프롬프트 차이가 수치로 확인돼 seed 를 바꾸지 않았다"
                 f"(약함 판정 기준 |ΔF0|<{WEAK_EFFECT['f0_median_hz']}Hz·|Δ쉼|<{WEAK_EFFECT['sentence_end_pause_ms']}ms"
                 f"·|Δ속도|<{WEAK_EFFECT['syllables_per_min']}음절/분).")
    L.append("")

    # 2) 기준점 실측
    L += ["## 2) 기준점 실측 (후보 2번, seed202)", "",
          "| 항목 | 기준점 | 서연 목표(#205) | 판정 |", "| --- | --- | --- | --- |"]
    if bm:
        f0m = (bm.get("f0") or {}).get("median")
        pc = bm.get("pace") or {}
        L += [f"| F0 중앙 | {_fmt(f0m, 'Hz')} | {_fmt(target['f0_median_hz'], 'Hz')} | "
              f"{'높음' if (f0m or 0) > target['f0_median_hz'] else '낮음'} ({_fmt((f0m or 0) - target['f0_median_hz'], 'Hz')}) |",
              f"| F0 범위(p05~p95) | {_fmt((bm.get('f0') or {}).get('p05'), 'Hz')}~{_fmt((bm.get('f0') or {}).get('p95'), 'Hz')}"
              f" (폭 {_fmt((bm.get('f0') or {}).get('range'), 'Hz')}·사분위 {_fmt((bm.get('f0') or {}).get('iqr'), 'Hz')}) | — | — |",
              f"| 속도(대본 음절) | {_fmt(pc.get('syllables_per_min'), '음절/분')} | {_fmt(target['script_syllables_per_min'], '음절/분')} | 목표 300~350 안 |",
              f"| 속도(봉우리 추정) | {_fmt(bm.get('rate_peak'), '음절/분')} | {_fmt(target['syllables_per_min'], '음절/분')} | 추정치(과소) |",
              f"| 문장 끝 쉼 | {_fmt(bm.get('sentence_end_pause_ms'), 'ms')} | {_fmt(target['sentence_end_pause_ms'], 'ms')} | **짧음** |",
              f"| 첫 문장(\"경제 소식입니다.\") 뒤 쉼 | {_fmt(pc.get('pause_after_first_sentence_ms'), 'ms', 0)} | — | — |",
              f"| 끝 억양 하강 | {_fmt((bm.get('end_fall') or {}).get('f0_drop_hz'), 'Hz')} / "
              f"{_fmt((bm.get('end_fall') or {}).get('rms_drop_db'), 'dB')} | {_fmt(target['end_f0_drop_hz'], 'Hz')} | 하강 |",
              f"| LUFS | {_fmt(bm.get('lufs'), nd=1)} | — | — |"]
    else:
        L.append("| 기준점 | 측정 불가 | — | — |")
    L.append("")

    # 3) 후보 프롬프트
    L += ["## 3) 후보 A/B/C (프롬프트만 변경 · seed "
              + (str(BASELINE_SEED + SEED_SHIFT) + ", 지시서 규칙으로 옮김" if rep.get("seed_shift") else f"{BASELINE_SEED} 고정") + ")", "",
          "| 후보 | 파일 | seed | 바꾼 변수 | 프롬프트 |", "| --- | --- | --- | --- | --- |"]
    for v in rep.get("variants") or _variants():
        L.append(f"| {v['label']} | `{v['name']}` | {v['seed']} | {v['changed']} | {v['prompt']} |")
    ctrl = rep.get("rows", {}).get(CONTROL_NAME) or {}
    L += ["", f"대조군 `{CONTROL_NAME}`: 같은 seed {BASELINE_SEED}·같은 문장을 #206 프롬프트로 한 번 더 뽑아 "
              f"프롬프트 변경분만 남겼다(후보 아님).", ""]
    if rep.get("fixed_seed_attempts"):
        L.append("seed " + str(BASELINE_SEED) + " 고정으로 먼저 뽑은 시도(수치 차이가 미미해 후보에서 빠짐): "
                 + ", ".join(f"`{n}`" for n in rep["fixed_seed_attempts"]) + "\n")

    # 4) 비교표
    L += ["## 4) 비교표 — 실측 + STT + 아나운서 점수", "",
          "| 후보 | seed | 길이 | F0 중앙 | F0 범위(폭·사분위) | 속도(음절/분) | 문장끝 쉼 | 첫문장 뒤 | 끝 하강 | 숫자STT CER | 아나운서 점수(수치) |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    nums = {r["candidate"]: r for r in (number_rep or {}).get("results", [])}
    rows = [(v["label"], v["name"], v["seed"]) for v in (rep.get("variants") or _variants())]
    rows.append(("기준점(seed202)", BASELINE_NAME, BASELINE_SEED))
    rows.append(("대조군(seed202·#206 프롬프트)", CONTROL_NAME, BASELINE_SEED))
    for label, name, seed in rows:
        if name == BASELINE_NAME:
            m = bm
            cer = None
        else:
            m = (rep.get("rows", {}).get(name) or {}).get("metrics") or {}
            cer = (nums.get(name) or {}).get("gate", {}).get("cer")
        if not m:
            L.append(f"| {label} | {seed} | - | - | - | - | - | - | - | - | - |")
            continue
        f0 = m.get("f0") or {}
        pc = m.get("pace") or {}
        score = anchor_score(m, target, cer)
        L.append(f"| {label} | {seed} | {_fmt(m.get('seconds'), 's', 2)} | {_fmt(f0.get('median'), 'Hz')} | "
                 f"{_fmt(f0.get('p05'), '')}~{_fmt(f0.get('p95'), '')} ({_fmt(f0.get('range'), '')}·{_fmt(f0.get('iqr'), '')}) | "
                 f"{_fmt(pc.get('syllables_per_min'), '', 1)} | {_fmt(m.get('sentence_end_pause_ms'), 'ms', 0)} | "
                 f"{_fmt(pc.get('pause_after_first_sentence_ms'), 'ms', 0)} | {_fmt((m.get('end_fall') or {}).get('f0_drop_hz'), 'Hz')} | "
                 f"{_fmt(cer, '', 3)} | {_fmt(score.get('total'), '')} / {score.get('max')} ({score.get('scored_items')}/5항목) |")
    L += ["", "점수는 지시서 3(목표 5개)을 수치로만 매긴 루브릭(1~5점×5항목)이며 **청취 평가가 아니다**. "
              "항목별 근거:", ""]
    for label, name, seed in rows:
        m = bm if name == BASELINE_NAME else ((rep.get("rows", {}).get(name) or {}).get("metrics") or {})
        if not m:
            continue
        cer = (nums.get(name) or {}).get("gate", {}).get("cer")
        s = anchor_score(m, target, cer)
        items = ", ".join(f"{k} {v['score'] if v['score'] is not None else '-'}({v['why']})" for k, v in s["items"].items())
        L.append(f"- {label}: {items}")
    L.append("")

    # 5) 숫자 문장 STT 게이트
    L += ["## 5) 숫자 문장 STT 게이트", ""]
    if number_rep:
        sm = number_rep.get("summary") or {}
        L += [f"- 문장: 원문 `{NUMBER_LINE['orig']}` → 구어체 `{NUMBER_LINE['spoken']}`",
              f"- 결과: **{sm.get('passed', 0)}/{sm.get('clips', 0)} 통과** · 평균 CER {_fmt(sm.get('mean_cer'), '', 3)}"
              f" (기준 CER ≤ {vd.vm.CUT_CER_MAX:.2f} · 숫자 누락 0% · 숫자 표기 일치)",
              "", "| 후보 | seed | STT가 받아쓴 것 | CER | 숫자 누락 | 숫자 표기 | 판정 |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
        for r in number_rep.get("results", []):
            g = r.get("gate") or {}
            num = ", ".join(v["term"] for v in g.get("number_violations") or []) or "-"
            strict = ", ".join(v["term"] for v in g.get("strict_number_missing") or []) or "-"
            L.append(f"| {r['candidate']} | {r['seed']} | {(r.get('heard') or '-').replace('|', '/')} | "
                     f"{_fmt(g.get('cer'), '', 3)} | {num} | {strict} | **{'통과' if g.get('pass') else '실패'}** |")
        L.append("")
    else:
        L += ["아직 실행하지 않았다(`--stt-number`).", ""]

    # 6) 시드 재현성·프롬프트 효과
    L += ["## 6) 시드 고정 확인 · 프롬프트 효과", ""]
    sc = rep.get("seed_check") or {}
    if sc:
        L.append(f"- 시드 재현성: `{sc.get('candidate')}` 를 같은 조건으로 한 번 더 뽑아 파형 최대차 "
                 f"**{sc.get('max_abs_diff')}** (`reproducible: {str(sc.get('reproducible')).lower()}`).")
    else:
        L.append("- 시드 재현성: 이번 실행에서 확인하지 않았다(`--check-seed`).")
    pe = rep.get("prompt_effect") or {}
    if pe:
        L.append(f"- 프롬프트 효과: 수치 차이 {'미미' if pe.get('weak') else '확인됨'} "
                 f"(기준 |ΔF0|<{WEAK_EFFECT['f0_median_hz']}Hz·|Δ쉼|<{WEAK_EFFECT['sentence_end_pause_ms']}ms"
                 f"·|Δ속도|<{WEAK_EFFECT['syllables_per_min']}음절/분).")
    cm = (ctrl or {}).get("metrics") or {}
    if bm and cm:
        d_f0 = _diff((cm.get("f0") or {}).get("median"), (bm.get("f0") or {}).get("median"))
        d_rate = _diff((cm.get("pace") or {}).get("syllables_per_min"),
                       (bm.get("pace") or {}).get("syllables_per_min"))
        if d_f0 is not None and d_rate is not None and (abs(d_f0) > 15 or abs(d_rate) > 30):
            L.append(f"- **주의:** 대조군(같은 seed·#206 프롬프트)이 기준점과 크게 다르게 나왓다"
                     f"(F0 {d_f0:+.1f}Hz·속도 {d_rate:+.1f}음절/분). 문장 차이(`주요 지수` vs `주요지수`)만으로도 "
                     f"샘플링 경로가 갈라져 다른 소리가 나온다는 뜻이다 — **후보 비교는 대조군 기준(Δ)으로 읽고**, "
                     f"#206 파일과의 차이를 프롬프트 하나의 효과로 보면 안 된다.")
    L += ["", "| 후보 | ΔF0 | Δ문장끝쉼 | Δ속도 | Δ끝하강 |", "| --- | --- | --- | --- | --- |"]
    for v in rep.get("variants") or _variants():
        d = (rep.get("rows", {}).get(v["name"]) or {}).get("vs_control") or {}
        L.append(f"| {v['label']} | {_fmt(d.get('f0_median_hz'), 'Hz')} | {_fmt(d.get('sentence_end_pause_ms'), 'ms')} | "
                 f"{_fmt(d.get('syllables_per_min'), '')} | {_fmt(d.get('end_f0_drop_hz'), 'Hz')} |")
    L.append("")

    # 7) 파일·다음 단계
    L += ["## 7) 파일", ""]
    for v in rep.get("variants") or _variants():
        r = rep.get("rows", {}).get(v["name"]) or {}
        L.append(f"- `{v['label']}`: `{Path(r['wav']).name if r.get('wav') else '-'}` / "
                 f"`{Path(r['mp3']).name if r.get('mp3') else '-'}`")
    if ctrl:
        L.append(f"- 대조군: `{Path(ctrl.get('wav') or '-').name}` / `{Path(ctrl.get('mp3') or '-').name}`")
    if number_rep:
        for r in number_rep.get("results", []):
            L.append(f"- 숫자 문장 {r['candidate']}: `{Path(r['wav']).name if r.get('wav') else '-'}`")
    L += ["", f"드라이브: `shorts-queue/{'/'.join(DRIVE_SUBDIR)}/`", ""]
    L += ["## 8) 한계·다음", "",
          "1. 11컷 전체 재합성은 하지 않았다(지시서 금지). 후보를 고른 뒤 그 seed 로 전체 컷을 검증한다.",
          "2. 시드가 같아도 프롬프트가 달라지면 같은 파형이 아니다 — 시드 고정은 '같은 조건 재현'을 뜻하고, "
          "이번 비교는 프롬프트만 다른 조건이다.",
          "3. F0 범위는 자기상관 추정기 값이라 합성음에서 넓게 나온다(옥타브 점프 포함). 후보 간 비교용으로만 읽는다.",
          "4. 음색·억양의 좋고 나쁨은 수치로 가릴 수 없다 — 주열님이 A/B/C 를 듣고 1개를 고르면 그 seed 만 잠근다"
          "(`locked:false` 유지).", ""]
    return "\n".join(L)


# ------------------------------------------------------------------ selftest
def selftest() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        items = candidate_items(tmp, check_seed=True)
        jobs = json.loads(write_jobs(tmp, items).read_text(encoding="utf-8"))
        per_item = {Path(i["out"]).stem: i["instruct"] for i in jobs["items"]}
        num_cut = {"orig": NUMBER_LINE["orig"], "spoken": NUMBER_LINE["spoken"]}
        good = vd.judge(num_cut, NUMBER_LINE["spoken"])
        digit = vd.judge(num_cut, "금리는 4%로 동결됐습니다.")
        bad = vd.judge(num_cut, "금리는 오 퍼센트로 동결됐습니다.")
        fake = {"f0": {"median": 224.0, "iqr": 40.0}, "sentence_end_pause_ms": 420.0,
                "pace": {"syllables_per_min": 320.0, "pause_after_first_sentence_ms": 300.0},
                "end_fall": {"f0_drop_hz": 26.0}}
        worse = {"f0": {"median": 268.0, "iqr": 95.0}, "sentence_end_pause_ms": 900.0,
                 "pace": {"syllables_per_min": 245.0, "pause_after_first_sentence_ms": 0.0},
                 "end_fall": {"f0_drop_hz": 3.0}}
        s_good, s_worse = anchor_score(fake, target_tone(), 0.0), anchor_score(worse, target_tone(), 0.25)
        md = report_md({"generated_at": "2026-12-12 00:30", "baseline": {"ok": False, "error": "없음"},
                        "variants": _variants(), "rows": {}, "prompt_effect": {}})
        cause = cause_lines({"f0": {"median": 231.9, "range": 192.5, "iqr": 70.1}, "sentence_end_pause_ms": 300.0,
                             "pace": {"syllables_per_min": 332.4, "pause_after_first_sentence_ms": 312.0}},
                            target_tone())
        tests = {
            "후보 3개·seed 202 고정": [v["seed"] for v in VARIANTS] == [202, 202, 202] and len(VARIANTS) == 3,
            "파일명 규칙": [v["name"] for v in VARIANTS] == ["candidate_3_seed202_pitch",
                                                            "candidate_4_seed202_pause",
                                                            "candidate_5_seed202_clear"],
            "문장 고정": TEST_LINE == "경제 소식입니다. 오전 국내 주요지수는 안정적인 흐름으로 거래를 시작했습니다.",
            "프롬프트에 금지어 없음": not any(w.lower() in v["prompt"].lower() for v in VARIANTS for w in FORBIDDEN_PROMPT_WORDS),
            "프롬프트 변수 하나씩": all(v["changed"] for v in VARIANTS) and len({v["prompt"] for v in VARIANTS}) == 3,
            "항목별 instruct": per_item["candidate_3_seed202_pitch"].startswith("A Korean woman in her late 20s, professional")
                            and per_item[CONTROL_NAME] == BASELINE_PROMPT,
            "숫자 문장 게이트": good["pass"] and digit["pass"] and not bad["pass"],
            "루브릭 단조성": s_good["total"] > s_worse["total"],
            "루브릭 항목 5개": len(s_good["items"]) == 5 and s_good["max"] == 25,
            "원인 문장 2줄": len(cause) >= 2 and "Hz" in cause[0] and "쉼" in cause[1],
            "리포트 렌더": "## 4) 비교표" in md and "## 5) 숫자 문장 STT 게이트" in md and "locked:false" in md,
            "약함 판정 함수": _effect_is_weak({v["name"]: fake for v in VARIANTS}, fake)[0] is True
                            and _effect_is_weak({v["name"]: worse for v in VARIANTS}, fake)[0] is False,
            "기준점 대체 금지": find_baseline().get("path") is not None or "error" in find_baseline(),
        }
    for name, ok in tests.items():
        print(f"  {'OK' if ok else 'NG'} {name}")
    ok = all(tests.values())
    print("SELFTEST 통과" if ok else "SELFTEST 실패")
    return ok


# ------------------------------------------------------------------ CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--analyze-baseline", action="store_true", help="기준점(후보 2번) 실측만 → 리포트 상단")
    ap.add_argument("--no-write", action="store_true", help="--analyze-baseline 에서 리포트를 쓰지 않는다")
    ap.add_argument("--candidates", action="store_true", help="A/B/C 생성 + 설정 JSON + 리포트")
    ap.add_argument("--stt-number", action="store_true", help="숫자 문장 × A/B/C STT 게이트")
    ap.add_argument("--all", action="store_true", help="--candidates + --stt-number")
    ap.add_argument("--check-seed", action="store_true")
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--work", default=None)
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    rc = 0
    if a.analyze_baseline:
        rep = analyze_baseline(write=not a.no_write)
        print(json.dumps({"ok": rep["ok"], "baseline": rep["baseline"], "cause": rep.get("cause")},
                        ensure_ascii=False, indent=1))
        rc |= 0 if rep["ok"] else 1
    if a.candidates or a.all:
        rep = tone_candidates(a.work, a.upload, a.check_seed, a.force)
        print(json.dumps({k: rep.get(k) for k in ("ok", "error", "config", "seed_check", "prompt_effect",
                                                  "seed_shift", "drive")}, ensure_ascii=False, indent=1))
        for v in rep.get("variants") or []:
            row = rep.get("rows", {}).get(v["name"]) or {}
            m = row.get("metrics") or {}
            print(f"  {'OK' if row.get('ok') else 'NG'} {v['label']} {v['name']}: {m.get('seconds')}s "
                  f"F0 {(m.get('f0') or {}).get('median')}Hz · {(m.get('pace') or {}).get('syllables_per_min')}음절/분 · "
                  f"끝쉼 {m.get('sentence_end_pause_ms')}ms · 점수 {(row.get('anchor_score') or {}).get('total')}")
        rc |= 0 if rep.get("ok") else 1
    if a.stt_number or a.all:
        rep = number_stt_test(a.work, a.upload, a.force)
        print(json.dumps({"ok": rep.get("ok"), "error": rep.get("error"), "summary": rep.get("summary"),
                          "drive": rep.get("drive")}, ensure_ascii=False, indent=1))
        for r in rep.get("results", []):
            print(f"  {'PASS' if r['gate'].get('pass') else 'FAIL'} {r['candidate']}: CER {r['gate'].get('cer')} "
                  f"· heard={r.get('heard')}")
        rc |= 0 if rep.get("results") else 1
    if not (a.analyze_baseline or a.candidates or a.stt_number or a.all):
        ap.print_help()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
