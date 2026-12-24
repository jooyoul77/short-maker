"""#8030531167 us10y v4 VoxCPM2 음성(work/us10y_v4_vox/gate_*.wav)으로 미리보기 mp4 재조립. 업로드·발행·approve 없음.
기존 v4 렌더 스크립트·공용 코드는 수정하지 않고 상수만 import 한다."""
import json, re, subprocess, sys, wave
from pathlib import Path
R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R / "scripts")]
import render_us10y_cnn_v4 as V
from ai_gateway.tts_numbers import to_spoken_tts
from ai_gateway import kinetic_subs as ks

FPS, GAP = V.FPS, V.GAP
VW = R / "work/us10y_v4_vox"
NAME = "econ_us10y_20261224_voxcpm2_preview"
OUTD = Path(r"D:/shorts_preview")
PUB = V.REM / f"public/news_{NAME}"
lines = V.LINES
wavs = [VW / f"gate_{i}.wav" for i in range(6)]
norm = lambda s: re.sub(r"[^0-9가-힣a-zA-Z]", "", s)
spans, t = [], 0.0
for w in wavs:
    with wave.open(str(w)) as f:
        d = f.getnframes() / f.getframerate()
    spans.append((round(t * FPS) / FPS, round((t + d + GAP) * FPS) / FPS)); t = spans[-1][1]
total = t
ins, flt = [], []
for i, (w, (a, b)) in enumerate(zip(wavs, spans)):
    ins += ["-i", str(w)]
    flt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,apad=whole_dur={b - a:.4f}[a{i}]")
fc = ";".join(flt) + ";" + "".join(f"[a{i}]" for i in range(6)) + "concat=n=6:v=0:a=1,anull[o]"
PUB.mkdir(parents=True, exist_ok=True)
mix = PUB / "voice.wav"
subprocess.run(["ffmpeg", "-hide_banner", "-y", *ins, "-filter_complex", fc, "-map", "[o]", "-ac", "2", str(mix)], check=True, capture_output=True)
m = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(mix), "-af", "loudnorm=print_format=json", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
m = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
gain = min(-16 - float(m["input_i"]), -2 - float(m["input_tp"]))
flat = VW / "voice_gain.wav"
subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(mix), "-af", f"volume={gain:.2f}dB", "-ar", "48000", str(flat)], check=True, capture_output=True)
flat.replace(mix)
print(f"gain {gain:+.2f}dB (입력 {m['input_i']} LUFS)")
OUTD.mkdir(exist_ok=True)
mp3 = OUTD / f"{NAME}.mp3"
subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(mix), "-b:a", "192k", str(mp3)], check=True, capture_output=True)
# Whisper 1:1 검증(컷별 + 전체)
spoken = (VW / "tts_text.txt").read_text(encoding="utf-8").split("\n")
rep = []
for i, w in enumerate(wavs):
    txt = " ".join(x["word"].strip() for x in ks.transcribe_words(str(w), model_size="small"))
    a, b = norm(txt), norm(spoken[i])
    import difflib
    sm = difflib.SequenceMatcher(None, a, b); miss = sum(j2 - j1 for tag, j1, j2, k1, k2 in sm.get_opcodes() if tag in ("delete", "replace"))
    miss_b = sum(j2 - j1 for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag in ("insert", "replace"))
    rep.append(dict(cut=i, ratio=round(sm.ratio(), 3), missing_chars=miss_b, tail_ok=a[-3:] == b[-3:], stt=txt)); print(rep[-1], flush=True)
(VW / "whisper_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
# 자막 정렬
sents = [(ci, x) for ci, l in enumerate(lines) for x in re.split(r"(?<=[.])\s+", l) if x]
sp_s = [to_spoken_tts(x) for _, x in sents]
aligned = ks.align_to_script(ks.transcribe_words(str(mix), model_size="small"), " ".join(sp_s))
props = json.loads((V.D / "props_v4.json").read_text(encoding="utf-8"))
s0 = props["shots"][0]
s0["chiron"] = "경제 위기 신호? 美 10년물 5.03%"
props["ticker"][0] = "경제 위기 신호? 美 10년물 5.03% · 1년 새 +0.85%p"
for s, (a, b), line in zip(props["shots"], spans, lines):
    s.update(start=round(a, 3), end=round(b, 3), duration=round(b - a, 3), frames=[round(a * FPS), round(b * FPS)], line=line)
props["format"].update(frames=round(total * FPS), duration_s=total, transition_frames=10)
props["audio"] = {"file": f"news_{NAME}/voice.wav", "muted": False, "duration_s": total}
props["title"] = "美 10년물 5.03% 경제 위기 신호?"
from sm.engines.gate import check_cnn_standard
if errs := check_cnn_standard(props):
    sys.exit("\n".join(errs))
pj = VW / "props_final.json"; pj.write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding="utf-8")
out = VW / f"{NAME}.mp4"
r = subprocess.run(f'npx remotion render src/index.ts StoryGenNews "{out}" --props="{pj}" --concurrency=50%', cwd=V.REM, shell=True)
if r.returncode: sys.exit(r.returncode)
master = VW / "master.mp4"; out.replace(master)
final = OUTD / f"{NAME}.mp4"
subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(master), "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-maxrate", "6M", "-bufsize", "12M", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(final)], check=True, capture_output=True)
print("OUT", final, mp3, f"총 {total:.2f}s")
