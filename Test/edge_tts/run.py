import asyncio, json, subprocess, sys
from pathlib import Path
import edge_tts
D = Path(__file__).parent
lines = json.load(open(D/"lines.json", encoding="utf-8"))
voices = ["ko-KR-InJoonNeural", "ko-KR-SunHiNeural", "ko-KR-HyunsuMultilingualNeural"]
async def main():
    avail = {v["ShortName"] for v in await edge_tts.list_voices() if v["Locale"] == "ko-KR"}
    print("ko-KR:", sorted(avail))
    for v in voices:
        if v not in avail: print("SKIP", v); continue
        segs = []
        for i, l in enumerate(lines):
            p = D/f"{v}_{i}.mp3"
            await edge_tts.Communicate(l, v, rate="-4%").save(str(p)); segs.append(p)
        sil = D/"sil.wav"
        subprocess.run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t","0.30",str(sil)],check=True)
        lst = D/f"{v}_list.txt"; items=[]
        for p in segs:
            w = p.with_suffix(".wav")
            subprocess.run(["ffmpeg","-y","-loglevel","error","-i",str(p),"-ar","48000","-ac","1",str(w)],check=True)
            items += [w, sil]
        lst.write_text("".join(f"file '{x.name}'\n" for x in items), encoding="utf-8")
        raw = D/f"{v}_raw.wav"
        subprocess.run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",str(lst),"-c","copy",str(raw)],check=True)
        out = D/f"edge_{v.split('-')[2]}.mp3"
        subprocess.run(["ffmpeg","-y","-loglevel","error","-i",str(raw),"-af","loudnorm=I=-16:TP=-1.5:LRA=11","-ar","48000","-c:a","libmp3lame","-b:a","192k",str(out)],check=True)
        print("OK", out.name)
asyncio.run(main())
