"""#209 `anchor_v2` 잠금 + 11컷 참조 음성 일관성 합성·STT 게이트 랩. LLM·네트워크 없음, 합성·STT 는 각 옵션을 줄 때만.

  python -m studio.tools.anchor_v2_lock_lab --lock                     # 후보 B 를 anchor_v2 로 잠근다(복사·sha256·설정)
  python -m studio.tools.anchor_v2_lock_lab --ensure-model              # Base 가중치 확인(없으면 tts_venv 로 내려받는다)
  python -m studio.tools.anchor_v2_lock_lab --synth [--max-retry 2]     # 11컷 복제 합성 + F0 + STT 게이트 → cut_manifest.json
  python -m studio.tools.anchor_v2_lock_lab --assemble                  # 11컷 이어붙인 -20 LUFS 미리듣기 mp3
  python -m studio.tools.anchor_v2_lock_lab --publish                   # 컷·통합 파일·리포트·manifest·잠근 원본을 드라이브로
  python -m studio.tools.anchor_v2_lock_lab --all [--upload]            # lock → ensure → synth → assemble → 리포트 → 드라이브
  python -m studio.tools.anchor_v2_lock_lab --selftest

모델: `Qwen/Qwen3-TTS-12Hz-1.7B-Base` (Apache-2.0, 상업 이용 가능) — 참조 음성 + 그 대본으로 같은 음색을 다시 만든다
(`generate_voice_clone`, ICL 모드). VoiceDesign(#206·#207)은 문장이 바뀌면 음색이 달라지므로 운영에는 쓰지 않고,
#207 에서 주열님이 고른 후보 B(`candidate_4_seed202_pause`, seed 202, 7.12초)를 참조 음성으로 잠근다.

산출물
  · 잠근 원본: `studio/assets/voices/anchor_v2_seed202_pause.wav` (+ sha256 — `assets/` 는 .gitignore, 드라이브 사본이 배포본)
  · 설정: `docs/reviews/voice_design_config.json` (`locked: true`, `selected_candidate`, `ref_audio_path`, `ref_text`)
  · 컷 잠금: `docs/reviews/cut_manifest.json` (통과 컷만 `locked: true`)
  · 리포트: `docs/reviews/anchor_v2_11cuts_report.md`
  · 통합 미리듣기: `work/anchor_v2_11cuts/anchor_v2_11cuts_full.mp3` (-20 LUFS)
  · `--upload`: `G:\\내 드라이브\\shorts-queue\\rendered\\voice_design_v2_locked\\`
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import wave
from array import array
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from studio.tools import voice_design_lab as vd  # noqa: E402
from studio.tools import voice_metrics as vm  # noqa: E402

SCHEMA = "anchor_v2_lock_v1"
MANIFEST_SCHEMA = "anchor_v2_cut_manifest_v1"
STT_MODEL = vd.STT_MODEL

# ---------------------------------------------------------------- 잠그는 원본 (#207 후보 B — 주열님 선택)
SELECTED_NAME = "candidate_4_seed202_pause"
SELECTED_SEED = 202
SELECTED_SHA256 = "ebe21090fd5b6980"          # #207 실측(16자 접두). 다르면 잠그지 않는다.
SELECTED_PROMPT = (
    "A Korean woman in her late 20s, professional news anchor, mid-low timbre, calm and trustworthy, "
    "clear pronunciation, slightly slower than conversational speed, deliberate short pauses before key "
    "words and after each sentence, falling sentence endings, not breathy, not sleepy")
REF_TEXT = "경제 소식입니다. 오전 국내 주요지수는 안정적인 흐름으로 거래를 시작했습니다."
LOCK_DIR = ROOT / "studio" / "assets" / "voices"
LOCK_NAME = "anchor_v2_seed202_pause.wav"
LOCK_REL = "studio/assets/voices/anchor_v2_seed202_pause.wav"

# ---------------------------------------------------------------- 모델·합성 (참조 음성 복제)
MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
MODEL_LICENSE = "apache-2.0"
MODEL_DIR = ROOT / "models_audio" / "Qwen__Qwen3-TTS-12Hz-1.7B-Base"
X_VECTOR_ONLY = False                          # ICL 모드(참조 오디오 코드 + 화자 임베딩)
SAMPLING = dict(vd.SAMPLING)                   # #206·#207 과 같은 샘플링(변수 고정)
EXTRA_GEN = {"max_new_tokens": 2048, "subtalker_dosample": True, "subtalker_top_k": 50,
             "subtalker_top_p": 1.0, "subtalker_temperature": 0.9}
SEED_STEP = 1                                  # 재합성마다 seed 를 1씩 올린다(202 → 203 → 204)
MAX_RETRY = 2                                  # 실패 컷 최대 2회 재합성

DEFAULT_WORK = ROOT / "work" / "anchor_v2_11cuts"
CONFIG_PATH = ROOT / "docs" / "reviews" / "voice_design_config.json"
REPORT_PATH = ROOT / "docs" / "reviews" / "anchor_v2_11cuts_report.md"
MANIFEST_PATH = ROOT / "docs" / "reviews" / "cut_manifest.json"
DRIVE_SUBDIR = ("rendered", "voice_design_v2_locked")

# 음색 일관성 기준: 컷 F0 중앙값이 11컷 전체 중앙값에서 이만큼 벗어나면 표시한다(게이트가 아니라 경고).
F0_TOL_HZ = 25.0
F0_STDEV_MAX_HZ = 12.0
GAP_SEC = 0.35                                 # 컷 사이 무음(이어붙일 때)
TRIM_GAP_SEC = 0.30                            # 트림 모드 기본 gap (#212, 운영 shorts_02 는 0.28)
# 운영(`shorts_02.assemble`)과 같은 앞뒤 무음 제거 필터
TRIM_FILTER = ("silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.03,areverse,"
               "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.05,areverse")
LUFS_TARGET = -20.0
PEAK_TP = -1.5

# ---------------------------------------------------------------- 11컷 대본
# 방송한 `stats_longform/shorts_issue_fomc_pre.py` BEATS 13개 중 차트 대응 2비트(11·12)를 뺀 11컷.
# 숫자·고유명사 밀도는 그대로 두고, 표시용 원문(orig)과 합성에 넣는 정규화 구어체(spoken)를 함께 적는다.
# spoken 에는 숫자·가운뎃점·퍼센트 기호가 없다(전부 한글 수사) — selftest 가 검사한다.
CUTS = (
    {"id": "b01", "label": "발표 시각",
     "orig": "오늘 밤 새벽 4시, 미국 기준금리가 결정됩니다.",
     "spoken": "오늘 밤 새벽 네 시, 미국 기준금리가 결정됩니다."},
    {"id": "b02", "label": "시장 예상",
     "orig": "시장은 이미 답을 정해 두고 기다리고 있습니다.",
     "spoken": "시장은 이미 답을 정해 두고 기다리고 있습니다."},
    {"id": "b03", "label": "금리 인상",
     "orig": "한 번에 0.25퍼센트포인트 인상, 확률이 95퍼센트를 넘습니다.",
     "spoken": "한 번에 영 점 이오 퍼센트포인트 인상, 확률이 구십오 퍼센트를 넘습니다."},
    {"id": "b04", "label": "금리 경로",
     "orig": "지금 금리 상단은 4.00퍼센트, 결과가 나오면 4.25퍼센트가 됩니다.",
     "spoken": "지금 금리 상단은 사 퍼센트, 결과가 나오면 사 점 이오 퍼센트가 됩니다."},
    {"id": "b05", "label": "핵심",
     "orig": "그런데 이미 반영된 숫자는 시장을 흔들지 못합니다.",
     "spoken": "그런데 이미 반영된 숫자는 시장을 흔들지 못합니다."},
    {"id": "b06", "label": "변수 1",
     "orig": "진짜 변수는 2027년 점도표입니다.",
     "spoken": "진짜 변수는 이천이십칠년 점도표입니다."},
    {"id": "b07", "label": "9월 점도표",
     "orig": "9월 점도표는 2027년 말 4.1퍼센트였습니다. 이번에 이 숫자가 올라가면 긴축이 길어집니다.",
     "spoken": "구 월 점도표는 이천이십칠년 말 사 점 일 퍼센트였습니다. 이번에 이 숫자가 올라가면 긴축이 길어집니다."},
    {"id": "b08", "label": "기자회견",
     "orig": "워시 의장은 이번에도 점도표에 참여하지 않을 전망이고, 새벽 4시 30분에 직접 말합니다.",
     "spoken": "워시 의장은 이번에도 점도표에 참여하지 않을 전망이고, 새벽 네 시 삼십 분에 직접 말합니다."},
    {"id": "b09", "label": "변수 2",
     "orig": "두 번째 변수는 빅스텝입니다. 확률은 5퍼센트 정도로 낮습니다.",
     "spoken": "두 번째 변수는 빅스텝입니다. 확률은 오 퍼센트 정도로 낮습니다."},
    {"id": "b10", "label": "배경",
     "orig": "물가가 아직 3.3퍼센트, 목표 2퍼센트를 웃도는 것도 이유입니다.",
     "spoken": "물가가 아직 삼 점 삼 퍼센트, 목표 이 퍼센트를 웃도는 것도 이유입니다."},
    {"id": "b11", "label": "안내",
     "orig": "투자 권유가 아닙니다. 결과는 내일 아침에 숫자로 정리합니다.",
     "spoken": "투자 권유가 아닙니다. 결과는 내일 아침에 숫자로 정리합니다."},
)
# spoken 에 있으면 안 되는 문자(숫자·특수기호). 정규화 구어체 규칙.
SPOKEN_FORBIDDEN = tuple("0123456789%·~$()[]{}<>/\\\"'`+=*&^#@!?_|")


# ---------------------------------------------------------------- 공통
def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def tts_python() -> Path:
    return ROOT / "tts_venv" / "Scripts" / "python.exe"


def sha256_of(path) -> str | None:
    return vd.sha256_of(path)


def weights_state(model_dir: Path = MODEL_DIR) -> dict:
    main = Path(model_dir) / "model.safetensors"
    tok = Path(model_dir) / "speech_tokenizer" / "model.safetensors"
    size = sum(p.stat().st_size for p in (main, tok) if p.is_file())
    return {"dir": str(model_dir), "weights": main.is_file() and tok.is_file(),
            "bytes": size, "gb": round(size / 2**30, 2)}


def ensure_model(download: bool = True) -> dict:
    """Base 가중치가 있는지 보고, 없고 download 면 tts_venv 의 huggingface_hub 로 받는다(4.2GB)."""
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


# ---------------------------------------------------------------- 1. 원본 잠금
def find_selected() -> dict:
    """#207 후보 B 파일을 찾는다. 없거나 sha256 이 다르면 다른 파일로 대신하지 않고 실패로 남긴다."""
    work_v2 = ROOT / "work" / "anchor_tone_v2" / "candidates" / f"{SELECTED_NAME}.wav"
    work_vd = ROOT / "work" / "voice_design_lab" / "candidates" / f"{SELECTED_NAME}.wav"
    cands = [("work/anchor_tone_v2", work_v2), ("work/voice_design_lab", work_vd)]
    q = vd.queue_dir()
    if q is not None:
        cands.append(("drive", q.joinpath("rendered", "voice_design_v2", f"{SELECTED_NAME}.wav")))
    for source, p in cands:
        if Path(p).is_file():
            return {"ok": True, "path": str(p), "source": source, "sha256": sha256_of(p)}
    return {"ok": False, "error": f"{SELECTED_NAME}.wav 를 찾지 못했다 — 위치 확인 필요(다른 파일로 대체하지 않는다)",
            "tried": [str(p) for _s, p in cands]}


