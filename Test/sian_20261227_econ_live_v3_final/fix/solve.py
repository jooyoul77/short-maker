"""숨소리 근본해결: 원본 VoxCPM2 raw 컷 → 에너지 기반 숨소리 구간 mute-only(길이 불변) + 전/후 Whisper 글자 일치 게이트(실패 시 보호마진 확장 재시도)."""
import sys, json, re, subprocess
import numpy as np
sys.path.insert(0, r"D:/shorts-maker/Test/audio_utils")
import auto_debreath as ad
from pathlib import Path
HERE = Path(__file__).parent; V = HERE.parent/"vox"; SR = 48000
OUT_MP3 = Path(r"D:/shorts_preview/econ_20261227_voice_solved.mp3")
OUT_JSON = Path(r"D:/shorts_preview/econ_20261227_voice_solved.json")

def load(p):
    t = HERE/(Path(p).stem+"_48k.wav"); ad._ffmpeg_to_wav(Path(p), t, SR); return ad.read_wav(t)[0]

def trim_idx(g):  # 제작 때(trim_audio.py)와 동일한 컷 자르기 인덱스 (gate_i 기준)
    h = int(SR*.01); n = len(g)//h
    rms = np.array([np.sqrt(np.mean(g[k*h:(k+1)*h]**2)+1e-12) for k in range(n)]); db = 20*np.log10(rms)
    act = np.where(db > db.max()-38)[0]
    return max(0, act[0]*h-int(.12*SR)), min(len(g), (act[-1]+1)*h+int(.30*SR))

def plan(x, guard_on, min_run=0.12, rel=26.0, guard_off=0.03):
    """말소리 임계(T=p99-rel dB) 미만이 min_run 이상 이어지는 구간 = 숨소리/무음 → 시작 guard_off, 끝 guard_on 만큼 보호하고 mute."""
    h = int(SR*.01); n = len(x)//h
    db = 20*np.log10(np.sqrt((x[:n*h].reshape(n, h)**2).mean(1))+1e-9)
    T = np.percentile(db, 99)-rel; low = db < T
    segs = []; k = 0
    while k < n:
        if low[k]:
            j = k
            while j < n and low[j]: j += 1
            if (j-k)*.01 >= min_run:
                a = k*.01+(guard_off if k > 0 else 0); b = j*.01-(guard_on if j < n else 0)
                if b > a: segs.append({"start": round(a, 3), "end": round(b, 3), "kind": "breath"})
                sb = max(b, a)
                if j < n and j*.01-.05 > sb+.02: segs.append({"start": round(sb, 3), "end": round(j*.01-.05, 3), "kind": "soft"})
            k = j
        else: k += 1
    return segs, float(T)

def apply_plan(x, segs, g=0.05, fade=0.015):
    y = ad.apply_silence(x, SR, ad.merge([s for s in segs if s["kind"] != "soft"]))
    G = np.ones(len(x), dtype=np.float32); f = int(fade*SR)
    for s in segs:
        if s["kind"] != "soft": continue
        a, b = int(s["start"]*SR), int(s["end"]*SR)
        G[a:b] = np.minimum(G[a:b], g)
        G[max(0, a-f):a] = np.minimum(G[max(0, a-f):a], np.linspace(1, g, a-max(0, a-f), dtype=np.float32))
        G[b:b+f] = np.minimum(G[b:b+f], np.linspace(g, 1, len(G[b:b+f]), dtype=np.float32))
    return y*G

def norm(s): return re.sub(r"[^0-9A-Za-z가-힣]", "", s)
_M = None
SCRIPT = ["성장률 추정치는 3.1%에서 0.8%로 꺾였는데, 1월 금리 인상 확률은 85%라는 겁니다.",
          "애틀랜타 연은 추정치인데요, 12월 1일 3.1%였던 4분기 전망이 23일엔 0.8%까지 내려온 겁니다. 다만 공식 통계는 아니에요.",
          "문제는 물가인데요, 11월 PCE는 3.8%, 근원은 3.4%예요. 연준이 금리를 쉽게 못 내리는 겁니다.",
          "10년물 금리는 23일 5.03%까지 올랐고, 24일엔 5.04%였습니다.",
          "연준은 12월에 올려 4%에서 4.25%인데요, 시장은 1월 0.25%포인트 추가 인상 확률을 85%로 봅니다.",
          "한국 기준금리는 3.25%라, 미국 금리가 더 오르면 환율과 대출 금리 부담이 같이 커질 수 있는 겁니다. 출처는 설명란, 투자 권유는 아닙니다."]
