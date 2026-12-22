"""12/22 전세난·토허제 r5 실렌더: S1=PIP(실사 정지컷+미세 줌) + S2~S6=r2 스틸 그대로 + 전환 10프레임.
컷당 TTS 1회, 음성은 econ_kshape_b 복제 고정(Gemini·Edge 미사용). 발행·업로드 없음.
사용: python scripts/render_jeonse_cnn_r5.py [--no-tts]"""
import json, re, subprocess, sys, wave
from pathlib import Path

R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R / "scripts")]
import jeonse_s1_pip_build_r5 as s1b
import jeonse_audio_clean as JC
from render_nasdaq_cnn import _cut_ok

D = R / "docs/reports/sian_jeonse_20261222"
WD = R / "work/jeonse_r5/render"
NAME = "econ_jeonse_20261222_cnn_r5"
FPS, GAP, TF = 30, 0.35, 10
TRIM = ("silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.05,"
        "areverse,silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.12,areverse,"
        "afade=t=in:d=0.03,areverse,afade=t=in:d=0.03,areverse")


def half_tf():
    return TF // 2


def ff(*args):
    return subprocess.run(["ffmpeg", "-hide_banner", "-y", *map(str, args)], check=True, capture_output=True,
                          text=True, encoding="utf-8", errors="replace").stderr