def lock(force: bool = False) -> dict:
    """후보 B 를 `studio/assets/voices/anchor_v2_seed202_pause.wav` 로 복사하고 설정을 `locked: true` 로 쓴다."""
    dst = LOCK_DIR / LOCK_NAME
    rep: dict = {"schema": SCHEMA, "generated_at": now(), "ok": False, "selected": SELECTED_NAME,
                 "seed": SELECTED_SEED, "locked_path": str(dst), "sha256": None}
    src = find_selected()
    rep["source"] = src
    if not src["ok"]:
        rep["error"] = src["error"]
        return rep
    if src.get("sha256") != SELECTED_SHA256:
        rep["error"] = (f"sha256 불일치: 찾은 파일 {src.get('sha256')} vs #207 기록 {SELECTED_SHA256} — "
                        "잠그지 않는다(다른 파일로 대체 금지)")
        return rep
    if dst.is_file() and not force:                 # 이미 잠근 파일이 있으면 덮어쓰지 않는다
        cur = sha256_of(dst)
        if cur != SELECTED_SHA256:
            rep["error"] = f"이미 다른 파일이 잠겨 있다: {dst} (sha256 {cur}) — 확인 뒤 --force"
            return rep
        rep["already_locked"] = True
    else:
        LOCK_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src["path"], dst)
        rep["copied"] = True
    rep["sha256"] = sha256_of(dst)
    rep["sha256_source"] = sha256_of(src["path"])   # 복사 뒤 원본이 그대로인지 확인
    rep["config"] = update_config_lock(rep)
    rep["ok"] = rep["sha256"] == SELECTED_SHA256 and rep["sha256_source"] == SELECTED_SHA256
    if not rep["ok"]:
        rep["error"] = rep.get("error") or "복사 뒤 해시가 달라졌다 — 원본·사본 확인 필요"
    return rep


