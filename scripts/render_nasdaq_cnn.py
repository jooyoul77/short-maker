"""나스닥의 부활 CNN 6컷(v3 props, S1 블룸버그 PIP 영상) 실렌더: Gemini TTS(ko-kr-podcaster-4) → 컷 길이 동기화 → Remotion StoryGenNews → mp4.
approve·발행 없음. 사용: python scripts/render_kshape_cnn.py [--no-tts]"""
import json, re, shutil, subprocess, sys, wave
from pathlib import Path

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R))
REM = R / "studio/fusion/remotion"
WD = R / "work/nasdaq_cnn"
VOICE = "ko-kr-podcaster-4"
GAP = 0.3
FPS = 30
# 화면 표기(자막) / 음성 원문 (숫자는 to_spoken 으로 한글 변환)
LINES = [
    "나스닥이 사흘 만에 7.7퍼센트 뛰었습니다. 4월 이후 가장 큰 상승입니다.",
    "18일 나스닥은 1.92퍼센트 올라 24,888.18에 마감했습니다. S&P500은 1.46퍼센트, 다우존스는 1.23퍼센트 올랐습니다.",
    "주도주는 앤트로픽입니다. 12.78퍼센트 급등했고, 21일 나스닥100에 편입됩니다. 반도체도 이번 주 11.2퍼센트 올랐습니다.",
    "그런데 마이크론은 수출통제 여파로 6.22퍼센트 떨어졌습니다. 미국 10년물 금리는 4.99퍼센트, 5퍼센트 턱밑입니다.",
    "화요일엔 고점 대비 12퍼센트 아래였는데, 지금은 9.8퍼센트입니다. 조정은 벗어났지만, 1월 연준이 금리를 올릴지가 변수입니다.",
    "자세한 내용은 설명란에서 확인하세요. 투자 권유가 아닙니다.",
]


def _silences(media, noise="-35dB", dur=0.2):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(media), "-af", f"silencedetect=n={noise}:d={dur}", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    return list(zip(st, en))


def _verify_cut_audio(wavs, spoken):
    """컷별 wav 를 따로 받아쓰기해 (1) 컷 안 숫자가 모두 들리는지 (2) 마지막 낱말이 끝까지 있는지 (3) 앞 컷 꼬리가 머리에 붙지 않았는지 확인.
    원인(2026-12-20): 합본 TTS 를 컷으로 쪼갤 때 경계가 밀려 '1.23퍼센트 올랐습니다' 가 다음 컷 머리로 넘어갔는데 전체 게이트는 통과했다."""
    from ai_gateway import kinetic_subs as ks
    from ai_gateway import quality_gate as QG
    from studio.tools import voice_metrics as vm
    bad = []
    for i, (w, sp) in enumerate(zip(wavs, spoken)):
        ws = QG._merge_split_numbers(ks.transcribe_words(str(w), model_size="small"))
        hw = [x["word"] for x in ws]
        heard = " ".join(hw)
        sw = sp.split()
        want = QG.number_values(sp)
        if want:    # 컷의 마지막 숫자는 반드시 들려야 한다(꼬리 잘림·다음 컷으로 유입 탐지). 중간 숫자는 STT 오인식이 잦아 게이트에 맡긴다.
            last_v = [v for v, _ in QG.number_items(sp)][-1:]
            if vm.missing_values(last_v, QG._heard_numbers(heard)[0]):
                bad.append(f"컷{i} 마지막 숫자 {last_v} 못 들음: ...{heard[-40:]}")
        t_cer = vm.jamo_cer(" ".join(sw[-2:]), " ".join(hw[-2:]))
        h_cer = vm.jamo_cer(" ".join(sw[:2]), " ".join(hw[:2]))
        if t_cer > 0.75:
            bad.append(f"컷{i} 꼬리 불일치(CER {t_cer:.2f}): 대본 '{' '.join(sw[-2:])}' / 들림 '{' '.join(hw[-2:])}'")
        if h_cer > 0.75:
            bad.append(f"컷{i} 머리 불일치(CER {h_cer:.2f}): 대본 '{' '.join(sw[:2])}' / 들림 '{' '.join(hw[:2])}'")
    if bad:
        sys.exit("컷 오디오 검증 실패:\n" + "\n".join(bad))


