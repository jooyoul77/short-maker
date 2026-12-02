# 프리미어 스타일 로컬 쇼츠 스튜디오 — 100% 순수 오픈소스 설계서

이 문서는 **Claude Code가 `C:\shorts-maker`에서 읽고 Phase 1 → 2 → 3 순서로 구현**하는 것을 전제로 쓴 설계서입니다.
목표는 하나입니다. **Google Flow 없이, 돈 한 푼 안 쓰고, 대본 한 개에서 1080×1920 쇼츠 MP4를 프리미어 같은 타임라인으로 편집해 뽑는다.**

- 작성일: 2026-12-02
- 기준 하드웨어: RTX 4070 (VRAM 12GB), Windows 10/11, `C:\shorts-maker`
- 선행 문서: [`COMFYUI_LOCAL_GUIDE.md`](COMFYUI_LOCAL_GUIDE.md) — **이 문서보다 먼저, 또는 최소한 §4까지는 끝나 있어야 합니다.**

## 0. `COMFYUI_LOCAL_GUIDE.md`와의 관계 (먼저 읽을 것)

두 문서는 **같은 파이프라인의 다른 층**입니다. 겹치는 내용은 이 문서에 다시 쓰지 않았습니다.

| | `COMFYUI_LOCAL_GUIDE.md` | 이 문서 (`PREMIERE_OPEN_SOURCE_SPEC.md`) |
| --- | --- | --- |
| 범위 | **한 조각**: 상품 사진 1장 → 3~5초 클립 (I2V) | **전체 시스템**: 대본 → 이미지 → 클립 → 나레이션 → 자막 → 타임라인 편집 → MP4 |
| 형태 | 설치·연동 가이드 (따라 하면 끝) | 설계서 + Claude Code 실행 프롬프트 3종 |
| 산출물 | `output\i2v\*.mp4`, `tools\comfy_i2v.py` | `studio\` (CLI + FastAPI + 웹 UI), `kits\<kit>\project.json` |
| 모델 | LTX-Video 0.9.5 2B, Wan 2.2 5B | 그대로 사용 + **FLUX.1 schnell 추가** |
| Flow 의존 | 투트랙(Flow 우선) 권장 | **Flow 0%** — 로컬만으로 완결 |

연결 지점은 세 군데입니다. 이 문서는 그 셋을 전제로 씁니다.

1. **`tools\comfy_i2v.py`를 그대로 재사용**합니다. 새로 만들지 마세요. 클립 생성 단계는 이 스크립트를 subprocess로 호출하는 얇은 래퍼(`studio/pipeline/i2v.py`)입니다.
2. **ComfyUI `http://127.0.0.1:8188`** 을 이미지 생성(FLUX)과 I2V 둘 다의 실행 엔진으로 씁니다. 새 런타임을 깔지 않습니다.
3. **`input\`·`script.json`은 읽기 전용**입니다. 이 문서의 모든 새 파일은 `studio\`, `kits\`, `assets\`, `output\` 아래에만 생깁니다.

> `COMFYUI_LOCAL_GUIDE.md` §7의 폴더 규칙(`output\i2v\` → `output\seg\`)은 이 문서에서 **`output\<kit>\i2v\` → `output\<kit>\segments\`** 로 한 단계 더 들어갑니다. 키트(제품)가 여러 개가 되기 때문입니다. 기존 파일을 옮기지 말고, 새 규칙으로만 쓰세요.

## 1. 한눈에 보기

```
script.json (대본)
      │  studio.cli init          ← 문장 분할 · 씬 6~8개 · 타이밍 예산
      ▼
kits/<kit>/project.json  ◀──────────────────────────────┐  (편집의 단일 진실)
      │                                                 │
      ├─ 이미지  FLUX.1 schnell ──▶ assets/<kit>/img/s03.png
      │        (또는 input/의 실사 사진 업로드)               │
      ├─ I2V    ComfyUI(LTX-Video) ─▶ output/<kit>/i2v/s03.mp4
      │        (comfy_i2v.py 재사용)
      ├─ TTS    edge-tts ──────────▶ assets/<kit>/tts/n03.mp3
      ├─ 정렬   faster-whisper ─────▶ project.json 의 subtitles[]
      │
      ▼
[웹 스튜디오 :8100]  좌:씬/대본 · 중앙:9:16 미리보기 · 하단:멀티트랙 타임라인 · 우상단:내보내기
      │   드래그로 컷 순서, 트림, 컷 교체, 자막 수정, BGM 볼륨
      ▼
FFmpeg 3패스 ──▶ output/<kit>/final.mp4  (1080×1920 / 30fps / H.264 yuv420p / AAC)
```

### 1-1. 역할 확정표

| 단계 | 도구 | 라이선스 | 12GB에서 | 이 문서 |
| --- | --- | --- | --- | --- |
| 대본 → 씬 분할 | 자체 파이썬 (규칙 기반) | — | 즉시 | §5-1 |
| 이미지 생성 | **FLUX.1 [schnell]** (ComfyUI) | Apache-2.0 | 가능(오프로딩) | §5-2 |
| 이미지 → 영상 | **LTX-Video 0.9.5 2B** (ComfyUI) → 대안 **Wan 2.2 TI2V-5B** | 코드 Apache-2.0 / 가중치 별도 · Apache-2.0 | 가능 | §5-3, `COMFYUI_LOCAL_GUIDE.md` §4·§8 |
| 나레이션 | **edge-tts** ≥ 7.3.1 | LGPL-3.0-only AND MIT | CPU/네트워크 | §5-4 |
| 자막 타이밍 | **faster-whisper** (large-v3, int8_float16) | MIT | 약 2~3GB VRAM | §5-5 |
| 미리보기 프록시 | **FFmpeg** | LGPL/GPL(빌드) | — | §5-6 |
| 최종 렌더 | **FFmpeg** (libx264 + libass) | 동일 | — | §8 |
| 서버 | **FastAPI** + **Uvicorn** | MIT / BSD-3 | — | §9 |
| 타임라인 UI | 직접 작성 (프레임워크 0) | — | — | §7 |

**돈이 드는 것: 0원.** GPU 전기값과 edge-tts가 쓰는 네트워크 외에는 없습니다.
**사람이 반드시 봐야 하는 지점은 두 곳**입니다: ① 씬별 이미지 프롬프트(초안은 자동 생성, 문장은 손으로) ② 최종 컷 선택. 나머지는 버튼입니다.

### 1-2. 라이선스에 대한 솔직한 단서

"무료"와 "상업적으로 써도 됨"은 다른 문제입니다. 이 저장소의 영상은 쿠팡파트너스 수익과 연결되므로 상업적 이용입니다.

- **FLUX.1 [schnell]**: Apache-2.0, 상업적 이용 가능. (`FLUX.1 [dev]`는 **비상업** 라이선스라 쓰지 않습니다. 이름이 비슷하니 체크포인트 파일명을 꼭 확인하세요.)
- **Wan 2.2**: Apache-2.0, 상업적 이용 가능.
- **LTX-Video 0.9.5 (2B)**: 코드는 Apache-2.0이지만 **가중치는 Lightricks 자체 라이선스**입니다. 모델 카드가 버전별 라이선스 파일(`ltx-video-2b-v0.9.5.license.txt`)을 링크합니다. 상업적 이용 조항은 **그 파일을 직접 읽고 판단**하세요. 이 문서는 그 전문을 해석하지 않습니다.
- **edge-tts**: 패키지는 LGPL-3.0-only AND MIT. 다만 이는 **Microsoft의 온라인 음성 서비스를 호출하는 클라이언트**이므로, 서비스 이용약관은 별개입니다. 대량 자동 호출은 하지 말고, 영상 1편당 문장 10~20개 수준으로 씁니다.
- **faster-whisper / Whisper 가중치**: MIT.
- **FFmpeg**: 빌드에 따라 LGPL-2.1+ 또는 GPL. **영상을 만드는 데 쓰는 것은 제약이 없고**, FFmpeg 바이너리 자체를 재배포할 때만 라이선스를 봅니다.

## 2. 지켜야 할 선 (Claude Code가 먼저 읽을 것)

1. `input\`(`01_mop_video.mp4`, `02_mop_photo.png`, `03_mop_kit.png`)은 **이름 변경·이동·삭제·덮어쓰기 금지.** 읽기만 한다.
2. `script.json`은 **수정 금지.** 읽어서 `kits\<kit>\project.json`으로 복사·분할만 한다.
3. `tools\comfy_i2v.py`, `tools\ltxv_i2v_api.json`은 **덮어쓰지 않는다.** 호출만 한다.
4. 모델 파일(수 GB), `output\`, `assets\`, `.venv\`는 **커밋 금지.** `.gitignore`에 넣는다.
5. 파이썬 패키지는 **`studio\.venv` 안에만** 설치한다. 시스템 파이썬과 ComfyUI의 `python_embeded`를 오염시키지 않는다.
6. **ComfyUI 작업은 반드시 직렬화**한다. FLUX·LTX·Wan을 동시에 큐에 넣으면 12GB에서 죽는다. 작업 큐는 워커 1개.
7. 렌더 결과는 **미리보기와 같은 `project.json` 하나에서 파생**되어야 한다. UI가 따로 계산한 값을 FFmpeg에 넘기지 않는다.
8. 각 단계는 "확인 명령 → 통과 기준"을 만족했을 때만 다음으로 넘어간다.

## 3. 시스템 구조

### 3-1. 폴더 구조

```
C:\shorts-maker\
├─ input\                      # 원본 소재 (읽기 전용)
├─ script.json                 # 원본 대본 (읽기 전용)
├─ COMFYUI_LOCAL_GUIDE.md
├─ PREMIERE_OPEN_SOURCE_SPEC.md
├─ tools\
│   ├─ comfy_i2v.py            # 기존 (그대로 사용)
│   └─ ltxv_i2v_api.json       # 기존 (Export (API))
├─ studio\                     # ★ 새로 만드는 전부
│   ├─ .venv\                  # gitignore
│   ├─ requirements.txt
│   ├─ cli.py                  # Phase 1: 명령줄 파이프라인
│   ├─ app.py                  # Phase 2: FastAPI 진입점
│   ├─ core\
│   │   ├─ project.py          # 로드/저장/검증/마이그레이션
│   │   ├─ schema.json         # project.json JSON Schema
│   │   ├─ timeline.py         # 시간 계산 (클립 누적, 트림, 스냅)
│   │   └─ paths.py            # kit별 경로 규칙 한 곳에
│   ├─ pipeline\
│   │   ├─ scenes.py           # 대본 → 씬 분할
│   │   ├─ image.py            # FLUX (ComfyUI API)
│   │   ├─ i2v.py              # comfy_i2v.py 호출 래퍼
│   │   ├─ tts.py              # edge-tts
│   │   ├─ align.py            # faster-whisper 정렬
│   │   ├─ proxy.py            # 미리보기 프록시·썸네일
│   │   ├─ ffmpeg.py           # 명령 조립 + 실행 + -progress 파싱
│   │   └─ render.py           # 3패스 렌더
│   ├─ server\
│   │   ├─ jobs.py             # 단일 워커 큐 + SSE
│   │   └─ api.py              # 라우트
│   ├─ web\
│   │   ├─ index.html          # 단일 페이지
│   │   ├─ app.js
│   │   ├─ timeline.js
│   │   ├─ preview.js
│   │   └─ style.css
│   └─ state\
│       ├─ jobs\               # 작업 상태 JSON
│       └─ cache.json          # 세그먼트 재사용 키
├─ kits\
│   └─ mop\
│       ├─ project.json        # ★ 편집의 단일 진실 (커밋 OK)
│       └─ notes.md
├─ presets\
│   ├─ subtitle_shorts.json    # 자막 스타일
│   ├─ export_1080x1920.json   # 인코딩 설정
│   └─ bgm_calm.json           # BGM 볼륨/덕킹
├─ assets\
│   └─ mop\
│       ├─ img\s01.png …
│       └─ tts\n01.mp3 … n01.wav, narration.wav
└─ output\
    └─ mop\
        ├─ i2v\s01.mp4 …
        ├─ segments\seg_001.mp4 … + concat.txt
        ├─ proxy\s01.mp4 …
        ├─ subtitles\final.ass
        ├─ base.mp4
        ├─ final.mp4          # ★ 최종 산출물
        └─ report.json        # 단계별 소요·해시·검증 결과