def update_config_lock(rep: dict) -> str:
    """`voice_design_config.json` 에 잠금 기록을 더한다. #206·#207 항목은 지우지 않는다."""
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    anchor_f0 = None
    try:
        from studio.tools.anchor_tone_v2_lab import measure_voice
        m = measure_voice(rep["locked_path"], REF_TEXT)
        anchor_f0 = (m.get("f0") or {}).get("median")
        anchor = {k: m.get(k) for k in ("seconds", "f0", "pace", "sentence_end_pause_ms", "lufs", "peak_dbfs")}
    except Exception as e:  # noqa: BLE001 — 수치를 못 재도 잠금은 기록한다(지어내지 않는다)
        anchor = {"error": f"{type(e).__name__}: {str(e)[:160]}"}
    cfg["locked"] = True
    cfg["selected_candidate"] = SELECTED_NAME
    cfg["ref_audio_path"] = LOCK_REL
    cfg["ref_text"] = REF_TEXT
    cfg["locked_at"] = rep["generated_at"]
    cfg["locked_note"] = ("주열님이 #207 후보 B(속도·쉼)를 골라 잠갔다. 합성은 VoiceDesign(프롬프트)이 아니라 "
                          f"`{MODEL_ID}` 의 `generate_voice_clone`(참조 음성 복제, ICL)로 한다 — 문장이 바뀌어도 음색이 같다.")
    cfg["anchor_v2"] = {
        "schema": "anchor_v2_v1",
        "selected_candidate": SELECTED_NAME,
        "selected_by": "주열님(2026-12-12, #207 A/B/C 중 B)",
        "seed": SELECTED_SEED,
        "wav": LOCK_NAME,
        "ref_audio_path": LOCK_REL,
        "ref_text": REF_TEXT,
        "sha256": rep.get("sha256"),
        "sha256_source": rep.get("sha256_source"),
        "source_path": (rep.get("source") or {}).get("path"),
        "source": (rep.get("source") or {}).get("source"),
        "locked_at": rep["generated_at"],
        "voice_prompt_207": SELECTED_PROMPT,
        "model": {"id": MODEL_ID, "license": MODEL_LICENSE, "commercial_use": "가능(Apache-2.0)",
                  "dir": str(MODEL_DIR), "x_vector_only_mode": X_VECTOR_ONLY,
                  "method": "generate_voice_clone(ICL: 참조 오디오 코드 + 화자 임베딩, 프롬프트 1회 캐시)"},
        "sampling": SAMPLING,
        "measured": anchor,
        "measured_f0_median_hz": anchor_f0,
        "note": "잠금 시점 실측은 참조 음성 자체의 톤(#207 B: F0 197.5Hz·294.9음절/분·문장끝 쉼 880ms)과 같아야 한다.",
    }
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(CONFIG_PATH)


def anchor_record() -> dict:
    """설정에 적힌 잠근 원본 기록(합성 전 확인용)."""
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return dict(cfg.get("anchor_v2") or {})
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------- 2. 복제 합성
def cut_items(work: Path, cuts=CUTS, attempt: int = 1, only=None) -> list[dict]:
    d = Path(work) / "cuts"
    out = []
    for c in cuts:
        if only and c["id"] not in only:
            continue
        out.append({"text": c["spoken"], "out": str(d / f"anchor_v2_{c['id']}_try{attempt}.wav"),
                    "seed": SELECTED_SEED + (attempt - 1) * SEED_STEP, "id": c["id"], "attempt": attempt})
    return out


def write_jobs(work: Path, items: list[dict], name: str = "jobs.json") -> Path:
    d = Path(work)
    d.mkdir(parents=True, exist_ok=True)
    jobs = {"language": "Korean", "ref_audio": str(LOCK_DIR / LOCK_NAME), "ref_text": REF_TEXT,
            "x_vector_only_mode": X_VECTOR_ONLY, "sampling": SAMPLING, "extra_gen": EXTRA_GEN,
            "items": [{k: v for k, v in it.items() if k != "id"} for it in items]}
    path = d / name
    path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def synth(jobs_path, force: bool = False) -> tuple[bool, str]:
    py = tts_python()
    if not py.exists():
        return False, f"tts_venv 파이썬 없음: {py}"
    cmd = [str(py), str(ROOT / "tools" / "qwen3_tts_clone_worker.py"), "--jobs", str(jobs_path)]
    if force:
        cmd.append("--force")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5400)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"{type(e).__name__}: {str(e)[:200]}"
    log = ((r.stdout or "") + (r.stderr or "")).strip()
    return r.returncode == 0, log[-2500:]


def measure(wav, spoken: str) -> dict:
    """컷의 F0 중앙값·속도·쉼 실측(#204·#205·#207 과 같은 자)."""
    try:
        from studio.tools.anchor_tone_v2_lab import measure_voice
        return measure_voice(wav, spoken)
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {str(e)[:160]}"}


def transcribe(wav) -> dict:
    """faster-whisper 1회(운영 게이트와 같은 엔진)."""
    return vd.transcribe(wav)


def f0_consistency(rows: list[dict], anchor_f0: float | None) -> dict:
    """컷별 F0 중앙값의 흩어짐 — 음색 일관성. 게이트가 아니라 판정 근거 수치다."""
    vals = [(r["id"], r["f0_median"]) for r in rows if r.get("f0_median")]
    out: dict = {"cuts_measured": len(vals), "anchor_hz": anchor_f0, "min": None, "median": None,
                 "max": None, "mean": None, "stdev": None, "spread": None, "delta_vs_anchor": {},
                 "flagged": [], "tol_hz": F0_TOL_HZ, "stdev_max_hz": F0_STDEV_MAX_HZ, "ok": False}
    if len(vals) < 2:
        out["error"] = "F0 를 잰 컷이 2개 미만"
        return out
    v = [x for _i, x in vals]
    med = round(statistics.median(v), 1)
    out.update(min=round(min(v), 1), median=med, max=round(max(v), 1),
               mean=round(statistics.fmean(v), 1), stdev=round(statistics.pstdev(v), 1),
               spread=round(max(v) - min(v), 1))
    for cid, f0 in vals:
        out["delta_vs_anchor"][cid] = round(f0 - anchor_f0, 1) if anchor_f0 else None
        if abs(f0 - med) > F0_TOL_HZ:
            out["flagged"].append({"id": cid, "f0_median": f0, "delta_vs_cut_median": round(f0 - med, 1)})
    out["ok"] = not out["flagged"] and out["stdev"] <= F0_STDEV_MAX_HZ
    return out


def prompt_mode(log: str) -> dict:
    """워커 stdout 의 마지막 RESULT JSON 에서 참조 프롬프트 캐시 여부를 꺼낸다(없으면 unknown)."""
    got: dict = {"mode": "unknown"}
    for line in reversed((log or "").splitlines()):
        line = line.strip()
        if not line.startswith("RESULT "):
            continue
        try:
            res = json.loads(line[len("RESULT "):])
        except ValueError:
            continue
        if "prompt_mode" in res:
            got = {k: res.get(k) for k in ("prompt_mode", "prompt_sec", "load_sec", "prompt_error")}
            got["mode"] = got.pop("prompt_mode")
            break
    return got


