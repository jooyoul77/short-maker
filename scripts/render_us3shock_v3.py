"""12/23 美 3중 충격 v3 본 렌더: 시안 v3(make_us3shock_sheet_v3) HTML 컷을 그대로 PNG 로 뽑아
ffmpeg 로 컷별 모션(슬로우줌·차트 와이프) + 컷당 TTS(econ_kshape_b) + 자막 번인 → mp4. 발행·approve 없음.
사용: python scripts/render_us3shock_v3.py [--no-tts]  (기본은 work/us3shock 의 검증 완료 TTS 재사용 --no-tts 와 동일하게 없으면 생성)"""
import json, re, subprocess, sys, wave
from pathlib import Path

R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R / "scripts")]
import make_us3shock_sheet_v3 as V
import render_us3shock_cnn as C

WD = R / "work/us3shock_v3"
SRC = R / "work/us3shock"
NAME = "econ_us3shock_20261223_v3_fixed" if "--fixed" in sys.argv else "econ_us3shock_20261223_v3"
SS = 4  # 무떨림: 4배 초해상도에서 줌(정수 반올림 오차 = 출력 1/4px)한 뒤 area 다운스케일
FPS, GAP = 30, 0.35
HIDE = {"on": False}
# 컷별 (공개 전 와이프 방향 or None, 줌 시작→끝)
REVEAL = {1: "wipeup", 2: None, 3: "wipeup", 4: "wipeleft", 5: "wipeleft", 6: None}
ZOOM = {1: (1.0, 1.05), 2: (1.0, 1.05), 3: (1.0, 1.05), 4: (1.0, 1.0), 5: (1.0, 1.06), 6: (1.0, 1.04)}


def ff(*args, cwd=None):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-y", *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=cwd)
    if r.returncode:
        sys.exit(r.stderr[-1500:])
    return r.stderr


def patch():
    """시안 v3 의 컷 번호·모션 라벨 제거, 공개 전(hide) 상태에서는 차트·화살표 숨김."""
    orig_frame, orig_chart, orig_map = V.frame, V.chart, V.map_html

    def frame(i, inner, bgs=None, alpha=.55, src=""):
        h = orig_frame(i, inner, bgs, alpha, src)
        h = h.replace(f"마켓 브리핑 · 컷 {i}/6", "마켓 브리핑")
        h = re.sub(r'<div[^>]*>▶ 모션:[^<]*</div>', "", h)
        return h

    def chart(opt, top, h, left=40, w=1000, cid="c"):
        if HIDE["on"]:
            return (f'<div style="position:absolute;top:{top}px;left:{left}px;width:{w}px;height:{h}px;'
                    f'background:rgba(7,11,20,.72);border-radius:12px;"></div>')
        return orig_chart(opt, top, h, left, w, cid)

    def map_html():
        s = orig_map()
        if HIDE["on"]:
            k = s.rfind('<defs><marker id="ar"')
            s = s[:k] + "</svg>"
        return s
    V.frame, V.chart, V.map_html = frame, chart, map_html


def shoot():
    from playwright.sync_api import sync_playwright
    patch()
    (WD / "cuts").mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        for i in range(1, 7):
            for hide in ([False, True] if REVEAL[i] else [False]):
                HIDE["on"] = hide
                pg.set_content(V.scene(i), wait_until="load")
                pg.wait_for_timeout(600)
                pg.screenshot(path=str(WD / "cuts" / f"cut{i}{'_pre' if hide else ''}.png"))
        b.close()


def voice(spoken):
    """검증 완료 TTS(sh_*.wav, econ_kshape_b 클론) 재사용 + 트림·QC·loudnorm -16."""
    from ai_gateway import audio_defects as AD, econ_tts
    from render_nasdaq_cnn import _cut_ok
    raw = [SRC / f"sh_{i:02d}.wav" for i in range(6)]
    meta = json.loads((SRC / "tts_engine.json").read_text(encoding="utf-8"))
    tts_txt = (SRC / "tts_text.txt").read_text(encoding="utf-8").splitlines()
    if tts_txt != spoken or not all(w.exists() for w in raw) or "--no-tts" not in sys.argv and "--reuse" not in sys.argv:
        raw = [WD / f"sh_{i:02d}.wav" for i in range(6)]
        for w in raw:
            w.unlink(missing_ok=True)
        econ_tts.clone_batch([{"text": s, "out": str(w)} for s, w in zip(spoken, raw)], print)
        meta = {"engine": econ_tts.CLONE, "voice_id": econ_tts.CLONE_VOICE_ID}
    assert meta["voice_id"] == "econ_kshape_b", meta
    TRIM = ("silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.05,"
            "areverse,silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.12,areverse,"
            "afade=t=in:d=0.03,areverse,afade=t=in:d=0.10,areverse")
    wavs = []
    for i, a in enumerate(raw):
        b = WD / f"vt_{i:02d}.wav"
        ff("-i", a, "-af", TRIM, b)
        if bad := AD.audit_wav(b, check_true_peak=True)["issues"]:
            sys.exit(f"오디오 결함 {b.name}: {bad}")
        print(f"tts cut{i + 1}: {_cut_ok(b, spoken[i]) or 'OK'}", flush=True)
        wavs.append(b)
    return wavs, meta