```

### 3-2. 두 개의 프로세스

| 프로세스 | 포트 | 역할 | 누가 띄우나 |
| --- | --- | --- | --- |
| ComfyUI | 8188 | FLUX 이미지, LTX/Wan 영상 | 사람이 한 번 띄워 두고 계속 켜 둠 (`run_nvidia_gpu.bat`) |
| studio (FastAPI) | 8100 | 편집 UI, 파이프라인 오케스트레이션, FFmpeg | `studio.cli serve` |

브라우저는 `http://127.0.0.1:8100` 만 연다. **외부 노출 금지**(`--host 127.0.0.1` 고정). 이건 로컬 편집기지 서비스가 아니다.

### 3-3. `project.json`이 유일한 진실

- UI는 메모리 상태를 바꾸고 **800ms 디바운스로 서버에 저장**한다.
- 내보내기·미리보기·자막 생성은 **모두 저장된 `project.json`을 다시 읽어서** 계산한다. UI 메모리를 신뢰하지 않는다.
- 그래서 "미리보기와 결과가 다르다"는 버그가 구조적으로 줄어든다.
- 저장 시 `project.json.bak`을 남기고, `project.json`에는 `updated_at`과 `revision`(정수)을 올린다. UI는 `PUT` 할 때 `revision`을 함께 보내 **충돌(다른 탭이 먼저 저장)** 을 감지한다.

### 3-4. ID와 파일명 규칙

- 씬 ID: `s01`~`s99` (0 채움 2자리). 클립 소스: `output/<kit>/i2v/s01.mp4`.
- 나레이션 ID: `n01`~ (`scene_id`와 1:1, 다만 한 씬에 문장이 길면 나레이션 1개를 유지하고 자막만 2~3개로 쪼갠다).
- 자막 ID: `t001`~ (타임라인 순서).
- 오디오 항목: `a_narr_01`, `a_bgm_01`.
- **파일명에 한글을 쓰지 않는다.** 제목은 `project.json`의 `meta.title`에만 넣는다. (한글 경로는 FFmpeg 필터·concat에서 사고를 낸다 — §12 참조)

## 4. 환경 준비

### 4-1. 파이썬 가상환경

시스템에 파이썬이 없으면 <https://www.python.org/downloads/windows/> 에서 3.12를 설치한다(설치 화면에서 **Add python.exe to PATH** 체크). ComfyUI Portable의 내장 파이썬은 쓰지 않는다 — 그건 ComfyUI 전용이다.

PowerShell, `C:\shorts-maker`에서:

```powershell
cd C:\shorts-maker
py -3.12 -m venv studio\.venv
studio\.venv\Scripts\Activate.ps1
python -m pip install -U pip wheel
pip install -r studio\requirements.txt
```

`studio\requirements.txt` (최소):

```text
fastapi>=0.115
uvicorn[standard]>=0.30
faster-whisper>=1.1
edge-tts>=7.3.1
nvidia-cublas-cu12
nvidia-cudnn-cu12==9.*
```

- `torch`는 **설치하지 않는다.** faster-whisper는 CTranslate2를 쓰고 torch가 필요 없다. (torch를 깔면 2GB 넘게 쓰고 CUDA 버전 충돌만 늘어난다.)
- `edge-tts`는 **7.3.1 이상**이어야 합니다. 2026년 10월 Microsoft가 `Sec-MS-GEC` v2 토큰을 강제하면서 7.2.x 이하가 전부 `403`을 냈습니다. 이미 깔려 있다면 `pip install -U edge-tts`.

### 4-2. FFmpeg

**libass가 들어간 빌드**여야 자막 번인이 됩니다. gyan.dev의 `full` 빌드를 권합니다.

```powershell
winget install --id Gyan.FFmpeg -e
# 새 터미널에서
ffmpeg -version
ffmpeg -hide_banner -filters | Select-String "ass|subtitles|drawtext"
```

통과 기준: `-filters` 목록에 `ass`와 `subtitles`가 보인다. 없으면 `essentials` 빌드다 — `full`로 다시 설치.

### 4-3. faster-whisper의 CUDA 함정 (Windows에서 가장 많이 막히는 곳)

CTranslate2 최신 버전은 **CUDA 12 + cuDNN 9** 를 요구합니다. 시스템에 CUDA Toolkit을 깔았다고 해서 DLL을 찾는 게 아니라, **파이썬 패키지의 DLL 폴더를 프로세스 PATH에 넣어야** 합니다. `studio\pipeline\align.py` 맨 위에서 이 함수를 호출하세요.

```python
# studio/core/cuda_dlls.py
import os, sys
from pathlib import Path

def enable_nvidia_dlls() -> list[str]:
    """Windows에서 pip로 설치한 nvidia-* 휠의 DLL 폴더를 프로세스에 등록한다."""
    if sys.platform != "win32":
        return []
    base = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    if not base.is_dir():
        return []
    added = []
    for sub in ("cuda_runtime", "cublas", "cudnn"):
        for bin_dir in (base / sub / "bin", base / sub / "lib" / "x86_64"):
            if not bin_dir.is_dir():
                continue
            try:
                os.add_dll_directory(str(bin_dir))
            except (AttributeError, OSError):
                pass
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
            added.append(str(bin_dir))
    return added
```

검증:

```powershell
python -c "from studio.core.cuda_dlls import enable_nvidia_dlls; print(enable_nvidia_dlls())"
python -c "from faster_whisper import WhisperModel; m=WhisperModel('large-v3', device='cuda', compute_type='int8_float16'); print('ok')"
```

- 두 번째가 `cudnn_ops64_9.dll` / `libcudnn` 오류로 죽으면: `pip install "nvidia-cudnn-cu12==9.*" nvidia-cublas-cu12` 후 재시도.
- 그래도 안 되면 **`device='cpu', compute_type='int8'`** 로 떨어뜨린다. large-v3가 202자 나레이션 한 편을 CPU로 처리해도 수십 초 수준이고, 파이프라인은 그대로 돈다. GPU 고집하다 하루 날리는 것보다 낫다. (실측치는 §15 참조)

### 4-4. 폰트

자막 기본 폰트는 **맑은 고딕**(`C:\Windows\Fonts\malgun.ttf`)입니다. 윈도우에 기본으로 있으니 추가 설치가 필요 없습니다. ASS 파일의 `Fontname`은 파일명이 아니라 **폰트 이름** `Malgun Gothic`으로 씁니다.

### 4-5. `doctor` — 환경 검증 명령 (Phase 1 첫 산출물)

```
python -m studio.cli doctor
```

검사 항목과 통과 기준:

| 검사 | 통과 기준 |
| --- | --- |
| Python / venv | 3.11~3.12, `sys.prefix`가 `studio\.venv` |
| FFmpeg | 버전 출력 + `ass` 필터 존재 |
| 폰트 | `C:\Windows\Fonts\malgun.ttf` 존재 |
| ComfyUI | `GET http://127.0.0.1:8188/system_stats` 200, GPU 이름에 `RTX 4070` |
| ComfyUI 모델 | `/models/checkpoints` 또는 `/object_info` 응답에 FLUX/LTX 파일명 확인 |
| faster-whisper | CUDA 로드 성공, 실패 시 CPU 폴백 표시 |
| edge-tts | 목소리 목록 조회 성공(`ko-KR` 3종 확인) |
| 디스크 | C: 여유 40GB 이상 |
| 경로 | 프로젝트 경로에 비ASCII 문자 없음(경고만) |