def synth_and_verify(work=None, max_retry: int = MAX_RETRY, force: bool = False) -> dict:
    """11컷 복제 합성 → F0 실측 → STT 게이트 → 실패 컷 재합성(최대 2회) → 통과 컷 manifest 잠금."""
    work = Path(work or DEFAULT_WORK)
    work.mkdir(parents=True, exist_ok=True)
    rep: dict = {"schema": SCHEMA, "generated_at": now(), "model": {"id": MODEL_ID, "license": MODEL_LICENSE,
                                                                   **weights_state()},
                 "anchor": anchor_record(), "ref_text": REF_TEXT, "x_vector_only_mode": X_VECTOR_ONLY,
                 "sampling": SAMPLING, "max_retry": max_retry, "cuts": [dict(c) for c in CUTS],
                 "rows": {}, "attempts": [], "ok": False}
    if not (LOCK_DIR / LOCK_NAME).is_file():
        rep["error"] = f"잠근 원본이 없다: {LOCK_DIR / LOCK_NAME} — 먼저 --lock"
        return rep
    rep["anchor"]["sha256_now"] = sha256_of(LOCK_DIR / LOCK_NAME)
    ensure = ensure_model(download=True)
    rep["model"].update(ensure)
    if not ensure["ok"]:
        rep["error"] = ensure.get("error") or "Base 모델 준비 실패"
        return rep
    anchor_f0 = (rep["anchor"].get("measured") or {}).get("f0", {}).get("median")
    pending = [c["id"] for c in CUTS]
    rows: dict = {}
    for attempt in range(1, max_retry + 2):
        if not pending:
            break
        items = cut_items(work, attempt=attempt, only=pending)
        jobs = write_jobs(work, items, name=f"jobs_try{attempt}.json")
        ok, log = synth(jobs, force)
        step = {"attempt": attempt, "cuts": [i["id"] for i in items], "seeds": [i["seed"] for i in items],
                "synth_ok": ok, "log": log[-1200:], "prompt": prompt_mode(log)}
        if step["prompt"].get("mode") != "unknown":
            rep.setdefault("prompt", step["prompt"])
        rep["attempts"].append(step)
        if not ok:
            step["error"] = "합성 실패 — RESULT 로그 확인"
        for it in items:
            wav = Path(it["out"])
            cid = it["id"]
            row = {"id": cid, "attempt": attempt, "seed": it["seed"],
                   "wav": str(wav) if wav.is_file() else None}
            cut = next(c for c in CUTS if c["id"] == cid)
            if not wav.is_file():
                row.update(ok=False, error="wav 없음", pass_=False)
                rows[cid] = row
                continue
            m = measure(wav, cut["spoken"])
            row["metrics"] = {k: m.get(k) for k in ("seconds", "f0", "pace", "sentence_end_pause_ms",
                                                    "lufs", "peak_dbfs", "noise")}
            row["f0_median"] = (m.get("f0") or {}).get("median")
            st = transcribe(wav)
            row.update(heard=st.get("text"), stt_engine=st.get("engine"), stt_error=st.get("error"))
            row["gate"] = vd.judge(cut, st.get("text") or "") if st.get("ok") else {
                "pass": False, "cer": None, "skipped": True, "why": st.get("error")}
            row["ok"] = bool(row["gate"].get("pass"))
            row["sha256"] = sha256_of(wav)
            mp3 = vd.to_mp3(wav)
            row["mp3"] = str(mp3) if mp3 else None
            rows[cid] = row
        pending = [cid for cid in pending if not (rows.get(cid) or {}).get("ok")]
    ordered = [rows[c["id"]] for c in CUTS if c["id"] in rows]
    for r in ordered:
        cut = next(c for c in CUTS if c["id"] == r["id"])
        r["label"], r["spoken"], r["orig"] = cut["label"], cut["spoken"], cut["orig"]
        r["locked"] = bool(r.get("ok"))
        r["number_missing"] = [v.get("term") for v in (r.get("gate") or {}).get("number_violations") or []]
    rep["rows"] = ordered
    rep["f0"] = f0_consistency(ordered, anchor_f0)
    passed = [r for r in ordered if r["locked"]]
    cers = [r["gate"]["cer"] for r in ordered if (r.get("gate") or {}).get("cer") is not None]
    rep["summary"] = {"cuts": len(ordered), "passed": len(passed), "failed": len(ordered) - len(passed),
                      "mean_cer": round(statistics.fmean(cers), 3) if cers else None,
                      "stt_failed": sum(1 for r in ordered if (r.get("gate") or {}).get("skipped")),
                      "number_missing_cuts": [r["id"] for r in ordered if r["number_missing"]],
                      "attempts_used": max((r["attempt"] for r in ordered), default=0)}
    rep["ok"] = len(passed) == len(CUTS) and rep["f0"].get("cuts_measured", 0) >= len(CUTS) - 1
    rep["manifest"] = write_manifest(rep, work)
    rep["report"] = write_report(rep, work)
    return rep


