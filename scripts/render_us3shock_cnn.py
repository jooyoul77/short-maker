"""12/23 美 3중 충격 CNN 6컷 본 렌더: Qwen 복제 성우(econ_kshape_b) 컷당 통문장 TTS 1회 → Remotion StoryGenNews(전환 10프레임) → mp4.
발행·approve 없음. 사용: python scripts/render_us3shock_cnn.py [--no-tts]"""
import json, re, subprocess, sys, wave
from pathlib import Path

R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R / "scripts")]
REM = R / "studio/fusion/remotion"
PUBN = "news_us3shock_20261223"
WD = R / "work/us3shock"
NAME = "econ_us3shock_20261223_cnn"
FPS, GAP, TF = 30, 0.35, 10
LINES = [
    "반도체지수가 하루에 4.57% 빠졌습니다. 악재가 셋이나 겹친 날, 무슨 일이었을까요?",
    "하원이 수출통제법을 331 대 0으로 통과시켰습니다. 같은 날 S&P는 엔비디아 신용등급을 AA에서 AA-로 내렸습니다. 이유는 내부통제 결함이었습니다.",
    "그런데 하나가 더 있었습니다. 호르무즈에서 유조선 네 척이 공격받았다고 이란 혁명수비대가 밝혔습니다. 미국산 원유는 3.3% 올라 84달러를 넘었습니다.",
    "그래서 증시가 밀렸습니다. 나스닥은 1.08% 내렸고, 소비자신뢰지수는 102.4에서 92.2로 급락했습니다. 2020년 4월 이후 최대 낙폭입니다. 10년물 금리는 5.01%였습니다.",
    "한국도 남의 일이 아닙니다. 법안은 동맹국에 150일 안에 대중 규제를 맞추라고 요구합니다. 삼성과 SK 중국 공장 예외는 미확인입니다. 기름값과 이자는 시차를 두고 올 수 있습니다.",
    "확정된 건 없습니다. 법안은 대통령 서명 전이고, 오늘 밤 PCE가 변수입니다. 투자 권유 아닙니다. 출처는 설명란에서 확인하세요. "
    "국내 증시 방향은? 삼성전자·SK하이닉스, 장 마감 직후 바로 2편으로 이어 갑니다!",
]
TICKER = ["NVDA -4.60%", "SOX -4.57%", "WTI $84.34 +3.3%", "US10Y 5.01%", "소비자신뢰 92.2", "투자 권유 아님"]
_PRON = [("AA-", "에이에이 마이너스"), ("AA", "에이에이"), ("SK", "에스케이"), ("PCE", "피씨이"), ("2편", "두 번째 편")]
CR_CAP = "United States Capitol - west front.jpg · Public domain · Wikimedia Commons"
CR_CHIP = "Microchip Technology PIC16C63 EPROM · CC0 · Wikimedia Commons"
CR_HOR = "USS Taylor passes tanker, Strait of Hormuz · Public domain · Wikimedia Commons"


def ff(*args):
    return subprocess.run(["ffmpeg", "-hide_banner", "-y", *map(str, args)], check=True, capture_output=True,
                          text=True, encoding="utf-8", errors="replace").stderr


def spoken_of(t):
    from ai_gateway.tts_numbers import to_spoken_tts
    for a, b in _PRON:
        t = t.replace(a, b)
    return to_spoken_tts(t).replace("십년물", "십 년물")


