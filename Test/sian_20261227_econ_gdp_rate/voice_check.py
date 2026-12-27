import sys, re, difflib, wave, subprocess, json
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R))
from ai_gateway import kinetic_subs as ks
V = Path(__file__).parent / "vox"; sp = (V/"tts_text.txt").read_text(encoding="utf8").split("\n")
n = lambda s: re.sub(r"[^0-9가-힣a-zA-Z]", "", s); rep = []; tot = 0
for i in range(6):
    w = V/f"gate_{i}.wav"; f = wave.open(str(w)); d = f.getnframes()/f.getframerate(); tot += d
    t = " ".join(x["word"].strip() for x in ks.transcribe_words(str(w), model_size="small"))
    r = difflib.SequenceMatcher(None, n(t), n(sp[i])).ratio(); rep.append({"cut": i+1, "sec": round(d,1), "match": round(r,3), "stt": t}); print(rep[-1])
(Path(__file__).parent/"voice_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf8")
lst = V/"list.txt"; lst.write_text("".join(f"file 'gate_{i}.wav'\n" for i in range(6)))
out = Path(__file__).parent/"voice_sian.mp3"
subprocess.run(["ffmpeg","-hide_banner","-y","-f","concat","-safe","0","-i",str(lst),"-af","loudnorm=I=-16:TP=-2","-b:a","192k",str(out)],check=True,capture_output=True)
print("total", round(tot,1), out)
