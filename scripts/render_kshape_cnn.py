"""K자형 CNN 6컷(v3, f35abd3b props) 실렌더: Gemini TTS(ko-kr-podcaster-4) → 컷 길이 동기화 → Remotion StoryGenNews → mp4.
approve·발행 없음. 사용: python scripts/render_kshape_cnn.py [--no-tts]"""
import json, re, shutil, subprocess, sys, wave
from pathlib import Path

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R))
REM = R / "studio/fusion/remotion"
WD = R / "work/kshape_cnn"
VOICE = "ko-kr-podcaster-4"
GAP = 0.3
FPS = 30
# 화면 표기(자막) / 음성 원문 (숫자는 to_spoken 으로 한글 변환)
LINES = [
    "환율이 오르면 반도체만 웃습니다. 나머지는 울상입니다.",
    "대외경제정책연구원 분석입니다. 고환율일 때 내수 업종 45개 중 41개, 91.1%에서 원가 부담이 더 큽니다.",
    "식료품은 2022년부터 2025년까지 원가 압력이 누적으로 6.6퍼센트포인트 쌓였습니다. 장바구니에서 바로 느끼는 숫자입니다.",
    "한국은행은 기준금리를 0.25퍼센트포인트 올리면, 가계와 기업의 이자 부담이 합쳐서 약 7조 원 늘어난다고 봅니다.",
    "물건값은 오르고 이자도 늘어납니다. 이중고입니다.",
    "출처는 설명란에서 확인하세요. 투자 권유가 아닙니다.",
]


def _silences(media, noise="-35dB", dur=0.2):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(media), "-af", f"silencedetect=n={noise}:d={dur}", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    return list(zip(st, en))


def main():
    from ai_gateway.tts_numbers import to_spoken
    from studio.pipeline import gemini_tts as G
    WD.mkdir(parents=True, exist_ok=True)
    props = json.loads((R / "docs/reports/sian_stills_20261220/props.json").read_text(encoding="utf-8"))
    spoken = [to_spoken(t) for t in LINES]
    (WD / "script.txt").write_text("\n".join(LINES), encoding="utf-8")
    (WD / "tts_text.txt").write_text("\n".join(spoken), encoding="utf-8")
    wavs = [WD / f"v_{i:02d}.wav" for i in range(6)]
    if "--no-tts" not in sys.argv or not all(w.exists() for w in wavs):
        parts, used, info = G.synth_script(spoken, voice=VOICE, style="차분하고 또렷하게 뉴스 앵커처럼")
        print("tts model:", used)
        for w, pcm in zip(wavs, parts):
            G.write_pcm(w, pcm)
    from ai_gateway import audio_defects as AD
    for w in wavs:  # 말미 풀스케일 노이즈 버스트('지직') 제거 — 원인: Gemini TTS 마지막 컷 끝 0.2초 포화(멱등)
        cut = AD.trim_tail_burst(w)
        if cut is not None:
            print(f"[tts] {w.name}: 말미 노이즈 버스트 {cut:.2f}s 이후 제거")
    # Gemini TTS 가 단어 사이에 0.5~0.8초 무음을 끼워 넣어(게이트가 문장 경계를 오인) 긴 무음은 0.15초로 압축하고 앞뒤 무음은 제거
    raw = wavs
    wavs = [WD / f"vt_{i:02d}.wav" for i in range(6)]
    for a_, b_ in zip(raw, wavs):
        subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(a_), "-af",
                        "silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.05:"
                        "stop_periods=-1:stop_duration=0.2:stop_threshold=-33dB:stop_silence=0.08,"
                        "areverse,silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.05,areverse,"
                        "afade=t=in:d=0.03,areverse,afade=t=in:d=0.03,areverse,alimiter=limit=0.89:level=disabled",
                        str(b_)], check=True, capture_output=True)
    durs = []
    for w in wavs:
        with wave.open(str(w)) as f:
            durs.append(f.getnframes() / f.getframerate())
    for w in wavs:  # 컷별 파형 게이트: 클리핑·True Peak·말미 버스트가 남아 있으면 렌더 중단
        bad = AD.audit_wav(w, check_true_peak=True)["issues"]
        if bad:
            sys.exit(f"오디오 결함 {w.name}: {bad}")
    # 합본 오디오: 컷 시작 = 누적, 컷 길이 = 음성 + GAP
    pub = REM / "public/news_econ_kshape_20261220"
    cuts, t = [], 0.0
    for d in durs:
        cuts.append((t, t + d + GAP))
        t += d + GAP
    total = round(t, 2)
    lst = WD / "concat.txt"
    inputs, flt = [], []
    for i, w in enumerate(wavs):
        inputs += ["-i", str(w)]
        flt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,apad=pad_dur={GAP}[a{i}]")
    fc = ";".join(flt) + ";" + "".join(f"[a{i}]" for i in range(6)) + "concat=n=6:v=0:a=1[o]"
    mix = pub / "voice.wav"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", fc, "-map", "[o]", "-ac", "2", str(mix)],
                   check=True, capture_output=True)
    # props 갱신
    for s, (a, b), line in zip(props["shots"], cuts, LINES):
        s["start"], s["end"], s["duration"] = round(a, 2), round(b, 2), round(b - a, 2)
        s["frames"] = [round(a * FPS), round(b * FPS)]
        s["line"] = line
    props["shots"][-1]["frames"][1] = round(total * FPS)
    props["format"]["frames"] = round(total * FPS)
    props["format"]["duration_s"] = total
    props["audio"] = {"file": "news_econ_kshape_20261220/voice.wav", "muted": False, "duration_s": total}
    pj = WD / "props_final.json"
    from sm.engines.gate import check_cnn_standard
    if errs := check_cnn_standard(props):  # 6컷·전환 8프레임 미달이면 렌더 중단
        sys.exit("\n".join(errs))
    pj.write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding="utf-8")
    # SRT (문장 단위, 컷 안에서 글자 수 비례)
    srt, n = [], 1

    def ts(x):
        h, m, s = int(x // 3600), int(x % 3600 // 60), x % 60
        return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")
    # 자막 타이밍 = 합본 음성의 실제 STT 단어 시각(게이트와 같은 whisper). 무음 탐지·글자 비례 추정은 쓰지 않는다.
    from ai_gateway import kinetic_subs as ks
    sents_all = [(ci, x) for ci, line in enumerate(LINES) for x in re.split(r"(?<=[.])\s+", line) if x]
    spoken_sents = [to_spoken(x) for _, x in sents_all]
    aligned = ks.align_to_script(ks.transcribe_words(str(mix), model_size="small"), " ".join(spoken_sents))
    k = 0
    for (ci, x), sp in zip(sents_all, spoken_sents):
        n_w = len(sp.split())
        ws = aligned[k:k + n_w]
        k += n_w
        a_, b_ = ws[0]["start"], ws[-1]["end"]
        srt.append(f"{n}\n{ts(a_)} --> {ts(b_)}\n{x.rstrip('.')}\n")
        n += 1
    out = WD / "econ_kshape_20261220_cnn.mp4"
    (WD / "econ_kshape_20261220_cnn.srt").write_text("\n".join(srt), encoding="utf-8")
    cmd = f'npx remotion render src/index.ts StoryGenNews "{out}" --props="{pj}" --concurrency=50%'
    print(cmd)
    r = subprocess.run(cmd, cwd=REM, shell=True)
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