def shots_def():
    def st(label, value, delta=None, tone="down"):
        d = {"label": label, "value": value, "tone": tone}
        if delta:
            d["delta"] = delta
        return d

    def card(label, value, note, tone="down"):
        return {"label": label, "value": value, "note": note, "tone": tone}
    bar = {"kind": "bar", "title": "소비자신뢰지수(컨퍼런스보드)", "unit": "", "source": "컨퍼런스보드 · 뉴스핌 2026-12-23",
           "series": [{"label": "11월(수정)", "value": 102.4}, {"label": "12월", "value": 92.2}]}
    common = {"photo": "graphic", "subtitle": None, "line": "", "source": ""}
    return [
        dict(common, id="S1", headline="하루 -4.57%, 반도체에 악재 3개가 겹친 날", chiron="속보 · 악재 3개 겹친 날",
             stats=[st("필라델피아 반도체지수", "-4.57%")], chart=None, photo="real", layout="hero", bigNumber=True,
             background={"kind": "still", "asset": "S1", "kenburns": [1, 1.06]}, source=CR_CHIP),
        dict(common, id="S2", headline="하원 331:0 통과, 엔비디아 신용등급 강등", chiron="강등",
             stats=[st("하원 수출통제법 통과", "331:0", tone="flat")], chart=None, photo="real", layout="hero", bigNumber=True,
             cards=[card("S&P 엔비디아", "AA→AA-", "전망 부정적"), card("엔비디아 주가", "-4.6%", "당일"),
                    card("2031년 만기 회사채", "5.71%", "수익률 +8bp")],
             flow={"title": "강등 사유 (S&P)", "active": -1, "steps": [
                 {"label": "내부통제 결함", "value": "경영진 감독 미흡"}, {"label": "수출통제 위반·조사 위험", "value": "보도 기준"},
                 {"label": "등급 AA → AA-", "value": "전망 부정적"}]},
             background={"kind": "still", "asset": "S2", "kenburns": [1, 1.06]}, source=CR_CAP),
        dict(common, id="S3", headline="호르무즈 유조선 4척 피격 주장, 유가 +3.3%", chiron="그런데 하나 더",
             stats=[st("미국산 원유(WTI)", "+3.3%", "$84.34", "up")], chart=None, photo="real", layout="hero", bigNumber=True,
             cards=[card("피격 유조선", "4척", "이란 혁명수비대 주장"), card("공격 주체", "미명시", "보도 기준", "flat")],
             background={"kind": "still", "asset": "S3", "kenburns": [1, 1.06]}, source=CR_HOR),
        dict(common, id="S4", headline="증시 하락, 소비자신뢰 92.2로 급락", chiron="그래서 증시가 밀렸다",
             stats=[st("소비자신뢰지수 전월 대비", "-10.2p")], chart=bar, layout="data", arrow="down",
             cards=[card("소비자신뢰 12월", "92.2", "전월 102.4"), card("최대 낙폭", "2020.4~", "이후 처음"),
                    card("미 10년물", "5.01%", "전날과 같음", "flat")],
             background={"kind": "still", "asset": None}),
        dict(common, id="S5", headline="한국도 남의 일 아니다: 150일 안에 규제 일치", chiron="내 지갑·한국",
             stats=[st("동맹국 대중 규제 일치 요구", "150일", tone="flat")], chart=None, photo="real", layout="hero", bigNumber=True,
             cards=[card("MATCH법 요구", "150일", "공식", "flat"), card("삼성·SK 중국 공장", "미확인", "예외 여부", "flat"),
                    card("기름값·이자", "해석", "시차 두고 올 수 있음", "flat")],
             flow={"title": "구분", "active": -1, "steps": [
                 {"label": "공식 · 동맹국 150일 요구", "value": "확인"}, {"label": "미확인 · 삼성·SK 예외", "value": "미확인"},
                 {"label": "해석 · 기름값·이자 시차", "value": "가정"}]},
             background={"kind": "still", "asset": "S5", "kenburns": [1.06, 1]}, source=CR_CHIP),
        dict(common, id="S6", headline="확정된 건 없다, 오늘 밤 PCE가 변수", chiron="국내 증시 방향은?",
             stats=[st("법안", "서명 전", tone="flat")], chart=None, layout="data", outroSource="국내 증시 방향은?",
             cards=[card("확정", "없음", "법안 대통령 서명 전", "flat"), card("변수", "PCE", "오늘 밤 11월 발표", "flat"),
                    card("다음 편", "2편", "장 마감 직후", "flat")],
             background={"kind": "still", "asset": None}),
    ]


