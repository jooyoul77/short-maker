"""앤트로픽 나스닥100 1편(시안 93cbcec) 실렌더: Edge SunHi TTS → 1.8초 이하 컷 분할 → Remotion StoryGenNews(cnn) → mp4+srt.
approve·발행 없음. 사용: python scripts/render_ant_ndx_cnn.py [--no-tts]"""
import json, re, subprocess, sys, wave
from pathlib import Path

R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R / "scripts")]
from render_nasdaq_cnn import _cut_ok

D = R / "docs/reports/sian_ant_ndx_20261221"
REM = R / "studio/fusion/remotion"
PUB = REM / "public/news_econ_ant_ndx_20261221"
WD = R / "work/ant_ndx"
NAME = "econ_ant_ndx_20261221_cnn"
FPS, GAP, MAX_CUT = 30, 0.25, 1.7

# 샷별 화면 순서. P=실사만 N=실사+큰숫자 C=+카드 F=+타임라인 G=차트만 K=차트+카드 L=차트+타임라인 O=출처
# 샷마다 그 샷에 데이터가 있는 종류만 쓴다(차트 없는 G/K/L 은 엉뚱한 기본 출처 화면이 된다)
PLAN = ["NCKPNC", "NFCPNF", "GNLPGN", "GPLNGPL", "NPCFPNC", "PFOPFO"]
# 실사 확대율(컷마다 달라야 점프컷이 보인다)
ZOOMS = [(1.0, 1.05), (1.32, 1.38), (1.14, 1.19), (1.5, 1.55)]


def variant(base, kind, z):
    s = {k: v for k, v in base.items() if k not in ("cards", "flow", "chart", "bigNumber", "arrow")}
    photo = kind in "PNCF"
    s["layout"] = "hero" if photo else "data"
    s["photo"] = "real" if photo else "graphic"
    s["background"] = {"kind": "still", "asset": "NDAQ" if photo else None, "kenburns": list(z)}
    if kind in "NCF":
        s["bigNumber"] = True
    if kind in "CK":
        s["cards"] = base["_cards"]
    if kind in "FL":
        s["flow"] = base["_flow"]
    if kind in "GKL":
        s["chart"] = base["_chart"]
    s["source"] = base["_credit"] if photo else ""
    return s


def split(a, b, words, first):
    """[a,b] 를 MAX_CUT 이하로 나눈다. 가능하면 낱말 시작 시각에 맞춘다."""
    out, t = [], a
    while b - t > (first if first and not out else MAX_CUT):
        lim = first if first and not out else MAX_CUT
        c = [w for w in words if t + 0.8 <= w <= t + lim and b - w >= 0.6]
        n = c[-1] if c else min(t + lim, (t + b) / 2 if b - t < 2 * lim else t + lim)
        out.append((t, n))
        t = n
    return out + [(t, b)]


def main():
    from ai_gateway.tts_numbers import latin_left_in_tts, to_spoken_tts
    from ai_gateway import audio_defects as AD
    from ai_gateway import econ_voice
    from ai_gateway import kinetic_subs as ks
    WD.mkdir(parents=True, exist_ok=True)
    props = json.loads((D / "props.json").read_text(encoding="utf-8"))
    lines = (D / "script.txt").read_text(encoding="utf-8").splitlines()
    spoken = [to_spoken_tts(t) for t in lines]
    left = [w for sp in spoken for w in latin_left_in_tts(sp)]
    if left:
        sys.exit(f"TTS 입력에 영문 표기가 남았다: {left}")
    (WD / "tts_text.txt").write_text("\n".join(spoken), encoding="utf-8")
    raw = [WD / f"sh_{i:02d}.wav" for i in range(len(lines))]
    # Gemini TTS 무료 일일 한도 초과(2026-12-21) → 영상 전체를 경제 채널 기본 성우 Edge SunHi 로(BRAND §8)
    for i, (w, sp) in enumerate(zip(raw, spoken)):
        if not ("--no-tts" in sys.argv and w.exists()):
            econ_voice.speak(sp, w, work_dir=WD)
        print(f"tts cut{i}: {_cut_ok(w, sp) or 'OK'}", flush=True)   # 참고용. 합격 판정은 아래 검증과 업로드 게이트
    wavs = [WD / f"vt_{i:02d}.wav" for i in range(len(lines))]
    for a, b in zip(raw, wavs):
        AD.trim_tail_burst(a)
        subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(a), "-af",
                        "silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.05:"
                        "stop_periods=-1:stop_duration=0.2:stop_threshold=-45dB:stop_silence=0.08,"
                        "areverse,silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.05,areverse,"
                        "afade=t=in:d=0.03,areverse,afade=t=in:d=0.03,areverse,alimiter=limit=0.89:level=disabled",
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
          + f"concat=n={len(wavs)}:v=0:a=1,loudnorm=I=-15:TP=-2:LRA=11,aresample=48000[o]")
    PUB.mkdir(parents=True, exist_ok=True)
    mix = PUB / "voice.wav"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", fc, "-map", "[o]", "-ac", "2", str(mix)],
                   check=True, capture_output=True)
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
    # 컷 분할
    shots = []
    for i, (base, (a, b), line) in enumerate(zip(props["shots"], spans, lines)):
        base = dict(base, line=line, _cards=base.get("cards"), _flow=base.get("flow"), _chart=base.get("chart"),
                    _credit=props["shots"][0]["source"])
        if i == 0:   # S1 카드·S2 타임라인 등 시안에 없던 조합은 같은 시안 데이터 안에서만 빌린다
            base["_flow"] = props["shots"][1]["flow"]
            base["_chart"] = props["shots"][3]["chart"]
        if i == 5:
            base["_flow"] = dict(props["shots"][1]["flow"], active=2)
        words = [w["start"] for w in aligned if a < w["start"] < b]
        for j, (x, y) in enumerate(split(a, b, words, 1.1 if i == 0 else 0)):
            kind = PLAN[i][j % len(PLAN[i])]
            s = variant(base, kind, ZOOMS[len(shots) % len(ZOOMS)])
            s = {k_: v for k_, v in s.items() if not k_.startswith("_")}
            s.update(index=len(shots), id=f"S{i+1}-{j+1}", start=round(x, 3), end=round(y, 3),
                     duration=round(y - x, 3), frames=[round(x * FPS), round(y * FPS)])
            shots.append(s)
    lens = [s["duration"] for s in shots]
    print(f"컷 {len(lens)}개 · 첫 {lens[0]:.2f}s · 평균 {sum(lens)/len(lens):.2f}s · 최대 {max(lens):.2f}s · 총 {total:.2f}s")
    assert max(lens) <= 1.8 and lens[0] <= 1.2
    props["shots"] = shots
    props["format"].update(frames=round(total * FPS), duration_s=total, transition_frames=1)
    props["audio"] = {"file": "news_econ_ant_ndx_20261221/voice.wav", "muted": False, "duration_s": total}
    props["title"] = "앤트로픽 나스닥100 편입"
    props["static_numbers"] = True
    pj = WD / "props_final.json"
    pj.write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding="utf-8")
    out = WD / f"{NAME}.mp4"
    r = subprocess.run(f'npx remotion render src/index.ts StoryGenNews "{out}" --props="{pj}" --concurrency=50%',
                       cwd=REM, shell=True)
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
