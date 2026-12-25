"""#8055902435 12/25 일본 국방비 v3 시각 교체판(컷1 초상·군비 실사, 컷2 엔화 실물). 음성은 v3 그대로 재사용. 원본 docstring: #8055627387 본 렌더(미리보기까지, 업로드·발행 없음).
단계: cuts(시안 v3 에서 시안 표식 제거한 PNG) → (음성은 work/jp_defense_v3/synth_vox.py: VoxCPM2+clean_ref) → assemble."""
import json, re, subprocess, sys, wave
from pathlib import Path
R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R)]
SD = R / "docs/reports/sian_20261225_jp_defense"
V4 = SD / "v4_assets"
WD = R / "work/jp_defense_v3_fix"
VW = WD / "vox"
NAME = "econ_jp_defense_20261225_v3_fix"
FPS, GAP, SS = 30, 0.35, 4
YEL_ASS = "&H004AD5FF"


def cuts():
    s = (SD / "build_v3.py").read_text(encoding="utf-8")
    s = s.split("meta = {}")[0]
    s = s.replace('src = (D / "build_pd.py").read_text(encoding="utf-8")',
                  'src = re.sub(r" \\(URL은 시트 하단 목록\\)\\s*\\S\\s*시안\\(렌더 전\\)", "", (D / "build_pd.py").read_text(encoding="utf-8")).replace(" · CUT {n}/6", "")')
    s = s.replace(' · 사진 라이선스는 시트 하단 목록 · 시안(렌더 전)', '').replace(' · 시안(렌더 전)', '')
    s = s.replace('d.rectangle([420, 240, W - 40, 280], fill="#06101d", outline=YEL, width=1)', "pass")
    s = s.replace('d.text((430, 244), f"{TL[n][0]} · 모션: {TL[n][1]}", font=ft(FR, 20), fill=YEL); return im, d', "return im, d")
    s = s.replace('im.save(D / f"v3_cut{i:02d}.png")', f'im.save(Path(r"{WD}") / "cuts" / f"cut{{i}}.png")')
    s = s.replace(" · 시안(렌더 전)", "")
    pre, post = s.split("ims = [ns[", 1)
    ns = {"__file__": str(SD / "build_v3.py"), "__name__": "x", "V4": V4}
    exec(compile(pre, "build_v3_clean_a", "exec"), ns)
    exec(compile((SD / "v4_cuts.py").read_text(encoding="utf-8"), "v4_cuts", "exec"), ns)
    exec(compile("ims = [ns[" + post, "build_v3_clean_b", "exec"), ns)


def ff(*a, cwd=None):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-y", *map(str, a)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    if r.returncode:
        sys.exit(r.stderr[-1500:])
    return r.stderr


# 컷별 줌(시작→끝) — 정지 컷 금지(탈-PPT). 컷4 는 지도 쪽으로 더 깊게.
ZOOM = {1: (1.05, 1.12), 2: (1.0, 1.06), 3: (1.0, 1.06), 4: (1.0, 1.10), 5: (1.0, 1.06), 6: (1.0, 1.05)}
PAN = {1: 0, 2: 1, 3: -1, 4: 0, 5: 1, 6: 0}


def clip(i, dur):
    z0, z1 = ZOOM[i]
    zf = f"({z0}+({z1}-{z0})*t/{dur:.3f})"
    W4, H4 = 1080 * SS, 1920 * SS
    # 무떨림: 4배에서 줌·크롭 후 area 다운스케일. 크롭 중심은 위(헤더 고정감)·약한 패럴랙스 패닝
    px = PAN[i]
    x = f"(iw-{W4})/2+({px})*(iw-{W4})*0.3*(t/{dur:.3f}-0.5)"
    flt = (f"[0:v]scale=w='round({W4}*{zf})':h='round({H4}*{zf})':eval=frame:flags=bicubic,"
           f"crop={W4}:{H4}:x='{x}':y='(ih-{H4})/2',scale=1080:1920:flags=area,setsar=1,fade=t=in:st=0:d=0.12,format=yuv420p[v]")
    out = f"clip{i}.mp4"
    ff("-loop", 1, "-framerate", FPS, "-t", f"{dur:.3f}", "-i", f"cuts/cut{i}.png", "-filter_complex", flt, "-map", "[v]", "-r", FPS,
       "-c:v", "libx264", "-crf", 16, "-preset", "medium", f"cuts/{out}", cwd=WD)
    return f"cuts/{out}"


def chunk(text, lim=16):
    out, cur = [], ""
    for w in text.split():
        if cur and len(cur) + 1 + len(w) > lim:
            out.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    return out + ([cur] if cur else [])


def hl(c):
    """한 줄당 핵심 숫자·키워드 딱 1단어만 강조."""
    ws = c.split()
    k = next((j for j, w in enumerate(ws) if re.search(r"\d", w)), None)
    if k is None:
        k = next((j for j, w in enumerate(ws) if re.search(r"핵|잠수함|항의|전쟁국가|반대|독도", w)), None)
    if k is not None:
        ws[k] = r"{\c" + YEL_ASS + "&}" + ws[k] + r"{\c&H00FFFFFF&}"
    return " ".join(ws)


