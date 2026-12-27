import sys, json
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R))
from ai_gateway import kinetic_subs as ks
D = Path(__file__).parent; V = D/"vox"; info=json.load(open(D/'trim_info.json'))
SC=[0.0]
for i in range(6): SC.append(SC[-1]+info[i]["trimmed"])
words=[]
for i in range(6):
    ws = ks.transcribe_words(str(V/f"trim_{i}.wav"), model_size="small")
    for x in ws: words.append(dict(cut=i, word=x["word"].strip(), s=round(SC[i]+x["start"],2), e=round(SC[i]+x["end"],2)))
json.dump(dict(SC=[round(s,2) for s in SC], words=words), open(D/"timing.json","w",encoding="utf8"), ensure_ascii=False, indent=1)
print("SC", [round(s,2) for s in SC])
for x in words: print(x["cut"], x["s"], x["e"], x["word"])
