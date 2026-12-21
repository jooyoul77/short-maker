"""앤트로픽 나스닥100 1편 v4 실렌더: K자형/나스닥 표준(S1~S6 6컷·전환 10프레임·시안 props 그대로). 컷 분할·연출 임의 변경 금지.
K자형 참조 복제 TTS → Remotion StoryGenNews(cnn) → mp4+srt. approve·발행 없음. 사용: python scripts/render_ant_ndx_cnn_v4.py [--no-tts]"""
import json, re, subprocess, sys, wave
from pathlib import Path

R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R / "scripts")]
from render_nasdaq_cnn import _cut_ok

D = R / "docs/reports/sian_ant_ndx_20261221"
REM = R / "studio/fusion/remotion"
PUB = REM / "public/news_econ_ant_ndx_20261221"
WD = R / "work/ant_ndx/v4"
NAME = "econ_ant_ndx_20261221_cnn_v4"
FPS, GAP = 30, 0.35
SEEDS = (101, 202, 303, 404)


def qwen_speak(spoken, wavs):
    """승인된 K자형 참조 음성(B)으로 6문장을 복제. 받아쓰기 검증에 떨어진 문장만 다음 시드."""
    from ai_gateway import econ_tts as et
    todo = list(range(len(spoken)))
    for seed in SEEDS:
        f = WD / "jobs.json"
        f.write_text(json.dumps({"language": "Korean", "ref_audio": str(et.REF_WAV),
            "ref_text": et.REF_TXT.read_text(encoding="utf-8-sig").strip(),
            "items": [{"text": spoken[i], "out": str(wavs[i]), "seed": seed} for i in todo]}, ensure_ascii=False), encoding="utf-8")
        subprocess.run([str(R / "tts_venv/Scripts/python.exe"), str(R / "tools/qwen3_tts_clone_worker.py"),
                        "--jobs", str(f), "--force"], check=True)
        bad = []
        for i in todo:
            why = _cut_ok(wavs[i], spoken[i])
            print(f"tts cut{i} seed{seed}: {why or 'OK'}", flush=True)
            if why:
                bad.append(i)
        todo = bad
        if not todo:
            return
    print(f"검증 미통과 문장(업로드 게이트에서 다시 판정): {todo}")