def write_manifest(rep: dict, work=None) -> str:
    """통과 컷만 `locked: true` 로 잠근다. 실패 컷도 기록은 남긴다(지어내지 않는다)."""
    work = Path(work or DEFAULT_WORK)
    rows = rep.get("rows") or []
    anchor = rep.get("anchor") or {}
    man = {
        "schema": MANIFEST_SCHEMA,
        "generated_at": rep.get("generated_at"),
        "locked": bool(rep.get("ok")),
        "anchor": {"wav": LOCK_NAME, "path": LOCK_REL, "sha256": anchor.get("sha256_now") or anchor.get("sha256"),
                   "ref_text": REF_TEXT, "selected_candidate": SELECTED_NAME, "seed": SELECTED_SEED,
                   "f0_median_hz": (anchor.get("measured") or {}).get("f0", {}).get("median")},
        "model": {"id": MODEL_ID, "license": MODEL_LICENSE, "method": "generate_voice_clone(ICL)",
                  "x_vector_only_mode": X_VECTOR_ONLY, "sampling": rep.get("sampling"),
                  "prompt": rep.get("prompt"), "weights_gb": (rep.get("model") or {}).get("gb")},
        "gate": {"stt": STT_MODEL, "cer_max": vm.CUT_CER_MAX, "number_missing_max": 0,
                 "retry": rep.get("max_retry"), "seed_rule": f"재합성마다 seed +{SEED_STEP}"},
        "cuts": [{"id": r["id"], "label": r.get("label"), "spoken": r.get("spoken"), "wav": r.get("wav"),
                  "mp3": r.get("mp3"), "sha256": r.get("sha256"), "seconds": (r.get("metrics") or {}).get("seconds"),
                  "f0_median_hz": r.get("f0_median"), "attempt": r.get("attempt"), "seed": r.get("seed"),
                  "stt": {"heard": r.get("heard"), "cer": (r.get("gate") or {}).get("cer"),
                          "number_missing": r.get("number_missing") or [],
                          "pass": bool((r.get("gate") or {}).get("pass"))},
                  "locked": bool(r.get("locked"))} for r in rows],
        "summary": rep.get("summary"),
        "f0_consistency": rep.get("f0"),
        "note": ("통과 컷(`locked: true`)만 운영에서 쓴다. `locked` 는 11컷 STT 전부 통과 + F0 측정 10컷 이상일 때만 true. "
                 "이 파일은 lab 결과이며 운영 파이프라인 연결은 별도 작업이다."),
    }
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    work.joinpath("cut_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(MANIFEST_PATH)


# ---------------------------------------------------------------- 3. 통합 미리듣기
def _ff(args: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def silence_stats(path, noise_db: float = -45.0, min_sec: float = 0.15) -> dict:
    """ffmpeg silencedetect — 길이 min_sec 이상인 무음 구간의 합과 전체 대비 비율."""
    try:
        total = float(vd.probe(path).get("seconds") or 0)
        p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                            f"silencedetect=noise={noise_db}dB:d={min_sec}", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        durs = [float(x) for x in re.findall(r"silence_duration:\s*([\d.]+)", p.stderr or "")]
        tot = round(sum(durs), 2)
        return {"silence_sec": tot, "silence_ratio": round(tot / total, 4) if total else None, "segments": len(durs)}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"silence_sec": None, "silence_ratio": None, "segments": None}


def assemble(work=None, trim: bool = False, gap: float | None = None, atempo: float | None = None,
             out_name: str | None = None) -> dict:
    """통과 컷을 순서대로 무음(기본 0.35초)으로 이어 붙이고 -20 LUFS mp3 로 만든다.

    trim=True(#212): 컷마다 앞뒤 무음을 운영과 같은 필터로 자르고(gap 기본 0.30), atempo 가 있으면 컷마다 배속.
    트림 모드는 기존 `anchor_v2_11cuts_full` 이름을 덮어쓰지 않도록 out_name 이 필수다.
    """
    work = Path(work or DEFAULT_WORK)
    man_path = work / "cut_manifest.json"
    name = out_name or "anchor_v2_11cuts_full"
    if trim and name == "anchor_v2_11cuts_full":
        return {"ok": False, "error": "트림 모드는 --out-name 이 필요하다(기존 anchor_v2_11cuts_full 보존)"}
    if atempo and not trim:
        return {"ok": False, "error": "--atempo 는 --trim 모드에서만 쓴다"}
    gap_sec = float(gap if gap is not None else (TRIM_GAP_SEC if trim else GAP_SEC))
    out: dict = {"ok": False, "wav": str(work / f"{name}.wav"),
                 "mp3": str(work / f"{name}.mp3"), "cuts": 0, "seconds": None, "lufs": None,
                 "trim": trim, "gap": gap_sec, "atempo": atempo if trim else None, "cut_rows": []}
    try:
        man = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.is_file() else \
            json.loads(man_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        out["error"] = f"manifest 읽기 실패: {type(e).__name__}"
        return out
    files = [c for c in man.get("cuts") or [] if c.get("locked") and c.get("wav") and Path(c["wav"]).is_file()]
    if not files:
        out["error"] = "이어붙일 통과 컷이 없다"
        return out
    work.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=str(work)))
    try:
        norm = []
        for c in files:                        # 포맷 통일(24k·mono·s16) — 컷마다 sr 이 달라도 이어붙는다
            p = tmp / f"{c['id']}.wav"
            af = []
            if trim:
                af = ["-af", TRIM_FILTER + (f",atempo={float(atempo):.2f}" if atempo else "")]
            r = _ff(["-i", c["wav"], "-vn", *af, "-ac", "1", "-ar", "24000", "-sample_fmt", "s16", str(p)])
            if r.returncode == 0 and p.is_file():
                norm.append(p)
                out["cut_rows"].append({"id": c["id"], "before": vd.probe(c["wav"]).get("seconds"),
                                        "after": vd.probe(p).get("seconds")})
        if not norm:
            out["error"] = "컷 포맷 변환 실패"
            return out
        sil = tmp / "gap.wav"
        _ff(["-f", "lavfi", "-i", f"anullsrc=r=24000:cl=mono", "-t", str(gap_sec), "-c:a", "pcm_s16le", str(sil)])
        seq: list[Path] = []
        for i, p in enumerate(norm):
            if i and sil.is_file():
                seq.append(sil)
            seq.append(p)
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in seq), encoding="utf-8")
        full = Path(out["wav"])
        r = _ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "pcm_s16le", str(full)])
        if r.returncode != 0 or not full.is_file():
            out["error"] = f"concat 실패: {(r.stderr or '')[-200:]}"
            return out
        out["cuts"] = len(norm)
        out["seconds"] = vd.probe(full).get("seconds")
        out["cuts_sum_sec"] = round(sum(r["after"] or 0 for r in out["cut_rows"]), 2)
        out.update({"wav_" + k: v for k, v in silence_stats(full).items()})
        meas = _loudnorm_measure(full)
        out["lufs_in"], out["peak_in"] = meas.get("I"), meas.get("TP")
        mp3 = Path(out["mp3"])
        args = ["-i", str(full)]
        needed = ("I", "TP", "LRA", "thresh", "offset")
        if all(meas.get(k) is not None for k in needed):      # 1패스 실측이 다 나왔을 때만 선형 정규화
            args += ["-af", (f"loudnorm=I={LUFS_TARGET}:TP={PEAK_TP}:LRA=11:measured_I={meas['I']}:"
                             f"measured_TP={meas['TP']}:measured_LRA={meas['LRA']}:"
                             f"measured_thresh={meas['thresh']}:offset={meas['offset']}:linear=true")]
        else:
            out["loudnorm_skipped"] = True
        args += ["-codec:a", "libmp3lame", "-b:a", "192k", str(mp3)]
        r = _ff(args)
        if r.returncode == 0 and mp3.is_file():
            pr = vd.probe(mp3)
            out.update(mp3_ok=True, mp3_seconds=pr.get("seconds"), lufs=pr.get("lufs"),
                       peak_dbfs=pr.get("peak_dbfs"))
        else:
            out["mp3_ok"] = False
            out["mp3_error"] = (r.stderr or "")[-200:]
        out["ok"] = bool(out.get("mp3_ok"))
        out["manifest"] = str(MANIFEST_PATH)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _loudnorm_measure(wav) -> dict:
    try:
        p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav), "-af",
                            f"loudnorm=I={LUFS_TARGET}:TP={PEAK_TP}:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=180)
        s = p.stderr or ""
        got = {}
        for key, field in (("input_i", "I"), ("input_tp", "TP"), ("input_lra", "LRA"),
                           ("input_thresh", "thresh"), ("target_offset", "offset")):
            m = re.search(rf'"{key}"\s*:\s*"?(-?[\d.]+)"?', s)
            try:
                got[field] = round(float(m.group(1)), 2) if m else None
            except (TypeError, ValueError):
                got[field] = None
        return got
    except (OSError, subprocess.SubprocessError):
        return {}


# ---------------------------------------------------------------- 4. 드라이브·리포트
def publish(files) -> dict:
    return vd.publish([f for f in files if f and Path(f).is_file()], sub=DRIVE_SUBDIR)


def _rel(p) -> str:
    """저장소 기준 상대 경로(밖이면 그대로)."""
    try:
        return str(Path(p).relative_to(ROOT))
    except ValueError:
        return str(p)


