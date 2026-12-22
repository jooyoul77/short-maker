import random,json,subprocess,soundfile as sf,numpy as np
parts=[]
for i in range(5):
    w,sr=sf.read(f"so/{i}.wav");w=w.mean(1) if w.ndim>1 else w
    parts+= [w,np.zeros(int(sr*0.35))]
sf.write("sohee_raw.wav",np.concatenate(parts),sr)
def norm(i,o): subprocess.run(["ffmpeg","-y","-loglevel","error","-i",i,"-ar","48000","-ac","1","-af","loudnorm=I=-16:TP=-1.5:LRA=11",o],check=True)
norm("sohee_raw.wav","sohee_n.wav");norm("vox_raw.wav","vox_n.wav")
order=["sohee","vox"];random.shuffle(order)
for k,n in zip("AB",order): subprocess.run(["ffmpeg","-y","-loglevel","error","-i",f"{n}_n.wav","-c:a","libmp3lame","-b:a","192k",f"blind_{k}.mp3"],check=True)
json.dump({"A":order[0],"B":order[1]},open("answer_key.json","w"))
print(open("answer_key.json").read())