def _cut_ok(wav, sp):
    """large-v3 로 컷 하나를 받아쓰기: 숫자(소수 끝자리 포함)가 전부 들리고 글자 오차가 작으면 None, 아니면 사유."""
    from ai_gateway import kinetic_subs as ks
    from ai_gateway import quality_gate as QG
    from studio.tools import voice_metrics as vm
    ws = QG._merge_split_numbers(ks.transcribe_words(str(wav), model_size="large-v3"))
    heard = " ".join(w["word"] for w in ws)
    want = [v for v, _ in QG.number_items(sp, 0)]
    miss, _l, trunc = vm.match_values(want, QG._heard_numbers(heard)[0], tol=False)
    if miss:
        return f"숫자 못 들음 {miss}: {heard[:80]}"
    cer = vm.jamo_cer(sp, heard)
    return f"CER {cer:.2f}: {heard[:80]}" if cer > 0.35 else None


def main():
    from ai_gateway.tts_numbers import latin_left_in_tts, to_spoken_tts
    from studio.pipeline import gemini_tts as G
    WD.mkdir(parents=True, exist_ok=True)
    props = json.loads((R / "docs/reports/sian_stills_nasdaq_20261220/props.json").read_text(encoding="utf-8"))
    spoken = [to_spoken_tts(t) for t in LINES]   # 발음 사전(S&P→에스 앤 피) + 소수 자릿수 띄움(일쩜 사 육 퍼센트)
    left = [w for sp in spoken for w in latin_left_in_tts(sp)]
    if left:
        sys.exit(f"TTS 입력에 영문 표기가 남았다(발음 사전에 추가 필요): {left}")
    (WD / "script.txt").write_text("\n".join(LINES), encoding="utf-8")
    (WD / "tts_text.txt").write_text("\n".join(spoken), encoding="utf-8")
    wavs = [WD / f"v_{i:02d}.wav" for i in range(6)]
    if "--no-tts" not in sys.argv or not all(w.exists() for w in wavs):
        # 컷별 합성 + large-v3 검증: 합본 1회 합성은 매번 다른 컷의 소수 끝자리(6.22→6.2)·말끝을 흘렸다(2026-12-20)
        for i, (w, sp) in enumerate(zip(wavs, spoken)):
            for attempt in range(1, 7):
                parts, used, info = G.synth_script([sp], voice=VOICE, style="차분하고 또렷하게 뉴스 앵커처럼")
                G.write_pcm(w, parts[0])
                why = _cut_ok(w, sp)
                print(f"tts cut{i} try{attempt} {used}: {why or 'OK'}", flush=True)
                if not why:
                    break
            else:
                sys.exit(f"컷{i} TTS 6회 모두 검증 실패: {why}")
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
                        "stop_periods=-1:stop_duration=0.2:stop_threshold=-45dB:stop_silence=0.08,"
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
    _verify_cut_audio(wavs, spoken)
    # 합본 오디오: 컷 시작 = 누적, 컷 길이 = 음성 + GAP
    pub = REM / "public/news_econ_nasdaq_20261220"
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
    props["audio"] = {"file": "news_econ_nasdaq_20261220/voice.wav", "muted": False, "duration_s": total}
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
    spoken_sents = [to_spoken_tts(x) for _, x in sents_all]
    aligned = ks.align_to_script(ks.transcribe_words(str(mix), model_size="small"), " ".join(spoken_sents))
    k = 0
    for (ci, x), sp in zip(sents_all, spoken_sents):
        n_w = len(sp.split())
        ws = aligned[k:k + n_w]
        k += n_w
        a_, b_ = ws[0]["start"], ws[-1]["end"]
        srt.append(f"{n}\n{ts(a_)} --> {ts(b_)}\n{x.rstrip('.')}\n")
        n += 1
    out = WD / "econ_nasdaq_20261220_cnn.mp4"
    (WD / "econ_nasdaq_20261220_cnn.srt").write_text("\n".join(srt), encoding="utf-8")
    cmd = f'npx remotion render src/index.ts StoryGenNews "{out}" --props="{pj}" --concurrency=50%'
    print(cmd)
    r = subprocess.run(cmd, cwd=REM, shell=True)
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