def report_md(rep: dict, assembled: dict | None = None) -> str:
    s = rep.get("summary") or {}
    f0 = rep.get("f0") or {}
    anchor = rep.get("anchor") or {}
    a_f0 = (anchor.get("measured") or {}).get("f0") or {}
    rows = rep.get("rows") or []
    L = [f"# anchor_v2 잠금 + 11컷 참조 음성 일관성·STT 검증 (#209, {str(rep.get('generated_at'))[:10]})", ""]
    L += ["## 1) 결론", ""]
    if rep.get("error"):
        L += [f"- **중단:** {rep['error']}", ""]
    L.append(f"- 11컷 복제 합성 결과 **{s.get('passed', 0)}/{s.get('cuts', 0)}컷 통과**"
             f"(STT 자모 CER ≤ {vm.CUT_CER_MAX:.2f}·숫자 누락 0%). 평균 CER {s.get('mean_cer')}.")
    L.append(f"- 음색 일관성(F0 중앙값): 11컷 중앙 **{f0.get('median')}Hz**, 범위 {f0.get('min')}~{f0.get('max')}Hz, "
             f"표준편차 {f0.get('stdev')}Hz, 잠근 원본 {f0.get('anchor_hz')}Hz 대비 편차는 5항 참고 — 판정 "
             f"**{'일관' if f0.get('ok') else '주의'}**.")
    L.append("- 잠근 원본은 주열님이 #207 A/B/C 중 고른 **후보 B**(`candidate_4_seed202_pause`, seed 202, 7.12초)다. "
             "합성은 VoiceDesign 프롬프트가 아니라 **참조 음성 복제**(`generate_voice_clone`)로 하므로 문장이 바뀌어도 음색이 같다.")
    L += ["", "## 2) 잠근 원본", "", "| 항목 | 값 |", "| --- | --- |",
          f"| 파일 | `{LOCK_REL}` |",
          f"| sha256 | `{anchor.get('sha256_now') or anchor.get('sha256')}` (원본 기록 `{anchor.get('sha256')}`) |",
          f"| 선택 | `{SELECTED_NAME}` · seed {SELECTED_SEED} · {anchor.get('selected_by') or '주열님 선택'} |",
          f"| 길이 | {(anchor.get('measured') or {}).get('seconds')}초 · 24kHz · mono |",
          f"| 참조 대본(ref_text) | {REF_TEXT} |",
          f"| F0 중앙 | **{a_f0.get('median')}Hz** (사분위 {a_f0.get('iqr')}Hz · p05~p95 {a_f0.get('p05')}~{a_f0.get('p95')}) |",
          f"| 속도·쉼 | {(anchor.get('measured') or {}).get('pace', {}).get('syllables_per_min')}음절/분 · "
          f"문장 끝 쉼 {(anchor.get('measured') or {}).get('sentence_end_pause_ms')}ms |",
          "| 잠금 방식 | 회사·이름 없는 가상 음성(VoiceDesign Apache-2.0 산출물) — 실존 인물 복제 아님 |", ""]
    L += ["## 3) 합성 조건", "", "| 항목 | 값 |", "| --- | --- |",
          f"| 모델 | `{MODEL_ID}` ({MODEL_LICENSE}, 상업 이용 가능) · {(rep.get('model') or {}).get('gb')}GB |",
          f"| 방식 | `generate_voice_clone` ICL 모드(x_vector_only={X_VECTOR_ONLY}) · "
          f"참조 프롬프트 {(rep.get('prompt') or {}).get('mode', 'unknown')}"
          f"{' (프롬프트 준비 ' + str((rep.get('prompt') or {}).get('prompt_sec')) + '초)' if (rep.get('prompt') or {}).get('prompt_sec') else ''} |",
          f"| 샘플링 | {', '.join(f'{k}={v}' for k, v in (rep.get('sampling') or {}).items())} |",
          f"| 시드 | 첫 시도 {SELECTED_SEED} · 재합성마다 +{SEED_STEP} |",
          f"| 재합성 | 실패 컷 최대 {rep.get('max_retry')}회 |",
          f"| STT | faster-whisper `{STT_MODEL}` (CUDA int8_float16, 실패 시 CPU int8) |",
          f"| 판정 | 전체 자모 CER ≤ {vm.CUT_CER_MAX:.2f} · 숫자 누락 0 · 핵심어 위반 0 · 숫자 표기 일치 |", ""]
    L += ["## 4) 11컷 대본", "", "| 컷 | 구분 | 원문(표시) | 합성 구어체 |", "| --- | --- | --- | --- |"]
    for c in rep.get("cuts") or []:
        L.append(f"| {c['id']} | {c['label']} | {c['orig']} | {c['spoken']} |")
    L += ["", "## 5) 컷별 결과", "",
          "| 컷 | 시도(seed) | F0 중앙 | 원본 대비 | STT 결과 | CER | 숫자 누락 | 판정 |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        g = r.get("gate") or {}
        d = (f0.get("delta_vs_anchor") or {}).get(r["id"])
        dtxt = f"{d:+.1f}Hz" if isinstance(d, (int, float)) else "-"
        heard = (r.get("heard") or "-").replace("|", "/")
        verdict = "통과" if r.get("locked") else ("STT 실패" if g.get("skipped") else "실패")
        L.append(f"| {r['id']} | {r.get('attempt')}({r.get('seed')}) | {r.get('f0_median')}Hz | "
                 f"{dtxt} | {heard} | {g.get('cer')} | {', '.join(r.get('number_missing') or []) or '-'} | **{verdict}** |")
    L += ["", "## 6) 음색 일관성 (F0 중앙값)", "",
          f"- 11컷 중앙 **{f0.get('median')}Hz** · 최소 {f0.get('min')}Hz · 최대 {f0.get('max')}Hz · "
          f"평균 {f0.get('mean')}Hz · 표준편차 **{f0.get('stdev')}Hz** · 폭 {f0.get('spread')}Hz",
          f"- 잠근 원본 {f0.get('anchor_hz')}Hz 대비 컷 편차는 5항의 '원본 대비' 열.",
          f"- 기준: 컷 중앙값에서 ±{F0_TOL_HZ}Hz 벗어나면 표시(flagged), 표준편차 {F0_STDEV_MAX_HZ}Hz 이하이면 일관. "
          f"→ 표시된 컷 {len(f0.get('flagged') or [])}개, 판정 **{'일관' if f0.get('ok') else '주의'}**.",
          "- F0 는 음색의 한 축일 뿐이다. 같은 음색인지는 청취로 판단해야 하고, 이 표는 그 판단을 돕는 수치다.", ""]
    L += ["## 7) 통합 미리듣기", ""]
    if assembled:
        if assembled.get("ok"):
            L += [f"- `anchor_v2_11cuts_full.mp3` — 통과 {assembled.get('cuts')}컷 · {assembled.get('mp3_seconds')}초 · "
                  f"**{assembled.get('lufs')} LUFS**(입력 {assembled.get('lufs_in')}) · peak {assembled.get('peak_dbfs')}dBFS",
                  f"- 컷 사이 무음 {GAP_SEC}초 · 원본 wav `anchor_v2_11cuts_full.wav`({assembled.get('seconds')}초)도 함께 둔다.", ""]
        else:
            L += [f"- 통합 파일 실패: {assembled.get('error') or assembled.get('mp3_error')}", ""]
    else:
        L += ["- 아직 만들지 않았다(`--assemble`).", ""]
    L += ["## 8) 한계·남은 일", "",
          "1. 컷별 표본은 1개(재합성은 실패 컷만)다. F0·속도의 오차범위를 말할 수 없다 — 같은 컷을 여러 번 뽑은 분포가 아니다.",
          "2. 이 결과는 **lab 검증**이다. 운영 파이프라인(`ECON_TTS_SPEED`·`make_voice` 경로)은 바꾸지 않았다 — "
          "연결은 다음 작업에서 잠근 원본·manifest 를 읽어 쓰는 방식으로 한다.",
          "3. 참조 음성은 VoiceDesign(Apache-2.0)으로 만든 가상 음성이다. 실존 아나운서 음성은 쓰지 않았다(#205 선).",
          "4. STT 게이트는 받아쓰기 일치만 본다. 억양·감정의 좋고 나쁨은 청취로 판단해야 한다.", ""]
    L += ["## 9) 파일", ""]
    for r in rows:
        L.append(f"- `{r['id']}` {r.get('label')}: `{Path(r['wav']).name if r.get('wav') else '-'}` "
                 f"{(r.get('metrics') or {}).get('seconds')}초 · "
                 f"`{(Path(r['mp3']).name if r.get('mp3') else '-')}`{' · 통과' if r.get('locked') else ' · 실패'}")
    L += [f"- 설정: `{_rel(CONFIG_PATH)}`", f"- 컷 잠금: `{_rel(MANIFEST_PATH)}`",
          f"- 드라이브: `shorts-queue/rendered/{'/'.join(DRIVE_SUBDIR[1:])}/`", ""]
    return "\n".join(L)


def write_report(rep: dict, work=None, assembled: dict | None = None) -> str:
    work = Path(work or DEFAULT_WORK)
    md = report_md(rep, assembled)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(md, encoding="utf-8")
    try:
        work.mkdir(parents=True, exist_ok=True)
        work.joinpath("report.md").write_text(md, encoding="utf-8")
        work.joinpath("result.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2,
                                                           default=str), encoding="utf-8")
    except OSError:
        pass
    return str(REPORT_PATH)


