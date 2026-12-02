#!/usr/bin/env python3
"""RIFE 프레임 보간 (ComfyUI 로컬 API, 표준 라이브러리만 사용).

mp4 1개 -> ComfyUI(LoadVideo -> FrameInterpolate(RIFE) -> SaveVideo) -> 보간된 mp4.
모델: ComfyUI\\models\\frame_interpolation\\rife426.pth (ComfyUI 0.47 기본 노드, 별도 설치 불필요)

  python tools\\comfy_rife.py --in output\\mop\\i2v\\s03.mp4 --out output\\mop\\i2v\\s03_x5.mp4 --multiplier 5 --src-fps 24
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comfy_i2v as base  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="ComfyUI RIFE 프레임 보간")
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workflow", default="tools/rife_api.json")
    ap.add_argument("--model", default="rife426.pth")
    ap.add_argument("--multiplier", type=int, default=5, help="프레임 배수 (24fps x5 = 120fps)")
    ap.add_argument("--src-fps", type=float, default=24.0)
    ap.add_argument("--server", default="127.0.0.1:8188")
    ap.add_argument("--timeout", type=int, default=900)
    a = ap.parse_args()

    out_fps = a.src_fps * a.multiplier
    if out_fps > 120:
        raise SystemExit(f"출력 {out_fps}fps 는 CreateVideo 상한(120)을 넘습니다. --multiplier 를 줄이세요.")
    wf = json.loads(Path(a.workflow).read_text(encoding="utf-8"))
    wf.pop("_comment", None)
    name = base.upload_image(a.server, a.src)           # input 폴더로 업로드 (영상도 같은 엔드포인트)
    wf["1"]["inputs"]["file"] = name
    wf["3"]["inputs"]["model_name"] = a.model
    wf["4"]["inputs"]["multiplier"] = a.multiplier
    wf["5"]["inputs"]["fps"] = float(out_fps)
    wf["6"]["inputs"]["filename_prefix"] = "video/rife_" + str(int(time.time()))
    print(f"[RIFE] {name} x{a.multiplier} -> {out_fps:g}fps ({a.model})")
    _, outputs = base.queue_and_wait(a.server, wf, a.timeout)
    if "6" not in outputs:   # LoadVideo(1) 도 미리보기 mp4 를 내므로 SaveVideo(6) 결과만 가져온다
        raise SystemExit("SaveVideo 출력이 없습니다: " + json.dumps(list(outputs)))
    base.grab_video(a.server, {"6": outputs["6"]}, a.out)


if __name__ == "__main__":
    main()
