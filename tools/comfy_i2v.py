#!/usr/bin/env python3
"""shorts-maker I2V 렌더러 (ComfyUI 로컬 API용, 표준 라이브러리만 사용).

정지 이미지 1장 + 프롬프트 -> ComfyUI에 큐 등록 -> 결과 mp4를 지정 경로에 저장.

사전 준비:
  1) ComfyUI 실행 (http://127.0.0.1:8188)
  2) ComfyUI에서 템플릿(LTXV Image to Video 또는 Wan2.2 5B)을 연 뒤
     Workflow 메뉴 > Export (API) 로 저장한 JSON을 이 스크립트에 --workflow 로 넘긴다.

사용 예:
  python tools\\comfy_i2v.py --image input\\02_mop_photo.png ^
      --prompt "A close-up product shot ... camera slowly pushes in ..." ^
      --workflow tools\\ltxv_i2v_api.json --length 121 --width 576 --height 1024 ^
      --strength 1.0 --out output\\i2v\\01_hero.mp4
"""
import argparse
import json
import mimetypes
import sys
import time
import uuid
from pathlib import Path
from urllib import error, parse, request

IMAGE_EXTS = (".mp4", ".webm", ".mov", ".mkv", ".gif")


def http_json(url, data=None, headers=None, timeout=120):
    req = request.Request(url, data=data, headers=headers or {})
    with request.urlopen(req, timeout=timeout) as resp:
        body = resp.read()
    return json.loads(body) if body else {}