def publish_files(work=None) -> list:
    """드라이브로 올릴 목록 — 통과 컷 wav·mp3, 통합 파일, 리포트·설정·manifest, 잠근 원본."""
    work = Path(work or DEFAULT_WORK)
    try:
        man = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.is_file() else {}
    except (OSError, ValueError):
        man = {}
    files = [c.get("wav") for c in man.get("cuts") or [] if c.get("locked")]
    files += [c.get("mp3") for c in man.get("cuts") or [] if c.get("locked")]
    files += [work / "anchor_v2_11cuts_full.wav", work / "anchor_v2_11cuts_full.mp3",
              REPORT_PATH, CONFIG_PATH, MANIFEST_PATH, LOCK_DIR / LOCK_NAME]
    return [f for f in files if f and Path(f).is_file()]


def run_all(upload: bool = False, max_retry: int = MAX_RETRY, force: bool = False) -> dict:
    """lock → ensure → synth(11컷) → assemble → 리포트 → (upload)."""
    out: dict = {"lock": lock(force=force)}
    if not out["lock"].get("ok"):
        out["ok"] = False
        return out
    rep = synth_and_verify(max_retry=max_retry, force=force)
    out["synth"] = rep
    asm = assemble() if rep.get("rows") else {"ok": False, "error": rep.get("error")}
    out["assemble"] = asm
    out["report"] = write_report(rep, assembled=asm)
    if upload:
        out["drive"] = publish(publish_files())
    out["ok"] = bool(rep.get("ok")) and bool(asm.get("ok"))
    return out


# ---------------------------------------------------------------- selftest
def _tone_wav(path: Path, freq: float = 200.0, sec: float = 1.0, sr: int = 24000) -> Path:
    import math
    frames = array("h", (int(6000 * math.sin(2 * math.pi * freq * i / sr)) for i in range(int(sr * sec))))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(frames.tobytes())
    return path


