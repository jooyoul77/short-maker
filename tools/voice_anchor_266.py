r"""#266 경제(`숫자로 읽는 세상`) 전담 여자 아나운서 후보 음성 4종 — 오디오만, 렌더 없음.

운영 파이프라인 코드는 건드리지 않는다. 이 스크립트는 후보 mp3/README 만 만든다(렌더·업로드·유튜브 없음).

    studio\.venv\Scripts\python.exe tools\voice_anchor_266.py --out rendered\voice_anchor_266 --drive
    studio\.venv\Scripts\python.exe tools\voice_anchor_266.py --out work\266_smoke --force-edge   (GPU 없이 점검)

후보 4종 (대본은 #265 와 같은 경제 15초 문장 하나 — 네 후보를 같은 문장·같은 마스터로 비교한다)
  1_voicedesign_anchor30_s401  Qwen3-TTS VoiceDesign(seed 401) — 글로 설명해 **새로 만든** 30대 여성 메인 앵커
  2_voicedesign_anchor30_s402  같은 설명·seed 402 — 같은 설명의 다른 표본(두 장 중 고르기)
  3_sohee_newsfirm_pitch       Qwen3-TTS Sohee + 메인 앵커 지시 + 1.15배 + 피치 +2.5%
  4_sunhi_edge_anchor          Edge TTS SunHi +15% · +3Hz — GPU 없이 도는 대조군

원칙(#265 실패에서 배운 것)
  · 실존 인물 음성 복제·모사 금지. VoiceDesign 은 instruct 문장만으로 음성을 만들고 참조 음성·화자 임베딩을 쓰지 않는다
    (Apache-2.0, 상업 이용 가능).
  · "같은 음성에서 파생"이라고 적은 파일은 **한 번의 합성 결과**에서 처리만 달리해 만든다(#265 A3·B4 는 따로 합성돼
    '같은 음성 + 보정' 비교가 아니었고 길이·음량이 어긋났다).
  · 네 후보 모두 **같은 마스터 체인**(-14 LUFS·3.2k/5.2k 명료도)을 씌워 목소리 차이만 비교한다.
  · 앞무음은 PCM 샘플 단위로 잘라 0.00초를 보장한다(silenceremove 는 0.0초 시작을 보장하지 못했다 — #265 실측).
  · 같은 대본인데 길이가 크게 다르면(잘린 합성) README 에 '길이 확인 필요'로 표시하고 수치를 지어내지 않는다.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
import wave
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FF = shutil.which("ffmpeg") or "ffmpeg"
FP = shutil.which("ffprobe") or "ffprobe"
SR = 48000

# ---------------------------------------------------------------- 대본 (#265 와 동일)
ECON_DISPLAY = ("미국 10년물 국채 금리가 4.88%까지 올랐는데, 유가는 오히려 7% 넘게 급락했습니다. "
                "이유는 단 하나, 공급 과잉 우려 때문입니다.")
ECON_SPOKEN = ("미국 십 년물 국채 금리가 사점 팔팔 퍼센트까지 올랐는데, 유가는 오히려 칠 퍼센트 넘게 급락했습니다. "
               "이유는 단 하나, 공급 과잉 우려 때문입니다.")

# ---------------------------------------------------------------- 목소리 지시
# 실존 인물 이름 금지. VoiceDesign 은 이 영어 한 문장만 instruct 로 넣는다(#206 규칙).
ANCHOR_PROMPT_EN = ("A Korean woman in her thirties, main evening news anchor, clear and powerful voice, "
                    "strong steady projection, crisp consonants, decisive sentence endings, "
                    "emphatic on numbers, professional and confident, not breathy, not sleepy, "
                    "not whispery, no drawn-out vowels, no long pauses")
NEWS_MAIN = ("한국 메인 뉴스 여자 앵커가 속보를 전하는 것처럼 또렷하고 힘 있게, 첫 음절부터 단단하게 붙여서, "
             "문장 끝을 단정하게 내리고, 핵심 숫자는 또박또박 강조해서")
FORBIDDEN = ("서연", "seoyeon", "조수빈", "김주하", "한민용", "김주아", "주아")

# ---------------------------------------------------------------- 마스터 (네 후보 공통 = 앵커 체인)
ANCHOR_MASTER = ("highpass=f=90,"
                 "equalizer=f=180:t=q:w=1.2:g=1.5,"
                 "equalizer=f=3200:t=q:w=1.4:g=3.0,"
                 "equalizer=f=5200:t=q:w=1.6:g=2.0,"
                 "equalizer=f=900:t=q:w=1.2:g=-1.5,"
                 "acompressor=threshold=-20dB:ratio=4:attack=5:release=100,"
                 "loudnorm=I=-14:TP=-1.5:LRA=6")

SPECS = (
    dict(id="1_voicedesign_anchor30_s401", engine="voicedesign", seed=401,
         setting="VoiceDesign · 30대 여성 메인 앵커 지시 · seed 401"),
    dict(id="2_voicedesign_anchor30_s402", engine="voicedesign", seed=402,
         setting="VoiceDesign · 같은 지시 · seed 402 (같은 설명의 다른 표본)"),
    dict(id="3_sohee_newsfirm_pitch", engine="sohee", tempo=1.15, pitch=1.025,
         setting="Sohee + 메인 앵커 지시 · 1.15배 · 피치 +2.5%"),
    dict(id="4_sunhi_edge_anchor", engine="edge", rate="+15%", pitch_hz="+3Hz",
         setting="Edge SunHi · +15% · +3Hz (GPU 없는 대조군)"),
)
# 같은 대본·같은 속도 기준 기대 길이(초). VoiceDesign 두 표본은 서로 15% 안이어야 한다.
EXPECTED_SEC = (7.0, 16.0)
PAIR_TOLERANCE = 0.15


def log(msg: str) -> None:
    print(msg, flush=True)


def run(cmd: list[str], timeout: int = 1800) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"{Path(cmd[0]).name} 실패: {((r.stderr or '') + (r.stdout or '')).strip()[:400]}")
    return r


# ---------------------------------------------------------------- ffmpeg 분석
def dur(p: Path) -> float:
    r = run([FP, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)])
    return round(float((r.stdout or "0").strip() or 0), 3)


def lufs(p: Path) -> dict:
    r = subprocess.run([FF, "-hide_banner", "-i", str(p), "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m:
        return {}
    d = json.loads(m.group(0))
    return {"lufs": round(float(d["input_i"]), 2), "true_peak": round(float(d["input_tp"]), 2),
            "lra": round(float(d["input_lra"]), 2)}


def peak_of(p: Path, end: float | None = None) -> float | None:
    af = "astats=metadata=1:reset=0" if end is None else f"atrim=0:{end},astats=metadata=1:reset=0"
    r = subprocess.run([FF, "-hide_banner", "-i", str(p), "-af", af, "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    vals = re.findall(r"Peak level dB:\s*(-?[\d.]+|-inf)", r.stderr or "")
    if not vals:
        return None
    v = vals[-1]
    return None if v == "-inf" else round(float(v), 2)


def lead_silence(p: Path, threshold_db: float = -45.0) -> float:
    """앞 무음 길이(초). 파일이 0.0초부터 소리면 0.0."""
    r = subprocess.run([FF, "-hide_banner", "-i", str(p), "-af",
                        f"silencedetect=n={threshold_db}dB:d=0.01", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    starts = [(float(a), float(b)) for a, b in
              re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+)", r.stderr or "", re.S)]
    if not starts:
        return 0.0
    a, b = starts[0]
    return round(b, 3) if a < 0.02 else 0.0


def pace_of(p: Path, chars: int) -> dict:
    """8ms RMS 로 쉼·속도(음절/분)를 잰다 — numpy 없이 돈다(anchor_voice_lab.measure 와 같은 방식)."""
    with wave.open(str(p)) as w:
        if w.getsampwidth() != 2:
            return {}
        hz, ch = w.getframerate(), w.getnchannels()
        pcm = array("h", w.readframes(w.getnframes()))
    if ch > 1:
        pcm = pcm[::ch]
    if not pcm:
        return {}
    seconds = len(pcm) / hz
    step = max(1, int(hz * 0.008))
    limit = 32768 * 10 ** (-45.0 / 20)
    pauses, start = [], None
    for at in range(0, len(pcm) + step, step):
        block = pcm[at:at + step]
        quiet = bool(block) and (sum(x * x for x in block) / len(block)) ** 0.5 < limit
        if quiet and start is None:
            start = at / hz
        elif not quiet and start is not None:
            end = min(at, len(pcm)) / hz
            if end - start >= 0.12:
                pauses.append({"start": round(start, 3), "end": round(end, 3)})
            start = None
    pause_sec = sum(p["end"] - p["start"] for p in pauses)
    return {"seconds": round(seconds, 3),
            "syllables_per_min": round(chars / seconds * 60, 1) if seconds else None,
            "pause_sec": round(pause_sec, 3),
            "silence_ratio": round(pause_sec / seconds, 3) if seconds else None}


def f0_median(p: Path, fmin: float = 70.0, fmax: float = 400.0) -> float | None:
    """자기상관 F0 중앙값. numpy 가 없으면 None(수치를 지어내지 않는다)."""
    try:
        import numpy as np
    except ImportError:
        return None
    raw = subprocess.run([FF, "-v", "error", "-i", str(p), "-ar", "16000", "-ac", "1", "-f", "f32le", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(raw, dtype="float32").astype("float64")
    win, hop = int(0.04 * 16000), int(0.01 * 16000)
    lo, hi = int(16000 / fmax), int(16000 / fmin)
    if len(x) < win:
        return None
    gate = 0.1 * float(np.sqrt(np.mean(x ** 2)))
    vals = []
    for i in range(0, len(x) - win + 1, hop):
        fr = x[i:i + win] - x[i:i + win].mean()
        if float(np.sqrt(np.mean(fr ** 2))) < max(gate, 1e-4):
            continue
        ac = np.correlate(fr, fr, mode="full")[win - 1:]
        if ac[0] <= 0:
            continue
        lag = lo + int(np.argmax(ac[lo:hi]))
        if ac[lag] / ac[0] > 0.45:
            vals.append(16000 / lag)
    return round(float(np.median(vals)), 1) if vals else None


# ---------------------------------------------------------------- 합성
def edge_tts(text: str, out_mp3: Path, voice: str = "ko-KR-SunHiNeural", rate: str = "+15%",
             pitch_hz: str = "+0Hz") -> None:
    import edge_tts
    for k in range(1, 4):
        try:
            asyncio.run(edge_tts.Communicate(text, voice, rate=rate, pitch=pitch_hz).save(str(out_mp3)))
            if out_mp3.exists() and out_mp3.stat().st_size > 1000:
                return
        except Exception as e:  # noqa: BLE001
            if k == 3:
                raise RuntimeError(f"edge-tts 실패: {type(e).__name__}: {e}") from e
            time.sleep(2)


def voicedesign_batch(work: Path, specs, force: bool) -> dict:
    """tools/qwen3_tts_voice_design_worker.py 한 번 호출(모델 1회 로드)."""
    from studio.tools import voice_design_lab as vdl
    jobs = {"language": "Korean", "instruct": ANCHOR_PROMPT_EN, "sampling": vdl.SAMPLING,
            "items": [{"text": ECON_SPOKEN, "out": str(work / f"{s['id']}.wav"), "seed": s["seed"]}
                      for s in specs]}
    p = work / "voicedesign_jobs.json"
    p.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    ok, logtxt = vdl.synth(p, force=force)
    return {"ok": ok, "log": (logtxt or "")[-1200:]}


def sohee_batch(work: Path, spec: dict, force: bool) -> dict:
    """tools/qwen3_tts_batch_worker.py — Sohee 한 문장."""
    py = ROOT / "tts_venv" / "Scripts" / "python.exe"
    worker = ROOT / "tools" / "qwen3_tts_batch_worker.py"
    if not py.exists() or not worker.exists():
        return {"ok": False, "error": f"tts_venv/배치워커 없음({py})"}
    jobs = {"speaker": "Sohee", "language": "Korean", "instruct": NEWS_MAIN,
            "items": [{"text": ECON_SPOKEN, "out": str(work / f"{spec['id']}_raw.wav")}]}
    p = work / "sohee_jobs.json"
    p.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
    cmd = [str(py), str(worker), "--jobs", str(p)]
    if force:
        cmd.append("--force")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    last = next((ln for ln in reversed((r.stdout or "").splitlines()) if ln.startswith("RESULT")), "")
    try:
        info = json.loads(last[7:])
    except Exception:  # noqa: BLE001
        info = {"ok": False, "error": ((r.stderr or "") + (r.stdout or ""))[-400:]}
    info["returncode"] = r.returncode
    return info


# ---------------------------------------------------------------- 후처리
def to_wav(src: Path, out: Path) -> None:
    run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-ar", str(SR), "-ac", "1",
         "-c:a", "pcm_s16le", str(out)])


def speed_pitch(wav: Path, out: Path, tempo: float = 1.0, pitch: float = 1.0) -> None:
    """atempo(속도) + 선택적 피치(asetrate 왕복). 피치만큼 생긴 속도 차이는 atempo 로 되돌린다."""
    parts = []
    at = tempo
    if abs(pitch - 1.0) > 1e-6:
        parts += [f"asetrate={int(SR * pitch)}", f"aresample={SR}"]
        at = tempo / pitch
    if abs(at - 1.0) > 1e-6:
        parts.append(f"atempo={min(max(at, 0.5), 2.0):.4f}")
    af = ",".join(parts) or "anull"
    run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav), "-af", af,
         "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(out)])


def trim_edges(wav: Path, keep_lead_ms: float = 1.0, keep_tail_ms: float = 80.0,
               threshold_db: float = -45.0) -> dict:
    """앞뒤 무음을 **샘플 단위로** 정확히 자른다(16bit 모노 48k PCM 전제)."""
    with wave.open(str(wav), "rb") as w:
        nch, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        if nch != 1 or width != 2:
            raise ValueError("16bit 모노 wav 아님")
        data = array("h")
        data.frombytes(w.readframes(w.getnframes()))
    limit = int(32768 * (10 ** (threshold_db / 20)))
    first = next((i for i, v in enumerate(data) if abs(v) > limit), 0)
    last = next((i for i in range(len(data) - 1, -1, -1) if abs(data[i]) > limit), len(data) - 1)
    a = max(0, first - int(rate * keep_lead_ms / 1000))
    b = min(len(data), last + int(rate * keep_tail_ms / 1000))
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data[a:b].tobytes())
    return {"before_sec": round(len(data) / rate, 3), "after_sec": round((b - a) / rate, 3),
            "lead_ms": round((first - a) / rate * 1000, 1)}


def master(wav: Path) -> None:
    tmp = wav.with_name(wav.stem + "_m.wav")
    run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav), "-af", ANCHOR_MASTER,
         "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(tmp)])
    tmp.replace(wav)


def to_mp3(wav: Path, mp3: Path) -> None:
    run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav), "-c:a", "libmp3lame", "-b:a", "192k",
         "-ar", str(SR), str(mp3)])


# ---------------------------------------------------------------- README
GUIDE = {
    "1_voicedesign_anchor30_s401": "VoiceDesign 으로 **새로 만든** 30대 여성 메인 앵커(seed 401). 기존 소희와 음색이 아예 다르다.",
    "2_voicedesign_anchor30_s402": "위와 같은 설명의 다른 표본(seed 402). 1번과 취향으로 고르면 된다.",
    "3_sohee_newsfirm_pitch": "지금 쓰는 소희에 '메인 앵커' 지시 + 1.15배 + 피치 +2.5%. 음색은 같고 발성만 바꾼 비교군.",
    "4_sunhi_edge_anchor": "GPU 없이 도는 Edge TTS 대조군. 목소리 결이 다르다는 것만 확인용.",
}


def write_readme(out: Path, rep: dict) -> Path:
    def eng(name: str) -> str:
        st = rep["engines"].get(name) or {}
        if rep.get("force_edge"):
            return "점검 실행(--force-edge) → edge 대체"
        if st.get("skipped"):
            return "이번 실행에서 생략(--only)"
        return "OK" if st.get("ok") else "실패 → edge 대체"

    leads = ", ".join(f"{x['file'].split('_')[0]}={x['lead_silence']}s" for x in rep["samples"] if x.get("file"))
    lines = ["# #266 경제 채널 여자 아나운서 후보 4종", "",
             f"생성 {rep['generated']} · VoiceDesign {eng('voicedesign')} · Sohee {eng('sohee')}", "",
             "## 듣는 순서", "1. `1` → `2` (VoiceDesign 으로 새로 만든 앵커 두 표본 — 음색이 다르다)",
             "2. `3` (지금 소희 + 메인 앵커 지시·피치) — 기존 톤에서 얼마나 갈 수 있는지",
             "3. `4` (Edge 대조군) — GPU 없는 목소리와 비교용", "",
             "## 파일", "| 파일 | 엔진 | 설정 | 길이 | 앞무음 | LUFS | 피크 | F0 | 음절/분 | 길이 판정 |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for s in rep["samples"]:
        lines.append(f"| {s['file']} | {s['engine']} | {s['setting']} | {s['seconds']}s | {s['lead_silence']}s | "
                     f"{s['lufs']} | {s['peak_dbfs']} | {s['f0_hz'] or '-'} | {s['syllables_per_min'] or '-'} | "
                     f"{s['length_check']} |")
    lines += ["", "## 각 파일이 뭘 보여주는지"]
    for s in rep["samples"]:
        lines.append(f"- **{s['file']}** — {GUIDE.get(s['id'], '')}")
    lines += ["", "## 대본(#265 와 같은 문장)", f"화면 표기: {ECON_DISPLAY}", f"TTS 읽기: {ECON_SPOKEN}", "",
              "## 목소리 지시", f"- VoiceDesign(영어 instruct): {ANCHOR_PROMPT_EN}",
              f"- Sohee(한국어 instruct): {NEWS_MAIN}",
              "- VoiceDesign 은 참조 음성·화자 임베딩·복제를 쓰지 않는다(설명만으로 새 음성 생성, Apache-2.0).",
              "  실존 아나운서 음성은 쓰지 않았다(#205 선).", "",
              "## 마스터링(네 후보 공통 = 앵커 체인)", f"`{ANCHOR_MASTER}`", "",
              "네 후보 모두 같은 마스터(-14 LUFS·3.2k/5.2k 명료도)를 씌웠다 — 음량이 아니라 **목소리 차이**만 비교한다.",
              "", "## 확인한 수치"]
    lines += [f"- 합성: VoiceDesign {eng('voicedesign')} · Sohee {eng('sohee')}",
              f"- 앞무음: {leads}",
              f"- 총 {len(rep['samples'])}개 · {rep['elapsed_sec']}초"]
    if rep.get("warnings"):
        lines += ["", "## 경고"] + [f"- {w}" for w in rep["warnings"]]
    lines += ["", "## 다음", "주열님이 1→2→3 순으로 듣고 1개를 고르시면, 그 seed(또는 지시)를 경제 채널 앵커로 잠근다.",
              "고른 뒤에는 11컷 전체로 STT·발음 검증을 한 번 더 돌린다(#209 방식).", ""]
    p = out / "README.txt"
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


# ---------------------------------------------------------------- 본체
def main() -> int:
    try:                                   # cp949 콘솔에서 한글 출력으로 죽지 않게
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    try:                                   # ffmpeg 가 PATH 에 없으면 winget 설치 경로를 붙인다
        from studio.pipeline.ffmpeg import ensure_tools
        ensure_tools()
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="rendered/voice_anchor_266")
    ap.add_argument("--only", default="all", choices=["all", "voicedesign", "sohee", "edge"])
    ap.add_argument("--drive", action="store_true", help="생성 뒤 드라이브 rendered/voice_anchor_266 로 복사")
    ap.add_argument("--force-edge", action="store_true", help="VoiceDesign·Sohee 자리를 edge 로 대신(점검용)")
    ap.add_argument("--force", action="store_true", help="이미 만든 wav 도 다시 합성")
    ap.add_argument("--no-download", action="store_true", help="VoiceDesign 가중치가 없어도 내려받지 않는다")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    work = out / "_raw"
    work.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    t0 = time.time()
    chars = len(re.sub(r"\s", "", ECON_SPOKEN))
    if any(w for w in FORBIDDEN if w.lower() in ANCHOR_PROMPT_EN.lower() or w in NEWS_MAIN):
        raise SystemExit("금지어(실존 인물 이름)가 지시 문장에 있습니다 — 지시를 고치세요.")

    # ---- 1) VoiceDesign
    v_specs = [s for s in SPECS if s["engine"] == "voicedesign"]
    vinfo = {"ok": False, "skipped": a.only not in ("all", "voicedesign")}
    if not vinfo["skipped"] and not a.force_edge:
        from studio.tools import voice_design_lab as vdl
        st = vdl.ensure_model(download=not a.no_download)
        log(f"[voicedesign] 모델 {st.get('dir')} weights={st.get('weights')} {st.get('gb')}GB")
        if st.get("ok"):
            log(f"[voicedesign] {len(v_specs)}문장 배치 합성…")
            vinfo = {**voicedesign_batch(work, v_specs, a.force), "skipped": False}
            log(f"[voicedesign] ok={vinfo['ok']} {str(vinfo.get('log') or '')[-160:]}")
        else:
            vinfo = {"ok": False, "skipped": False, "error": st.get("error") or "가중치 준비 실패"}
            warnings.append(f"VoiceDesign 가중치 준비 실패 → edge 대체: {str(vinfo['error'])[:160]}")

    # ---- 2) Sohee
    s_spec = next(s for s in SPECS if s["engine"] == "sohee")
    sinfo = {"ok": False, "skipped": a.only not in ("all", "sohee")}
    if not sinfo["skipped"] and not a.force_edge:
        py = ROOT / "tts_venv" / "Scripts" / "python.exe"
        log(f"[sohee] 합성…")
        sinfo = {**sohee_batch(work, s_spec, a.force), "skipped": False}
        log(f"[sohee] ok={sinfo.get('ok')} {str(sinfo.get('error') or '')[:160]}")
        if not sinfo.get("ok"):
            warnings.append(f"Sohee 합성 실패 → edge 대체: {str(sinfo.get('error'))[:160]}")

    # ---- 3) 조립
    rows = []
    for i, s in enumerate(SPECS):
        sid = s["id"]
        if a.only != "all" and s["engine"] != a.only:
            continue
        raw_out = work / f"{sid}_src.wav"
        engine = {"voicedesign": "qwen3_tts_voicedesign", "sohee": "qwen3_tts_sohee", "edge": "edge SunHi"}[s["engine"]]
        fallback = False
        ok = True
        try:
            if s["engine"] == "voicedesign":
                src = work / f"{sid}.wav"
                if not (vinfo.get("ok") and src.is_file()):
                    raise RuntimeError("voice design 합성 실패")
                to_wav(src, raw_out)
            elif s["engine"] == "sohee":
                src = work / f"{sid}_raw.wav"
                if not (sinfo.get("ok") and src.is_file()):
                    raise RuntimeError("sohee 합성 실패")
                to_wav(src, raw_out)
            else:
                mp3 = work / f"{sid}_edge.mp3"
                edge_tts(ECON_SPOKEN, mp3, rate=s.get("rate", "+15%"), pitch_hz=s.get("pitch_hz", "+3Hz"))
                to_wav(mp3, raw_out)
        except Exception as e:  # noqa: BLE001 — 한 후보 실패가 전체를 멈추지 않는다
            ok, fallback, engine = False, True, "edge SunHi(대체)"
            warnings.append(f"{sid}: {type(e).__name__}: {str(e)[:160]} → edge 로 대체 생성")
            try:
                mp3 = work / f"{sid}_fallback.mp3"
                rates = {"1_voicedesign_anchor30_s401": "+12%", "2_voicedesign_anchor30_s402": "+12%",
                         "3_sohee_newsfirm_pitch": "+0%"}
                edge_tts(ECON_SPOKEN, mp3, rate=rates.get(sid, "+15%"), pitch_hz="+3Hz")
                to_wav(mp3, raw_out)
            except Exception as e2:  # noqa: BLE001
                log(f"[{sid}] 대체 생성도 실패: {e2}")
                rows.append({"id": sid, "file": "-", "engine": engine, "setting": s["setting"], "seconds": None,
                             "lead_silence": None, "lufs": None, "peak_dbfs": None, "f0_hz": None,
                             "syllables_per_min": None, "length_check": "실패", "ok": False})
                continue
        # 속도·피치(소희만) → 샘플 단위 앞무음 0.00초 → 마스터
        spd = work / f"{sid}_spd.wav"
        speed_pitch(raw_out, spd, tempo=float(s.get("tempo", 1.0)), pitch=float(s.get("pitch", 1.0)))
        tr = trim_edges(spd)
        master(spd)
        mp3 = out / f"{sid}.mp3"
        mp3.parent.mkdir(parents=True, exist_ok=True)
        to_mp3(spd, mp3)
        m = lufs(spd)
        pc = pace_of(spd, chars)
        rows.append({"id": sid, "file": mp3.name, "engine": engine, "setting": s["setting"],
                     "seconds": dur(spd), "lead_silence": lead_silence(spd), "lufs": m.get("lufs"),
                     "true_peak": m.get("true_peak"), "peak_dbfs": peak_of(spd),
                     "peak_head_67ms": peak_of(spd, 0.067), "f0_hz": f0_median(spd),
                     "syllables_per_min": pc.get("syllables_per_min"),
                     "pause_sec": pc.get("pause_sec"), "length_check": "확인", "trim": tr, "ok": True,
                     "fallback_to_edge": fallback})
        log(f"[{mp3.name}] {rows[-1]['seconds']}s 앞무음 {rows[-1]['lead_silence']}s LUFS {rows[-1]['lufs']} "
            f"피크 {rows[-1]['peak_dbfs']} F0 {rows[-1]['f0_hz']} 음절/분 {rows[-1]['syllables_per_min']}")

    # ---- 4) 길이 점검 (같은 대본·같은 속도 → 두 VoiceDesign 표본은 서로 15% 안)
    live = [r for r in rows if r.get("ok")]
    for r in live:
        sec = r["seconds"] or 0
        if not (EXPECTED_SEC[0] <= sec <= EXPECTED_SEC[1]):
            r["length_check"] = f"기대 밖({EXPECTED_SEC[0]}~{EXPECTED_SEC[1]}s)"
            warnings.append(f"{r['file']}: 길이 {sec}s 가 기대 {EXPECTED_SEC[0]}~{EXPECTED_SEC[1]}s 밖 — 잘린 합성인지 들어보세요")
    vd = [r for r in live if r["id"].startswith(("1_", "2_"))]
    if len(vd) == 2:
        lo, hi = sorted(r["seconds"] for r in vd)
        if lo and hi / lo - 1 > PAIR_TOLERANCE:
            for r in vd:
                r["length_check"] = f"두 표본 차이 {round((hi / lo - 1) * 100)}%"
            warnings.append(f"VoiceDesign 두 표본 길이가 {lo}s / {hi}s 로 15% 넘게 다릅니다 — 한쪽이 잘렸을 수 있습니다")
    for r in live:
        if r["length_check"] == "확인":
            r["length_check"] = "정상"

    rep = {"schema": "voice_anchor_266_v1", "generated": time.strftime("%Y-%m-%d %H:%M"),
           "force_edge": bool(a.force_edge),
           "script": {"display": ECON_DISPLAY, "spoken": ECON_SPOKEN},
           "prompt": {"voicedesign_en": ANCHOR_PROMPT_EN, "sohee_ko": NEWS_MAIN},
           "master": ANCHOR_MASTER, "engines": {"voicedesign": vinfo, "sohee": sinfo},
           "samples": rows, "warnings": warnings, "elapsed_sec": round(time.time() - t0, 1)}
    (out / "samples.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    readme = write_readme(out, rep)
    if a.drive:
        try:
            from studio.tools import voice_design_lab as vdl
            files = [out / r["file"] for r in live] + [out / "samples.json", readme]
            pub = vdl.publish(files, sub=("rendered", "voice_anchor_266"))
            log(f"[drive] {pub.get('dir')} ← {len(pub.get('files') or [])}개 {'' if pub.get('ok') else pub.get('error')}")
        except Exception as e:  # noqa: BLE001
            log(f"[drive] 복사 실패: {type(e).__name__}: {str(e)[:160]}")
    log(json.dumps({"ok": len(live) == len([s for s in SPECS if a.only in ('all', s['engine'])]),
                    "files": len(live), "warnings": len(warnings)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
