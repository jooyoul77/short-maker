# ComfyUI 로컬 I2V 가이드 — RTX 4070 12GB / Windows

이 문서는 **Claude Code / Claude Desktop이 `C:\shorts-maker`에서 읽고 그대로 실행**하는 것을 전제로 쓴 설치·연동 가이드입니다.
목표는 하나입니다. **상품 사진 1장을 3~5초짜리 움직이는 세로 클립으로 바꿔, 기존 `shorts-maker` 합본 파이프라인에 넣는다.**

- 작성일: 2026-12-02
- 기준 하드웨어: RTX 4070 (VRAM 12GB), Windows 10/11, `C:\shorts-maker`에 기존 소재·대본이 있는 PC
- 이 문서에 적힌 파일명·URL·수치는 모두 아래 "공식 출처"의 문서에서 확인한 것입니다. 확인되지 않은 파일명은 쓰지 않았습니다.

## 0. 한눈에 보기

| 항목 | 결정 |
| --- | --- |
| 하는 일 | 정지 이미지 → 짧은 클립(I2V)만 |
| 하지 않는 일 | 대본 생성(LLM), 이미지 생성(FLUX 등), 자막·TTS·합본 로직 변경 |
| 1순위 모델 | **LTX-Video 0.9.5 (2B)** — 체크포인트 5.91GB, ComfyUI 공식 템플릿 존재 |
| 대안 모델 | **Wan 2.2 TI2V-5B** — 9.31GB, 화질 우선. 12GB에서도 네이티브 오프로딩으로 동작(공식 문서 명시) |
| 1순위 아님 | **LTX-2 계열(19B)** — Lightricks 공식 요구 사양이 **32GB+ VRAM**. 12GB에서는 권장하지 않음 |
| 렌더 해상도 | 테스트 `576×1024`(정확히 9:16) → 최종 후보 `704×1280` |
| 렌더 길이 | 24fps 기준 `97프레임`≈4.0초, `121프레임`≈5.0초 |
| 최종 규격 | 1080×1920 / H.264 (`yuv420p`) — 기존 합본 단계에서 변환 |
| 필요한 디스크 | LTX 1순위 약 **15GB**(fp16 T5) 또는 **11GB**(fp8 T5), Wan 5B 약 **17GB**, ComfyUI 본체 약 5GB |

## 1. 지켜야 할 선 (Claude가 먼저 읽을 것)

