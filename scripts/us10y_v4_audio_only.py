"""#8022968024 12/24 us10y v4 음성 단독(Audio-First). mp4·enqueue·업로드 없음.
사용: python scripts/us10y_v4_audio_only.py [--redo=1,3] [--diag]
컷별 Whisper 받아쓰기 vs 대본 대조 → 끝 음절 누락 컷만 새 시드로 재합성 → 합본 wav/mp3(말끝 +250ms·25ms 페이드만)."""
import json, re, subprocess, sys, wave
from pathlib import Path
R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R / "scripts")]
import render_us10y_cnn_v4 as V
from ai_gateway.tts_numbers import to_spoken_tts
from ai_gateway import audio_defects as AD, kinetic_subs as ks

WD = V.WD
OUT = Path(r"D:/shorts_preview/econ_us10y_20261224_audio_only")
KEY = {1: "뛰었습니다", 2: "낮습니다", 4: "높습니다"}   # 끝 어절 필수 확인
norm = lambda s: re.sub(r"[^0-9가-힣a-zA-Z]", "", s)


def stt(p):
    return " ".join(w["word"].strip() for w in ks.transcribe_words(str(p), model_size="small"))


def tail_ok(i, txt, spoken):
    end = norm(spoken[i])[-3:]
    return norm(txt).endswith(end) or norm(txt)[-4:] == norm(spoken[i])[-4:]


def main():
    spoken = [to_spoken_tts(t) for t in V.LINES]
    # 연음 방지: "건"(ㄴ 받침)이 뒤 소리에 붙어 "껄"로 들림 → TTS 입력에만 쉼표 휴지 삽입(자막은 원문 유지)
    spoken = [re.sub(r"(만\s?[껀건])\s?(?=[으보])", r"\1, ", s) for s in spoken]
    raw = [WD / f"sh_{i:02d}.wav" for i in range(6)]
    redo = []
    for a in sys.argv:
        if a.startswith("--redo="):
            redo = [int(x) for x in a.split("=")[1].split(",") if x]
    if redo:
        V.SEEDS = (1111, 1212, 1313, 1414, 1515, 1616)
        for i in redo:
            raw[i].unlink(missing_ok=True)
        V.qwen_speak([spoken[i] for i in redo], [raw[i] for i in redo])
    rows, fin = [], []
    OUT.mkdir(parents=True, exist_ok=True)
    for i, a in enumerate(raw):
        b = OUT / f"cut_{i}.wav"
        # 앞 무음만 정리, 끝은 원본 + 25ms 페이드. 말끝 무음은 최대 250ms만(원본 자연 꼬리 유지).
        x, sr = AD.read_mono(a)
        import numpy as np
        h = int(sr * .01); n = len(x) // h
        r = np.sqrt((x[:n * h].reshape(n, h) ** 2).mean(1)); on = np.flatnonzero(r >= 1e-3)
        s0 = max(0, (on[0] - 5) * h) if len(on) else 0
        e0 = min(len(x), (on[-1] + 1) * h + int(sr * .25)) if len(on) else len(x)
        y = x[s0:e0].copy(); f = int(sr * .025); y[-f:] *= np.linspace(1, 0, f)
        with wave.open(str(b), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
        txt = stt(b)
        rows.append((i, spoken[i], txt, tail_ok(i, txt, spoken)))
        fin.append(b)
    (OUT / "compare.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    for i, sp, tx, ok in rows:
        print(f"[{i}] {'OK ' if ok else 'BAD'}\n  대본: {sp}\n  STT : {tx}")
    if "--diag" in sys.argv:
        return
    lst = OUT / "list.txt"
    sil = OUT / "gap.wav"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "0.35", str(sil)], check=True, capture_output=True)
    lst.write_text("".join(f"file '{p.as_posix()}'\nfile '{sil.as_posix()}'\n" for p in fin), encoding="utf-8")
    # 샘플레이트 불일치 방지: concat 필터
    ins = []
    for p in fin:
        ins += ["-i", str(p), "-i", str(sil)]
    fc = "".join(f"[{k}:a]aresample=48000,aformat=channel_layouts=mono[a{k}];" for k in range(12)) + "".join(f"[a{k}]" for k in range(12)) + "concat=n=12:v=0:a=1[o]"
    full = OUT / "econ_us10y_20261224_audio_only.wav"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", *ins, "-filter_complex", fc, "-map", "[o]", str(full)], check=True, capture_output=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(full), "-af", "loudnorm=I=-16:TP=-2", "-b:a", "192k", str(full.with_suffix(".mp3"))], check=True, capture_output=True)
    print("OUT", full.with_suffix(".mp3"))


main()
