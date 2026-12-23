"""S.6088 v4 음성 더빙 선제작(영상 렌더·업로드 아님). 컷별 wav → 합본 mp3 + 타이밍 매니페스트."""
import json, subprocess, sys, wave
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ai_gateway import audio_defects as AD
OUT = Path(r"D:\shorts_preview\longform_s6088")
WD = OUT / "narr_v4"
# (컷, 자막 원문, 읽기용) — 읽기용은 숫자·약어를 한글 발음으로 직접 적었다
CUTS = [
 ("S01", "반대표 0장, 331:0. 그런데 서명은 아직 없습니다.", "반대표 영 장, 삼백삼십일 대 영. 그런데 대통령 서명은 아직 없습니다."),
 ("S02", "칩 병목은 장비·소재·메모리. 3국을 동시에 조이는 걸로 보입니다.", "미국이 노리는 건 칩 병목입니다. 네덜란드는 이유브이 장비, 일본은 소재와 장비, 한국은 메모리와 에이치비엠. 세 나라를 동시에 조인다는 분석입니다."),
 ("S03", "거부권을 쓰면 초당적 재의결과 레임덕 부담이 따를 수 있습니다. 확정은 아닙니다.", "거부권을 쓰면 어떻게 될까요. 초당적 재의결과 레임덕 부담이 따를 수 있다는 건, 확정이 아니라 가능성입니다."),
 ("S04", "숫자 세 개. 15일, 50%, ×4.", "법안의 숫자 세 개. 십오 일, 오십 퍼센트, 네 배. 승인 전 의회 통지, 중국 물량 상한, 벌금입니다. 수치는 해설 기준이고, 원문 대조 전입니다."),
 ("S05", "12/31, 삼성·SK 중국 공장 연간 승인이 만료됩니다. 갱신 결과는 미확인.", "십이월 삼십일일, 삼성과 에스케이의 중국 공장 연간 승인이 끝납니다. 갱신 결과는 아직 확인되지 않았습니다."),
 ("S06", "반도체지수 -4.57%.", "시장은 먼저 반응했습니다. 십이월 이십이일, 반도체지수는 마이너스 사점 오칠 퍼센트였습니다."),
 ("S07", "달력 시한 12/31. 서명하면 D+150 시계가 돕니다.", "달력 시한은 십이월 삼십일일. 서명하면, 디 플러스 백오십 일 시계가 돌기 시작합니다."),
 ("S08", "확정 4, 미확인 4. 서명 결과가 나오면 바로 이어 갑니다.", "확정된 것 네 가지, 아직 모르는 것 네 가지. 서명 결과가 나오면, 바로 이어서 보겠습니다."),
]
GAP = 0.15   # 컷 끝 무음 패딩 0.2s 가 따로 붙으므로 사이 간격은 짧게
def dur(p):
    with wave.open(str(p)) as w: return w.getnframes() / w.getframerate()
def ff(*a): subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *a], check=True)
def main():
    WD.mkdir(parents=True, exist_ok=True)
    texts = [c[2] for c in CUTS]
    raws = [WD / f"{c[0]}_raw.wav" for c in CUTS]
    engine = None
    if "--reuse" in sys.argv and all(r.exists() for r in raws):     # 기존 컷별 원본 wav 로 후처리만 다시(TTS 재합성 없음)
        engine = json.loads((OUT / "s6088_v4_timings.json").read_text(encoding="utf-8"))["engine"]
    else:
      try:
        from studio.pipeline import gemini_tts as G
        parts, used, info = G.synth_script(texts, voice="ko-kr-podcaster-4", style="차분하고 또렷하게 뉴스 앵커처럼")
        for r, pcm in zip(raws, parts): G.write_pcm(r, pcm)
        engine = f"gemini:{used}:ko-kr-podcaster-4"
      except Exception as e:
        print("gemini 실패:", str(e)[:200]); sys.exit(3)
    wavs, cues, t = [], [], 0.0
    for c, r in zip(CUTS, raws):
        w = WD / f"{c[0]}.wav"
        fin = WD / f"{c[0]}_fin.wav"
        info = AD.finalize_wav(r, fin)          # 끝 고주파 노이즈 제거 + 150ms 페이드아웃 + 0.2s 무음 패딩
        ff("-i", str(fin), "-af", "silenceremove=start_periods=1:start_threshold=-50dB,loudnorm=I=-16:TP=-1.5:LRA=11",
           "-ar", "48000", "-ac", "1", str(w))
        bad = AD.tail_spike_issues(*AD.read_mono(w))      # FAIL-CLOSED: 컷 끝 스파이크가 남으면 중단
        if bad:
            print("QA FAIL", c[0], bad); sys.exit(4)
        ff("-i", str(w), "-c:a", "libmp3lame", "-q:a", "2", str(WD / f"{c[0]}.mp3"))
        d = dur(w); cues.append({"cut": c[0], "start": round(t, 2), "end": round(t + d, 2), "sec": round(d, 2), "subtitle": c[1], "tts_text": c[2]})
        wavs.append(w); t += d + GAP
    lst = WD / "concat.txt"; sil = WD / "gap.wav"
    ff("-f", "lavfi", "-i", f"anullsrc=r=48000:cl=mono", "-t", str(GAP), str(sil))
    lst.write_text("".join(f"file '{w.as_posix()}'\nfile '{sil.as_posix()}'\n" for w in wavs), encoding="utf-8")
    full = WD / "full.wav"
    ff("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(full))
    mp3 = OUT / "s6088_v4_narration_clean.mp3"
    ff("-i", str(full), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "44100", "-c:a", "libmp3lame", "-q:a", "2", str(mp3))
    (OUT / "s6088_v4_timings.json").write_text(json.dumps({"engine": engine, "gap_sec": GAP, "total_sec": round(t, 2), "cuts": cues}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(engine, round(t, 1), mp3)
main()
