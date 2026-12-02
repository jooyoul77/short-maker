"""나레이션 생성 — edge-tts (스펙 §5-4).

- 씬별 mp3 -> 즉시 48kHz 스테레오 wav 변환 (합성·정렬은 wav만 쓴다)
- 실패 시 2초 간격 3회 재시도, 그래도 실패하면 그 문장을 명시하고 예외 (조용히 넘어가지 않는다)
- 40자 초과 문장은 ',' 에서 두 번 호출하고 사이에 80ms 무음
- 마지막에 narration.wav 조립 (adelay + amix, 길이 == meta.duration)
"""
from __future__ import annotations

import asyncio
import time
import wave
from pathlib import Path

from studio.core import project as proj
from studio.core import timeline
from studio.core.paths import ROOT, KitPaths
from studio.pipeline import ffmpeg as ff

LONG = 40
GAP_MS = 80


class TTSError(RuntimeError):
    pass


async def _synth(text: str, voice: str, rate: str, out: Path) -> None:
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(str(out))


def synth_with_retry(text: str, voice: str, rate: str, out: Path, tries: int = 3, wait: float = 2.0) -> None:
    last: Exception | None = None
    for k in range(1, tries + 1):
        try:
            asyncio.run(_synth(text, voice, rate, out))
            if out.exists() and out.stat().st_size > 0:
                return
            raise TTSError("빈 파일이 생성되었습니다")
        except ImportError as e:
            raise TTSError("edge-tts 가 설치되어 있지 않습니다: pip install -U edge-tts (>=7.3.1)") from e
        except Exception as e:  # 네트워크/403 등
            last = e
            if k < tries:
                time.sleep(wait)
    raise TTSError(f"edge-tts 실패({tries}회 시도): {type(last).__name__}: {str(last)[:200]}\n"
                   f"  문장: {text}")


def split_long(text: str) -> list[str]:
    """40자 초과이고 ',' 가 있으면 가운데에 가장 가까운 ',' 뒤에서 한 번 끊는다."""
    t = text.strip()
    if len(t) <= LONG:
        return [t]
    cuts = [i + 1 for i, ch in enumerate(t) if ch == "," and i + 1 < len(t) and t[i + 1] == " "]
    if not cuts:
        return [t]
    mid = len(t) / 2
    c = min(cuts, key=lambda x: abs(x - mid))
    a, b = t[:c].strip().rstrip(","), t[c:].strip()
    return [x for x in (a, b) if x]


def mp3_to_wav(mp3: Path, wav: Path, sample_rate: int = 48000) -> None:
    ff.run_ffmpeg(["-i", mp3.name, "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_s16le", wav.name], cwd=mp3.parent)


def concat_wavs(parts: list[Path], out: Path, gap_ms: int = GAP_MS) -> None:
    with wave.open(str(parts[0]), "rb") as w0:
        params = w0.getparams()
    gap = b"\x00" * (int(params.framerate * gap_ms / 1000) * params.nchannels * params.sampwidth)
    with wave.open(str(out), "wb") as wo:
        wo.setparams(params)
        for i, p in enumerate(parts):
            with wave.open(str(p), "rb") as wi:
                wo.writeframes(wi.readframes(wi.getnframes()))
            if i < len(parts) - 1:
                wo.writeframes(gap)


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


def assemble_narration(kit: str, project: dict) -> Path:
    kp = KitPaths(kit)
    items = []
    for n in project["narration"]:
        # UI의 A1 트림: trim_in(파일 앞부분 자르기)과 duration(재생 길이)이 원본 길이보다 짧을 때만 atrim을 건다
        trim_in = float(n.get("trim_in", 0.0) or 0.0)
        try:
            full = wav_seconds(ROOT / n["audio"])
        except Exception:
            full = None
        play = n["duration"] if (full is not None and n["duration"] < full - trim_in - 0.02) else None
        items.append((n["audio"], n["start"], trim_in, play) if (trim_in > 0 or play is not None)
                     else (n["audio"], n["start"]))
    args = ff.narration_mix_args(items, project["meta"]["duration"], KitPaths.rel(kp.narration_wav),
                                 project["meta"]["sample_rate"])
    ff.run_ffmpeg(args, cwd=ROOT)
    return kp.narration_wav


def run(kit: str, voice: str | None = None, rate: str | None = None,
        scene_ids: list[str] | None = None, log=print) -> dict:
    t0 = time.time()
    ff.ensure_tools()
    kp = KitPaths(kit)
    kp.ensure_dirs()
    project = proj.load(kit)
    sr = project["meta"]["sample_rate"]
    scenes = {s["id"]: s for s in project["scenes"]}

    n_ok = 0
    for n in project["narration"]:
        if scene_ids and n["scene_id"] not in scene_ids:
            continue
        if voice:
            n["voice"] = voice
        if rate:
            n["rate"] = rate
        n["text"] = scenes[n["scene_id"]]["narration"] if n["scene_id"] in scenes else n["text"]
        parts_txt = split_long(n["text"])
        wavs: list[Path] = []
        for k, t in enumerate(parts_txt):
            suffix = "" if len(parts_txt) == 1 else "abcdefgh"[k]
            mp3 = kp.tts / f"{n['id']}{suffix}.mp3"
            log(f"  [tts] {n['id']}{suffix}: {t}")
            synth_with_retry(t, n["voice"], n["rate"], mp3)
            wav = kp.tts / f"{n['id']}{suffix}.wav"
            mp3_to_wav(mp3, wav, sr)
            wavs.append(wav)
        final_wav = kp.narration_scene_wav(n["id"])
        if len(wavs) == 1:
            if wavs[0] != final_wav:
                wavs[0].replace(final_wav)
        else:
            concat_wavs(wavs, final_wav)
            for w in wavs:
                w.unlink(missing_ok=True)
        n["audio"] = KitPaths.rel(final_wav)
        n["duration"] = round(wav_seconds(final_wav), 3)
        n_ok += 1

    warns = timeline.fit_to_narration(project, lambda rel: _src_len(rel))
    proj.save(kit, project)
    errs, _ = proj.validate(project, kit)
    if errs:
        raise TTSError("나레이션 반영 후 project.json 검증 실패:\n" + "\n".join(errs))
    assemble_narration(kit, project)
    secs = time.time() - t0
    proj.record_report(kit, "tts", secs, scenes=n_ok, narration_seconds=project["meta"]["duration"])
    return {"scenes": n_ok, "duration": project["meta"]["duration"], "warnings": warns, "seconds": secs}


def _src_len(rel: str) -> float | None:
    p = ROOT / rel
    if not p.exists():
        return None
    try:
        return ff.probe_duration(p)
    except ff.FFmpegError:
        return None