def main():
    from ai_gateway.tts_numbers import latin_left_in_tts, to_spoken_tts
    from ai_gateway import audio_defects as AD
    from ai_gateway import kinetic_subs as ks
    WD.mkdir(parents=True, exist_ok=True)
    props = json.loads((D / "props.json").read_text(encoding="utf-8"))
    lines = (D / "script.txt").read_text(encoding="utf-8").splitlines()
    spoken = [to_spoken_tts(t).replace("나스닥 백", "나스닥, 백") for t in lines]   # 붙여 읽으면 100 이 안 들린다
    left = [w for sp in spoken for w in latin_left_in_tts(sp)]
    if left:
        sys.exit(f"TTS 입력에 영문 표기가 남았다: {left}")
    (WD / "tts_text.txt").write_text("\n".join(spoken), encoding="utf-8")
    raw = [WD / f"sh_{i:02d}.wav" for i in range(len(lines))]
    if not ("--no-tts" in sys.argv and all(w.exists() for w in raw)):
        qwen_speak(spoken, raw)
    wavs = [WD / f"vt_{i:02d}.wav" for i in range(len(lines))]
    for a, b in zip(raw, wavs):
        AD.trim_tail_burst(a)
        subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(a), "-af",
                        "silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.05:"
                        "stop_periods=-1:stop_duration=0.45:stop_threshold=-45dB:stop_silence=0.3,"
                        "areverse,silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.05,areverse,"
                        "afade=t=in:d=0.03,areverse,afade=t=in:d=0.03,areverse",
                        str(b)], check=True, capture_output=True)
        bad = AD.audit_wav(b, check_true_peak=True)["issues"]
        if bad:
            sys.exit(f"오디오 결함 {b.name}: {bad}")
    spans, t = [], 0.0
    for w in wavs:
        with wave.open(str(w)) as f:
            d = f.getnframes() / f.getframerate()
        spans.append((round(t * FPS) / FPS, round((t + d + GAP) * FPS) / FPS))
        t = spans[-1][1]
    total = t
    inputs, flt = [], []
    for i, (w, (a, b)) in enumerate(zip(wavs, spans)):
        inputs += ["-i", str(w)]
        flt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,apad=whole_dur={b - a:.4f}[a{i}]")
    fc = (";".join(flt) + ";" + "".join(f"[a{i}]" for i in range(len(wavs)))
          + f"concat=n={len(wavs)}:v=0:a=1,anull[o]")
    PUB.mkdir(parents=True, exist_ok=True)
    mix = PUB / "voice.wav"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", fc, "-map", "[o]", "-ac", "2", str(mix)],
                   check=True, capture_output=True)
    # 압축 없이 전체 게인만: -16 LUFS 목표, True Peak -2dB 상한
    m = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(mix), "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    m = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    gain = min(-16 - float(m["input_i"]), -2 - float(m["input_tp"]))
    flat = WD / "voice_gain.wav"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(mix), "-af", f"volume={gain:.2f}dB", "-ar", "48000", str(flat)],
                   check=True, capture_output=True)
    flat.replace(mix)
    print(f"gain {gain:+.2f}dB (입력 {m['input_i']} LUFS)")
    # 자막(.srt)·컷 경계 = 합본 음성의 STT 단어 시각
    sents = [(ci, x) for ci, l in enumerate(lines) for x in re.split(r"(?<=[.])\s+", l) if x]
    sp_s = [to_spoken_tts(x) for _, x in sents]
    aligned = ks.align_to_script(ks.transcribe_words(str(mix), model_size="small"), " ".join(sp_s))

    def ts(x):
        return f"{int(x // 3600):02d}:{int(x % 3600 // 60):02d}:{x % 60:06.3f}".replace(".", ",")
    srt, k = [], 0
    for n, ((_, x), sp) in enumerate(zip(sents, sp_s), 1):
        ws = aligned[k:k + len(sp.split())]
        k += len(sp.split())
        srt.append(f"{n}\n{ts(ws[0]['start'])} --> {ts(ws[-1]['end'])}\n{x.rstrip('.')}\n")
    (WD / f"{NAME}.srt").write_text("\n".join(srt), encoding="utf-8")
    # K자형/나스닥 표준: 시안 6컷 그대로, 시각만 음성 길이에 맞춘다
    for s, (a, b), line in zip(props["shots"], spans, lines):
        s.update(start=round(a, 3), end=round(b, 3), duration=round(b - a, 3),
                 frames=[round(a * FPS), round(b * FPS)], line=line)
    print(f"컷 {len(spans)}개 · " + " ".join(f"{b - a:.2f}" for a, b in spans) + f" · 총 {total:.2f}s")
    props["format"].update(frames=round(total * FPS), duration_s=total, transition_frames=10)
    props["audio"] = {"file": "news_econ_ant_ndx_20261221/voice.wav", "muted": False, "duration_s": total}
    props["title"] = "앤트로픽 나스닥100 편입"
    pj = WD / "props_final.json"
    from sm.engines.gate import check_cnn_standard
    if errs := check_cnn_standard(props):  # 6컷·전환 8프레임 미달이면 렌더 중단
        sys.exit("\n".join(errs))
    pj.write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding="utf-8")
    out = WD / f"{NAME}.mp4"
    r = subprocess.run(f'npx remotion render src/index.ts StoryGenNews "{out}" --props="{pj}" --concurrency=50%',
                       cwd=REM, shell=True)
    if r.returncode:
        sys.exit(r.returncode)
    master = WD / "master.mp4"
    out.replace(master)
    subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(master), "-c:v", "libx264", "-preset", "slow", "-crf", "20",
                    "-maxrate", "6M", "-bufsize", "12M", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
                    str(out)], check=True, capture_output=True)
    (WD / f"{NAME}.script.txt").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