결과는 `output\doctor.txt`에도 남긴다.

## 5. 자산 파이프라인 (CLI로 먼저)

UI보다 CLI를 먼저 만든다. UI는 CLI가 만든 파일을 보여 주는 껍데기일 뿐이고, 문제가 생겼을 때 **UI 없이 재현**할 수 있어야 디버깅이 된다.

### 5-1. 대본 → 씬 분할

```
python -m studio.cli init --kit mop --from script.json --scenes 7
```

규칙(결정적, LLM 없음):

1. `narration`을 문장 단위로 자른다. 구분자는 `[.?!]` 뒤의 공백. 따옴표·숫자는 건드리지 않는다.
2. 문장을 순서대로 담되, 누적 **어절 14~24개** 또는 **60자**에 닿으면 씬을 끊는다. 마지막 씬이 8어절 미만이면 앞 씬에 합친다.
3. 목표 씬 수(`--scenes`)와 다르면 경고만 하고 실제 분할 결과를 쓴다. **문장을 반으로 쪼개지 않는다.**
4. 각 씬에 만든다: `id`, `narration`, `est_seconds`(글자수 ÷ 초당 5.2자 + 0.25s 호흡), `prompt_image`(초안), `prompt_i2v`(초안), `prompt_source: "draft"`.
5. `est_seconds` 합이 30초를 넘으면 경고. 쇼츠는 25~35초가 목표.

프롬프트 초안은 제품명과 씬 문장에서 뽑은 키워드로 만든 **템플릿 문장**이다. 예: `"A studio product shot of {product}, {keyword}, light wooden floor, soft daylight, photorealistic, vertical 9:16 composition, no text"`. **`prompt_source`가 `draft`인 씬은 반드시 사람이 고쳐야 한다.** `studio.cli prompts --kit mop`이 이 목록만 뽑아 보여 준다.

### 5-2. 이미지 — FLUX.1 schnell

**언제 쓰나**: 실사 제품 사진이 없는 컷(사용 장면, 손 클로즈업, 물이 뿌려지는 순간, CTA 배경). 있는 사진(`input\02_mop_photo.png`)은 **절대 FLUX로 다시 그리지 않는다.** 제품 형태가 틀어지면 그 영상은 못 쓴다.

모델(택 1):

| 방식 | 파일 | 크기 | 위치 | 비고 |
| --- | --- | --- | --- | --- |
| **A. 올인원 fp8 (권장)** | `flux1-schnell-fp8.safetensors` | 17.2GB | `models\checkpoints\` | 파일 1개, `Load Checkpoint` 노드 |
| B. 분리형 | `flux1-schnell.safetensors` | 23.8GB | `models\diffusion_models\` | `Load Diffusion Model` + `weight_dtype: fp8_e4m3fn` |
| | `clip_l.safetensors` | 0.2GB | `models\text_encoders\` | `DualCLIPLoader` type `flux` |
| | `t5xxl_fp8_e4m3fn.safetensors` | 4.9GB | `models\text_encoders\` | **`COMFYUI_LOCAL_GUIDE.md` §4에서 이미 받은 파일** |
| | `ae.safetensors` | 0.3GB | `models\vae\` | |

```powershell
# A안 (한 파일)
curl.exe -L -o "C:\ComfyUI\ComfyUI\models\checkpoints\flux1-schnell-fp8.safetensors" `
  "https://huggingface.co/Comfy-Org/flux1-schnell/resolve/main/flux1-schnell-fp8.safetensors"
```

- 이 URL은 **Comfy-Org 리패키지**라 게이트가 없습니다. 원본 BFL 저장소는 로그인·약관 동의가 필요해 `401`이 납니다. `401`이 보이면 잘못된 URL을 잡은 것입니다.
- B안은 VAE(`ae.safetensors`)를 따로 받아야 하고 그 배포처가 게이트로 막혀 있을 수 있습니다. 파일 4개를 각각 맞추다 하루를 쓰기 쉬우니 **확실한 A안을 권합니다.**

생성 파라미터 (FLUX schnell은 4스텝 증류 모델):

| 항목 | 값 |
| --- | --- |
| 해상도 | **768×1344** (정확히 9:16, 16의 배수, 약 1메가픽셀) |
| steps | 4 |
| cfg / guidance | 1.0 |
| sampler / scheduler | `euler` / `simple` |
| denoise | 1.0 |
| batch | 1 (12GB에서 2는 위험) |

- FLUX는 **16의 배수** 해상도에서 동작하고 약 1MP에 튜닝돼 있습니다. 1080×1920을 직접 요청하지 마세요(1080은 16의 배수도 아니고 2MP).
- **이미지 해상도가 최종 영상 해상도를 정하지 않습니다.** I2V가 576×1024 또는 704×1280으로 뽑고, 1080×1920은 FFmpeg이 만듭니다(§8).
- 프롬프트는 **영문**, 제품 형태 고정 문구를 넣습니다: `stable product shape, no text changes, no logo warping`.
- 시드는 `project.json`에 남긴다. 같은 씬을 다시 뽑을 때 `seed`만 바꿔 비교할 수 있어야 한다.

구현: `studio/pipeline/image.py`는 `tools/comfy_i2v.py`와 같은 방식(표준 라이브러리만, `/upload/image` → `/prompt` → `/history` → `/view`)으로 **FLUX 워크플로 API JSON**을 패치해 실행한다. 워크플로는 ComfyUI Template Library에서 `Flux.1 Schnell (FP8)`을 열고 **Workflow → Export (API)** 로 `tools\flux_schnell_t2i_api.json`에 저장한다.

### 5-3. 이미지 → 영상 (I2V)

**새로 만들지 않는다.** `tools\comfy_i2v.py`를 호출한다.

```powershell
python tools\comfy_i2v.py --image assets\mop\img\s03.png `
  --workflow tools\ltxv_i2v_api.json --prompt "<씬별 영문 프롬프트>" `
  --width 576 --height 1024 --length 121 --strength 1.0 `
  --out output\mop\i2v\s03.mp4
