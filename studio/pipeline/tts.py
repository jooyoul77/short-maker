"""나레이션 생성 — Gemini TTS(1순위, 영상당 요청 1회) / edge-tts(폴백) (스펙 §5-4).

- 씬별 mp3 -> 즉시 48kHz 스테레오 wav 변환 (합성·정렬은 wav만 쓴다)
- 실패 시 2초 간격 3회 재시도, 그래도 실패하면 그 문장을 명시하고 예외 (조용히 넘어가지 않는다)
- 40자 초과 문장은 ',' 에서 두 번 호출하고 사이에 80ms 무음
- 마지막에 narration.wav 조립 (adelay + amix, 길이 == meta.duration)
"""
from __future__ import annotations

import asyncio
import json
import os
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


async def _synth(text: str, voice: str, rate: str, out: Path, capture_words: bool = False) -> None:
    if capture_words:      # #296: SHORTS_EDGE_WORDS=1 — 단어 경계를 <out 이름>.words.json 으로 함께 저장
        from studio.pipeline import edge_words as ew
        words = await ew.collect(text, voice, rate, out)
        dur = max((w["end_ms"] for w in words), default=0)
        ew.words_path_for(out).write_text(json.dumps(
            {"schema": ew.SCHEMA, "voice": voice, "rate": rate, "pitch": "+0Hz", "text_sha1": ew._sha1(text),
             "duration_ms": dur, "words": words}, ensure_ascii=False), encoding="utf-8")
        return
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(str(out))


def synth_with_retry(text: str, voice: str, rate: str, out: Path, tries: int = 3, wait: float = 2.0,
                     capture_words: bool = False) -> None:
    last: Exception | None = None
    for k in range(1, tries + 1):
        try:
            asyncio.run(_synth(text, voice, rate, out, capture_words))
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


def trim_silence(wav: Path, max_gap_ms: int = 250, threshold_db: float = -45.0) -> tuple[float, float]:
    """앞뒤 무음 + max_gap_ms 넘는 내부 무음을 잘라낸다. (before_sec, after_sec) 반환.

    FFmpeg 1회로 임시 .tmp.wav 에 쓴 뒤 성공했을 때만 원본과 교체한다. 결과가 0.2초 미만이거나 줄어든 길이가 0.01초 미만이면
    원본을 그대로 둔다(복구). 내부 무음은 완전히 지우지 않고 50ms 만 남겨 단어가 붙지 않게 한다.
    """
    wav = Path(wav)
    before = wav_seconds(wav)
    tmp = wav.with_name(wav.stem + ".tmp.wav")
    # 앞 무음 제거 + 내부 무음(>max_gap)은 stop_duration 만큼만 남김. 끝 무음은 한 번 뒤집어 같은 방식으로 제거 (FFmpeg 1회)
    af = (f"silenceremove=start_periods=1:start_duration=0:start_threshold=-50dB:"
          f"stop_periods=-1:stop_duration={max_gap_ms / 1000:g}:stop_threshold={threshold_db:g}dB:stop_silence=0.05:detection=peak,"
          f"areverse,silenceremove=start_periods=1:start_duration=0:start_threshold=-50dB:detection=peak,areverse")
    try:
        ff.run_ffmpeg(["-i", wav.name, "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", tmp.name], cwd=wav.parent)
        after = wav_seconds(tmp)
        if after < 0.2 or before - after < 0.01:
            tmp.unlink(missing_ok=True)       # 너무 짧아졌거나 줄어든 게 없으면 원본 유지
            return before, before
        os.replace(tmp, wav)
        return before, after
    except Exception:
        tmp.unlink(missing_ok=True)           # 실패하면 원본 그대로
        return before, before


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


def narration_settings(project: dict) -> dict:
    return (project.get("export") or {}).get("narration") or {}