def main():
    from ai_gateway import audio_defects as AD, econ_tts, voice_guard, kinetic_subs as ks
    from ai_gateway.tts_numbers import latin_left_in_tts
    from render_nasdaq_cnn import _cut_ok
    from sm.engines.gate import check_cnn_standard
    WD.mkdir(parents=True, exist_ok=True)
    spoken = [spoken_of(t) for t in LINES]
    if left := [w for s in spoken for w in latin_left_in_tts(s)]:
        sys.exit(f"TTS 입력에 영문 표기가 남았다: {left}")
    (WD / "script.txt").write_text("\n".join(LINES), encoding="utf-8")
    (WD / "tts_text.txt").write_text("\n".join(spoken), encoding="utf-8")
    raw = [WD / f"sh_{i:02d}.wav" for i in range(6)]
    meta = WD / "tts_engine.json"
    if not ("--no-tts" in sys.argv and meta.exists() and all(w.exists() for w in raw)):
        for w in raw:
            w.unlink(missing_ok=True)
        econ_tts.clone_batch([{"text": s, "out": str(w)} for s, w in zip(spoken, raw)], print)
        meta.write_text(json.dumps({"engine": econ_tts.CLONE, "voice_id": econ_tts.CLONE_VOICE_ID, "count": 6}), encoding="utf-8")
    used = json.loads(meta.read_text(encoding="utf-8"))
    TRIM = ("silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.05,"
            "areverse,silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.12,areverse,"
            "afade=t=in:d=0.03,areverse,afade=t=in:d=0.10,areverse")
    wavs = [WD / f"vt_{i:02d}.wav" for i in range(6)]
    for i, (a, b) in enumerate(zip(raw, wavs)):
        AD.trim_tail_burst(a)
        ff("-i", a, "-af", TRIM, b)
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
    ff(*inputs, "-filter_complex", ";".join(flt) + ";" + "".join(f"[a{i}]" for i in range(6)) + "concat=n=6:v=0:a=1[o]",
       "-map", "[o]", "-ac", "2", mix)
    m = ff("-i", mix, "-af", "loudnorm=print_format=json", "-f", "null", "-")
    m = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    gain = min(-16 - float(m["input_i"]), -2 - float(m["input_tp"]))
    ff("-i", mix, "-af", f"volume={gain:.2f}dB", "-ar", "48000", voice)
    (REM / "public" / PUBN / "voice.wav").write_bytes(voice.read_bytes())

    base = json.loads((R / "docs/reports/sian_stills_20261220/props.json").read_text(encoding="utf-8"))
    shots = shots_def()
    for i, (s, (a, b), l) in enumerate(zip(shots, spans, LINES)):
        s.update(index=i, start=round(a, 3), end=round(b, 3), duration=round(b - a, 3), frames=[frames[i], frames[i + 1]], line=l)
    props = {k: base[k] for k in ("schema", "template", "palette", "type_scale", "layout", "warnings", "outDir")}
    props.update(
        generatedAt="2026-12-23T00:00:00.000Z", slug="econ_us3shock_20261223", title="12/23 美 3중 충격 — 하루 -4.57%, 반도체에 악재 3개가 겹친 날",
        brand="숫자로 읽는 세상", kicker="속보 · 뉴욕증시", headline="하루 -4.57%, 반도체에 악재 3개가 겹친 날",
        ticker=TICKER, tickerLabel="마켓", source="뉴스핌 2026-12-23 · 투자 권유 아님",
        format={"width": 1080, "height": 1920, "fps": FPS, "frames": frames[-1], "duration_s": round(total, 2), "aspect": "9:16", "transition_frames": TF},
        shots=shots, assets={"S1": f"{PUBN}/chip.jpg", "S2": f"{PUBN}/capitol.jpg", "S3": f"{PUBN}/hormuz.jpg", "S5": f"{PUBN}/chip.jpg"},
        audio={"file": f"{PUBN}/voice.wav", "muted": False, "duration_s": round(total, 2)}, renderer={"scrim": "light", "skin": "cnn"})
    if errs := check_cnn_standard(props):
        sys.exit("\n".join(errs))
    pj = WD / "props_final.json"
    pj.write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding="utf-8")

    sents = [x for l in LINES for x in re.split(r"(?<=[.?!])\s+", l) if x]
    sp_s = [spoken_of(x) for x in sents]
    aligned = ks.align_to_script(ks.transcribe_words(str(voice), model_size="small"), " ".join(sp_s))

    def ts(x):
        return f"{int(x // 3600):02d}:{int(x % 3600 // 60):02d}:{x % 60:06.3f}".replace(".", ",")
    srt, k = [], 0
    for n, (x, sp) in enumerate(zip(sents, sp_s), 1):
        ws = aligned[k:k + len(sp.split())]
        k += len(sp.split())
        srt.append(f"{n}\n{ts(ws[0]['start'])} --> {ts(ws[-1]['end'])}\n{x.rstrip('.!')}\n")
    (WD / f"{NAME}.srt").write_text("\n".join(srt), encoding="utf-8")
    out = WD / f"{NAME}.mp4"
    r = subprocess.run(f'npx remotion render src/index.ts StoryGenNews "{out}" --props="{pj}" --concurrency=50%', cwd=REM, shell=True)
    if r.returncode:
        sys.exit(r.returncode)
    spec = {"engine": used["engine"], "voice_id": used["voice_id"]}
    voice_guard.write_voice_sidecar(out, spec, spec, audio=voice, reference=econ_tts.REF_WAV if used["engine"] == econ_tts.CLONE else None)
    print(f"{out} · 총 {total:.2f}s · " + " ".join(f"{b - a:.2f}" for a, b in spans))


if __name__ == "__main__":
    main()