```

- 해상도·프레임·strength 규칙은 `COMFYUI_LOCAL_GUIDE.md` §4·§5를 그대로 따른다. 여기서 다시 정하지 않는다.
- 래퍼(`studio/pipeline/i2v.py`)가 하는 일은 셋뿐: ① `project.json`에서 그 씬의 프롬프트·시드 읽기 ② 위 명령 조립 ③ 결과 파일 존재·길이 검증 후 `project.json`의 `clip.src` 갱신.
- **모델 스왑**: FLUX를 돌린 직후 LTX를 돌리면 12GB에서 스왑이 일어난다. 작업 사이에 `POST /free {"unload_models": true, "free_memory": true}`를 호출한다.
- 정지 컷(사진을 그대로 쓰는 컷)은 I2V를 건너뛰고 `clip.src`에 원본 이미지를 두되, `clip.kind: "still"`로 표시한다. 렌더에서 `-loop 1`로 처리한다(§8).

### 5-4. 나레이션 — edge-tts

```
python -m studio.cli tts --kit mop --voice ko-KR-SunHiNeural --rate +8%
```

| 목소리 | 성별 | 용도 |
| --- | --- | --- |
| `ko-KR-SunHiNeural` | 여성 | 기본. 또렷하고 상품 설명에 무난 |
| `ko-KR-InJoonNeural` | 남성 | 낮은 톤 |
| `ko-KR-HyunsuMultilingualNeural` | 남성 | 다국어 혼용 문장에 강함 |

- 씬별로 `assets\<kit>\tts\n01.mp3` 생성 → **즉시 WAV로 변환**한다: `ffmpeg -i n01.mp3 -ar 48000 -ac 2 n01.wav`.
  MP3 인코더 지연(수십 ms)이 그대로 남으면 자막과 어긋난다. **합성·정렬은 WAV만 쓴다.**
- `rate`는 `+8%`부터. 쇼츠는 정보 밀도가 생명이지만 `+15%`를 넘으면 기계적으로 들린다.
- **실패 재시도**: edge-tts는 네트워크 서비스다. 1회 실패 시 2초 대기 후 3회까지 재시도하고, 그래도 실패하면 그 문장만 보고한다. 조용히 넘어가지 말 것.
- 문장이 40자를 넘으면 `,` 뒤에서 한 번 끊어 두 번 호출하고, 사이에 80ms 무음을 넣는다. 한 번에 긴 문장을 읽히면 호흡이 무너진다.
- 나레이션 트랙 조립: `start`가 지정된 순서대로 `adelay`로 밀어 붙이고 `amix=inputs=N:normalize=0` → `assets\<kit>\tts\narration.wav` (48kHz 스테레오, 길이 = `project.json`의 `meta.duration`). 기본 배치는 "앞 항목 끝 + 0.15s".

### 5-5. 자막 타이밍 — faster-whisper

```
python -m studio.cli align --kit mop --model large-v3
```

원칙: **타이밍은 whisper에서, 글자는 대본에서.** whisper가 숫자·영문을 잘못 받아쓰는 것을 자막에 그대로 쓰면 안 된다.

1. `narration.wav`를 `word_timestamps=True, vad_filter=True, language="ko"`로 전사한다.
2. 씬별 오디오 구간(`narration[].start` ~ `start+duration`)을 알고 있으므로, 그 구간에 속한 whisper 단어들의 시작·끝을 모은다.
3. 대본 문장을 자막 덩어리로 쪼갠다: `[.?!,]` 뒤에서 1차 분할 → 한 덩어리가 **16자 초과**면 어절 경계에서 분할 → **5자 미만** 덩어리는 앞뒤와 병합. 한 화면에 최대 **2줄, 줄당 8~10자**.
4. 덩어리 길이를 그 씬의 whisper 구간에 **글자 수 비율로 배분**하고, 경계를 ±0.15s 안의 가장 가까운 단어 시작에 스냅한다.
5. 최소 표시 시간 0.6s, 인접 자막 간격 0.05s를 강제하고 씬 구간을 넘지 않게 클램프한다.
6. `subtitles[]`에 `start`, `end`, `text`(대본 글자), `timing_source: "whisper"`를 쓴다.

결과가 이상하면 `--report`를 붙여 ① whisper 원문 ② 배분된 타임코드 ③ 글자수 표를 `output\<kit>\align-report.txt`로 뽑는다. 자막이 한 글자씩 튀는 문제는 대부분 3번(덩어리 병합)이 원인이다.

### 5-6. 프록시와 썸네일

```
python -m studio.cli proxy --kit mop
```

- 각 클립 → `output\<kit>\proxy\s01.mp4` (**480×854, 15fps, crf 30, 무음**). 12GB GPU로 1080p 여러 개를 브라우저에서 동시에 디코딩하면 미리보기가 끊긴다.
- 썸네일: `proxy\s01.jpg` (첫 프레임). 타임라인 클립 블록 배경에 쓴다.
- **내보내기는 프록시를 절대 쓰지 않는다.** 원본 `i2v\s01.mp4`에서 직접 뽑는다.

## 6. `project.json` 데이터 모델

`kits\<kit>\project.json` — 편집의 단일 진실. 아래는 필드가 **전부** 보이는 3씬 축약 예시입니다(실제는 6~8씬). `meta.duration` 13.2는 이 세 클립의 합(4.0 + 3.2 + 4.5 + 1.5)과 정확히 맞춰 둔 값입니다 — 실제 키트에서는 7씬 30초 안팎이 됩니다.

```json
{
  "version": 1,
  "revision": 12,
  "updated_at": "2026-12-02T21:14:03+09:00",
  "meta": {
    "title": "9,300원 코멧 스프레이 밀대걸레",
    "kit": "mop",
    "width": 1080,
    "height": 1920,
    "fps": 30,
    "sample_rate": 48000,
    "duration": 13.2,
    "affiliate_disclosure": "이 영상은 쿠팡파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
  },
  "clips": [
    {
      "id": "c001",
      "scene_id": "s01",
      "kind": "video",
      "src": "output/mop/i2v/s01.mp4",
      "in": 0.0,
      "out": 4.0,
      "speed": 1.0,
      "freeze_tail": 0.0,
      "transition": { "type": "cut", "duration": 0.0 }
    },
    {
      "id": "c002",
      "scene_id": "s02",
      "kind": "still",
      "src": "input/02_mop_photo.png",
      "in": 0.0,
      "out": 3.2,
      "speed": 1.0,
      "freeze_tail": 0.0,
      "transition": { "type": "crossfade", "duration": 0.25 }
    },
    {
      "id": "c003",
      "scene_id": "s03",
      "kind": "video",
      "src": "output/mop/i2v/s03.mp4",
      "in": 0.4,
      "out": 4.9,
      "speed": 1.0,
      "freeze_tail": 1.5,
      "transition": { "type": "cut", "duration": 0.0 }
    }
  ],
  "narration": [
    {
      "id": "n01",
      "scene_id": "s01",
      "text": "허리 숙여서 물걸레질 아직도 하세요?",
      "voice": "ko-KR-SunHiNeural",
      "rate": "+8%",
      "audio": "assets/mop/tts/n01.wav",
      "start": 0.0,
      "duration": 2.6
    },
    {
      "id": "n02",
      "scene_id": "s02",
      "text": "물통에 물만 채우고 손잡이 당기면 칙 하고 물이 바로 나와요.",
      "voice": "ko-KR-SunHiNeural",
      "rate": "+8%",
      "audio": "assets/mop/tts/n02.wav",
      "start": 2.75,
      "duration": 3.5
    }
  ],
  "subtitle_styles": {
    "shorts": {
      "font": "Malgun Gothic",
      "size": 72,
      "primary": "&H00FFFFFF",
      "outline_color": "&H00000000",
      "back_color": "&H80000000",
      "border_style": 1,
      "outline": 4,
      "shadow": 0,
      "bold": true,
      "alignment": 2,
      "margin_l": 60,
      "margin_r": 60,
      "margin_v": 300,
      "max_chars_per_line": 10,
      "max_lines": 2
    }
  },
  "subtitles": [
    {
      "id": "t001",
      "start": 0.2,
      "end": 2.5,
      "text": "허리 숙여서\n물걸레질 아직도 하세요?",
      "style": "shorts",
      "timing_source": "whisper"
    },
    {
      "id": "t002",
      "start": 2.9,
      "end": 6.2,
      "text": "물통에 물만 채우고\n손잡이 당기면 칙!",
      "style": "shorts",
      "timing_source": "whisper"
    }
  ],
  "audio": [
    {
      "id": "a_narr_01",
      "role": "narration",
      "src": "assets/mop/tts/narration.wav",
      "start": 0.0,
      "in": 0.0,
      "out": 13.2,
      "gain_db": 0.0,
      "fade_in": 0.0,
      "fade_out": 0.0
    },
    {
      "id": "a_bgm_01",
      "role": "bgm",
      "src": "assets/mop/bgm/calm_01.mp3",
      "start": 0.0,
      "in": 4.0,
      "out": 13.2,
      "gain_db": -20.0,
      "fade_in": 1.2,
      "fade_out": 1.8,
      "duck_db": -7.0
    }
  ],
  "export": {
    "preset": "export_1080x1920",
    "crf": 18,
    "encoder_preset": "medium",
    "audio_bitrate": "192k",
    "loudnorm": "I=-14:TP=-1.5:LRA=11"
  }
}
```

필드 규칙 (검증기가 강제할 것):

| 규칙 | 이유 |
| --- | --- |
| `clips`는 **배열 순서가 곧 타임라인 순서**다. 빈 구간(gap)은 없다. | 드래그 재정렬이 단순해지고, FFmpeg concat이 성립한다 |
| `clip.out - clip.in > 0`, `speed ∈ [0.5, 2.0]` | 0길이·역재생 방지 |
| `kind: "still"`이면 `speed`는 1.0, `freeze_tail` 무시 | 정지 컷에 배속은 의미 없음 |
| `duration = (out - in) / speed + freeze_tail` 로 **계산**하고 저장하지 않는다 | 값이 두 군데 있으면 반드시 어긋난다 |
| `subtitle.start < end`, 자막끼리 겹치면 경고 | 번인 시 겹침 |
| `audio.out - audio.in <= meta.duration` | 소스 길이를 넘는 참조 방지 |
| `meta.duration`은 클립 길이 합과 **0.05s 이내**로 일치 | 미리보기·내보내기 길이 불일치 방지 |
| 모든 경로는 `/` 구분자, 프로젝트 루트 기준 상대경로 | 윈도우 `\`는 FFmpeg 필터에서 이스케이프 지옥 |

`studio/core/schema.json`(JSON Schema draft 2020-12)으로 검증하고, `studio.cli validate --kit mop`이 위 규칙 위반을 줄 번호와 함께 출력한다.

## 7. 프리미어 스타일 타임라인 UI

### 7-1. 화면 (1440×900 기준)

```
┌──────────────────────────────────────────────────────────────────────────┐
│ short-maker studio · mop · 30.4s          [1080×1920 MP4 내보내기 ▶]     │  ← 상단 56px
├───────────────┬──────────────────────────────────────────────────────────┤
│ 씬 1  허리 숙… │                                                          │
│ [재생성 img]  │              ┌──────────────────┐                        │
│ [재생성 I2V]  │              │                  │  ← 중앙: 9:16 미리보기 │
│ 씬 2  손잡이… │              │   1080×1920      │     (검은 여백 레터박스)│
│ [재생성 img]  │              │   video + 자막    │                        │
│ [재생성 I2V]  │              └──────────────────┘                        │
│ …             │   ◀◀  ▶  ▶▶   00:04.12 / 00:30.40   🔊 ─────●──         │
│               │                                                          │
│ 대본 편집      │  프롬프트: [영문 프롬프트 textarea]        seed [   ]    │
├───────────────┴──────────────────────────────────────────────────────────┤
│ 0s      5s      10s      15s      20s      25s      30s        [−] [+]    │  ← 눈금
│ V1 ▐s01 4.0s▐▐ s02 3.2s ▐▐  s03 4.5s  ▐▐ s04 …                          │  ← 비디오 컷
│ T1   ▐허리 숙여서…▐ ▐물통에 물만…▐  ▐무거운 양동이…▐                       │  ← 자막
│ A1      ▐ n01 ▐▐  n02   ▐▐   n03      ▐                                  │  ← 나레이션
│ A2 ▓▓▓▓▓▓▓▓▓▓ BGM calm_01  −20dB ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓            │  ← BGM
└──────────────────────────────────────────────────────────────────────────┘
```

- 좌측 320px 고정, 타임라인 높이 260px(드래그로 160~480 조절), 나머지가 미리보기.
- 좌측 맨 위에 **킷 선택 드롭다운 + [새 킷]** 이 있다. 프로젝트를 열고 닫는 유일한 곳이다.
- **단일 페이지**다. `index.html` 하나가 `app.js`·`timeline.js`·`preview.js`를 ES module로 불러온다. 빌드 도구·번들러·npm은 쓰지 않는다.
- 상단 우측 버튼은 **항상 같은 자리**에 있다. 내보내는 동안 버튼이 진행률 바로 바뀐다.

### 7-2. 타임라인 조작 규칙 (애매함을 없애는 것이 핵심)

| 동작 | V1 (비디오 컷) | T1 (자막) | A1 (나레이션) | A2 (BGM) |
| --- | --- | --- | --- | --- |
| 드래그 | **순서 변경**(리플, 빈틈 없음) | 이동 | 이동 | 이동(전체 구간만) |
| 좌우 끝 핸들 | **소스 트림**(`in`/`out` 조절, 클립 길이 변화 → 뒤 클립이 밀림) | 시작/끝 조절 | 시작/끝 조절 | 시작/끝 조절 |
| 더블클릭 | 프록시로 그 구간만 재생 | 텍스트 인라인 편집 | 해당 구간 재생 | — |
| 우클릭 | [컷 교체] [복제] [삭제] [정지컷으로] | [삭제] [다음 자막과 병합] [스타일 변경] | [재생성(TTS)] [삭제] | [볼륨] [페이드] [덕킹] |
| 휠 | 타임라인 확대/축소(커서 기준) | 동일 | 동일 | 동일 |
| 스냅 | 0.1s 격자 · 재생헤드 · 인접 클립 경계 · 자막 경계 (Shift로 해제) | | | |

- **V1에는 빈 구간이 없다.** 컷을 지우면 뒤가 당겨진다. "빈 곳"이 필요하면 정지컷을 넣는다. 이 규칙 하나로 concat 렌더가 단순해진다.
- **트림은 소스 기준**이다. 클립을 왼쪽으로 줄이면 `in`이 늘고, 오른쪽으로 늘리면 `out`이 는다. 소스 길이를 넘으면 `freeze_tail`로 마지막 프레임을 얼린다(최대 2.0s).
- 자막은 **타임라인 절대 시간**이다. 컷을 재배치해도 자막은 따라가지 않는다. 대신 "자막 자동 재정렬" 버튼(나레이션 구간 기준)을 우클릭 메뉴에 둔다. 이 동작은 **되돌리기 가능**해야 한다.
- 모든 변경은 명령 객체로 실행하고 `undo`/`redo` 스택(50단계)에 넣는다. 스냅샷은 `project.json` 전체의 JSON 문자열이다 — 3만 자 수준이라 메모리 부담이 없다.

### 7-3. 미리보기 엔진 (브라우저에서 정확히 재생하기)

- `<video>` 두 개(A/B)를 겹쳐 두고 **더블 버퍼링**한다. 현재 클립은 표시, 다음 클립은 `preload="auto"`로 미리 로드한 뒤 경계에서 `swap`.
- 재생 루프는 `requestAnimationFrame`에서 `performance.now()`로 시간을 세고, `video.currentTime = clip.in + (t - clipStart) * speed`로 **매 프레임 보정**한다(`timeupdate`는 4Hz라 부족).
- 비디오는 **항상 음소거**한다. 내보내기도 클립 오디오를 쓰지 않으므로(`-an`) 미리보기와 결과가 일치한다. 소리는 A1/A2의 `<audio>`에서 낸다.
- 자막은 `<div>` 오버레이. 하단 여백은 `margin_v / 1920` 비율로 환산해 미리보기 크기에 맞춘다. ASS를 브라우저에서 렌더링하지 않는다 — **폰트·크기·줄바꿈 규칙만 맞추고**, 최종 확인은 내보낸 MP4로 한다.
- 재생 중 컷을 드래그하면 재생을 멈춘다(편집 중 소리 겹침 방지).
- 프록시가 없으면 원본을 쓴다(느리다는 배지만).

### 7-4. 단축키

| 키 | 동작 | 키 | 동작 |
| --- | --- | --- | --- |
| `Space` | 재생/정지 | `S` | 재생헤드에서 컷 분할 |
| `←` / `→` | 1프레임 | `Shift+←/→` | 10프레임 |
| `J` / `K` / `L` | 되감기/정지/빨리감기 | `Home` / `End` | 처음/끝 |
| `Delete` | 선택 항목 삭제 | `Ctrl+Z` / `Ctrl+Shift+Z` | 실행취소/재실행 |
| `Ctrl+S` | 저장 | `Ctrl+E` | 내보내기 |
| `+` / `-` | 타임라인 줌 | `F` | 선택 컷 화면 맞춤 |

### 7-5. 서버 저장과 충돌

- 변경 800ms 후 `PUT /api/project` (`revision` 포함).
- 서버 `revision`이 더 크면 `409` + 최신본을 돌려준다. UI는 "다른 곳에서 수정됨" 배너를 띄우고 **덮어쓰지 않는다**. 사용자가 [내 것으로 덮어쓰기]를 눌러야만 한다.
- 저장 실패 시 `localStorage`에 임시 보관하고 상단에 경고를 띄운다. 조용히 실패하지 말 것.

## 8. FFmpeg 렌더 사양 (3패스)

### 8-1. 1패스 — 클립마다 세그먼트 정규화

```powershell
ffmpeg -y -hide_banner -nostdin -i "output/mop/i2v/s01.mp4" -filter_complex `
 "[0:v]trim=start=0.0:end=4.0,setpts=(PTS-STARTPTS)/1.0,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30,format=yuv420p[v]" `
 -map "[v]" -an -c:v libx264 -preset medium -crf 18 -g 60 -pix_fmt yuv420p `
 "output/mop/segments/seg_001.mp4"
```

