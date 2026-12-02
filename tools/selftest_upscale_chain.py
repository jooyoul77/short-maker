"""Phase 13·14 GPU 없는 검증 (실제 API·ComfyUI·FLUX·I2V·RIFE 호출 없음).  python tools/selftest_upscale_chain.py"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from studio.pipeline import ffmpeg as ff, upscale  # noqa: E402
from studio.core.paths import KitPaths  # noqa: E402

res: list[bool] = []
ENV = {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


def check(name: str, ok: bool, info: str = "") -> None:
    res.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f" — {info}" if info else ""), flush=True)


def cli(*args: str, mod: str = "studio.cli") -> tuple[int, str]:
    import os
    r = subprocess.run([sys.executable, "-m", mod, *args], cwd=str(ROOT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env={**os.environ, **ENV}, timeout=300)
    return r.returncode, (r.stdout + r.stderr)


# --- Phase 13: radar_batch (API 0회)
quota = ROOT / "studio" / "state" / "radar_quota.json"
before = quota.read_text(encoding="utf-8") if quota.exists() else None
rc, out = cli("--dry-run", mod="studio.radar_batch")
print(out)
check("radar_batch --dry-run 종료 0", rc == 0)
check("dry-run: 키워드 7개·채널 1개·예상 700 units", "키워드 7개" in out and "채널 1개" in out and "700 units" in out)
after = quota.read_text(encoding="utf-8") if quota.exists() else None
check("dry-run 은 쿼터 파일을 바꾸지 않음(API 0회)", before == after)

# --- Phase 14
rc, out = cli("upscale", "--selftest")
print(out)
check("upscale --selftest ALL PASS", rc == 0 and "ALL PASS" in out)

i2v_dir = ROOT / "output" / "mop" / "i2v"
snap = sorted(p.name for p in i2v_dir.glob("*")) if i2v_dir.exists() else []
rc, out = cli("upscale", "--kit", "mop", "--dry-run")
print(out)
snap2 = sorted(p.name for p in i2v_dir.glob("*")) if i2v_dir.exists() else []
check("upscale --kit mop --dry-run 종료 0·파일 변화 없음", rc == 0 and snap == snap2, f"{len(snap)} -> {len(snap2)}")
check("dry-run 이 엔진 결정을 출력", "최종 엔진 결정" in out)

rc, out = cli("clip", "--kit", "mop", "--plan")
print(out)
check("clip --plan 종료 0·ComfyUI 호출 로그 없음", rc == 0 and "[image]" not in out and "[i2v]" not in out and "I2V 생성 중" not in out)
rc, out = cli("clip", "--kit", "mop", "--plan", "--upscale", "--chain", "--chain-scenes", "s02,s03")
print(out)
check("clip --plan --upscale --chain 매핑 출력", rc == 0 and "chain:from_s01" in out and "upscale=on" in out)

# ffmpeg 경로 실측 (CPU)
test = ROOT / "output" / "_test"
test.mkdir(parents=True, exist_ok=True)
for f in test.glob("synth*"):
    f.unlink()
ff.run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=704x1248:rate=24", "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "output/_test/synth.mp4"], ROOT)
import time
t0 = time.time()
rc, out = cli("upscale", "--file", "output/_test/synth.mp4", "--out", "output/_test/synth_up.mp4", "--engine", "ffmpeg")
print(out, f"(경과 {time.time() - t0:.1f}s)")
v = ff.probe_video(test / "synth_up.mp4") if (test / "synth_up.mp4").exists() else {}
nb = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries", "stream=nb_read_frames",
                     "-of", "default=nw=1:nk=1", str(test / "synth_up.mp4")], capture_output=True, text=True).stdout.strip()
print(f"결과: {v.get('width')}x{v.get('height')} fps={v.get('r_frame_rate')} dur={v.get('duration', 0):.2f}s frames={nb}")
check("ffmpeg 업스케일 1080x1920·24fps·1.0s", rc == 0 and (v.get("width"), v.get("height")) == (1080, 1920)
      and v.get("r_frame_rate") == "24/1" and abs(v.get("duration", 0) - 1.0) < 0.1)

# 마지막 프레임 추출
o1 = upscale.last_frame("output/_test/synth.mp4", "output/_test/chain/from_s00.png")
o2 = upscale.last_frame("output/_test/synth.mp4", "output/_test/chain/from_s00.png")
d = ff._probe(ROOT / o1, ["stream=width,height"], select="v:0")["streams"][0]
files = list((test / "chain").glob("*"))
check("last_frame: PNG 704x1248·두 번 실행해도 1개", (d["width"], d["height"]) == (704, 1248) and len(files) == 1 and o1 == o2, str(d))

# validate / validate_order
rc, out = cli("validate", "--kit", "mop")
print(out)
check("validate --kit mop 오류 0", rc == 0)
from studio.worker import validate_order  # noqa: E402
o = validate_order({"kit": "t", "narration": "x", "upscale": True, "chain_last_frame": True})
check("validate_order 키 보존", o["upscale"] is True and o["chain_last_frame"] is True and o["upscale_engine"] is None, str({k: o[k] for k in ("upscale", "chain_last_frame", "upscale_engine")}))
o2 = validate_order({"kit": "t", "narration": "x"})
check("validate_order 기본값 꺼짐", o2["upscale"] is False and o2["chain_last_frame"] is False)

# 프리셋 병합
from studio import presets  # noqa: E402
from studio.core import project as proj  # noqa: E402
pj = proj.load("mop")
pj2, _ = presets.apply(pj, "export", "export_quality_30fps")
check("프리셋 export_quality_30fps 병합", pj2["export"]["upscale"]["enabled"] is True and pj2["export"]["upscale"]["model"] == "4x-UltraSharp.pth"
      and pj2["export"]["interp"]["enabled"] is True)
check("기본값은 꺼짐(프로젝트 원본 불변)", upscale.settings(pj)["enabled"] is False and upscale.chain_settings(pj)["enabled"] is False)

print("ALL PASS" if all(res) else "FAIL")
sys.exit(0 if all(res) else 1)
