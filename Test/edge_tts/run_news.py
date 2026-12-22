import asyncio, json, subprocess
from pathlib import Path
import edge_tts
D = Path(__file__).parent
lines = json.load(open(D/"lines.json", encoding="utf-8"))
voices = ["ko-KR-InJoonNeural", "ko-KR-SunHiNeural", "ko-KR-HyunsuMultilingualNeural"]
CHAIN = ("highpass=f=80,equalizer=f=180:t=q:w=1.2:g=2.5,equalizer=f=3200:t=q:w=1.5:g=2.0,"
         "acompressor,loudnorm=I=-16:TP=-1.5:LRA=11")
N = D/"news"; N.mkdir(exist_ok=True)
def ff(*a): subprocess.run(["ffmpeg","-y","-loglevel","error",*a],check=True)
async def main():
    sil = N/"sil.wav"; ff("-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t","0.30",str(sil))
    for v in voices:
        items=[]
        for i,l in enumerate(lines):
            p=N/f"{v}_{i}.mp3"
            await edge_tts.Communicate(l, v, rate="-6%", pitch="-2Hz").save(str(p))
            w=p.with_suffix(".wav"); ff("-i",str(p),"-ar","48000","-ac","1",str(w)); items+=[w,sil]
        lst=N/f"{v}_list.txt"; lst.write_text("".join(f"file '{x.name}'\n" for x in items),encoding="utf-8")
        raw=N/f"{v}_raw.wav"; ff("-f","concat","-safe","0","-i",str(lst),"-c","copy",str(raw))
        out=D/f"edge_news_{v.split('-')[2]}.mp3"
        ff("-i",str(raw),"-af",CHAIN,"-ar","48000","-c:a","libmp3lame","-b:a","192k",str(out)); print("OK",out.name)
asyncio.run(main())