- `still` 클립은 `-loop 1 -t {len} -i "input/02_mop_photo.png"` 로 입력을 바꾸고, 필터는 `scale`부터 시작한다.
- `freeze_tail > 0`이면 `trim` 뒤에 `,tpad=stop_mode=clone:stop_duration={freeze_tail}` 를 넣는다.
- 소스가 `out`보다 짧으면 `tpad`가 메우고, 그래도 부족하면 경고를 남긴다(조용히 짧아진 영상이 제일 나쁘다).
- 세그먼트는 `segments/.cache.json`에 `(src, src_mtime, in, out, speed, freeze_tail)` 해시로 기록하고, **바뀐 것만 다시 만든다.** 편집 반복이 이 캐시로 빨라진다.

### 8-2. 2패스 — 무손실 이어붙이기

`output/mop/segments/concat.txt` (상대 파일명만, **cwd를 segments로**):

```text
file 'seg_001.mp4'
file 'seg_002.mp4'
file 'seg_003.mp4'
```

```powershell
cd output\mop\segments
ffmpeg -y -hide_banner -f concat -safe 0 -i concat.txt -c copy -fflags +genpts ..\base.mp4
```

- 모든 세그먼트가 **같은 인코더 설정·같은 해상도·같은 fps·같은 픽셀 포맷**이라 `-c copy`가 성립한다. 하나라도 다르면 깨진다 — 1패스가 이를 보장한다.
- **절대경로를 concat.txt에 쓰지 않는다.** 한글 경로·드라이브 콜론에서 깨진다(§12).

### 8-3. 3패스 — 자막 번인 + 오디오 믹스

> 아래 명령의 `30.4`는 **7씬짜리 실제 키트의 총 길이 예시**입니다. 실제 명령은 항상 `project.json`의 `meta.duration`에서 값을 가져와 조립한다. 손으로 숫자를 고쳐 쓰지 말 것.

```powershell
cd C:\shorts-maker
ffmpeg -y -hide_banner -i output/mop/base.mp4 -i assets/mop/tts/narration.wav -i assets/mop/bgm/calm_01.mp3 `
 -filter_complex "[0:v]ass=output/mop/subtitles/final.ass[v];[1:a]aresample=48000,volume=0.0dB[nar];[2:a]aresample=48000,atrim=0:30.4,asetpts=PTS-STARTPTS,volume=-20.0dB,afade=t=in:st=0:d=1.2,afade=t=out:st=28.6:d=1.8[bgm];[nar][bgm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mix];[mix]loudnorm=I=-14:TP=-1.5:LRA=11[a]" `
 -map "[v]" -map "[a]" -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p `
 -c:a aac -b:a 192k -ar 48000 -movflags +faststart -t 30.4 output/mop/final.mp4
