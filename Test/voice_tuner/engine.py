"""voice_tuner 엔진: Edge TTS 합성(studio venv 서브프로세스) + ffmpeg 후처리. 기존 파이프라인과 무관."""
import json, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
STUDIO_PY = ROOT / "studio" / ".venv" / "Scripts" / "python.exe"
VOICES = {"SunHi (여)": "ko-KR-SunHiNeural", "InJoon (남)": "ko-KR-InJoonNeural",
          "Hyunsu (남·다국어)": "ko-KR-HyunsuMultilingualNeural"}

_TTS = ("import sys,asyncio,edge_tts\n"
        "v,r,p,o=sys.argv[1:5];t=sys.stdin.buffer.read().decode('utf-8')\n"
        "asyncio.run(edge_tts.Communicate(t,v,rate=r,pitch=p).save(o))\n")


def build_filter(bass_db, clarity_db, metal_db, reverb_pct, dehuman=False, hp_hz=80, notch_db=-4.0, comp=0.5):
    """dehuman=True: 탈기계음 체인 highpass + 5.5kHz 노치 + compand (뒤에 loudnorm -16)."""
    f = []
    if dehuman:
        f.append(f"highpass=f={int(hp_hz)}")
        f.append(f"equalizer=f=5500:t=q:w=2:g={notch_db}")
        a = 0.3 * (1 - comp) + 0.05  # 압축 강할수록 attack 짧게
        f.append(f"compand=attacks={a:.2f}:decays=0.3:points=-80/-80|-45/-{45 - 6 * comp:.1f}|-20/-{20 - 8 * comp:.1f}|0/-3:soft-knee=6:gain=0")
    f += [f"equalizer=f=180:t=q:w=1:g={bass_db}",
         f"equalizer=f=3200:t=q:w=1:g={clarity_db}",
         f"equalizer=f=5500:t=q:w=2:g={metal_db}"]
    if reverb_pct > 0:
        d = reverb_pct / 100.0  # 0~20% → 잔향 세기
        f.append(f"aecho=0.8:{0.9 - d * 0.5:.2f}:40|70:{d:.2f}|{d * 0.6:.2f}")
    f.append("loudnorm=I=-16:TP=-1.5:LRA=11")
    return ",".join(f)


def synth(text, voice, rate, pitch, bass, clarity, metal, reverb, out_path, **dh):
    out_path = Path(out_path)
    with tempfile.TemporaryDirectory() as td:
        raw = Path(td) / "raw.mp3"
        r = subprocess.run([str(STUDIO_PY), "-c", _TTS, voice, f"{rate:+d}%", f"{pitch:+d}Hz", str(raw)],
                           input=text.encode("utf-8"), capture_output=True, timeout=120)
        if r.returncode or not raw.exists():
            raise RuntimeError("TTS 실패: " + r.stderr.decode("utf-8", "ignore")[-300:])
        r = subprocess.run(["ffmpeg", "-y", "-i", str(raw), "-af", build_filter(bass, clarity, metal, reverb, **dh),
                            "-ar", "44100", str(out_path)], capture_output=True, timeout=120)
        if r.returncode:
            raise RuntimeError("ffmpeg 실패: " + r.stderr.decode("utf-8", "ignore")[-300:])
    return out_path


def list_presets():
    return sorted(p.stem for p in (HERE / "presets").glob("*.json"))


def save_preset(name, data):
    safe = "".join(c for c in name if c.isalnum() or c in "-_ 가-힣").strip() or "preset"
    (HERE / "presets" / f"{safe}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return safe


def load_preset(name):
    return json.loads((HERE / "presets" / f"{name}.json").read_text(encoding="utf-8"))