def run(kit: str, voice: str | None = None, rate: str | None = None,
        scene_ids: list[str] | None = None, log=print, silence_trim: bool | None = None) -> dict:
    t0 = time.time()
    ff.ensure_tools()
    kp = KitPaths(kit)
    kp.ensure_dirs()
    project = proj.load(kit)
    sr = project["meta"]["sample_rate"]
    scenes = {s["id"]: s for s in project["scenes"]}
    nar = narration_settings(project)
    if not rate and nar.get("rate"):          # --rate 가 없으면 export.narration.rate 를 쓴다
        rate = str(nar["rate"])
    trim = silence_trim if silence_trim is not None else bool(nar.get("silence_trim", True))
    max_gap_ms = int(nar.get("max_gap_ms", 250))
    thr_db = float(nar.get("threshold_db", -45.0))
    if timeline.GAP > 0.25:
        log(f"  [경고] timeline.GAP={timeline.GAP}s 가 쇼츠 호흡 상한 0.25s 를 넘습니다.")
    removed_total = 0.0

    targets = [n for n in project["narration"] if not scene_ids or n["scene_id"] in scene_ids]
    for n in targets:
        if voice:
            n["voice"] = voice
        if rate:
            n["rate"] = rate
        n["text"] = scenes[n["scene_id"]]["narration"] if n["scene_id"] in scenes else n["text"]

    # Phase 23: export.narration.engine = "gemini" 이면 Gemini TTS 먼저. 한 씬이라도 실패(한도 초과 등)하면
    # 목소리가 섞이지 않도록 '영상 전체'를 edge-tts 로 다시 만든다.
    engine = str(nar.get("engine", "edge")).lower()
    others = {n.get("engine") for n in project["narration"] if n not in targets and n.get("audio")}
    from ai_gateway.voice_guard import block_fallback
    if scene_ids and others == {"edge"}:
        if engine == "gemini" and voice is None:
            block_fallback("gemini", "edge", "기존 씬이 edge 음성 — 전체를 다시 생성해야 합니다", nar, log)
        engine = "edge"           # 일부 씬만 다시 만들 때는 나머지 씬과 같은 엔진(목소리)을 쓴다
    gemini_model, fallback, gemini_info = None, None, {}
    if engine == "gemini" and voice is None:
        try:
            gemini_model, gemini_info = _gemini_all(kp, targets, nar, sr, log)
        except Exception as e:
            fallback = str(e).splitlines()[0][:300]
            block_fallback("gemini", "edge", fallback, nar, log)      # #408: strict 면 여기서 중단
            log(f"  [tts] Gemini TTS 실패 -> edge-tts 로 전체 폴백: {fallback[:160]}")
            engine = "edge"
    else:
        if engine == "gemini" and voice is not None:
            fallback = "--voice 지정(edge 목소리) -> edge-tts"
        engine = "edge"
    if engine == "edge":
        for n in targets:
            _edge_scene(kp, n, sr, log)

    n_ok = 0
    for n in targets:
        final_wav = kp.narration_scene_wav(n["id"])
        n["engine"] = engine
        if trim:   # 씬 최종 wav 가 완성된 뒤 한 번만 (40자 분할 조각마다 호출하지 않는다)
            b, a = trim_silence(final_wav, max_gap_ms, thr_db)
            if b - a >= 0.01:
                removed_total += b - a
                log(f"  [tts] {n['id']} 무음 정리 {b:.2f}s -> {a:.2f}s ({b - a:.2f}s 제거)")
        n["audio"] = KitPaths.rel(final_wav)
        n["duration"] = round(wav_seconds(final_wav), 3)
        n_ok += 1

    if trim:
        log(f"  [tts] 무음 정리 합계 {removed_total:.2f}s 제거")
    warns = timeline.fit_to_narration(project, lambda rel: _src_len(rel))
    proj.save(kit, project)
    errs, _ = proj.validate(project, kit)
    if errs:
        raise TTSError("나레이션 반영 후 project.json 검증 실패:\n" + "\n".join(errs))
    assemble_narration(kit, project)
    secs = time.time() - t0
    extra = {"gemini_model": gemini_model} if gemini_model else {}
    if gemini_model and gemini_info:      # #148: 어떻게 잘랐는지(asr/energy)·지시문 낭독 제거 초
        extra.update(gemini_cut=gemini_info.get("source"), preamble_sec=gemini_info.get("preamble_sec", 0.0))
    if fallback:
        extra["fallback_reason"] = fallback      # Phase 24: 왜 edge 로 갔는지 리포트에 남긴다 (키 원문은 없음)
    proj.record_report(kit, "tts", secs, scenes=n_ok, narration_seconds=project["meta"]["duration"], engine=engine,
                       requested=str(nar.get("engine", "edge")).lower(), **extra)
    return {"scenes": n_ok, "duration": project["meta"]["duration"], "warnings": warns, "seconds": secs,
            "engine": engine, **extra}


def _edge_scene(kp: KitPaths, n: dict, sr: int, log) -> Path:
    """edge-tts: 40자 초과 문장은 ',' 에서 나눠 두 번 호출 후 이어 붙인다 -> 씬 최종 wav."""
    parts_txt = split_long(n["text"])
    wavs: list[Path] = []
    for k, t in enumerate(parts_txt):
        suffix = "" if len(parts_txt) == 1 else "abcdefgh"[k]
        mp3 = kp.tts / f"{n['id']}{suffix}.mp3"
        log(f"  [tts] {n['id']}{suffix}: {t}")
        from studio.pipeline import edge_words as _ew
        synth_with_retry(t, n["voice"], n["rate"], mp3, capture_words=_ew.enabled() and len(parts_txt) == 1)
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
    return final_wav