```

- `ass=` 경로는 **프로젝트 루트 기준 상대경로 + `/` 구분자**로 쓴다. 절대경로를 쓰면 `C\:` 이스케이프를 해야 하고, 한글이 섞이면 libass가 파일을 못 연다. `cwd`를 루트로 두고 상대경로를 넘기는 것이 가장 안전하다.
- BGM이 없으면 `-i`에서 빼고 `[1:a]...[mix]` 부분을 `[1:a]aresample=48000,loudnorm=...[a]`로 바꾼다. **필터 문자열을 직접 손으로 조립하지 말고 `studio/pipeline/ffmpeg.py`가 조건 분기로 만든다.**
- `loudnorm`은 쇼츠 표준(-14 LUFS)에 맞춘다. 인스타·유튜브 모두 이 값을 기준으로 정규화하므로, 맞춰 두면 플랫폼에서 음량이 줄지 않는다.
- **덕킹(선택, Phase 3)**: BGM을 나레이션 아래에서만 낮춘다.
  `[nar]asplit=2[nar1][nar2];[bgm][nar2]sidechaincompress=threshold=0.05:ratio=8:attack=5:release=300[bgmd];[nar1][bgmd]amix=inputs=2:duration=first:normalize=0[mix]`
- 진행률: `-progress pipe:1 -nostats`로 `out_time_ms`를 읽어 SSE로 UI에 보낸다. 총 길이 대비 %로 환산.

### 8-4. ASS 생성 규칙

`studio/pipeline/render.py`가 `subtitles[]` + `subtitle_styles`로 만든다.

```text
[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: shorts,Malgun Gothic,72,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,60,60,300,1

[Events]
Format: Layer, Start, End, Style, Name, Effect, Text
Dialogue: 0,0:00:00.20,0:00:02.50,shorts,,,허리 숙여서\N물걸레질 아직도 하세요?
Dialogue: 0,0:00:02.90,0:00:06.20,shorts,,,물통에 물만 채우고\N손잡이 당기면 칙!
```

- 색은 `&HAABBGGRR` (RGB의 역순). 흰색 `&H00FFFFFF`, 반투명 검정 박스 `&H80000000`.
- 줄바꿈은 `\N` (하드 브레이크). `project.json`의 `\n`을 `\N`으로 바꿔 넣는다.
- `{`, `}`는 ASS에서 태그로 해석되므로 `\{` `\}`로 이스케이프하거나 제거한다.
- 파일은 **UTF-8(BOM 없이)** 로 쓴다. BOM이 있으면 첫 자막 줄이 깨진다.
- `MarginV: 300`은 화면 아래 15.6%를 비운다. 인스타 릴스·틱톡의 UI(캡션·버튼)가 그 자리를 먹기 때문.

## 9. HTTP API 설계

| 메서드 | 경로 | 요청 | 응답 | 비고 |
| --- | --- | --- | --- | --- |
| GET | `/` | — | `index.html` | |
| GET | `/api/kits` | — | `[{kit, title, duration, updated_at}]` | |
| GET | `/api/project?kit=mop` | — | `project.json` | |
| PUT | `/api/project` | `{kit, revision, project}` | `{revision, saved_at}` / 409 | 전체 저장 |
| POST | `/api/jobs/scene-image` | `{kit, scene_id, prompt, seed, width, height}` | `{job_id}` | FLUX |
| POST | `/api/jobs/scene-clip` | `{kit, scene_id, prompt, seed, length, width, height, model}` | `{job_id}` | LTX/Wan |
| POST | `/api/jobs/tts` | `{kit, scene_ids, voice, rate}` | `{job_id}` | edge-tts |
| POST | `/api/jobs/align` | `{kit, model}` | `{job_id}` | faster-whisper |
| POST | `/api/jobs/proxy` | `{kit}` | `{job_id}` | |
| POST | `/api/jobs/export` | `{kit, crf, preset}` | `{job_id}` | 3패스 렌더 |
| GET | `/api/jobs` | — | `[{id, kind, status, progress, started_at}]` | |
| GET | `/api/jobs/{id}` | — | `{id, status, progress, message, log_tail, result}` | `status`: queued/running/done/error/canceled |
| GET | `/api/jobs/{id}/events` | — | SSE `text/event-stream` | `progress` 이벤트 |
| POST | `/api/jobs/{id}/cancel` | — | `{ok}` | 진행 중 subprocess 종료 |
| POST | `/api/upload` | multipart `kit, scene_id, file` | `{path}` | 사용자 이미지/영상 |
| GET | `/media/{path}` | — | 파일 | `assets/`, `output/`, `input/`만, **경로 탈출 차단** |

작업 큐 규칙:

- **워커 1개, FIFO.** GPU를 쓰는 작업(image/clip/align/export)은 절대 동시에 돌리지 않는다.
- 상태는 `studio/state/jobs/{job_id}.json`에 원자적으로 쓴다(임시 파일 → `os.replace`). 서버가 죽어도 진행 상황이 남는다.
- 각 작업은 `subprocess.Popen`으로 명령을 실행하고, 마지막 200줄의 로그를 메모리 링버퍼 + 파일(`output/<kit>/logs/{job_id}.log`)에 남긴다. UI의 "로그 보기"가 이걸 읽는다.
- **작업이 끝나면 `project.json`을 다시 읽어** 결과를 반영한다(예: `clip.src` 갱신). UI는 SSE `done` 이벤트를 받고 프로젝트를 다시 GET 한다.
- `POST /api/jobs/export`는 **저장된 `project.json`을 다시 읽고 검증한 뒤** 시작한다. 검증 실패면 400 + 위반 목록.

## 10. Claude Code 실행 가이드

### 10-0. 세 프롬프트 공통 규칙 (각 프롬프트 맨 앞에 붙여도 됨)

- 작업 위치는 `C:\shorts-maker`. 이 문서를 먼저 끝까지 읽고, `COMFYUI_LOCAL_GUIDE.md`의 §1(지켜야 할 선)도 읽어라.
- **하지 말 것**: `input\`·`script.json`·`tools\comfy_i2v.py` 수정, 모델 파일 커밋, 시스템 파이썬에 pip install, 외부 서버 배포, 유료 API 호출.
- 각 단계는 **실제로 실행해서** 통과 기준을 확인한 뒤 다음으로 넘어간다. 실행할 수 없는 환경이면 그 사실을 먼저 보고하고 추측으로 완성하지 않는다.
- 수치·파일명·API 경로를 모르면 **추측해서 만들지 말고** `# TODO(확인필요): ...` 주석으로 남기고 보고에 모아라.
- 윈도우 경로·인코딩: 파일 읽기/쓰기는 **항상 `encoding="utf-8"`**, `subprocess.run(..., text=True, encoding="utf-8", errors="replace")`. `cwd`를 지정하고 FFmpeg에는 상대경로를 넘긴다.
- 완료 보고는 "만든 파일 목록 / 실행한 명령 / 통과 기준 결과 / 남은 TODO" 네 항목으로.

### 10-1. Phase 1 — 순수 오픈소스 CLI 파이프라인

````text
너는 C:\shorts-maker 저장소에서 "Phase 1: CLI 파이프라인"을 구현한다.
먼저 PREMIERE_OPEN_SOURCE_SPEC.md 전체와 COMFYUI_LOCAL_GUIDE.md의 §1·§4·§6·§7을 읽어라.

목표: 웹 UI 없이, 명령 몇 줄로 script.json에서 1080×1920 MP4까지 나오게 한다.
      (GPU 단계를 빼면 `python -m studio.cli all --kit mop` 한 줄로 끝까지 가야 한다.)

만들 파일 (이 목록 밖의 새 파일은 만들지 말고, 필요하면 보고해라):
  studio/requirements.txt
  studio/cli.py
  studio/core/{__init__,paths,project,timeline,cuda_dlls}.py
  studio/core/schema.json
  studio/pipeline/{__init__,scenes,image,i2v,tts,align,proxy,ffmpeg,render}.py
  .gitignore 갱신

구현 요구:
1. studio/core/paths.py — kit별 경로를 한 곳에서 만든다(스펙 §3-1 그대로).
   모든 경로는 pathlib.Path, 프로젝트 루트는 이 파일에서 한 번만 계산한다.
2. project.py — 로드/저장(원자적: temp→os.replace)/검증(schema.json + 스펙 §6의 필드 규칙)/revision 증가.
   깨진 project.json을 만나면 절대 덮어쓰지 말고 project.json.bak으로 백업한 뒤 예외를 던진다.
3. scenes.py — 스펙 §5-1의 결정적 분할 규칙. LLM 호출 금지. 결과는 kits/<kit>/project.json.
4. image.py — ComfyUI API로 FLUX.1 schnell. tools/comfy_i2v.py의 HTTP 패턴(upload/prompt/history/view)을
   그대로 따르되 새 파일로 만든다. 워크플로는 tools/flux_schnell_t2i_api.json(Export (API)).
   파일이 없으면 명확한 안내와 함께 종료한다.
5. i2v.py — subprocess로 tools/comfy_i2v.py를 호출만 한다. 스크립트를 수정/복사하지 않는다.
   실행 전후로 POST /free {"unload_models":true,"free_memory":true}를 호출한다.
6. tts.py — edge-tts 파이썬 API 사용. mp3 생성 후 즉시 48kHz 스테레오 wav로 변환.
   3회 재시도(2초 간격), 문장 40자 초과 시 ','에서 2회 호출. 마지막에 narration.wav 조립(adelay+amix).
7. align.py — 스펙 §5-5의 6단계 알고리즘. timing은 whisper, 글자는 대본. --report로 진단 파일.
8. ffmpeg.py — 명령을 리스트로 조립한다(셸 문자열 조합 금지). -progress pipe:1 -nostats 파싱,
   진행률 콜백. 실행 실패 시 마지막 40줄 stderr를 예외 메시지에 넣는다.
9. render.py — 스펙 §8의 3패스. 세그먼트 캐시(state/cache.json)로 바뀐 것만 재생성.
   최종 출력 후 ffprobe로 width/height/fps/pix_fmt/duration을 검사해 report.json에 남기고,
   기대값(1080/1920/30/yuv420p/±0.1s)과 다르면 0이 아닌 종료 코드.
10. cli.py 서브커맨드: doctor, init, prompts, image, clip, tts, align, proxy, build, render, validate, all.
    all = tts → align → proxy → build → render (GPU 단계인 image/clip은 포함하지 않는다).
    각 단계는 앞 단계 산출물이 없으면 건너뛰고 그 사실을 출력한다.

수용 기준 (직접 실행해서 확인):
  python -m studio.cli doctor                 → 9개 항목 표, 실패 0개(ComfyUI 꺼져 있으면 그 항목만 실패로 표시)
  python -m studio.cli init --kit mop --from script.json --scenes 7
  python -m studio.cli validate --kit mop     → 오류 0
  python -m studio.cli build --kit mop        → segments 7개 + base.mp4 생성, base.mp4 길이 == meta.duration ±0.05
  python -m studio.cli render --kit mop       → output/mop/final.mp4 생성
  python -m studio.cli all --kit mop          → 위 과정을 한 번에, 중간 산출물이 있으면 재사용
  ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate,pix_fmt -of default=nw=1 output/mop/final.mp4
    → 1080 / 1920 / 30/1 / yuv420p
  ffprobe ... -show_entries format=duration     → 대본 예상 길이 ±0.5s
  자막이 실제로 화면에 보이는지: final.mp4에서 자막 구간 1프레임을 추출해 눈으로 확인
    ffmpeg -ss 3 -i output/mop/final.mp4 -frames:v 1 -y output/mop/check_t002.png

주의:
- ComfyUI가 꺼져 있어 image/clip 단계를 못 돌리면, 나머지 단계는 input/02_mop_photo.png를 still 클립으로
  넣어 끝까지 완주시켜라(파이프라인 전체가 도는지가 Phase 1의 핵심이다). 이 사실을 보고에 명시해라.
- 실제 렌더 시간은 report.json에 단계별로 기록해라. 스펙 §15에 실측치를 채울 것이다.
````

### 10-2. Phase 2 — FastAPI + 프리미어 스타일 타임라인 UI

````text
너는 "Phase 2: 웹 스튜디오"를 구현한다. Phase 1의 CLI가 이미 동작한다고 가정한다.
먼저 PREMIERE_OPEN_SOURCE_SPEC.md §6·§7·§8·§9를 다시 읽어라.

목표: http://127.0.0.1:8100 에서 9:16 미리보기 + 멀티트랙 타임라인으로 편집하고,
      우상단 버튼 하나로 final.mp4를 다시 뽑는다.

만들 파일:
  studio/app.py
  studio/server/{__init__,api,jobs}.py
  studio/web/{index.html,style.css,app.js,timeline.js,preview.js}

구현 요구:
1. FastAPI, host 127.0.0.1 고정. 정적 파일은 studio/web. /media/{path}는 assets|output|input 화이트리스트만,
   resolve() 후 루트 하위인지 검사(경로 탈출 차단).
2. jobs.py — 워커 스레드 1개 + queue.Queue. 상태 파일 원자적 기록. SSE로 progress 전송(1초 이하 간격).
   GPU 작업 종류는 kind로 구분하고, 큐에 동시에 2개 이상 들어가지 않게 한다.
3. UI는 프레임워크 없이 순수 HTML/CSS/JS. 빌드 스텝 금지. index.html에서 ES module로 3개 js 로드.
4. 타임라인(§7-2):
   - V1: 드래그 순서 변경(삽입 표시선), 양끝 트림(in/out), 우클릭 메뉴(컷 교체/복제/삭제/정지컷으로).
   - T1: 블록 이동/리사이즈, 더블클릭 인라인 편집(textarea), 2줄 표시.
   - A1/A2: 이동/리사이즈, A2는 볼륨·페이드·덕킹 슬라이더.
   - 휠 줌(커서 기준, 20~240 px/s), 스냅(0.1s·재생헤드·인접 경계, Shift 해제), 눈금에 타임코드.
5. 미리보기(§7-3): video 2개 더블버퍼, rAF 루프에서 currentTime 보정, 자막은 DOM 오버레이,
   video는 항상 muted, 오디오는 audio 엘리먼트로 재생. 프록시가 있으면 프록시를 쓴다.
6. 편집 상태: 변경 즉시 로컬 반영 → 800ms 디바운스로 PUT /api/project(revision 포함).
   409면 덮어쓰지 말고 "다른 곳에서 수정됨" 배너 + [내 것으로 덮어쓰기].
   undo/redo 50단계(Ctrl+Z / Ctrl+Shift+Z). Ctrl+S 강제 저장.
7. 내보내기: 버튼 → POST /api/jobs/export → 진행률 바 → 완료 시 파일 경로와 "폴더 열기" 안내.
   실패 시 로그 tail을 접이식으로 보여준다.
8. 씬 패널: 씬 카드마다 썸네일, 대본, 프롬프트 textarea, seed, [이미지 재생성] [I2V 재생성].
   버튼은 작업 큐에 넣고, 진행 중이면 스피너 + 취소 버튼.

수용 기준 (브라우저에서 직접 확인하고, 각 항목의 스크린샷을 남겨라):
  a. 첫 로드에 기존 project.json이 그대로 보인다(클립 순서·자막·BGM).
  b. 컷 2개를 드래그로 바꾸면 V1 순서가 바뀌고, 미리보기 재생 순서도 바뀐다.
  c. 클립 오른쪽 핸들을 끌어 길이를 줄이면 뒤 클립이 당겨지고 전체 길이가 줄어든다.
  d. 자막 텍스트를 고치고 저장 → 새로고침해도 유지된다.
  e. 내보내기 → final.mp4가 새로 생성되고, ffprobe 결과가 1080×1920/30fps/yuv420p이고,
     b에서 바꾼 순서가 실제 영상에 반영돼 있다(각 구간 1프레임 추출로 확인).
  f. Ctrl+Z로 되돌리면 b 이전 상태로 돌아간다.
  g. 서버 재시작 후에도 작업 상태 파일이 남아 있어 "running"으로 잘못 표시되지 않는다
     (시작 시 stale job을 interrupted로 정리).

주의:
- 미리보기와 내보내기가 다른 코드 경로로 시간을 계산하면 반드시 어긋난다.
  두 곳 모두 studio/core/timeline.py의 같은 함수를 import해서 써라.
- 자막을 브라우저에서 ASS로 렌더링하려 하지 마라. DOM 오버레이는 근사치이고, 최종 판정은 MP4다.
````

### 10-3. Phase 3 — 프리셋·배치·운영

````text
너는 "Phase 3: 프리셋과 배치"를 구현한다. Phase 1·2가 동작한다고 가정한다.
PREMIERE_OPEN_SOURCE_SPEC.md §6·§8·§11을 읽어라.

목표: 두 번째 제품부터는 "script.json 넣고 명령 2줄"로 끝나게 한다.

만들 파일:
  studio/presets.py
  presets/subtitle_shorts.json      (스펙 §8-4 스타일)
  presets/subtitle_big_bold.json    (더 큰 글씨, 박스형)
  presets/export_1080x1920.json
  presets/bgm_calm.json             (-20dB, 페이드 1.2/1.8, 덕킹 -7dB)
  studio/templates/product_short.json   (씬 프롬프트 템플릿 7종: 훅/문제/해결/구성/가격/신뢰/CTA)
  studio/batch.py

구현 요구:
1. 프리셋은 project.json의 부분집합(subtitle_styles/export/audio)을 덮어쓰는 방식.
   CLI: --preset-subtitle, --preset-export, --preset-bgm.
2. batch: kits/list.txt(한 줄에 kit 이름)를 읽어 init→tts→align→build→render를 순차 실행.
   한 키트가 실패해도 다음으로 넘어가고, 마지막에 표로 성공/실패/소요를 출력.
   --dry-run은 실행할 명령만 출력하고 실행하지 않는다.
   GPU 단계(image/clip)는 기본 제외하고 --with-gpu를 줘야 포함한다.
3. studio/templates/product_short.json의 7개 비트로 씬 프롬프트 초안을 개선:
   hook / problem / solution / kit / price / trust / cta. 각 비트에 영문 프롬프트 기본형과
   권장 길이(초)를 넣는다. init --template product_short 로 적용.
4. 썸네일 커버 생성: --cover 옵션이면 final.mp4의 0.5초 프레임 + 제목 텍스트를 1080×1920 PNG로.
   (drawtext 사용, malgun.ttf 경로는 설정에서)
5. 운영 리포트: output/reports/summary.csv (kit, 씬수, 길이, 렌더초, 파일크기, 생성일).

수용 기준:
  설정된 목록으로 batch --dry-run 실행 → 2개 kit의 전체 명령이 출력되고 실행은 없음
  batch 실행(키트 2개, GPU 단계 제외) → 두 키트 모두 final.mp4 생성, summary.csv 2행
  프리셋 3종 각각 적용 후 validate --kit mop 통과
  커버 PNG가 1080×1920이고 텍스트가 한글 깨짐 없이 보임(직접 확인)

주의:
- 배치가 GPU 단계를 몰래 실행하면 12GB에서 반나절이 날아간다. 기본값은 항상 안전한 쪽(제외).
- 프리셋 파일은 사람이 읽고 고칠 수 있는 JSON으로, 주석 대신 "_comment" 키를 쓴다.
````

### 10-4. 진행 순서 요약

| 순서 | 명령 | 끝나면 확인할 것 |
| --- | --- | --- |
| 1 | Phase 1 프롬프트 | `doctor` 통과, `render`로 mp4 1편 |
| 2 | mp4를 직접 재생 | 자막·음성·길이·9:16이 맞는가 (여기서 어긋나면 UI를 만들지 말 것) |
| 3 | Phase 2 프롬프트 | 브라우저에서 a~g 통과 |
| 4 | 실제로 1편 편집 | 컷 순서를 손으로 바꿔 다시 내보내기 |
| 5 | Phase 3 프롬프트 | 두 번째 제품을 30분 안에 |

## 11. 성능·자원·디스크

### 11-1. VRAM 12GB 배분 (동시에 쓰지 않는다)

| 모델 | 대략 점유 | 비고 |
| --- | --- | --- |
| FLUX.1 schnell (fp8 올인원) | 12GB에 안 들어감 → ComfyUI가 자동 부분 로딩 | 첫 로드가 느리다. 한 번에 여러 장 뽑을 때 유리 |
| LTX-Video 2B + T5 fp8 | 약 6GB + 5GB | `COMFYUI_LOCAL_GUIDE.md` §4 |
| Wan 2.2 TI2V-5B | 약 9.3GB + 텍스트 인코더 | 화질 우선, 느림 |
| faster-whisper large-v3 int8 | 약 2~3GB | 정렬할 때만 |

**규칙**: 이미지 → (free) → 클립 → (free) → 정렬. `POST /free`를 습관처럼 호출한다.

### 11-2. 디스크

| 항목 | 크기 |
| --- | --- |
| FLUX schnell fp8 | 17.2GB |
| LTX 2B + T5 fp8 | 11GB |
| Wan 2.2 5B(선택) | 17GB |
| whisper large-v3 | 약 3GB |
| output (1편) | 약 40~80MB (i2v 7개 + 세그먼트 + 프록시 + 최종) |

모델 합계 약 31~48GB. C: 여유 40GB는 **최소선**이고, Wan까지 쓰면 60GB를 잡는다.

### 11-3. 시간

이 문서는 **렌더 시간 수치를 확정하지 않는다.** GPU·드라이버·모델 로딩 상태에 따라 크게 달라지고, 공식 벤치마크도 없다. 대신 `output/<kit>/report.json`에 단계별 소요를 남기게 만들고, **3편을 만든 뒤 실측 평균을 이 표에 채운다.**

| 단계 | 예상(미검증) | 실측 1 | 실측 2 | 실측 3 |
| --- | --- | --- | --- | --- |
| FLUX 이미지 1장 | 10~40초(첫 로드 제외) | | | |
| LTX I2V 1클립(121f, 576×1024) | 1~3분 | | | |
| edge-tts 1문장 | 1~3초 | | | |
| 정렬(30초 오디오) | 10~40초 | | | |
| 세그먼트 7개 + concat | 20~60초 | | | |
| 최종 렌더(자막+믹스, 30초) | 30~90초 | | | |
| **1편 합계** | **15~40분** | | | |

## 12. 트러블슈팅

| 증상 | 원인 | 조치 |
| --- | --- | --- |
| `edge-tts` 403 `Invalid response status` | 7.2.x 이하, Sec-MS-GEC v2 미지원 / PC 시계 오차 | `pip install -U edge-tts`(≥7.3.1), 시계 동기화 |
| `cudnn_ops64_9.dll is not found` | CTranslate2가 CUDA 12 + cuDNN 9 요구 | `pip install "nvidia-cudnn-cu12==9.*" nvidia-cublas-cu12` + `enable_nvidia_dlls()` |
| faster-whisper가 계속 CUDA 실패 | DLL PATH 문제 | `device="cpu", compute_type="int8"`로 폴백(파이프라인은 계속 돈다) |
| 한글 자막이 네모(□□) | 폰트 미지정 / 폰트에 한글 글리프 없음 | `Malgun Gothic` 지정, ASS `Fontname`은 파일명이 아니라 폰트 이름 |
| 첫 자막 줄만 깨짐 | ASS 파일 BOM | UTF-8 BOM 없이 저장 |
| `Impossible to open ...` (concat) | concat.txt에 절대경로/한글 경로 | cwd를 segments로, 상대 파일명만 |
| `Error initializing filter 'subtitles'` | 윈도우 드라이브 콜론 미이스케이프 | cwd=루트 + 상대경로(`output/mop/subtitles/final.ass`) |
| `UnicodeDecodeError: 'cp949'` | subprocess `text=True` 기본 인코딩 | `encoding="utf-8", errors="replace"` |
| 미리보기에서 컷 경계가 검게 깜빡임 | 다음 클립 미로드 | 더블버퍼 프리로드, 경계 0.3s 전 `load()` |
| 미리보기와 결과 길이가 다름 | UI가 따로 시간 계산 | 둘 다 `core/timeline.py` 사용, `meta.duration` 검증 |
| 결과가 1080×1920이 아님 | scale/crop 순서, `setsar` 누락 | `scale=...:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1` |
| 영상이 중간에 짧아짐 | 소스가 `out`보다 짧음 | `tpad=stop_mode=clone`, 경고 로그 확인 |
| 음성이 자막보다 늦게 들림 | mp3 인코더 지연 누적 | TTS 출력을 즉시 48kHz WAV로 변환, 전 구간 `-ar 48000` |
| BGM이 나레이션을 덮음 | 볼륨 과다 | `-20dB`부터, 덕킹 `sidechaincompress` 적용 |
| ComfyUI `/prompt` 400 | 워크플로가 UI 형식이거나 모델명 불일치 | Export (API) 재저장, 응답 `node_errors` 확인 |
| 12GB OOM | 모델 동시 상주 | 순차 실행 + `POST /free`, 해상도·프레임 하향 |
| `401` (FLUX 다운로드) | 게이트된 원본 저장소 URL | Comfy-Org 리패키지 URL 사용 |

## 13. 완료 체크리스트

Phase 1
- [ ] `studio\.venv` 생성, `requirements.txt` 설치
- [ ] `doctor` 9개 항목 통과(또는 실패 항목과 이유 기록)
- [ ] `init`으로 `kits\mop\project.json` 생성, 씬 6~8개
- [ ] `prompts`로 draft 프롬프트 목록 확인 → 사람이 영문 프롬프트 확정
- [ ] FLUX 모델 설치, 이미지 1장 생성
- [ ] `clip`으로 I2V 1개 생성(`comfy_i2v.py` 경유 확인)
- [ ] `tts`로 씬별 mp3 + `narration.wav` 생성
- [ ] `align`으로 자막 타이밍 생성, `align-report.txt` 검토
- [ ] `build` → 세그먼트 7개 + `base.mp4`, 길이 일치
- [ ] `render` → `final.mp4` 1080×1920/30fps/yuv420p, 자막·음성 확인
- [ ] `report.json`에 단계별 소요 기록

Phase 2
- [ ] `serve` → `http://127.0.0.1:8100` 접속
- [ ] 클립 드래그 재정렬 → 미리보기 반영
- [ ] 트림 → 뒤 클립 리플
- [ ] 자막 편집 → 새로고침 후 유지
- [ ] BGM 볼륨/페이드 조절
- [ ] 내보내기 → 순서가 반영된 새 mp4
- [ ] Ctrl+Z 되돌리기
- [ ] 서버 재시작 시 stale job 정리
- [ ] `/media` 경로 탈출 시도가 차단됨

Phase 3
- [ ] 프리셋 3종 적용 후 `validate` 통과
- [ ] `batch --dry-run`이 명령만 출력
- [ ] 키트 2개 배치 완주, `summary.csv` 생성
- [ ] 커버 PNG 1080×1920, 한글 정상

## 14. 공식 출처

- FLUX.1 schnell ComfyUI 올인원 체크포인트(파일명·17.2GB·SHA256·다운로드 URL): <https://comfy.org/hub/models/local/flux1-schnell-fp8.md>
- FLUX.1 ComfyUI 튜토리얼(4파일 구성, schnell 4스텝): <https://docs.comfy.org/tutorials/flux/flux-1-text-to-image>
- ComfyUI FLUX 예제(파일 배치): <https://github.com/comfyanonymous/ComfyUI_examples/blob/master/flux/README.md>
- FLUX.1 schnell 라이선스 Apache-2.0 / dev는 비상업: <https://huggingface.co/black-forest-labs/FLUX.1-schnell>
- FLUX 해상도 16의 배수·약 1MP: <https://loupeandruler.com/ai-image-size/flux1/>
- Wan 2.2 Apache-2.0: <https://github.com/Wan-Video/Wan2.2>
- LTX-Video 모델 카드(버전별 라이선스 파일 링크, 0.9.x는 legacy 표기): <https://huggingface.co/Lightricks/LTX-Video>
- LTX-Video 0.9.5 가중치 라이선스: <https://huggingface.co/Lightricks/LTX-Video/blob/main/ltx-video-2b-v0.9.5.license.txt>
- edge-tts(버전·Sec-MS-GEC v2, 7.3.0): <https://github.com/rany2/edge-tts/pull/492> · <https://pypi.org/project/edge-tts>
- edge-tts 403 논의: <https://github.com/rany2/edge-tts/discussions/422>
- faster-whisper 벤치마크(VRAM), word_timestamps: <https://github.com/SYSTRAN/faster-whisper>
- faster-whisper cuDNN 9 DLL 문제(윈도우): <https://github.com/SYSTRAN/faster-whisper/issues/1080>
- cuDNN pip 설치(Windows, CUDA 12): <https://docs.nvidia.com/cudnn/installation/backend/windows>
- FFmpeg `ass`/`subtitles` 필터와 윈도우 경로 이스케이프: <https://ffmpeg.org/ffmpeg-filters.html#subtitles-1>
- 윈도우 한글 경로에서 concat/subtitles 실패 사례(상대경로 처방): <https://github.com/browser-use/video-use/issues/193>
- ASS 색상·스타일 형식: <https://aegisub.org/docs/latest/ass_tags/>

## 15. 이 문서에서 확인하지 못한 것

- **RTX 4070 12GB에서 FLUX schnell fp8 1장 생성 시간**: 공식 수치 없음. 첫 실행은 모델 로딩으로 훨씬 길다. §11-3 표를 실측으로 채울 것.
- **LTX-Video 0.9.5 가중치 라이선스의 상업적 이용 조건**: 라이선스 파일 전문을 이 문서에서 해석하지 않았다. 쿠팡파트너스 영상에 쓰기 전에 `ltx-video-2b-v0.9.5.license.txt`를 직접 읽어라.
- **edge-tts를 상업 영상 내레이션에 쓰는 것의 서비스 약관상 지위**: 패키지 라이선스(LGPL/MIT)와 Microsoft 서비스 약관은 별개다. 이 문서는 판단하지 않는다.
- **faster-whisper large-v3의 CPU int8 처리 속도**: 벤치마크는 있으나 이 PC에서 측정하지 않았다. 폴백 시 `report.json`으로 실측할 것.
- **FLUX fps/스텝별 품질 차이, LTX 0.9.8 distilled 2B가 0.9.5보다 나은지**: `COMFYUI_LOCAL_GUIDE.md` §9와 같은 이유로 0.9.5를 기준으로 잡았다. 파이프라인이 안정된 뒤 A/B로 판단할 실험 항목이다.
- **크로스페이드 전환의 정확한 구현**: 이 문서의 3패스는 **컷 전환만** 확실히 지원한다. `transition.type: "crossfade"`는 `project.json`에 자리를 잡아 두었지만, FFmpeg `xfade`는 세그먼트 경계마다 필터 체인을 다시 조립해야 하고 `-c copy` concat과 함께 쓸 수 없다. Phase 2에서 **컷만 지원하고 crossfade는 UI에서 비활성**으로 두거나, Phase 3에서 `xfade` 전용 렌더 경로(`concat` 대신 필터 그래프)로 추가한다. 지금 단계에서 반쯤 구현된 전환은 미리보기와 결과를 어긋나게 만든다.
- **세로 쇼츠에서 안전 영역(인스타 릴스·틱톡 UI)의 정확한 픽셀 값**: 플랫폼별로 다르고 공식 문서가 수치를 고정하지 않는다. `MarginV: 300`은 경험적 기본값이며, 실제 업로드 후 육안 확인이 필요하다.