1. `input/` 안의 기존 파일(`01_mop_video.mp4`, `02_mop_photo.png`, `03_mop_kit.png`)은 **이름 변경·이동·삭제하지 않는다.** 읽기만 한다.
2. `script.json`은 **수정하지 않는다.** 내레이션은 그대로 TTS에 쓴다.
3. 기존 합본 스크립트(Edge-TTS + faster-whisper + FFmpeg 1080×1920)는 **덮어쓰지 않는다.** 새 파일은 `tools\`, 새 출력은 `output\i2v\`·`output\seg\`에만 만든다.
4. 모델 파일(수 GB)은 **이 저장소에 커밋하지 않는다.** `.gitignore`에 `output/`, `tools/*.json`(API 내보내기)를 넣는다.
5. Python 패키지는 **ComfyUI 전용 환경**(Portable의 `python_embeded`, Desktop 빌드)에만 설치한다. 시스템 Python에 깔지 않는다.
6. 각 단계는 "확인 명령 → 통과 기준"을 만족했을 때만 다음으로 넘어간다. 실패하면 §11 트러블슈팅을 먼저 본다.

## 2. 환경 확인

PowerShell에서 아래를 실행하고 결과를 `output\i2v\setup-log.txt`에 남긴다.

```powershell
nvidia-smi
git --version
python --version
Get-PSDrive C | Select-Object Used,Free
```

| 항목 | 통과 기준 | 비고 |
| --- | --- | --- |
| GPU | `nvidia-smi`에 `RTX 4070`, `12282MiB` 안팎의 VRAM 표시 | 드라이버가 오래되면 `nvidia-smi`가 CUDA 버전을 낮게 표시할 수 있음. ComfyUI Portable(CUDA 13.0)은 최신 드라이버 권장 |
| CUDA | `nvidia-smi` 우측 상단 `CUDA Version` 12.x 이상 | 실제 CUDA 런타임은 ComfyUI 패키지에 포함되므로 별도 CUDA Toolkit 설치는 불필요 |
| Git | 2.x 이상 | ComfyUI 업데이트·커스텀 노드 설치용 |
| Python | 3.12~3.14 | ComfyUI 공식 권장 범위. **Portable을 쓰면 내장 Python(현재 3.13)을 쓰므로 시스템 Python은 필요 없음** |
| 디스크 | C: 여유 40GB 이상 | 모델 + 출력 + 임시 파일 |

> 주의: 브리프에는 "Python 3.12"로 적혀 있지만, ComfyUI 공식 문서의 권장 범위는 **3.12~3.14**이고 Windows Portable 기본 패키지는 **Python 3.13 / CUDA 13.0**입니다. 시스템 Python 버전을 3.12로 고정할 필요는 없습니다.

## 3. ComfyUI 설치

두 방법 중 하나만 쓴다. **처음이면 3-A(Desktop)**, "항상 최신 커밋 + 폴더 구조를 내가 직접 관리"면 **3-B(Portable)**.

### 3-A. Comfy Desktop (공식 권장)

1. <https://www.comfy.org/download> 에서 `DOWNLOAD DESKTOP` → Windows x64 설치 파일 실행
2. 첫 실행 시 뜨는 설정 화면에서 **Local build**(이 PC에 설치)를 선택하고 `Install`
   - 설치 위치를 `C:\ComfyUI`로 바꾸려면 `Change`에서 경로 지정
   - 빌드 하나당 약 **4.85GB** 필요
3. 설치 후 ComfyUI 창이 열리면 주소가 `http://127.0.0.1:8188` 인지 확인

### 3-B. ComfyUI Portable (경로를 고정하고 싶을 때)

1. 아래 파일을 받는다 (NVIDIA 표준 패키지, CUDA 13.0 / Python 3.13).
   `https://github.com/Comfy-Org/ComfyUI/releases/latest/download/ComfyUI_windows_portable_nvidia.7z`
2. 7-Zip으로 압축을 풀고, 생긴 `ComfyUI_windows_portable` 폴더를 **`C:\ComfyUI`로 이름을 바꿔** 옮긴다.
3. `C:\ComfyUI\run_nvidia_gpu.bat` 더블클릭 → 콘솔에 `To see the GUI go to: http://127.0.0.1:8188` 이 뜨면 성공.
   **이 콘솔 창을 닫으면 ComfyUI가 꺼진다.**

이 경우 모델 폴더는 `C:\ComfyUI\ComfyUI\models\...`, 출력은 `C:\ComfyUI\ComfyUI\output\...` 가 된다.

### 3-C. 설치 확인 (필수)

```powershell
curl.exe http://127.0.0.1:8188/system_stats
curl.exe http://127.0.0.1:8188/models/checkpoints
```

- 첫 명령이 GPU 이름과 VRAM을 담은 JSON을 돌려주면 서버가 살아 있는 것.
- 두 번째는 지금 `models\checkpoints`에 있는 파일 목록이다. 지금은 `[]` 여도 정상.

## 4. 1순위 모델 설치 — LTX-Video 0.9.5 (2B)

ComfyUI 공식 튜토리얼의 "LTXV Image to Video" 구성 그대로 쓴다. 2B 모델이라 12GB VRAM에서 가장 부담이 적고, 첫 테스트까지 걸리는 시간이 짧다.

| 파일 | 크기 | 넣을 위치 | 출처 |
| --- | --- | --- | --- |
| `ltx-video-2b-v0.9.5.safetensors` | 5.91GB | `ComfyUI\models\checkpoints\` | <https://huggingface.co/Lightricks/LTX-Video/resolve/main/ltx-video-2b-v0.9.5.safetensors> |
| `t5xxl_fp16.safetensors` | 9.12GB | `ComfyUI\models\text_encoders\` | <https://huggingface.co/comfyanonymous/flux_text_encoders/resolve/main/t5xxl_fp16.safetensors> |
| (선택, 저용량) `t5xxl_fp8_e4m3fn.safetensors` | 4.89GB | `ComfyUI\models\text_encoders\` | <https://huggingface.co/comfyanonymous/flux_text_encoders/resolve/main/t5xxl_fp8_e4m3fn.safetensors> |

12GB에서는 **fp8 T5를 권장**한다. 품질 차이는 작고, fp16 T5(9.12GB)는 모델 로딩·스왑 때문에 체감 속도가 느려진다. fp8을 쓰면 `CLIPLoader` 노드에서 파일명만 바꾸면 된다.

```powershell
# Portable 기준 경로. Desktop이면 실제 models 폴더로 바꿀 것
$M = "C:\ComfyUI\ComfyUI\models"
curl.exe -L -o "$M\checkpoints\ltx-video-2b-v0.9.5.safetensors" `
  "https://huggingface.co/Lightricks/LTX-Video/resolve/main/ltx-video-2b-v0.9.5.safetensors"
curl.exe -L -o "$M\text_encoders\t5xxl_fp8_e4m3fn.safetensors" `
  "https://huggingface.co/comfyanonymous/flux_text_encoders/resolve/main/t5xxl_fp8_e4m3fn.safetensors"
```

**검증:** `curl.exe http://127.0.0.1:8188/models/checkpoints` 에 `ltx-video-2b-v0.9.5.safetensors`가 보여야 한다. 안 보이면 ComfyUI를 재시작하고, 파일명에 `.part` 등이 붙지 않았는지 확인한다.

### 12GB를 위한 해상도 규칙 (꼭 지킬 것)

LTX-Video 공식 모델 카드 제약:

- 가로·세로는 **32의 배수**
- 프레임 수는 **8n+1** (예: 97, 121)
- 권장 범위는 **720×1280 이하**, **257프레임 미만**
- 출력 fps는 템플릿의 `CreateVideo` 값 **24fps**

그래서 숏폼용 세로 클립은 이렇게 잡는다.

| 용도 | width×height | frames | 길이(24fps) | 메모 |
| --- | --- | --- | --- | --- |
| 빠른 테스트 | 576×1024 | 97 | 4.04초 | 정확히 9:16, 가장 빠름 |
| 최종 후보 | 704×1280 | 121 | 5.04초 | 세로 비율 0.55, 화질 우선 |
| 가로 컷(참고) | 1280×704 | 121 | 5.04초 | Wan 기본값과 동일 비율 |

`1080×1920`을 직접 넣지 않는다. 1080은 32의 배수가 아니라 내부에서 패딩·크롭이 일어나고, 권장 해상도(720×1280)도 넘는다. **1080×1920은 FFmpeg 합본 단계에서 만든다.**

## 5. UI에서 첫 렌더 1회 (API 전에 손으로 확인)

자동화 전에 한 번은 눈으로 봐야 "모델이 제대로 붙었는지"를 알 수 있다.

1. ComfyUI 좌측 **Template Library** → Video → **`LTXV Image to Video`** 선택
   (목록에 없으면 ComfyUI가 오래된 것 — §11 참고)
2. `LoadImage` 노드에 `C:\shorts-maker\input\02_mop_photo.png` 업로드
3. 값 입력:
   - `LTXVImgToVideo`: width `576`, height `1024`, length `121`, batch_size `1`, **strength `1.0`**
   - `CLIPLoader`: `t5xxl_fp8_e4m3fn.safetensors`(또는 fp16), type `ltxv`
   - `CheckpointLoaderSimple`: `ltx-video-2b-v0.9.5.safetensors`
4. 프롬프트는 **영문으로 길게** 쓴다. LTX-Video는 짧은 프롬프트에서 품질이 크게 떨어진다(템플릿 안내문 그대로).
5. `Run` → 결과는 `ComfyUI\output\video\` 아래 mp4로 저장된다.

프롬프트 예시(코멧 스프레이 밀대걸레, 상품 컷):

```text
A studio product shot of a white spray mop standing on a light wooden floor, the camera slowly
pushes in and slightly orbits to the right, water sprays in a fine mist from the built-in nozzle
as the handle is gently pulled, a soft highlight travels across the silver pole, the microfiber pad
stays perfectly still and sharp, clean minimal background, soft diffused daylight from the left,
shallow depth of field, photorealistic, stable product edges, no text changes, no logo warping.
```

- 상품 사진은 **제품 형태가 흔들리면 바로 실패**다. `strength`를 1.0 가까이 두고, "카메라가 조금 움직인다" 정도의 모션만 요청한다.
- 물·김·천 같은 요소가 있는 컷에서 로컬 모델이 특히 잘 나온다.

**통과 기준:** 결과 mp4가 재생되고, 첫 프레임이 원본 사진과 형태상 일치하며, 4~5초 동안 로고·글자가 깨지지 않는다.

## 6. API 자동화 — `tools\comfy_i2v.py`

### 6-1. 워크플로를 API 형식으로 내보내기

UI에서 템플릿을 연 상태로 **Workflow 메뉴 → Export (API)** → `C:\shorts-maker\tools\ltxv_i2v_api.json`으로 저장.
(Wan 5B를 쓸 경우 같은 방식으로 `wan5b_api.json`)

UI 형식 파일(`"nodes": [...]`)을 그대로 넘기면 스크립트가 거부한다. API 형식은 노드 ID를 키로 하는 JSON이다.

### 6-2. 스크립트 전문

`C:\shorts-maker\tools\comfy_i2v.py` — 표준 라이브러리만 쓰므로 추가 설치가 없다.

```python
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
```

### 6-3. 사용과 판정

스크립트는 표준 라이브러리만 쓰므로 **시스템 Python이든 ComfyUI 내장 Python이든** 아무거나로 실행된다. 시스템에 Python이 없으면 `C:\ComfyUI\python_embeded\python.exe`를 그대로 쓰면 된다(아래 예의 `python` 자리에 넣으면 됨).

```powershell
cd C:\shorts-maker

# 1) 먼저 패치 결과만 확인 (서버 없이도 동작)
python tools\comfy_i2v.py --image input\02_mop_photo.png --workflow tools\ltxv_i2v_api.json `
  --prompt "A studio product shot ..." --width 576 --height 1024 --length 121 --strength 1.0 --dry-run

# 2) 실제 렌더
python tools\comfy_i2v.py --image input\02_mop_photo.png --workflow tools\ltxv_i2v_api.json `
  --prompt "A studio product shot ..." --width 576 --height 1024 --length 121 --strength 1.0 `
  --out output\i2v\01_hero.mp4
```

성공 판정: 마지막 줄이 `[저장] output\i2v\01_hero.mp4 (… MB …)`이고, 파일이 0바이트가 아니며, `ffprobe -v error -show_entries stream=width,height,nb_frames -of csv=p=0 output\i2v\01_hero.mp4` 가 요청한 해상도·프레임을 보여준다.

실패 시: `/prompt 거부됨 (HTTP 400)`이면 응답 본문의 `node_errors`에 어떤 노드의 어떤 입력이 틀렸는지 나온다. 대개 모델 파일명 오타이거나, 템플릿 업데이트로 노드 입력 이름이 바뀐 경우다.

## 7. 기존 `shorts-maker` 파이프라인에 연결

역할 분담만 바꾼다. **영상 소스 앞단에 I2V를 끼워 넣고, 뒤단(내레이션·자막·합본)은 손대지 않는다.**

```
input\*.png ──[ComfyUI I2V]──▶ output\i2v\*.mp4 ──┐
input\*.mp4 (직접 촬영/기존 소재) ─────────────────┤
                                                   ├─▶ (기존) 정규화 → Edge-TTS + faster-whisper → FFmpeg 1080x1920 합본
script.json \n narration ──────────────────────────┘
```

### 7-1. 폴더 규칙

| 경로 | 용도 |
| --- | --- |
| `input\` | 원본 소재. **읽기 전용** |
| `tools\` | `comfy_i2v.py`, `ltxv_i2v_api.json`(API 내보내기, 커밋 금지) |
| `output\i2v\` | ComfyUI가 만든 날것의 클립 (576×1024 / 704×1280) |
| `output\seg\` | 1080×1920으로 정규화된 세그먼트 — 합본 단계의 입력 |

### 7-2. 클립을 1080×1920 세그먼트로 정규화

```powershell
ffmpeg -y -i output\i2v\01_hero.mp4 -an `
  -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30" `
  -c:v libx264 -crf 20 -pix_fmt yuv420p output\seg\seg_01.mp4
```

- `force_original_aspect_ratio=increase` + `crop` = 9:16에 꽉 채우고 남는 쪽을 잘라낸다.
- I2V 클립에는 오디오가 없으므로 `-an`. 내레이션은 기존 TTS 단계에서 붙인다.
- 짧은 클립을 더 길게 늘려야 하면 `-i` **앞에** `-stream_loop 3`, **뒤에** `-t 8`을 준다.

### 7-3. 컷 수 계획

현재 `script.json`의 `narration`은 202자(공백 제외 149자)로, 읽는 속도에 따라 **대략 30~40초** 분량이다. 5초 클립 기준으로 **6~8개 세그먼트**면 한 편이 채워진다.

- 상품컷(정지 사진 → 미세 모션): `output\i2v\`에서 3~4개
- 사용 장면·구성품 컷: `input\01_mop_video.mp4` 크롭 또는 I2V 2~3개
- 마지막 CTA 컷: 제품 정면 + 가격 강조(자막은 기존 단계)

## 8. 대안/업그레이드 — Wan 2.2 TI2V-5B

"화질이 더 필요하고, 한 컷에 시간을 더 써도 된다"일 때 쓴다. ComfyUI 공식 문서는 **5B 모델이 네이티브 오프로딩으로 8GB VRAM에서도 잘 동작한다**고 명시한다. 12GB면 여유가 있다.

| 파일 | 크기 | 위치 | 출처 |
| --- | --- | --- | --- |
| `wan2.2_ti2v_5B_fp16.safetensors` | 9.31GB | `models\diffusion_models\` | <https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors> |
| `wan2.2_vae.safetensors` | 1.31GB | `models\vae\` | <https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan2.2_vae.safetensors> |
| `umt5_xxl_fp8_e4m3fn_scaled.safetensors` | 6.27GB | `models\text_encoders\` | <https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors> |

- 템플릿: Template Library에서 **`Wan2.2 5B`**
- 템플릿 기본값: **1280×704, 121프레임, 24fps** — 세로로 쓰려면 `Wan22ImageToVideoLatent`에서 width `704`, height `1280`으로 바꾼다.
- 프레임 수는 **4의 배수** 규칙(이 노드의 step=4). 121은 그대로 유효.
- I2V로 쓰려면 템플릿의 `LoadImage` 노드가 활성이어야 한다(비활성이면 Ctrl+B로 켜서 `start_image`에 연결).
- 같은 `tools\comfy_i2v.py`가 `--workflow tools\wan5b_api.json`으로 그대로 동작한다.

**선택 기준**

| 상황 | 추천 |
| --- | --- |
| 처음 세팅, 빠른 반복, 여러 변형 뽑기 | LTX-Video 0.9.5 |
| 최종 확정 컷 1~2개를 고화질로 | Wan 2.2 5B |
| 12GB에서 둘 다 상주 | 동시에 쓰지 말 것. 한쪽 모델을 내리고(`/free`) 다른 쪽 실행 |

## 9. LTX-2 계열에 대한 사실 정리

브리프에는 "LTX-Video / LTX-2.3 계열이 12GB에서 가장 빠른 I2V"로 적혀 있지만, **공식 문서 기준으로는 12GB에 권장할 수 없다.**

- LTX-2는 19B 파라미터 모델이고, Lightricks의 `ComfyUI-LTXVideo` 저장소는 사전 요구사항으로 **CUDA GPU 32GB+ VRAM, 100GB+ 여유 공간**을 명시한다.
- ComfyUI에는 `ltx-2-19b-dev`, `ltx-2-19b-dev-fp8`, `ltx-2-19b-distilled` 체크포인트와 I2V 템플릿이 있지만, 12GB에서 돌리려면 대규모 오프로딩이 필요해 "가장 빠른 선택"과는 거리가 멀다.
- 따라서 이 PC의 1순위는 **LTX-Video 0.9.5(2B)**, 2순위는 **Wan 2.2 5B**로 고정한다. 32GB 이상 GPU를 쓰게 되면 그때 LTX-2로 올린다.
- 참고: Hugging Face의 `Lightricks/LTX-Video`에는 `ltxv-2b-0.9.8-distilled` 같은 더 새로운 2B 모델도 있다. 다만 ComfyUI 공식 튜토리얼·템플릿이 **0.9.5 기준**으로 문서화되어 있으므로, 0.9.5로 파이프라인이 완성된 뒤에 실험한다.

## 10. 운영 전략 — 투트랙

| 상황 | 쓰는 도구 | 이유 |
| --- | --- | --- |
| 평소 하루 1편 제작 | **Google Flow 우선** (계정에 매일 지급되는 무료 크레딧) | 크레딧이 남아 있을 때 품질·속도·안정성이 가장 좋다 |
| Flow 크레딧 소진 | 로컬 ComfyUI | 추가 비용 0원, 무제한 재시도 |
| 같은 컷을 10가지 변형으로 테스트 | 로컬 ComfyUI | 크레딧 소모 없이 시드만 바꿔 비교 |
| 인물·복잡한 카메라 워크 | Flow | 로컬 2B/5B 모델이 아직 약한 영역 |
| 제품 정지컷의 미세 모션(물, 김, 천, 회전) | 로컬 ComfyUI | `strength 1.0`으로 제품 형태를 고정하기 쉽다 |
| 마감 직전 최종 컷 | Flow 또는 Wan 5B | 화질 우선 |

원칙: **로컬은 "크레딧을 아끼는 보조"이지 대체가 아니다.** 로컬 결과물이 Flow보다 좋다고 판단되면 그때 비중을 올린다.

## 11. 트러블슈팅

| 증상 | 원인 | 조치 |
| --- | --- | --- |
| VRAM 부족 / 드라이버 리셋 / 검은 화면 | 해상도·프레임 과다, T5 fp16 상주 | 576×1024·97프레임으로 낮추고, T5를 fp8로 교체, ComfyUI 재시작 |
| Template Library에 `LTXV Image to Video`가 없음 | ComfyUI가 오래됨 | Desktop: Manage 패널 → Update 탭에서 Stable/Latest로 업데이트 / Portable: `C:\ComfyUI\update\update_comfyui_stable.bat`(안정판) 또는 `update_comfyui.bat`(최신 커밋) 실행 후 재시작 |
| `models/checkpoints`에 모델이 안 보임 | 파일명 오타, 다운로드 미완료, 잘못된 폴더 | 파일명을 문서와 정확히 일치시키고, `.part`·`.tmp` 제거, 재시작 |
| `/prompt` 400 + `node_errors` | 모델명 불일치 또는 노드 입력 이름 변경 | 응답 본문에서 노드 ID·입력명 확인 후 템플릿을 다시 Export (API) |
| 결과가 0바이트/재생 안 됨 | 코덱·픽셀 포맷 | §7-2 FFmpeg 정규화를 거치면 `yuv420p` H.264로 정리됨 |
| 결과물이 사진과 너무 달라짐 | `strength`가 낮음 | `strength` 0.9~1.0, 프롬프트에서 "제품 형태 고정"을 명시 |
| 결과가 거의 정지 화면 | 프롬프트가 짧거나 모션 서술 없음 | 카메라 이동·물리 현상을 구체적으로 서술 (LTX는 긴 프롬프트가 필수) |
| 8188 포트 충돌 | ComfyUI가 이미 실행 중 | 기존 창 확인. 새로 띄우지 말고 그 인스턴스 사용 |
| 렌더가 너무 느림 | 첫 실행 모델 로딩 포함 | 두 번째 실행부터 빨라진다. `--timeout`을 넉넉히(1800초) |

## 12. 완료 체크리스트 (Claude가 순서대로 실행)

- [ ] §2 환경 확인 → `output\i2v\setup-log.txt`에 결과 저장
- [ ] §3 ComfyUI 설치 → `/system_stats` 200 응답, GPU 이름 확인
- [ ] §4 LTX 모델 2개 다운로드 → `/models/checkpoints` 목록에 확인
- [ ] §5 UI에서 576×1024·121프레임 1회 렌더 → `ComfyUI\output\video\*.mp4` 생성 확인
- [ ] §6-1 `tools\ltxv_i2v_api.json` Export (API)
- [ ] §6-2 `tools\comfy_i2v.py` 저장
- [ ] §6-3 `--dry-run` 통과 → 실제 렌더 `output\i2v\01_hero.mp4` 생성
- [ ] §7-2 FFmpeg로 `output\seg\seg_01.mp4`(1080×1920, 30fps, yuv420p) 생성
- [ ] §7-3 대본 202자에 맞춰 세그먼트 6~8개 계획표 작성
- [ ] (선택) §8 Wan 5B 설치 후 같은 스크립트로 1회 렌더
- [ ] `README.md`의 로컬 가이드 링크 확인, `.gitignore`에 `output/`·`tools/*.json` 추가

## 13. 공식 출처

- ComfyUI 설치(Desktop, 권장): <https://docs.comfy.org/installation/desktop/overview> · 다운로드 <https://www.comfy.org/download>
- ComfyUI Portable(Windows): <https://docs.comfy.org/installation/comfyui_portable_windows>
- ComfyUI 시스템 요구사항(Python 3.12~3.14 등): <https://docs.comfy.org/installation/system_requirements>
- LTX-Video 0.9.5 I2V 튜토리얼·모델 배치: <https://docs.comfy.org/tutorials/video/ltxv>
- LTX-Video 모델 카드(32 배수·8n+1·720×1280 권장): <https://huggingface.co/Lightricks/LTX-Video>
- LTX-2 in ComfyUI: <https://docs.comfy.org/tutorials/video/ltx/ltx-2>
- LTX-2 사전 요구사항(32GB+ VRAM): <https://github.com/Lightricks/ComfyUI-LTXVideo>
- Wan 2.2 in ComfyUI(5B, 8GB VRAM 오프로딩 언급): <https://docs.comfy.org/tutorials/video/wan/wan2_2>
- Wan 2.2 리패키지 모델: <https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged>
- ComfyUI 서버 API 경로: <https://docs.comfy.org/development/comfyui-server/comms_routes>
- ComfyUI 서버 API 예제(HTTP/WebSocket/History): <https://docs.comfy.org/development/comfyui-server/api-examples>

## 14. 이 문서에서 확인하지 못한 것

- **RTX 4070에서 1클립당 정확한 렌더 시간**: 공식 문서에 수치가 없다. 첫 실행(모델 로딩 포함)과 두 번째 실행이 크게 다르므로, 실제 측정값을 `output\i2v\setup-log.txt`에 기록해 두는 것을 권한다.
- **Google Flow의 일일 무료 크레딧 수치**: 계정·요금제에 따라 다를 수 있어 이 문서에는 수치를 적지 않았다. 실제 잔액은 Flow 화면에서 확인한다.
- **local 오픈소스 모델이 Flow 품질을 넘는지**: 상품컷 미세 모션에서는 충분히 쓸 만하지만, 인물·복잡한 모션에서는 아직 Flow가 우위라는 것이 일반적 평가다. 컷 유형별로 A/B 비교 후 판단한다.
- **`shorts-maker` 저장소의 합본 스크립트**: 현재 공개 저장소에는 `README.md`, `script.json`, `input/` 소재만 있고 합본 코드는 들어 있지 않다. 합본 스크립트가 로컬(`C:\shorts-maker`)에만 있다면, 위 §7 폴더 규칙(`output\seg\`를 입력으로 받기)에 맞춰 그 스크립트의 입력 경로만 확인하면 된다.
