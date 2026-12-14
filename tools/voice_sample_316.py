"""#316 음성 수정 확인용 샘플 mp3 1개 (6문장, 예비 2문장). 롱폼·mp4·업로드 없음."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SENTENCES = [
    "지난달 소비는 전년보다 19.4퍼센트 늘었습니다.",
    "한국은행이 기준금리를 4.25퍼센트로 올렸어요.",
    "환전하는 날의 환율을 꼭 확인하세요.",
    "이번이 석 달 만입니다.",
    "거세질까 봐 손을 썼어요.",
    "영원하지 않아요.",
]
SPARE = ["왜 약할까요?", "이 이익은 순식간에 사라지거든요."]
GAP_S = 0.40
SR = 48000


def _ff() -> str:
    from ai_gateway.audio_mastering import _ffmpeg
    return _ffmpeg()


def _to48(src: Path, dst: Path) -> None:
    r = subprocess.run([_ff(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-ar", str(SR), "-ac", "1",
                        "-c:a", "pcm_s16le", str(dst)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-200:])


def _dur(p: Path) -> float:
    with wave.open(str(p), "rb") as w:
        return w.getnframes() / w.getframerate()


def _concat(wavs: list[Path], out: Path) -> None:
    gap = b"\x00\x00" * int(SR * GAP_S)
    with wave.open(str(out), "wb") as o:
        o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR)
        for i, p in enumerate(wavs):
            with wave.open(str(p), "rb") as w:
                o.writeframes(w.readframes(w.getnframes()))
            if i < len(wavs) - 1:
                o.writeframes(gap)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="work/316_sample")
    ap.add_argument("--drive", action="store_true")
    a = ap.parse_args()
    out = (ROOT / a.out).resolve()
    (out / "clone").mkdir(parents=True, exist_ok=True)
    from ai_gateway.audio_mastering import master_econ_anchor_voice, measure_loudness
    from stats_longform.common import tts_text
    from studio.tools import anchor_voice

    shown = SENTENCES + SPARE
    spoken = [tts_text(s, natural=True) for s in shown]
    for s, t in zip(shown, spoken):
        print(f"{s}  =>  {t}")
    items = [{"text": t, "out": str(out / "clone" / f"s{i:02d}.wav")} for i, t in enumerate(spoken)]
    res = anchor_voice.batch(items, fallback=None, log=print)
    if res.get("engine") != "qwen3_tts_clone" or not (res.get("worker") or {}).get("ok"):
        print("샘플 미생성:", json.dumps(res, ensure_ascii=False)[-200:])
        return 3
    durs = []
    wavs = []
    for i, it in enumerate(items):
        w = out / "clone" / f"s{i:02d}_48k.wav"
        _to48(Path(it["out"]), w)
        wavs.append(w); durs.append(round(_dur(w), 2))
    n = len(SENTENCES)
    base = sum(durs[:n]) + GAP_S * (n - 1)
    use = n if base >= 18 else n + 2          # 18초 미만이면 예비 2문장을 뒤에 붙인다
    raw = out / "sample_316_raw.wav"
    _concat(wavs[:use], raw)
    mastered = out / "sample_316_master.wav"
    m = master_econ_anchor_voice(raw, mastered)
    mp3 = out / "sample_316_after.mp3"
    r = subprocess.run([_ff(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(mastered), "-ar", str(SR), "-ac", "1",
                        "-b:a", "192k", str(mp3)], capture_output=True, text=True)
    if r.returncode != 0:
        print("mp3 실패:", r.stderr[-200:]); return 4
    ld = measure_loudness(mastered)
    summary = {"engine": res["engine"], "sentences": [{"shown": shown[i], "spoken": spoken[i], "sec": durs[i]} for i in range(use)],
               "total_sec": round(_dur(mastered), 2), "lufs": ld.get("lufs"), "true_peak": ld.get("true_peak"),
               "mp3_bytes": mp3.stat().st_size, "spare_used": use > n}
    if a.drive:
        from studio.tools.voice_design_lab import publish
        pub = publish([mp3], sub=("voice_sample_316",))
        summary["drive"] = {"ok": pub.get("ok"), "dir": pub.get("dir")}
        print("drive:", summary["drive"])
    (out / "manifest.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
