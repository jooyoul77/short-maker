r"""#265 성우 톤 샘플 생성 — 리빙픽(쇼츠 톤) · 숫자로 읽는 세상(뉴스 앵커 톤) 비교용 오디오 7종.

운영 파이프라인 코드는 건드리지 않는다. 이 스크립트는 샘플 mp3/README 만 만든다(렌더·업로드 없음).

    studio\.venv\Scripts\python.exe tools\voice_tone_samples.py --out rendered\voice_samples_265 --drive
    studio\.venv\Scripts\python.exe tools\voice_tone_samples.py --out work\265_smoke --force-edge   (GPU 없이 점검)

- qwen 자리는 tts_venv 의 tools/qwen3_tts_batch_worker.py 로 한 번에 합성한다(모델 1회 로드).
- tts_venv 가 없거나 합성이 실패하면 edge-tts(ko-KR-SunHiNeural)로 대체하고 README 에 그 사실을 적는다.
- 임팩트안(B3/B4): 첫 문장을 훅 전용 지시로 따로 합성 → 마스터 뒤 앞 1.1초 +3.5dB·리미터 → 앞무음 0.00초.
- 앞무음은 FFmpeg silenceremove 가 start_silence 값에 따라 자르는 지점이 달라져(실측 0.005 → 0.81초 잔존)
  PCM 샘플 단위로 자른다(trim_edges).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]        # work/ 안에 두므로 저장소 루트
FF = shutil.which("ffmpeg") or "ffmpeg"
FP = shutil.which("ffprobe") or "ffprobe"
SR = 48000

# ---------------------------------------------------------------- 대본
ECON_DISPLAY = ("미국 10년물 국채 금리가 4.88%까지 올랐는데, 유가는 오히려 7% 넘게 급락했습니다. "
                "이유는 단 하나, 공급 과잉 우려 때문입니다.")
ECON_SPOKEN = ("미국 십 년물 국채 금리가 사점 팔팔 퍼센트까지 올랐는데, 유가는 오히려 칠 퍼센트 넘게 급락했습니다. "
               "이유는 단 하나, 공급 과잉 우려 때문입니다.")
LIVING_DISPLAY = ("설거지할 때마다 배 앞부분 다 젖죠? 이거 하나만 싱크대 앞에 붙이면 물 튐이 싹 사라집니다. "
                  "가격은 프로필 링크 22번에서 확인하세요.")
LIVING_SPOKEN = ("설거지할 때마다 배 앞부분 다 젖죠? 이거 하나만 싱크대 앞에 붙이면 물 튐이 싹 사라집니다. "
                 "가격은 프로필 링크 이십이 번에서 확인하세요.")
LIVING_HOOK = "설거지할 때마다 배 앞부분 다 젖죠?"
LIVING_BODY = "이거 하나만 싱크대 앞에 붙이면 물 튐이 싹 사라집니다. 가격은 프로필 링크 이십이 번에서 확인하세요."

# ---------------------------------------------------------------- 톤 지시
ECON_INSTRUCT = "차분하고 신뢰감 있는 경제 다큐 내레이터 톤으로, 또박또박 또렷하게, 숫자는 천천히"      # 운영값
NEWS_FIRM = ("속보를 전하는 한국 뉴스 아나운서처럼 또렷하고 단호하게, 문장 첫머리에 힘을 싣고 문장 끝을 단정하게 "
             "내려서, 핵심 숫자에 힘을 주어")
LIVING_INSTRUCT = "밝고 또렷한 홈쇼핑 아나운서 톤, 조금 빠르게"                                        # 운영값
LIVING_FAST = "밝고 발랄한 쇼츠 리뷰 진행자처럼 경쾌하게, 첫 문장부터 시청자에게 말을 거는 듯이"
HOOK_INSTRUCT = ("쇼츠 첫 문장을 치고 들어가는 훅으로, 아주 힘차고 단호하게, 첫 음절부터 최대 음량으로 시작해서 "
                 "빠르게 던지듯, 질문 끝을 살짝 올려서")

# ---------------------------------------------------------------- 마스터링 체인
MASTER = {
    # 운영 기본값(ai_gateway.audio_mastering.ANNOUNCER_FILTER 와 동일)
    "std": ("highpass=f=80,equalizer=f=200:t=q:w=1.2:g=2.5,equalizer=f=3500:t=q:w=1.5:g=3.0,"
            "acompressor=threshold=-18dB:ratio=3.5:attack=10:release=120,loudnorm=I=-14:TP=-1.5:LRA=7"),
    # 보정안: 저역 살짝 줄이고 3.2k·5.2k 명료도 강화 + 컴프 더 단단 + -13.5 LUFS
    "hot": ("highpass=f=90,equalizer=f=180:t=q:w=1.2:g=1.5,equalizer=f=3200:t=q:w=1.4:g=3.0,"
            "equalizer=f=5200:t=q:w=1.6:g=2.0,equalizer=f=900:t=q:w=1.2:g=-1.5,"
            "acompressor=threshold=-20dB:ratio=4:attack=5:release=100,loudnorm=I=-13.5:TP=-1.2:LRA=6"),
    # 임팩트안: 훅 뒤 +3.5dB 를 더하므로 마스터 목표를 -14.3 으로 낮춰 최종 -13.4 근처로 맞춘다
    "impact": ("highpass=f=90,equalizer=f=180:t=q:w=1.2:g=1.5,equalizer=f=3200:t=q:w=1.4:g=3.0,"
               "equalizer=f=5200:t=q:w=1.6:g=2.0,equalizer=f=900:t=q:w=1.2:g=-1.5,"
               "acompressor=threshold=-20dB:ratio=4:attack=5:release=100,loudnorm=I=-14.3:TP=-1.5:LRA=6"),
}

SPECS = [
    dict(id="A1_econ_default", script="econ", engine="qwen", instruct=ECON_INSTRUCT, tempo=1.17, master="std"),
    dict(id="A2_econ_newsfirm", script="econ", engine="qwen", instruct=NEWS_FIRM, tempo=1.15, master="std"),
    dict(id="A3_econ_newsfirm_hot", script="econ", engine="qwen", instruct=NEWS_FIRM, tempo=1.15,
         pitch=1.015, master="hot"),
    dict(id="B1_living_default", script="living", engine="qwen", instruct=LIVING_INSTRUCT, tempo=1.08, master="std"),
    dict(id="B2_living_sunhi_fast", script="living", engine="edge", rate="+20%", pitch_hz="+2Hz", master="std"),
    dict(id="B3_living_impact", script="living", engine="qwen", impact=True, master="impact"),
    dict(id="B4_living_impact_sfx", script="living", engine="qwen", impact=True, master="impact", sfx=True),
]


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} 실패: {r.stderr.strip()[:300]}")
    return r


def dur(p: Path) -> float:
    r = run([FP, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)])
    return round(float(r.stdout.strip() or 0), 3)


def lufs(p: Path) -> dict:
    r = subprocess.run([FF, "-hide_banner", "-i", str(p), "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m:
        return {}
    d = json.loads(m.group(0))
    return {"lufs": float(d["input_i"]), "true_peak": float(d["input_tp"]), "lra": float(d["input_lra"])}


def lead_silence(p: Path, threshold_db: float = -45.0) -> float:
    """앞 무음 길이(초). 파일이 0.0초부터 소리면 0.0."""
    r = subprocess.run([FF, "-hide_banner", "-i", str(p), "-af", f"silencedetect=n={threshold_db}dB:d=0.01",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    starts = [(float(a), float(b)) for a, b in re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+)",
                                                          r.stderr, re.S)]
    if not starts:
        return 0.0
    a, b = starts[0]
    return round(b, 3) if a < 0.02 else 0.0


def seg_lufs(p: Path, end: float) -> float | None:
    """앞 end 초 구간의 통합 음량 — 훅이 실제로 더 큰지 재는 용도."""
    r = subprocess.run([FF, "-hide_banner", "-i", str(p), "-af", f"atrim=0:{end},loudnorm=print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"\"input_i\" : \"(-?[\d.]+)\"", r.stderr)
    return float(m.group(1)) if m else None


# ---------------------------------------------------------------- 합성
def edge_tts(text: str, out_mp3: Path, voice: str, rate: str, pitch_hz: str = "+0Hz") -> None:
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


def qwen_batch(items: list[dict], work: Path) -> dict:
    """tts_venv 의 qwen3_tts_batch_worker 로 한 번에 합성. 실패/미설치면 ok=False."""
    py = ROOT / "tts_venv" / "Scripts" / "python.exe"
    worker = ROOT / "tools" / "qwen3_tts_batch_worker.py"
    if not py.exists() or not worker.exists():
        return {"ok": False, "error": f"tts_venv/배치워커 없음({py})"}
    jobs = work / "qwen_jobs.json"
    jobs.write_text(json.dumps({"speaker": "Sohee", "language": "Korean", "items": items}, ensure_ascii=False),
                    encoding="utf-8")
    p = subprocess.run([str(py), str(worker), "--jobs", str(jobs), "--force"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    last = next((ln for ln in reversed((p.stdout or "").splitlines()) if ln.startswith("RESULT")), "")
    try:
        info = json.loads(last[7:])
    except Exception:  # noqa: BLE001
        info = {"ok": False, "error": ((p.stderr or "") + (p.stdout or ""))[-400:]}
    info["returncode"] = p.returncode
    return info


# ---------------------------------------------------------------- 후처리
def to_wav(src: Path, out: Path) -> None:
    run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-ar", str(SR), "-ac", "1",
         "-c:a", "pcm_s16le", str(out)])


def eq_speed(at: float, pitch: float = 1.0) -> str:
    """atempo(속도) + 선택적 피치(asetrate 왕복)."""
    parts = []
    if abs(pitch - 1.0) > 1e-6:
        parts += [f"asetrate={int(SR * pitch)}", f"aresample={SR}"]
        at = at / pitch
    if abs(at - 1.0) > 1e-6:
        parts.append(f"atempo={min(max(at, 0.5), 2.0):.4f}")
    return ",".join(parts)


def trim_edges(wav: Path, keep_lead_ms: float, keep_tail_ms: float = 80.0, threshold_db: float = -45.0) -> dict:
    """앞뒤 무음을 **샘플 단위로** 정확히 자른다(FFmpeg silenceremove 는 start_silence 값에 따라
    자르는 지점이 달라져 0.0초 시작을 보장하지 못했다 — 실측). 16bit 모노 48k PCM 전제."""
    import array
    import wave
    with wave.open(str(wav), "rb") as w:
        nch, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        if nch != 1 or width != 2:
            raise ValueError("16bit 모노 wav 아님")
        data = array.array("h")
        data.frombytes(w.readframes(w.getnframes()))
    limit = int(32768 * (10 ** (threshold_db / 20)))     # -45dBFS ≈ 184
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


def assemble(parts: list[tuple[Path, float]], gap_ms: int, out: Path, tempo: float, pitch: float,
             master: str, lead_ms: float, hook_boost_db: float = 0.0) -> None:
    """parts=[(wav, gain_db)] → (선택)무음 → 속도·피치 → 샘플 단위 앞뒤 무음 정리 → 마스터링."""
    inputs, labels = [], []
    for i, (p, g) in enumerate(parts):
        inputs += ["-i", str(p)]
        labels.append(f"[{i}:a]volume={g}dB[p{i}]")
    gap = gap_ms / 1000
    n = len(parts)
    chain = ";".join(labels)
    if n > 1 and gap > 0:
        chain += f";anullsrc=r={SR}:cl=mono,atrim=0:{gap}[g]"
        order = "[p0][g]" + "".join(f"[p{i}]" for i in range(1, n))
        chain += f";{order}concat=n={n + 1}:v=0:a=1[cat]"
        src = "[cat]"
    else:
        order = "".join(f"[p{i}]" for i in range(n))
        chain += f";{order}concat=n={n}:v=0:a=1[cat]"
        src = "[cat]"
    sp = eq_speed(tempo, pitch)
    chain += f";{src}{sp}[o]" if sp else f";{src}anull[o]"
    pre = out.with_name(out.stem + "_sp.wav")
    run([FF, "-y", "-hide_banner", "-loglevel", "error", *inputs, "-filter_complex", chain,
         "-map", "[o]", "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(pre)])
    trim_edges(pre, keep_lead_ms=lead_ms, keep_tail_ms=80.0)
    run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", str(pre), "-af", MASTER[master],
         "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(out)])
    pre.unlink(missing_ok=True)
    if hook_boost_db:
        # 마스터링(loudnorm 동적 모드)이 훅 강조를 깎아서, 마스터 뒤 첫 1.1초만 한 번 더 올리고 리미터로 막는다
        boosted = out.with_name(out.stem + "_boost.wav")
        af = (f"volume=enable='lt(t,1.10)':volume={hook_boost_db}dB,"
              "alimiter=level_in=1:level=false:limit=0.891:attack=5:release=50")
        run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", str(out), "-af", af,
             "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(boosted)])
        os.replace(boosted, out)


def mix_sfx(voice: Path, sfx: Path, out: Path, gain_db: float = -16.0, delay_ms: int = 0) -> None:
    # 주의: aformat 으로 모노→스테레오 업믹하면 -3dB 가 깎인다(실측). pan 으로 복사해 레벨을 유지한다.
    fc = (f"[1:a]aformat=sample_rates={SR}:channel_layouts=stereo,volume={gain_db}dB,adelay={delay_ms}|{delay_ms}[s];"
          f"[0:a]aformat=sample_rates={SR},pan=stereo|c0=c0|c1=c0[v];[v][s]amix=inputs=2:duration=first:normalize=0,"
          "pan=mono|c0=c0,alimiter=level_in=1:level=false:limit=0.891:attack=3:release=40[a]")
    run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", str(voice), "-i", str(sfx),
         "-filter_complex", fc, "-map", "[a]", "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(out)])


def to_mp3(wav: Path, mp3: Path) -> None:
    run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav), "-c:a", "libmp3lame", "-b:a", "192k",
         "-ar", str(SR), str(mp3)])


def drive_dir() -> Path | None:
    """shorts-queue 폴더(워커와 같은 규칙: SHORTS_QUEUE → G:/내 드라이브/shorts-queue)."""
    try:
        from stats_longform.common import find_queue
        return find_queue()
    except Exception:  # noqa: BLE001
        import string
        cands = [Path(os.environ["SHORTS_QUEUE"])] if os.environ.get("SHORTS_QUEUE") else []
        cands += [Path(f"{c}:") / par / "shorts-queue" for c in string.ascii_uppercase
                  for par in ("내 드라이브", "My Drive")]
        return next((c for c in cands if c.is_dir()), None)


GUIDE = {
    "A1_econ_default": "경제 채널 운영값 그대로(Sohee + 차분한 다큐 지시 + 1.17배 + 표준 마스터). 비교의 기준선.",
    "A2_econ_newsfirm": "같은 문장을 김주아 아나운서풍 '뉴스 속보' 지시로. A1과 지시·속도만 다르다.",
    "A3_econ_newsfirm_hot": "A2 와 같은 합성음에 -13.5 LUFS·3.2k/5.2k 고역 명료도·살짝 빠른 피치 보정만 씌운 것. 음압·또렷함 차이만 듣는다.",
    "B1_living_default": "리빙픽 운영값(밝고 빠른 홈쇼핑 톤 + 1.08배 + 표준 마스터).",
    "B2_living_sunhi_fast": "GPU 없이 도는 Edge TTS 대조군(SunHi +20%). 목소리 결이 다르다는 것만 확인용.",
    "B3_living_impact": "훅 임팩트안 — 첫 문장을 훅 전용 지시로 따로 합성(본문보다 빠르게), 앞 1.1초 +3.5dB, 0.00초 시작.",
    "B4_living_impact_sfx": "B3 과 완전히 같고 오프닝 팝 SFX(-6dB, 0ms)만 섞었다. 차이는 첫 0.07초뿐.",
}


def write_readme(out: Path, rep: dict) -> Path:
    q = rep["qwen"]
    lines = ["# #265 성우 톤 샘플", "", f"생성 {rep['generated']} · 엔진 qwen3_tts(Sohee) {'OK' if q.get('ok') else 'FAIL → edge 대체'}",
             "", "## 듣는 순서", "1. B1 → B3 → B4 (리빙픽 기본 → 훅 임팩트 → 임팩트+팝 SFX)",
             "2. A1 → A2 → A3 (경제 기본 → 뉴스 앵커 → 음압·명료도 보정)", "3. B2 (Edge TTS 대조군)", "",
             "## 파일", "| 파일 | 채널 | 엔진 | 설정 | 길이 | 앞무음 | LUFS | 첫1.2s | 훅리프트 |",
             "|---|---|---|---|---|---|---|---|---|"]
    for s in rep["samples"]:
        lines.append(f"| {s['file']} | {s['script']} | {s['engine']} | {s['setting']} | {s['seconds']}s | "
                     f"{s['lead_silence']}s | {s['lufs']} | {s['head1_2s_lufs']} | {s['hook_lift_db']:+}dB |")
    lines += ["", "## 각 파일이 뭘 보여주는지"]
    for s in rep["samples"]:
        key = s["file"].rsplit("_", 1)[0]
        lines.append(f"- **{s['file']}** — {GUIDE.get(key, '')}")
    lines += ["", "## 대본", "### 경제(숫자로 읽는 세상)", f"화면 표기: {rep['scripts']['econ']['display']}",
              f"TTS 읽기: {rep['scripts']['econ']['spoken']}", "", "### 리빙픽",
              f"화면 표기: {rep['scripts']['living']['display']}",
              f"TTS 읽기: {rep['scripts']['living']['spoken']}",
              f"훅(첫 문장): {rep['scripts']['living']['hook']}", "", "## 톤 지시",
              f"- 경제 운영값: {ECON_INSTRUCT}", f"- 뉴스 앵커풍: {NEWS_FIRM}", f"- 리빙픽 운영값: {LIVING_INSTRUCT}",
              f"- 리빙픽 본문(임팩트안): {LIVING_FAST}", f"- 리빙픽 훅(임팩트안): {HOOK_INSTRUCT}", "",
              "## 마스터링 체인", "- std (운영값)", f"  `{rep['master']['std']}`", "- hot (음압·명료도 보정)",
              f"  `{rep['master']['hot']}`", "- impact (임팩트안: 훅 +3.5dB 를 더하므로 목표를 -14.3 으로)",
              f"  `{rep['master']['impact']}`", "", "## 참고",
              "- 임팩트안은 첫 문장을 훅 전용 지시로 따로 합성하고(본문보다 1.15~1.2배 빠르게), 마스터 뒤 첫 1.1초를 +3.5dB "
              "다시 올린 뒤 리미터로 막았다. loudnorm 동적 모드가 마스터 안에서 훅 강조를 깎기 때문(실측: 분리 전 +2.5dB 지시 → "
              "최종 +1.4dB, 마스터 후 보정 → +3.7dB).",
              "- 앞무음은 FFmpeg `silenceremove` 가 start_silence 값에 따라 자르는 지점이 달라져(0.005 → 0.81초 잔존) 샘플 단위 "
              "PCM 트림으로 바꿨다. 결과 파일 앞무음 0.00초.",
              f"- qwen3_tts: {'성공' if q.get('ok') else '실패 → edge 로 대체 생성(' + str(q.get('error'))[:120] + ')'}",
              f"- 총 {len(rep['samples'])}개 · {rep['elapsed_sec']}초", ""]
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
    ap.add_argument("--out", default="rendered/voice_samples_265")
    ap.add_argument("--only", default="all", choices=["all", "edge", "qwen"])
    ap.add_argument("--drive", action="store_true", help="생성 뒤 드라이브 shorts-queue/rendered/voice_samples_265 로 복사")
    ap.add_argument("--force-edge", action="store_true", help="qwen 자리를 edge 로 대신(파이프라인 점검용)")
    a = ap.parse_args()
    work = Path(a.out).resolve() / "_raw"
    work.mkdir(parents=True, exist_ok=True)
    force_edge = a.force_edge or os.environ.get("SM265_FORCE_EDGE") == "1"
    rows, t0 = [], time.time()

    # 1) qwen 이 필요한 문장을 모아 한 번에 합성
    need = [s for s in SPECS if s["engine"] == "qwen" and a.only in ("all", "qwen")]
    jobs, qinfo = [], {"ok": False, "skipped": True}
    for s in need:
        tag = s["id"]
        if s.get("impact"):
            jobs.append({"text": LIVING_HOOK, "out": str(work / f"{tag}_hook.wav"), "instruct": HOOK_INSTRUCT})
            jobs.append({"text": LIVING_BODY, "out": str(work / f"{tag}_body.wav"), "instruct": LIVING_FAST})
        else:
            jobs.append({"text": ECON_SPOKEN if s["script"] == "econ" else LIVING_SPOKEN,
                         "out": str(work / f"{tag}.wav"), "instruct": s["instruct"]})
    if jobs and not force_edge and a.only != "edge":
        print(f"[qwen] {len(jobs)}문장 배치 합성…", flush=True)
        qinfo = qwen_batch(jobs, work)
        print(f"[qwen] ok={qinfo.get('ok')} {str(qinfo.get('error') or '')[:160]}", flush=True)
    qwen_ok = bool(qinfo.get("ok"))

    for s in SPECS:
        if a.only == "edge" and s["engine"] != "edge":
            continue
        if a.only == "qwen" and s["engine"] != "qwen":
            continue
        sid, script = s["id"], s["script"]
        # --- 소스 음성
        if s["engine"] == "edge" or not qwen_ok:
            eng = "edge"
            voice, rate, phz = "ko-KR-SunHiNeural", s.get("rate", "+15%"), s.get("pitch_hz", "+0Hz")
            parts_src = []
            if s.get("impact"):
                h, b = work / f"{sid}_edge_hook.wav", work / f"{sid}_edge_body.wav"
                edge_tts(LIVING_HOOK, h.with_suffix(".mp3"), voice, "+32%", phz)
                edge_tts(LIVING_BODY, b.with_suffix(".mp3"), voice, "+14%", phz)
                to_wav(h.with_suffix(".mp3"), h)
                to_wav(b.with_suffix(".mp3"), b)
                parts_src = [(h, 2.5), (b, 0.0)]
            else:
                src = work / f"{sid}_edge.mp3"
                edge_tts(ECON_SPOKEN if script == "econ" else LIVING_SPOKEN, src, voice, rate, phz)
                to_wav(src, work / f"{sid}_edge.wav")
                parts_src = [(work / f"{sid}_edge.wav", 0.0)]
            tempo, pitch, note_eng = 1.0, 1.0, f"edge {voice} rate={s.get('rate', '+15%')} pitch={phz}"
            if s.get("impact"):
                tempo, note_eng = 1.0, f"edge {voice} 훅 rate=+32% · 본문 +14% · 훅 +2.5dB"
        else:
            eng = "qwen3_tts"
            if s.get("impact"):
                parts_src = [(work / f"{sid}_hook.wav", 2.5), (work / f"{sid}_body.wav", 0.0)]
                tempo, pitch, note_eng = 1.0, 1.0, "Qwen3-TTS Sohee 훅/본문 분리 지시 · 훅 +2.5dB"
            else:
                parts_src = [(work / f"{sid}.wav", 0.0)]
                tempo, pitch = s.get("tempo", 1.0), s.get("pitch", 1.0)
                note_eng = f"Qwen3-TTS Sohee tempo={tempo}"
        lead_ms = 1 if s.get("impact") else 5
        gap_ms = 60 if s.get("impact") else 80
        master = work / f"{sid}_master.wav"
        assemble(parts_src, gap_ms, master, tempo, pitch, s.get("master", "std"), lead_ms,
                 hook_boost_db=3.5 if s.get("impact") else 0.0)
        out_wav = master
        if s.get("sfx"):
            sfx = ROOT / "assets" / "sfx" / "plink" / "pop.wav"
            out_wav = work / f"{sid}_sfx.wav"
            mix_sfx(master, sfx, out_wav, gain_db=-6.0, delay_ms=0)
        mp3 = Path(a.out).resolve() / f"{sid}_{'edge' if eng == 'edge' else 'sohee'}.mp3"
        mp3.parent.mkdir(parents=True, exist_ok=True)
        to_mp3(out_wav, mp3)
        m = lufs(out_wav)
        head = seg_lufs(out_wav, 1.2)
        rows.append({"file": mp3.name, "script": script, "engine": eng, "instruct": s.get("instruct") or
                     (HOOK_INSTRUCT + " / " + LIVING_FAST if s.get("impact") else ""),
                     "setting": note_eng + (f" pitch={pitch}" if pitch != 1.0 else "") +
                     f" master={s.get('master')}" + (f" sfx={-6.0}dB@0ms" if s.get("sfx") else ""),
                     "seconds": dur(out_wav), "lead_silence": lead_silence(out_wav),
                     "lufs": m.get("lufs"), "true_peak": m.get("true_peak"),
                     "head1_2s_lufs": head, "hook_lift_db": round(head - m["lufs"], 1) if head and m.get("lufs") else None,
                     "display": ECON_DISPLAY if script == "econ" else LIVING_DISPLAY})
        print(f"[{mp3.name}] {dur(out_wav)}s LUFS {m.get('lufs')} 앞무음 {lead_silence(out_wav)}s "
              f"훅1.2s {head} ({rows[-1]['hook_lift_db']:+}dB)" if rows[-1]["hook_lift_db"] is not None
              else f"[{mp3.name}] {dur(out_wav)}s LUFS {m.get('lufs')} 앞무음 {lead_silence(out_wav)}s", flush=True)

    rep = {"schema": "voice_samples_265_v1", "generated": time.strftime("%Y-%m-%d %H:%M"),
           "qwen": {"ok": qwen_ok, "error": qinfo.get("error"), "load_sec": qinfo.get("load_sec")},
           "master": MASTER, "scripts": {"econ": {"display": ECON_DISPLAY, "spoken": ECON_SPOKEN},
                                         "living": {"display": LIVING_DISPLAY, "spoken": LIVING_SPOKEN,
                                                    "hook": LIVING_HOOK, "body": LIVING_BODY}},
           "samples": rows, "elapsed_sec": round(time.time() - t0, 1)}
    out = Path(a.out).resolve()
    (out / "samples.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    readme = write_readme(out, rep)
    if a.drive:
        q = drive_dir()
        if q:
            dest = q / "rendered" / "voice_samples_265"
            dest.mkdir(parents=True, exist_ok=True)
            for f in sorted(out.glob("*.mp3")) + [out / "samples.json", readme]:
                shutil.copy2(f, dest / f.name)
            print(f"[drive] {dest} ← {len(list(dest.glob('*')))}개", flush=True)
        else:
            print("[drive] shorts-queue 폴더를 찾지 못해 복사 생략", flush=True)
    print(json.dumps({"ok": True, "files": len(rows), "elapsed": rep["elapsed_sec"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