def _trim_selftest(tmp: Path) -> dict:
    """가짜 3컷(앞 0.5초·뒤 1.0초 무음 패딩 + 톤 1초)으로 트림·gap·파일명 분기를 본다."""
    global MANIFEST_PATH
    res: dict = {}
    cuts = []
    for i in range(1, 4):
        p = tmp / "trimsrc" / f"c{i}.wav"
        p.parent.mkdir(parents=True, exist_ok=True)
        sr = 24000
        import math as _m
        tone = array("h", (int(6000 * _m.sin(2 * _m.pi * 200 * k / sr)) for k in range(sr)))
        pad_a, pad_b = array("h", [0] * (sr // 2)), array("h", [0] * sr)
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes((pad_a + tone + pad_b).tobytes())
        cuts.append({"id": f"b{i:02d}", "locked": True, "wav": str(p)})
    man = tmp / "trim_manifest.json"
    man.write_text(json.dumps({"cuts": cuts}), encoding="utf-8")
    old = MANIFEST_PATH
    MANIFEST_PATH = man
    try:
        work = tmp / "trimwork"
        r = assemble(work, trim=True, gap=0.30, out_name="t_trim")
        raw = assemble(work, trim=False, out_name="t_raw")
        guard = assemble(work, trim=True)
        res["트림 앞뒤 패딩 제거"] = bool(r.get("ok")) and all(0.95 <= x["after"] <= 1.2 for x in r["cut_rows"])             and all(x["before"] >= 2.4 for x in r["cut_rows"])
        res["트림 gap 0.30 적용"] = bool(r.get("ok")) and abs(r["seconds"] - (r["cuts_sum_sec"] + 0.60)) < 0.08
        res["무트림은 gap 0.35·원본 길이"] = bool(raw.get("ok")) and abs(raw["seconds"] - (3 * 2.5 + 0.70)) < 0.08
        res["파일명 분기"] = (Path(r["wav"]).name == "t_trim.wav" and Path(raw["wav"]).name == "t_raw.wav"
                              and Path(r["wav"]).is_file())
        res["트림은 out-name 없으면 거부"] = guard.get("ok") is False and "out-name" in (guard.get("error") or "")
    finally:
        MANIFEST_PATH = old
    return res


def selftest() -> bool:
    from studio.tools.anchor_tone_v2_lab import measure_voice  # 실측기 존재 확인
    res: dict = {}
    res["컷 11개"] = len(CUTS) == 11 and [c["id"] for c in CUTS] == [f"b{i:02d}" for i in range(1, 12)]
    res["spoken 숫자·기호 없음"] = all(not any(ch in c["spoken"] for ch in SPOKEN_FORBIDDEN) for c in CUTS)
    res["orig 에는 숫자 있음"] = sum(1 for c in CUTS if any(ch.isdigit() for ch in c["orig"])) >= 6
    res["참조 대본 고정"] = REF_TEXT == "경제 소식입니다. 오전 국내 주요지수는 안정적인 흐름으로 거래를 시작했습니다."
    res["잠금 이름·시드"] = SELECTED_NAME == "candidate_4_seed202_pause" and SELECTED_SEED == 202
    res["Base 모델"] = MODEL_ID == "Qwen/Qwen3-TTS-12Hz-1.7B-Base" and MODEL_LICENSE == "apache-2.0"
    res["샘플링 = #206"] = SAMPLING == vd.SAMPLING and "temperature" in SAMPLING
    res["프롬프트에 실명 없음"] = not any(w in SELECTED_PROMPT.lower() for w in vd.FORBIDDEN_PROMPT_WORDS)
    good = all(vd.judge(c, c["orig"])["pass"] and vd.judge(c, c["spoken"])["pass"] for c in CUTS)
    res["11컷 게이트 통과(같은 문장)"] = good
    bad = vd.judge(CUTS[2], CUTS[2]["spoken"].replace("구십오", "오십오"))
    res["숫자 바꾸면 실패"] = bad["pass"] is False and bad["number_violations"]
    res["빈 STT 실패"] = vd.judge(CUTS[0], "")["pass"] is False
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        items = cut_items(tmp, attempt=2, only={"b01", "b03"})
        jobs = json.loads(write_jobs(tmp, items, "j.json").read_text(encoding="utf-8"))
        by_out = {Path(i["out"]).name: i for i in jobs["items"]}
        res["jobs 참조 음성·대본"] = (jobs["ref_audio"].endswith(LOCK_NAME) and jobs["ref_text"] == REF_TEXT
                                     and jobs["x_vector_only_mode"] is False)
        res["재합성 seed +1"] = by_out["anchor_v2_b01_try2.wav"]["seed"] == SELECTED_SEED + SEED_STEP
        res["jobs 항목 2개"] = len(jobs["items"]) == 2 and "id" not in jobs["items"][0]
        w = _tone_wav(tmp / "t.wav", 200.0, 2.0)
        m = measure_voice(w, CUTS[0]["spoken"])
        res["F0 실측 동작"] = (m.get("f0") or {}).get("median") is not None
        rows = [{"id": f"b{i:02d}", "f0_median": 200.0 + (0 if i < 11 else 60.0)} for i in range(1, 12)]
        f = f0_consistency(rows, 197.5)
        res["F0 일관성 계산"] = (f["median"] == 200.0 and len(f["flagged"]) == 1 and f["ok"] is False
                                 and f["delta_vs_anchor"]["b01"] == 2.5)
        rows2 = [{"id": f"b{i:02d}", "f0_median": 200.0 + (i % 3)} for i in range(1, 12)]
        res["F0 일관이면 ok"] = f0_consistency(rows2, 197.5)["ok"] is True
        res.update(_trim_selftest(tmp))
        res["manifest 스키마"] = MANIFEST_SCHEMA.startswith("anchor_v2") and report_md({}).startswith("# anchor_v2")
    for k, v in res.items():
        print(f"  {'OK' if v else 'NG'} {k}")
    ok = all(res.values())
    print("SELFTEST 통과" if ok else "SELFTEST 실패")
    return ok


# ---------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--lock", action="store_true", help="후보 B 를 anchor_v2 로 잠근다")
    ap.add_argument("--ensure-model", action="store_true", help="Base 가중치 확인(없으면 내려받는다)")
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--synth", action="store_true", help="11컷 복제 합성 + F0 + STT 게이트")
    ap.add_argument("--assemble", action="store_true", help="11컷 -20 LUFS 통합 미리듣기")
    ap.add_argument("--trim", action="store_true", help="(--assemble) 컷마다 앞뒤 무음을 운영과 같은 필터로 자른다")
    ap.add_argument("--gap", type=float, default=None, help="(--assemble) 컷 사이 무음 초(트림 기본 0.30, 무트림 0.35)")
    ap.add_argument("--atempo", type=float, default=None, help="(--assemble --trim) 트림 뒤 배속, 예 1.17")
    ap.add_argument("--out-name", default=None, help="(--assemble) work 아래 저장 이름(확장자 없이)")
    ap.add_argument("--publish", action="store_true", help="이미 만든 컷·통합 파일·리포트를 드라이브로 복사")
    ap.add_argument("--all", action="store_true", help="lock → synth → assemble → 리포트")
    ap.add_argument("--upload", action="store_true", help="드라이브 voice_design_v2_locked 로 복사")
    ap.add_argument("--max-retry", type=int, default=MAX_RETRY)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--work", default=None)
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    if a.ensure_model:
        st = ensure_model(download=not a.no_download)
        print(json.dumps(st, ensure_ascii=False))
        return 0 if st.get("ok") else 1
    if a.all:
        out = run_all(upload=a.upload, max_retry=a.max_retry, force=a.force)
        print(json.dumps({"ok": out.get("ok"), "lock": {k: out["lock"].get(k) for k in ("ok", "error", "sha256")},
                          "summary": (out.get("synth") or {}).get("summary"),
                          "f0": (out.get("synth") or {}).get("f0"),
                          "assemble": {k: out.get("assemble", {}).get(k) for k in ("ok", "cuts", "mp3_seconds", "lufs")},
                          "drive": out.get("drive")}, ensure_ascii=False, indent=1))
        return 0 if out.get("ok") else 1
    rc = 0
    if a.lock:
        rep = lock(force=a.force)
        print(json.dumps({k: rep.get(k) for k in ("ok", "error", "sha256", "sha256_source", "locked_path", "config")},
                         ensure_ascii=False, indent=1))
        rc |= 0 if rep.get("ok") else 1
    if a.synth:
        rep = synth_and_verify(a.work, a.max_retry, a.force)
        print(json.dumps({"ok": rep.get("ok"), "error": rep.get("error"), "summary": rep.get("summary"),
                          "f0": {k: rep["f0"].get(k) for k in ("anchor_hz", "median", "min", "max", "stdev", "ok")}
                          if rep.get("f0") else None,
                          "manifest": rep.get("manifest"), "report": rep.get("report")}, ensure_ascii=False, indent=1))
        for r in rep.get("rows") or []:
            print(f"  {'PASS' if r.get('locked') else 'FAIL'} {r['id']} try{r.get('attempt')} "
                  f"F0 {r.get('f0_median')}Hz CER {(r.get('gate') or {}).get('cer')} heard={r.get('heard')}")
        rc |= 0 if rep.get("ok") else 1
    if a.assemble:
        asm = assemble(a.work, trim=a.trim, gap=a.gap, atempo=a.atempo, out_name=a.out_name)
        print(json.dumps(asm, ensure_ascii=False, indent=1))
        if asm.get("ok") and not a.trim and REPORT_PATH.is_file():   # 트림 모드는 #209 리포트를 건드리지 않는다
            try:
                rep = json.loads((Path(a.work or DEFAULT_WORK) / "result.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                rep = {}
            write_report(rep, a.work, assembled=asm)
        rc |= 0 if asm.get("ok") else 1
    if a.publish:
        print(json.dumps(publish(publish_files(a.work)), ensure_ascii=False, indent=1))
    if not (a.lock or a.synth or a.assemble or a.all or a.ensure_model or a.publish):
        ap.print_help()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