# 문장별 화면 자막(숫자는 대본과 동일 값). 음성 문장 수·순서와 1:1.
DISPLAY = [
    ["일본 5년 국방비가 66조 3천억 엔입니다", "4년 전 계획은 43조 엔이었습니다"],
    ["그런데 늘어난 폭이 큽니다", "23조 엔이 더해져 54% 늘었습니다"],
    ["안보 관련 경비까지 묶으면 약 90조 엔입니다", "66조는 이 안에 들어 있는 몫이라 둘을 더하면 안 됩니다"],
    ["그래서 더 눈길을 끄는 게 있습니다", "원자력 추진 잠수함을 검토한다고 적었습니다", "도입이 정해진 건 아니고 결론은 2027 회계연도 안에 냅니다"],
    ["그러자 반응이 바로 나왔습니다", "중국은 강하게 반대하며 엄중히 항의했고 북한은 일본을 전쟁국가라고 불렀습니다"],
    ["한국 정부는 일본의 방위력 강화가 역내 평화와 안정에 기여하는 방향이어야 한다고 밝혔습니다", "독도 영유권 주장이 문서에 들어간 건 따로 항의했습니다",
     "핵잠 결론과 2031 회계연도 국내총생산 3% 목표 둘을 지켜보세요", "출처는 설명란 정리는 고정댓글에 있습니다"],
]


def sent_times(wavs, spoken):
    """컷 wav 를 Whisper 로 받아 대본 어절에 정렬 → 문장별 (시작, 끝) 초(컷 내부 기준)."""
    from ai_gateway import kinetic_subs as ks
    out = []
    for w, sp in zip(wavs, spoken):
        words = ks.align_to_script(ks.transcribe_words(str(w), model_size="small"), sp)
        sents = [x for x in re.split(r"(?<=[.?!])\s+", sp) if x]
        n = sum(len(x.split()) for x in sents)
        if len(words) != n:
            sys.exit(f"정렬 어절 수 불일치 {len(words)}!={n}")
        k, row = 0, []
        for x in sents:
            m = len(x.split()); row.append((words[k]["start"], words[k + m - 1]["end"])); k += m
        out.append(row)
    return out


def ass(spans, spoken, wavs):
    ts = lambda x: f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"
    ev, srt, n, mx = [], [], 0, 0
    for (a, b), disp, st in zip(spans, DISPLAY, sent_times(wavs, spoken)):
        assert len(disp) == len(st), (disp, st)
        for text, (s0, s1) in zip(disp, st):
            chunks = chunk(text); tot = sum(len(x) for x in chunks); t = a + s0
            for x in chunks:
                d = (s1 - s0) * len(x) / tot; mx = max(mx, len(x)); n += 1
                ev.append(f"Dialogue: 0,{ts(t)},{ts(t + d)},S,,0,0,0,,{hl(x)}")
                srt.append(f"{n}\n{ts(t).replace('.', ',')} --> {ts(t + d).replace('.', ',')}\n{x}\n")
                t += d
    # y≈1425: 하단정렬(2) 글자 바닥 ≈1465 → MarginV 455
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
            "Style: S,Malgun Gothic,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,40,40,455,1\n\n"
            "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    (WD / "subs.ass").write_text(head + "\n".join(ev) + "\n", encoding="utf-8")
    (WD / f"{NAME}.srt").write_text("\n".join(srt), encoding="utf-8")
    return mx


def assemble():
    cj = json.loads((SD / "script_6cuts.json").read_text(encoding="utf-8"))["cuts"]
    wavs = [VW / f"gate_{i}.wav" for i in range(6)]
    frames, t = [0], 0.0
    for w in wavs:
        with wave.open(str(w)) as f:
            t += f.getnframes() / f.getframerate() + GAP
        frames.append(round(t * FPS))
    spans = [(a / FPS, b / FPS) for a, b in zip(frames, frames[1:])]
    ins, flt = [], []
    for i, (w, (a, b)) in enumerate(zip(wavs, spans)):
        ins += ["-i", w]
        flt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,apad=whole_dur={b - a:.4f}[a{i}]")
    ff(*ins, "-filter_complex", ";".join(flt) + ";" + "".join(f"[a{i}]" for i in range(6)) + "concat=n=6:v=0:a=1[o]", "-map", "[o]", "-ac", "2", WD / "voice_mix.wav")
    m = ff("-i", WD / "voice_mix.wav", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-")
    m = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    gain = min(-16 - float(m["input_i"]), -2 - float(m["input_tp"]))
    ff("-i", WD / "voice_mix.wav", "-af", f"volume={gain:.2f}dB", "-ar", 48000, WD / "voice.wav")
    clips = [f'cuts/clip{i + 1}.mp4' if (WD / f'cuts/clip{i + 1}.mp4').exists() else clip(i + 1, b - a) for i, (a, b) in enumerate(spans)]
    (WD / "list.txt").write_text("".join(f"file '{c}'\n" for c in clips), encoding="utf-8")
    ff("-f", "concat", "-safe", 0, "-i", "list.txt", "-c", "copy", "silent.mp4", cwd=WD)
    print("자막 최장 줄:", ass(spans, (VW / "tts_text.txt").read_text(encoding="utf-8").split("\n"), wavs), "자")
    out = WD / f"{NAME}.mp4"
    ff("-i", "silent.mp4", "-i", "voice.wav", "-vf", "subtitles=subs.ass", "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", 18, "-preset", "medium",
       "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", 48000, "-shortest", "-movflags", "+faststart", out.name, cwd=WD)
    print(out, f"총 {spans[-1][1]:.2f}s", " ".join(f"{b - a:.2f}" for a, b in spans))


if __name__ == "__main__":
    {"cuts": cuts, "assemble": assemble}[sys.argv[1]]()
