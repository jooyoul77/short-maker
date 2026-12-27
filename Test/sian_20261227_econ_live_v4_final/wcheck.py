import sys,re,json,difflib
sys.path.insert(0,r"D:/shorts-maker")
from ai_gateway import kinetic_subs as ks
ws=ks.transcribe_words(r"D:/shorts_preview/econ_20261227_live_v4_final.mp4",model_size="small")
txt=" ".join(w["word"].strip() for w in ws)
open("whisper_final.txt","w",encoding="utf-8").write(txt)
print(txt)
for k in ["오라클","CDS","투자 권유","투자권유"]: print(k, txt.count(k))