def upload_image(server, image_path):
    """POST /upload/image -> ComfyUI input 폴더에 올리고 노드에 넣을 이름을 돌려준다."""
    path = Path(image_path)
    if not path.is_file():
        raise SystemExit(f"이미지 파일이 없습니다: {path}")
    boundary = "----comfy" + uuid.uuid4().hex
    name = path.name
    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    buf = []
    buf.append(f'--{boundary}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'.encode())
    buf.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
        f"Content-Type: {ctype}\r\n\r\n".encode()
    )
    buf.append(path.read_bytes())
    buf.append(f"\r\n--{boundary}--\r\n".encode())
    payload = b"".join(buf)
    resp = http_json(
        f"http://{server}/upload/image",
        data=payload,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    sub = resp.get("subfolder") or ""
    uploaded = resp.get("name") or name
    return f"{sub}/{uploaded}" if sub else uploaded


def find(prompt, class_types):
    return [nid for nid, n in prompt.items() if n.get("class_type") in class_types]


def pick_positive(prompt):
    cands = find(prompt, {"CLIPTextEncode"})
    if not cands:
        raise SystemExit("CLIPTextEncode 노드가 없습니다. API 포맷으로 내보낸 워크플로인지 확인하세요.")
    for nid in cands:
        title = (prompt[nid].get("_meta") or {}).get("title", "")
        if "positive" in title.lower():
            return nid
    negative = set()
    for node in prompt.values():
        neg = node.get("inputs", {}).get("negative")
        if isinstance(neg, list) and neg:
            negative.add(neg[0])
    for nid in cands:
        if nid not in negative:
            return nid
    return cands[0]


def build_prompt(workflow, args, image_name):
    prompt = json.loads(json.dumps(workflow))  # deep copy

    for nid in find(prompt, {"LoadImage"}):
        prompt[nid]["inputs"]["image"] = image_name

    latent_patched = False
    for nid in find(prompt, {"LTXVImgToVideo"}):
        inp = prompt[nid]["inputs"]
        inp["width"], inp["height"] = args.width, args.height
        inp["length"] = args.length
        inp["strength"] = args.strength
        latent_patched = True
    for nid in find(prompt, {"Wan22ImageToVideoLatent"}):
        inp = prompt[nid]["inputs"]
        inp["width"], inp["height"] = args.width, args.height
        inp["length"] = args.length
        latent_patched = True
    if not latent_patched:
        print("[경고] LTXVImgToVideo / Wan22ImageToVideoLatent 노드를 찾지 못했습니다. "
              "해상도·길이는 워크플로 기본값으로 렌더됩니다.", file=sys.stderr)

    # (선택) 샘플러 CFG 덮어쓰기. 지정하지 않으면 워크플로 값을 그대로 쓴다.
    if getattr(args, "cfg", None) is not None:
        for nid in find(prompt, {"SamplerCustom", "KSampler", "KSamplerAdvanced"}):
            prompt[nid]["inputs"]["cfg"] = args.cfg
    # (선택) LTXVScheduler max_shift 덮어쓰기 (노이즈 스케줄의 shift). 지정하지 않으면 워크플로 값을 그대로 쓴다.
    if getattr(args, "max_shift", None) is not None:
        for nid in find(prompt, {"LTXVScheduler"}):
            prompt[nid]["inputs"]["max_shift"] = args.max_shift
    # (선택) LTXVPreprocess: 입력 이미지에 압축 열화를 줘서 모델이 정지 화면으로 굳지 않게 한다 (ComfyUI 코어 노드).
    comp = getattr(args, "img_compression", None)
    if comp is not None and comp > 0:
        used = False
        for nid in find(prompt, {"LTXVImgToVideo"}):
            src = prompt[nid]["inputs"].get("image")
            if isinstance(src, list):
                pre = "pre_" + nid
                prompt[pre] = {"class_type": "LTXVPreprocess",
                               "inputs": {"image": src, "img_compression": int(comp)},
                               "_meta": {"title": "LTXV Preprocess"}}
                prompt[nid]["inputs"]["image"] = [pre, 0]
                used = True
        if not used:
            print("[경고] LTXVImgToVideo 노드를 찾지 못해 img_compression 을 적용하지 못했습니다.", file=sys.stderr)

    # (선택) 네거티브 프롬프트에서 지정한 구절을 뺀다 (예: "inconsistent motion,jittery"). 생략하면 그대로.
    rm = [x.strip() for x in (getattr(args, "neg_remove", None) or "").split(",") if x.strip()]
    if rm:
        negs = set()
        for node in prompt.values():
            ng = node.get("inputs", {}).get("negative")
            if isinstance(ng, list) and ng:
                negs.add(ng[0])
        for nid in negs:
            n = prompt.get(nid)
            if n and n.get("class_type") == "CLIPTextEncode" and isinstance(n["inputs"].get("text"), str):
                parts = [p.strip() for p in n["inputs"]["text"].split(",")]
                n["inputs"]["text"] = ", ".join(p for p in parts if p and p.lower() not in {r.lower() for r in rm})

    pos = pick_positive(prompt)
    prompt[pos]["inputs"]["text"] = args.prompt

    seeds = 0
    for node in prompt.values():
        inp = node.get("inputs", {})
        for key in ("seed", "noise_seed"):
            if key in inp and isinstance(inp[key], int):
                inp[key] = args.seed
                seeds += 1
    if seeds == 0:
        print("[경고] 시드 입력을 찾지 못했습니다.", file=sys.stderr)

    return prompt


def queue_and_wait(server, prompt, timeout, poll=2.0):
    client_id = str(uuid.uuid4())
    body = json.dumps({"prompt": prompt, "client_id": client_id}).encode()
    try:
        resp = http_json(
            f"http://{server}/prompt",
            data=body,
            headers={"Content-Type": "application/json"},
        )
    except error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        raise SystemExit(f"/prompt 거부됨 (HTTP {e.code}):\n{detail}")
    prompt_id = resp.get("prompt_id")
    if not prompt_id:
        raise SystemExit(f"/prompt 응답에 prompt_id가 없습니다: {resp}")
    print(f"[큐] prompt_id={prompt_id} (대기열 {resp.get('number')}번째)")

    deadline = time.time() + timeout
    while time.time() < deadline:
        hist = http_json(f"http://{server}/history/{prompt_id}")
        entry = hist.get(prompt_id)
        if entry:
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                raise SystemExit("실행 실패:\n" + json.dumps(status, ensure_ascii=False, indent=2))
            if entry.get("outputs"):
                return prompt_id, entry["outputs"]
        time.sleep(poll)
    raise SystemExit(f"{timeout}초 안에 렌더가 끝나지 않았습니다. ComfyUI 창의 로그를 확인하세요.")


def grab_video(server, outputs, out_path):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    for node_id, node_out in outputs.items():
        for item in node_out.get("images", []):
            fname = item.get("filename", "")
            if not fname.lower().endswith(IMAGE_EXTS):
                continue
            query = parse.urlencode({
                "filename": fname,
                "subfolder": item.get("subfolder", ""),
                "type": item.get("type", "output"),
            })
            with request.urlopen(f"http://{server}/view?{query}", timeout=300) as resp:
                data = resp.read()
            suffix = Path(fname).suffix
            final = out_path if out_path.suffix.lower() == suffix.lower() else out_path.with_suffix(suffix)
            final.write_bytes(data)
            print(f"[저장] {final} ({len(data) / 1e6:.1f} MB, 노드 {node_id}: {fname})")
            return final
    raise SystemExit("결과물에 영상 파일이 없습니다. 출력 노드가 SaveVideo인지 확인하세요.")


def main():
    ap = argparse.ArgumentParser(description="ComfyUI 로컬 API로 이미지 1장을 짧은 영상 클립으로 렌더")
    ap.add_argument("--image", required=True, help="정지 이미지 경로 (예: input\\02_mop_photo.png)")
    ap.add_argument("--prompt", required=True, help="영문 묘사 프롬프트 (길고 구체적으로)")
    ap.add_argument("--workflow", default="tools/ltxv_i2v_api.json", help="Export (API)로 저장한 워크플로 JSON")
    ap.add_argument("--out", default="output/i2v/clip.mp4", help="저장할 경로")
    ap.add_argument("--server", default="127.0.0.1:8188")
    ap.add_argument("--width", type=int, default=576)
    ap.add_argument("--height", type=int, default=1024)
    ap.add_argument("--length", type=int, default=121, help="프레임 수: 8n+1 권장 (97≈4초, 121≈5초 @24fps)")
    ap.add_argument("--strength", type=float, default=1.0, help="LTXV: 1.0=원본 이미지 최대 보존")
    ap.add_argument("--cfg", type=float, default=None, help="샘플러 CFG 덮어쓰기 (생략=워크플로 값)")
    ap.add_argument("--max-shift", dest="max_shift", type=float, default=None,
                    help="LTXVScheduler max_shift 덮어쓰기 (생략=워크플로 값)")
    ap.add_argument("--neg-remove", dest="neg_remove", default=None,
                    help="네거티브 프롬프트에서 뺄 구절(쉼표 목록, 생략=그대로)")
    ap.add_argument("--img-compression", dest="img_compression", type=int, default=None,
                    help="LTXVPreprocess 압축량 0~100 (생략=사용 안 함, 권장 시작값 35)")
    ap.add_argument("--seed", type=int, default=-1)
    ap.add_argument("--timeout", type=int, default=1800, help="렌더 대기 상한(초)")
    ap.add_argument("--dry-run", action="store_true", help="업로드·실행 없이 패치된 워크플로만 확인")
    args = ap.parse_args()

    if args.seed < 0:
        args.seed = int(time.time()) % (2**31)

    wf_path = Path(args.workflow)
    if not wf_path.is_file():
        raise SystemExit(f"워크플로 파일이 없습니다: {wf_path} (ComfyUI에서 Export (API)로 저장)")
    workflow = json.loads(wf_path.read_text(encoding="utf-8"))
    if workflow.get("nodes"):
        raise SystemExit("이 파일은 UI 형식입니다. ComfyUI의 Workflow 메뉴에서 'Export (API)'로 다시 저장하세요.")

    if args.dry_run:
        prompt = build_prompt(workflow, args, Path(args.image).name)
        print(json.dumps(prompt, ensure_ascii=False, indent=2)[:4000])
        return

    image_name = upload_image(args.server, args.image)
    print(f"[업로드] {image_name}")
    prompt = build_prompt(workflow, args, image_name)
    _, outputs = queue_and_wait(args.server, prompt, args.timeout)
    grab_video(args.server, outputs, args.out)


if __name__ == "__main__":
    main()