def _gemini_all(kp: KitPaths, targets: list[dict], nar: dict, sr: int, log) -> tuple[str, dict]:
    """한 영상 = 한 모델 (씬마다 모델이 바뀌면 음색이 섞인다).

    Phase 24: 씬마다 요청하면 무료 한도(모델당 하루 10회)를 씬 11개짜리 영상 하나가 다 써 버린다(chopper_v2 폴백 원인).
    -> 모델당 '요청 1회'로 전체 대본을 합성하고 씬 경계에서 자른다(#148: whisper 단어 시각 기준 split_by_words,
       ASR 을 못 쓰면 split_pcm 에너지 방식. 앞머리에 낭독된 지시문은 잘라낸다).
    오늘 하루 한도가 끝난 모델(studio/state/gemini_quota.json)은 요청하지 않는다. 전부 성공했을 때만 씬 wav 를 교체한다.
    (성공한 모델 이름, 분할 info)를 돌려준다."""
    from studio.pipeline import gemini_tts
    order = [m.strip() for m in str(nar.get("gemini_model") or "").split(",") if m.strip()] or gemini_tts.models()
    order, skipped = gemini_tts.available_models(order)
    errors: list[str] = []
    if skipped:
        log(f"  [tts] 오늘 무료 한도가 끝난 모델 건너뜀: {', '.join(skipped)}")
        errors += [f"{m}: 하루 한도 소진(기록됨)" for m in skipped]
    texts = [n["text"] for n in targets]
    for model in order:
        staged: list[tuple[Path, Path]] = []
        try:
            parts, used, info = gemini_tts.synth_script(texts, voice=nar.get("gemini_voice"),
                                                         style=nar.get("gemini_style"), model=model)
            if info.get("kept") != list(range(len(targets))):
                raise TTSError("빈 대본 씬이 있어 합성할 수 없습니다: "
                               + ", ".join(n["id"] for i, n in enumerate(targets) if i not in info.get("kept", [])))
            sy = info.get("synth") or {}
            log(f"  [tts] gemini {used} 프롬프트={sy.get('prompt_mode')} '{sy.get('prompt_head')}' "
                f"대본 {sy.get('chars')}자 음성 {sy.get('audio_sec')}s style_dropped={sy.get('style_dropped')}")
            log(f"  [tts] gemini {used} 분할={info['source']} 프리앰블 {info['preamble_sec']:.2f}s 제거 "
                f"매핑 {info['mapped']} 폴백경계 {info['fallback_bounds']} 의심 {info['suspect']}"
                + (f" ({info['why']})" if info.get("why") else ""))
            log(f"  [tts] gemini {used}: 요청 1회로 {len(targets)}씬 합성 -> 씬 경계에서 자름")
            for n, pcm in zip(targets, parts):
                raw = kp.tts / f"{n['id']}.gemini.raw.wav"
                tmp = kp.tts / f"{n['id']}.gemini.wav"
                gemini_tts.write_pcm(raw, pcm)
                log(f"  [tts] {n['id']} (gemini {used}, {len(pcm) / (gemini_tts.SAMPLE_RATE * 2):.2f}s): {n['text']}")
                mp3_to_wav(raw, tmp, sr)
                raw.unlink(missing_ok=True)
                tempo = float(nar.get("gemini_tempo", 1.0) or 1.0)
                if abs(tempo - 1.0) > 0.01:
                    t2 = tmp.with_name(tmp.stem + ".t.wav")
                    ff.run_ffmpeg(["-i", tmp.name, "-af", f"atempo={tempo:g}", "-c:a", "pcm_s16le", t2.name], cwd=tmp.parent)
                    os.replace(t2, tmp)
                staged.append((tmp, kp.narration_scene_wav(n["id"])))
        except Exception as e:
            errors.append(str(e).splitlines()[-1][:200])
            log(f"  [tts] {model} 로 전체 합성 실패 -> 다음 모델: {errors[-1]}")
            for tmp, _ in staged:
                tmp.unlink(missing_ok=True)
            for n in targets:
                (kp.tts / f"{n['id']}.gemini.raw.wav").unlink(missing_ok=True)
            continue
        for tmp, final in staged:
            os.replace(tmp, final)
        return used, info
    raise gemini_tts.GeminiTTSError("모든 Gemini 모델 실패: " + " | ".join(errors))


def _src_len(rel: str) -> float | None:
    p = ROOT / rel
    if not p.exists():
        return None
    try:
        return ff.probe_duration(p)
    except ff.FFmpegError:
        return None