def mix(wavs):
    frames, t = [0], 0.0
    for w in wavs:
        with wave.open(str(w)) as f:
            t += f.getnframes() / f.getframerate() + GAP
        frames.append(round(t * FPS))
    spans = [(a / FPS, b / FPS) for a, b in zip(frames, frames[1:])]
    inputs, flt = [], []
    for i, (w, (a, b)) in enumerate(zip(wavs, spans)):
        inputs += ["-i", w]
        flt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,apad=whole_dur={b - a:.4f}[a{i}]")
    m_, v_ = WD / "voice_mix.wav", WD / "voice.wav"
    ff(*inputs, "-filter_complex", ";".join(flt) + ";" + "".join(f"[a{i}]" for i in range(6)) + "concat=n=6:v=0:a=1[o]",
       "-map", "[o]", "-ac", "2", m_)
    m = ff("-i", m_, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-")
    m = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    gain = min(-16 - float(m["input_i"]), -2 - float(m["input_tp"]))
    ff("-i", m_, "-af", f"volume={gain:.2f}dB", "-ar", "48000", v_)
    return v_, spans


def clip(i, dur):
    z0, z1 = ZOOM[i]
    A = f"cuts/cut{i}.png"
    ins = ["-loop", "1", "-framerate", FPS, "-t", f"{dur:.3f}"]
    if REVEAL[i]:
        inp = [*ins, "-i", f"cuts/cut{i}_pre.png", *ins, "-i", A, *ins, "-i", A]
        head = f"[0:v][1:v]xfade=transition={REVEAL[i]}:duration=1.0:offset=0.35[x];"
    else:
        inp = [*ins, "-i", A, *ins, "-i", A, *ins, "-i", A]
        head = "[0:v]null[x];"
    if "--fixed" in sys.argv:
        zf = f"({z0}+({z1}-{z0})*t/{dur:.3f})"
        zoom = (f"[x]scale=w='round({1080 * SS}*{zf})':h='round({1920 * SS}*{zf})':eval=frame:flags=bicubic,"
                f"crop={1080 * SS}:{1920 * SS},scale=1080:1920:flags=area,setsar=1[z];")
    else:  # v3 원본(떨림 원인): 폭을 짝수 정수로 trunc → 1~2px 계단 줌·크롭 오프셋 → 부들부들
        zoom = f"[x]scale=w='trunc(1080*({z0}+({z1}-{z0})*t/{dur:.3f})/2)*2':h=-2:eval=frame,crop=1080:1920,setsar=1[z];"
    flt = (head + zoom +
           "[2:v]split[s1][s2];[s1]crop=1080:100:0:0[top];[s2]crop=1080:70:0:1850[bot];"
           f"[z][top]overlay=0:0[z1];[z1][bot]overlay=0:1850,fade=t=in:st=0:d=0.15,format=yuv420p[v]")
    out = f"cuts/clip{i}.mp4"
    ff(*inp, "-filter_complex", flt, "-map", "[v]", "-r", FPS, "-c:v", "libx264", "-crf", 16, "-preset", "medium", out, cwd=WD)
    return out


def chunk(sentence, lim=16):
    ws, out, cur = sentence.split(), [], ""
    for w in ws:
        if cur and len(cur) + 1 + len(w) > lim:
            out.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    return out + ([cur] if cur else [])


def ass(spans, lines, wavs):
    """컷당 실제 음성 길이 안에서 문장→16자 이하 조각, 글자 수 비례 타이밍."""
    def ts(x):
        return f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"
    ev, srt, n = [], [], 0
    for (a, b), l, w in zip(spans, lines, wavs):
        with wave.open(str(w)) as f:
            vd = f.getnframes() / f.getframerate()
        sents = [x for x in re.split(r"(?<=[.?!])\s+", l) if x]
        chunks = [(s_i, c.rstrip(".!,")) for s_i, s in enumerate(sents) for c in chunk(s)]
        tot = sum(len(c) for _, c in chunks) or 1
        t = a + 0.05
        for _, c in chunks:
            d = vd * len(c) / tot
            ev.append(f"Dialogue: 0,{ts(t)},{ts(t + d)},S,,0,0,0,,{c}")
            n += 1
            srt.append(f"{n}\n{ts(t).replace('.', ',')} --> {ts(t + d).replace('.', ',')}\n{c}\n")
            t += d
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,"
            "ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
            "Style: S,Malgun Gothic,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,40,40,150,1\n\n"
            "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    (WD / "subs.ass").write_text(head + "\n".join(ev) + "\n", encoding="utf-8")
    (WD / f"{NAME}.srt").write_text("\n".join(srt), encoding="utf-8")
    mx = max(len(c) for _, c in chunks)
    return mx


def main():
    WD.mkdir(parents=True, exist_ok=True)
    spoken = [C.spoken_of(t) for t in C.LINES]
    wavs, meta = voice(spoken)
    vo, spans = mix(wavs)
    if not (all((WD / "cuts" / f"cut{i}.png").exists() for i in range(1, 7)) and "--reuse" in sys.argv):
        shoot()
    clips = [clip(i + 1, b - a) for i, (a, b) in enumerate(spans)]
    (WD / "list.txt").write_text("".join(f"file '{c}'\n" for c in clips), encoding="utf-8")
    ff("-f", "concat", "-safe", 0, "-i", "list.txt", "-c", "copy", "silent.mp4", cwd=WD)
    print("자막 최장 줄:", ass(spans, C.LINES, wavs), "자")
    out = WD / f"{NAME}.mp4"
    ff("-i", "silent.mp4", "-i", "voice.wav", "-vf", "subtitles=subs.ass", "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", 18,
       "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", 48000, "-shortest", "-movflags", "+faststart",
       out.name, cwd=WD)
    print(out, f"총 {spans[-1][1]:.2f}s", " ".join(f"{b - a:.2f}" for a, b in spans))


if __name__ == "__main__":
    main()