def whisper(x, tag):
    """초기 프롬프트=대본 → 전/후 동일 편향으로 ASR 흔들림(연준/연주, 사/4) 억제. 차이는 실제 음성 훼손만 반영."""
    global _M
    from faster_whisper import WhisperModel
    if _M is None: _M = WhisperModel("small", device="cpu", compute_type="int8")
    p = HERE/f"w_{tag}.wav"; ad.write_wav(p, x, SR); w16 = HERE/f"w_{tag}_16k.wav"; ad._ffmpeg_to_wav(p, w16, 16000)
    audio = ad.read_wav(w16)[0]
    prompt = " ".join(SCRIPT) if tag.endswith("all") else SCRIPT[int(tag[1])]
    segs, _ = _M.transcribe(audio, language="ko", word_timestamps=False, vad_filter=False, condition_on_previous_text=False,
                            initial_prompt=prompt, temperature=0.0, beam_size=5)
    return norm("".join(s.text for s in segs))
import difflib
def sim(a, b): return difflib.SequenceMatcher(None, a, b).ratio()
SC = None
def whole_ok(Bx, Rx):
    global SC
    SC = norm("".join(SCRIPT)); fb, fr = whisper(Bx, "Ball"), whisper(Rx, "Rall")
    return fb, fr, (fb == fr) or (sim(fr, SC) >= sim(fb, SC))   # 긴 오디오 ASR 흔들림은 대본 일치도(후>=전)로 판정, 컷별 일치 게이트와 병행

def residual(x, T):  # 숨소리 잔류: 말소리 임계 아래·-70dB 위 에너지가 120ms+ 이어지는 곳
    h = int(SR*.01); n = len(x)//h
    db = 20*np.log10(np.sqrt((x[:n*h].reshape(n, h)**2).mean(1))+1e-9); m = (db < T) & (db > -70)
    best = run = 0
    for v in m: run = run+1 if v else 0; best = max(best, run)
    return best*10

LADDER = (0.06, 0.10, 0.14, 0.20)
raws = []
for i in range(6):
    raw = load(V/f"raw_{i}.wav"); gate = load(V/f"gate_{i}.wav"); a, b = trim_idx(gate); raws.append(raw[a:b])
F0 = [whisper(r, f"b{i}") for i, r in enumerate(raws)]
for floor_g in LADDER:
    base, res, rep_cuts = [], [], []
    for i in range(6):
        raw, f0 = raws[i], F0[i]
        for guard in [g for g in LADDER if g >= floor_g]:
            segs, T = plan(raw, guard)
            y = apply_plan(raw, segs)
            f1 = whisper(y, f"a{i}")
            ok = (f0 == f1) and len(y) == len(raw)
            print(floor_g, i, "guard", guard, "mute", len(segs), "OK" if ok else f"FAIL", flush=True)
            if ok: break
        base.append(raw); res.append(y)
        rep_cuts.append({"cut": i, "guard_on": guard, "segments": segs, "note": "breath=0볼륨, soft=-26dB(보호마진 안쪽 잔여 숨꼬리)", "T_db": round(T, 1), "whisper_before": f0, "whisper_after": f1,
                         "gate_pass": ok, "residual_before_ms": residual(raw, T), "residual_after_ms": residual(y, T)})
    fb, fr, wok = whole_ok(np.concatenate(base), np.concatenate(res))
    if wok and all(c["gate_pass"] for c in rep_cuts): break
    print("전체 이어붙인 Whisper 불일치 → 보호 마진 확장", flush=True)
B, R = np.concatenate(base), np.concatenate(res)
ad.write_wav(HERE/"base.wav", B, SR); ad.write_wav(HERE/"res.wav", R, SR)
LN = "loudnorm=I=-16:TP=-2"
for n, o in (("base", HERE/"base.mp3"), ("res", OUT_MP3)):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(HERE/f"{n}.wav"), "-af", LN, "-b:a", "192k", str(o)], check=True)
dur = lambda p: float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]).decode())
db_, dr_ = dur(HERE/"base.mp3"), dur(OUT_MP3)
# 전체 이어붙인 결과 전/후 Whisper (경계 포함) 최종 게이트
rep = {"source": "vox/raw_0..5.wav (VoxCPM2 원본 컷, 제작 trim 인덱스 동일)", "method": "mute-only(에너지 기반 숨소리 구간 0 덮기, 20ms 페이드, 길이 불변)",
       "base_len_sec": round(db_, 3), "result_len_sec": round(dr_, 3), "len_diff_sec": round(abs(dr_-db_), 3),
       "production_voice_final_sec": round(dur(HERE.parent/"voice_final.mp3"), 3),
       "whisper_all_before": fb, "whisper_all_after": fr, "whisper_all_exact_match": fb == fr, "script_sim_before": round(sim(fb, SC), 4), "script_sim_after": round(sim(fr, SC), 4), "whisper_all_match": wok,
       "cuts": rep_cuts, "pass": wok and abs(dr_-db_) <= .05 and all(c["gate_pass"] for c in rep_cuts)}
OUT_JSON.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: rep[k] for k in ("base_len_sec", "result_len_sec", "len_diff_sec", "production_voice_final_sec", "whisper_all_match", "pass")}, ensure_ascii=False))
print([(c["cut"], c["guard_on"], c["residual_before_ms"], c["residual_after_ms"]) for c in rep_cuts])