def main():
    from ai_gateway import audio_defects as AD, econ_tts, kinetic_subs as ks, voice_guard
    from ai_gateway.tts_numbers import latin_left_in_tts, to_spoken_tts
    from sm.engines.gate import check_cnn_standard
    WD.mkdir(parents=True, exist_ok=True)
    lines = (D / "script.txt").read_text(encoding="utf-8").splitlines()
    spoken = [to_spoken_tts(t) for t in lines]
    left = [w for s in spoken for w in latin_left_in_tts(s)]
    if left:
        sys.exit(f"TTS 입력에 영문 표기가 남았다: {left}")
    (WD / "tts_text.txt").write_text("\n".join(spoken), encoding="utf-8")

    raw = [WD / f"sh_{i:02d}.wav" for i in range(len(lines))]
    meta = WD / "tts_engine.json"
    if not ("--no-tts" in sys.argv and meta.exists() and all(w.exists() for w in raw)):
        econ_tts.clone_batch([{"text": s, "out": str(w)} for s, w in zip(spoken, raw)], print)
        used = {"engine": econ_tts.CLONE, "voice_id": econ_tts.CLONE_VOICE_ID, "count": len(raw)}
        meta.write_text(json.dumps(used, ensure_ascii=False), encoding="utf-8")
    used = json.loads(meta.read_text(encoding="utf-8"))
    print(f"TTS: {used}", flush=True)

    wavs = [WD / f"vt_{i:02d}.wav" for i in range(len(lines))]
    for i, (a, b) in enumerate(zip(raw, wavs)):
        print(f"cut{i + 1} 정리: {JC.clean(a, b) or '조각 없음'}", flush=True)
        if bad := AD.audit_wav(b, check_true_peak=True)["issues"]:
            sys.exit(f"오디오 결함 {b.name}: {bad}")
        print(f"tts cut{i + 1}: {_cut_ok(b, spoken[i]) or 'OK'}", flush=True)

    frames, t = [0], 0.0
    for w in wavs:
        with wave.open(str(w)) as f:
            t += f.getnframes() / f.getframerate() + GAP
        frames.append(round(t * FPS))
    spans = [(a / FPS, b / FPS) for a, b in zip(frames, frames[1:])]
    total = spans[-1][1]

    inputs, flt = [], []
    for i, (w, (a, b)) in enumerate(zip(wavs, spans)):
        inputs += ["-i", w]
        flt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,apad=whole_dur={b - a:.4f}[a{i}]")
    mix, voice = WD / "voice_mix.wav", WD / "voice.wav"
    ff(*inputs, "-filter_complex",
       ";".join(flt) + ";" + "".join(f"[a{i}]" for i in range(6)) + "concat=n=6:v=0:a=1[o]",
       "-map", "[o]", "-ac", "2", mix)
    m = ff("-i", mix, "-af", "loudnorm=print_format=json", "-f", "null", "-")
    m = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    gain = min(-16 - float(m["input_i"]), -2 - float(m["input_tp"]))    # 압축 없이 전체 게인만
    ff("-i", mix, "-af", f"volume={gain:.2f}dB", "-ar", "48000", voice)
    print(f"gain {gain:+.2f}dB (입력 {m['input_i']} LUFS)")

    props = {"renderer": {"skin": "cnn", "engine": "playwright_stills+ffmpeg_xfade"},
             "format": {"width": 1080, "height": 1920, "fps": FPS, "frames": frames[-1], "duration_s": total,
                        "transition_frames": TF},
             "shots": [{"id": f"S{i + 1}", "start": round(a, 3), "end": round(b, 3), "line": l}
                       for i, ((a, b), l) in enumerate(zip(spans, lines))]}
    if errs := check_cnn_standard(props):
        sys.exit("\n".join(errs))
    (WD / "props_final.json").write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding="utf-8")

    # 장면: 시안 코드 그대로. 전환(TF)은 컷 경계에 가운데 맞춤
    st = WD / "stills"
    st.mkdir(parents=True, exist_ok=True)
    for i in range(1, 7):
        (st / f"cut{i:02d}.png").write_bytes((D / "r2" / f"cut{i:02d}.png").read_bytes())
    n1 = frames[1] - frames[0] + half_tf()
    s1clip = s1b.build(WD / "s1", lines[0], n1, FPS)
    half = TF // 2
    inputs, flt, last = [], [], "v0"
    for i in range(6):
        n = frames[i + 1] - frames[i] + (half if i else 0) + (half if i < 5 else 0)
        if i == 0:
            inputs += ["-i", s1clip]
        else:
            inputs += ["-loop", "1", "-framerate", FPS, "-t", f"{n / FPS:.6f}", "-i", WD / "stills" / f"cut{i + 1:02d}.png"]
        flt.append(f"[{i}:v]format=yuv420p,setsar=1,settb=1/{FPS}[v{i}]")
    for i in range(1, 6):
        flt.append(f"[{last}][v{i}]xfade=transition=fade:duration={TF / FPS:.6f}:"
                   f"offset={(frames[i] - half) / FPS:.6f}[x{i}]")
        last = f"x{i}"
    out = WD / f"{NAME}.mp4"
    ff(*inputs, "-i", voice, "-filter_complex", ";".join(flt), "-map", f"[{last}]", "-map", "6:a",
       "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-r", FPS, "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-frames:v", frames[-1], "-movflags", "+faststart", out)

    # 자막(.srt) = 합본 음성의 STT 단어 시각
    sents = [x for l in lines for x in re.split(r"(?<=[.?])\s+", l) if x]
    sp_s = [to_spoken_tts(x) for x in sents]
    aligned = ks.align_to_script(ks.transcribe_words(str(voice), model_size="small"), " ".join(sp_s))

    def ts(x):
        return f"{int(x // 3600):02d}:{int(x % 3600 // 60):02d}:{x % 60:06.3f}".replace(".", ",")
    srt, k = [], 0
    for n, (x, sp) in enumerate(zip(sents, sp_s), 1):
        ws = aligned[k:k + len(sp.split())]
        k += len(sp.split())
        srt.append(f"{n}\n{ts(ws[0]['start'])} --> {ts(ws[-1]['end'])}\n{x.rstrip('.')}\n")
    (WD / f"{NAME}.srt").write_text("\n".join(srt), encoding="utf-8")
    (WD / f"{NAME}.script.txt").write_text("\n".join(lines), encoding="utf-8")
    spec = {"engine": used["engine"], "voice_id": used["voice_id"]}
    voice_guard.write_voice_sidecar(out, spec, spec, audio=voice,
                                    reference=econ_tts.REF_WAV if used["engine"] == econ_tts.CLONE else None)
    print(f"{out} · 총 {total:.2f}s · " + " ".join(f"{b - a:.2f}" for a, b in spans))


if __name__ == "__main__":
    main()
