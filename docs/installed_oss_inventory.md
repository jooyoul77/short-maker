# 설치된 오픈소스·외부 도구 인벤토리

- 작성: 2026-12-30 (읽기 전용 스캔, 설치·삭제·수정 없음)
- 상태 표기: `사용중`(파이프라인·코드가 참조) / `보류`(시험·파일럿 폴더에만 있음) / `미확인`(확인 못 함)
- 확인하지 못한 값은 추측하지 않고 `미확인`으로 적었다. 용량은 `du`로 잰 폴더만 적었고 나머지는 `미확인`이다.
- 한계: 가상환경은 핵심 패키지만 골라 표시했다(전체 `pip list` 아님). `Test/` 하위 파일럿 폴더 일부(약 50개 시안 폴더)는 오픈소스가 아니라 산출물이라 제외했다.

## 1. 블렌더 생태계

| 이름 | 용도 | 설치 위치 | 버전/용량 | 상태 |
|---|---|---|---|---|
| Blender | 3D 모델링·렌더 | `D:\tools\3d-studio\blender-5.2.6-windows-x64\` (PATH 에는 없음) | 5.2.6 / 934M (zip `downloads\` 에 보관) | 사용중 |
| 3d-studio 작업 루트 | 에셋·캐릭터·설정 모음 | `D:\tools\3d-studio\` | 하위 `assets` 2.5G, `blender_extensions` 371M, `downloads` 700M | 사용중 |
| blender_mcp_addon.py | 블렌더 MCP 연결 애드온 | `%APPDATA%\Blender Foundation\Blender\5.2\scripts\addons\` | 미확인 | 사용중 |
| BlenderKit 애드온 | 에셋 라이브러리 | 위와 같은 addons 폴더 (설치 zip: `D:\tools\addon_dl\blenderkit.zip`) | 미확인 | 보류 |
| Poly Haven 애드온 (`polyhavenassets`) | CC0 HDRI·재질·모델 | 위와 같은 addons 폴더 (설치 zip: `D:\tools\addon_dl\ph.zip`) | 미확인 | 보류 |
| MPFB | 휴먼 캐릭터 생성 | `D:\tools\3d-studio\blender_extensions\user_default\mpfb` (zip: `downloads\mpfb-2.0.18.zip`) | 2.0.18 | 사용중 |
| gorani | 확장(자체 제작 추정) | `D:\tools\3d-studio\blender_extensions\user_default\gorani` | 미확인 | 미확인 |
| MakeHuman system assets (CC0) | MPFB 의류·머리카락 | `D:\tools\3d-studio\downloads\makehuman_system_assets_cc0.zip` | 미확인 | 미확인 |
| live_macro_bridge | 라이브 블렌더 매크로 브릿지 | `D:\tools\3d-studio\live\blender_profile\extensions\` | 미확인 | 사용중 |
| `studio/blender_kit` | 블렌더 품질 게이트·cinema·nodekit (자체 코드) | `D:\shorts-maker\studio\blender_kit\` | - | 사용중 |
| HDRI (city_day·city_night·studio) | 조명 | `D:\tools\3d-studio\assets\hdri` | 151M | 사용중 |
| CC0 재질 12종 (car_paint·concrete_asphalt·facade·gold·metal_*·paper_clay·road·rubber·stone_dark·tiles 등) | 셰이더 텍스처 | `D:\tools\3d-studio\assets\materials` | 741M | 사용중 |
| CC0 모델 (nature·roads·street·vehicles) | 3D 소품 | `D:\tools\3d-studio\assets\models` | 318M | 사용중 |
| diorama_rate, diorama_rate_v3 | 디오라마 씬 | `D:\tools\3d-studio\assets\3d` | 611M | 사용중 |
| OSM 여의도 건물·도로 JSON | 3D 건물 입력 | `D:\tools\3d-studio\assets\osm` | 396K | 사용중 |
| CC0 PBR 10종 (Metal032·walnut·fleece·tiles·marble·oak·linen·plaster·wood_floor·white_home_studio) | 재질 | `D:\tools\3d-studio\assets_cc0` | 92M | 사용중 |
| anchor_v1 캐릭터 | 고정 캐릭터 | `D:\tools\3d-studio\characters` | 33M | 사용중 |
| 라이선스 기록 | CC0 출처 | `D:\tools\3d-studio\assets\_licenses\` | - | 사용중 |
| `Test/blender_*` 5개 (detail_pack·froggie_8step·froggie_study·game_stack·lab_v2) | Froggie 등 학습·실험 | `D:\shorts-maker\Test\` | 미확인 | 보류 |
| Arrietty | 폴더 못 찾음 | - | - | 미확인 |

## 2. 영상·음성·이미지·분석 도구

| 이름 | 용도 | 설치 위치 | 버전/용량 | 상태 |
|---|---|---|---|---|
| FFmpeg | 영상·오디오 처리 | WinGet 패키지 (PATH) | 9.1 full_build | 사용중 |
| Node.js | Remotion·JS 도구 실행 | `C:\Program Files\nodejs` | v24.14.0 | 사용중 |
| Remotion | 본 영상 렌더 | `sm\engines\remotion`, `studio\fusion\remotion` | 4.0.550 | 사용중 |
| HyperFrames + GSAP | 오버레이 렌더 | `tools\overlay` | hyperframes 0.10.10 / gsap 3.15.0 | 사용중 |
| VoxCPM2 | 한국어 TTS | `Test\voxcpm2\venv` | voxcpm 2.0.3 (torch 2.11.0+cu128) | 사용중 |
| Qwen3-TTS | TTS | venv `tts_venv` + 모델 `models_audio` | qwen-tts 0.1.1 | 사용중 |
| CosyVoice2 | TTS 비교 | `Test\cosyvoice2\venv`, `D:\tools\CosyVoice`, 모델 `models_audio` | torch 2.3.1 | 보류 |
| Applio | 음성 변환 | `Test\applio\venv` | 8.0G(venv) | 보류 |
| edge-tts | 무료 TTS | `studio\.venv` | 7.4.2 | 사용중 |
| faster-whisper | 자막·STT | `studio\.venv` | 1.2.1 | 사용중 |
| openai-whisper | STT (CosyVoice 환경) | `Test\cosyvoice2\venv` | 20231117 | 보류 |
| qwen-asr | 강제정렬·STT | `.venv-align` | 0.0.6 | 사용중 |
| YuE (7B·1B) + xcodec | 음악 생성 모델 | `models_audio` | 용량 미확인 | 보류 |
| ACE-Step 1.5 / DiffRhythm | 음악 생성 | `D:\tools\ACE-Step-1.5`, `D:\tools\DiffRhythm` | 미확인 | 보류 |
| yt-dlp | 영상 다운로드 | `studio\.venv` (PATH 에는 없음) | 2026.11.23 | 사용중 |
| PySceneDetect | 컷 감지 | `studio\.venv` | 0.7.3 | 사용중 |
| MediaPipe | 포즈·얼굴 | `D:\tools\mp-venv` | 0.10.21 | 보류 |
| LivePortrait | 얼굴 애니메이션 | `D:\tools\liveportrait`, venv `D:\tools\lp-venv` | torch 2.3.0+cu121 | 보류 |
| OpenCV | 영상 처리 | `studio\.venv` 5.1.0.95 / `lp-venv` 4.10 / `mp-venv` contrib 4.11 | 좌측 참고 | 사용중 |
| Depth-Anything-V2-Small | 깊이 추정 | `models_depth`, venv `Test\depth_pilot\venv` | 용량 미확인 | 보류 |
| OmniParser | GUI 파싱 | `Test\deskdive\omniparser\repo` | 버전 미확인 | 보류 |
| CUA / UFO2 | GUI 에이전트 | `Test\gui_engines\cua`, `ufo2` | 미확인 | 보류 |
| ComfyUI portable | 이미지·영상 생성 | `D:\ComfyUI\ComfyUI_windows_portable` | 0.47.0 / torch 2.14.1+cu130 | 사용중 |
| ComfyUI-IC-Light, ComfyUI_Nvidia_VFX_Nodes | 커스텀 노드 | `…\ComfyUI\custom_nodes` | 버전 미확인 | 보류 |
| ComfyUI 체크포인트 | Realistic_Vision_V5.1, flux1-schnell-fp8, ltx-video-2b-v0.9.5 | `…\models\checkpoints` | 합계 24G | 사용중 |
| ComfyUI diffusion_models | anima-turbo-v1.2, flux-2-klein-4b, wan2.2_ti2v_5B, z_image_turbo | `…\models\diffusion_models` | 합계 32G | 사용중 |
| ComfyUI 기타 모델 | ControlNet(canny·depth), RIFE 4.26·4.9, 4x-UltraSharp, VAE 5종, 텍스트 인코더(qwen3 0.6b·4b, t5xxl fp8, umt5 xxl fp8), unet | `…\models\` | controlnet 1.4G, text_encoders 20G, vae 2.5G, unet 1.7G | 사용중 |
| shotforge / hildegard / opsis | 외부 스튜디오 클론 | `external_studios\` | 미확인 | 보류 |
| Anything2Explainer, OpenVideoHarness, agents-video-editing-skills, claude-animation-skills, toonflow, video-analyzer, animate, cartoon350 | 영상 도구 클론 | `D:\tools\` | 미확인 | 미확인 |
| Streamlit | 관제 UI | `control_tower_mvp\.venv` | 1.68.0 | 사용중 |
| Playwright / Selenium | 브라우저 자동화 | `studio\.venv` | 1.65.3 / 4.55.0 | 사용중 |
| Graphify | 코드 지도 | `.venv-graphify` | graphifyy 0.9.129 | 사용중 |

## 3. 파이썬 (가상환경별 핵심 라이브러리)

| 환경 | Python | 용량 | 핵심 패키지 |
|---|---|---|---|
| 시스템 | 3.14 / 3.12 / 3.10 | 미확인 | 미확인 |
| `studio\.venv` (메인) | 3.12.10 | 3.2G | faster-whisper 1.2.1, scenedetect 0.7.3, yt-dlp 2026.11.23, opencv 5.1.0.95, playwright 1.65.3, selenium 4.55.0, edge-tts 7.4.2, onnxruntime 1.32.0, fastapi 0.165.0, numpy 2.5.5, pandas 3.1.2, pillow 13.0.0, pytest 9.2.0, google-api-python-client 2.204.1 |
| `.venv-align` | 3.12.10 | 6.7G | torch 2.14.1+cu126, transformers 4.57.6, qwen-asr 0.0.6, qwen-omni-utils 0.0.9, librosa 1.0.1, accelerate 1.12.0 |
| `.venv-cohere` | 3.12.10 | 4.8G | torch 2.11.0+cu128, torchaudio, transformers 5.28.0.dev0 |
| `.venv-graphify` | 3.14.3 | 182M | graphifyy 0.9.129, networkx 3.7, RapidFuzz 3.14.7 |
| `tts_venv` | 3.12.10 | 5.1G | qwen-tts 0.1.1, torch 2.11.0+cu128, transformers 4.57.3, librosa 1.0.1 |
| `Test\voxcpm2\venv` | 미확인 | 미확인 | voxcpm 2.0.3, torch 2.11.0+cu128, transformers 5.27.1 |
| `Test\applio\venv` | 3.12.10 | 8.0G | torch 2.11.0+cu128, onnxruntime-gpu 1.22.0, transformers 5.13.1 |
| `Test\cosyvoice2\venv` | 3.10.9 | 6.2G | torch 2.3.1+cu121, openai-whisper 20231117, diffusers 0.29.0, transformers 4.51.3 |
| `Test\depth_pilot\venv` | 3.12.10 | 4.7G | torch 2.11.0+cu128, transformers 5.27.1 |
| `Test\earshot_smoke\.venv` | 3.14.3 | 466M | librosa 1.1.0, scipy 1.18.1 |
| `control_tower_mvp\.venv` | 3.14.3 | 401M | streamlit 1.68.0, pytest 9.2.0 |
| `D:\tools\lp-venv` | 3.10.9 | 6.1G | torch 2.3.0+cu121, torchvision 0.18.0, opencv 4.10 |
| `D:\tools\mp-venv` | 3.10.9 | 765M | mediapipe 0.10.21, opencv-contrib 4.11.0.86 |
| ComfyUI `python_embeded` | 미확인 | 미확인 | torch 2.14.1+cu130, comfyui_frontend_package 1.59.15 |
| `output\graphcut_241\.venv`, `D:\patch-manager\venv` | 미확인 | 미확인 | 미확인 |

## 4. Node/JS (`package.json` 기준, 일부만 표시)

| 위치 | 용도 | 주요 의존성 | 상태 |
|---|---|---|---|
| `sm\engines\remotion` | 본 렌더 엔진 | remotion/@remotion/cli 4.0.550, react 18.3.1, three 0.187.0, echarts 6.1.0 | 사용중 |
| `studio\fusion\remotion` | fusion 렌더 | 위와 동일 + typescript 5.6.3 | 사용중 |
| `tools\overlay` | 오버레이 | hyperframes 0.10.10, gsap 3.15.0 | 사용중 |
| `cozy_lofi\bot` | 마인크래프트 봇 | mineflayer 4.39, mineflayer-pathfinder 2.4.5, dotenv 18 | 사용중 |
| `external_studios\hildegard` (+`mcp`) | 외부 스튜디오 | biome 2.5.15, esbuild 0.28.2, typescript 7.0.2, vitest 5.0.5 / mcp: @modelcontextprotocol/sdk 1.32.1, zod 4.6.7 | 보류 |
| `external_studios\opsis` | 외부 스튜디오 | concurrently 9.2 | 보류 |
| `Test\docu_tools\revideo` | Revideo 시험 | lerna 9, eslint 10, typescript 6 (모노레포 개발 의존성) | 보류 |
| `Test\docu_tools\kaestral` | Kaestral 시험 | kaestral 1.0.5 | 보류 |
| `Test\design_engines\explainer-video` | 설명 영상 시험 | playwright-core 1.50, three 0.170 | 보류 |
| `Test\mapcast` | 지도 캐스트 | MCP sdk 1.32.2, playwright 1.64.1, polylabel 2.1.0 | 보류 |
| `Test\takt_pilot` | takt 시험 | takt 0.82.0 | 보류 |
| `Test\real_oss_run\mf` | 폰트·GSAP | gsap 3.15.1, @fontsource(inter·instrument-serif·jetbrains-mono) | 보류 |
| `tmp_ctxmode`, `output\_p23\probe`, `work\astryx_*`, `Test\treegen\_meta` | 임시·작업 | 미확인 | 미확인 |

## 5. 로컬 LLM·AI 모델

`ollama` 0.40.24 / 모델 저장소 `D:\ollama_models` (blobs 38개)

| 이름 | 용도 | 위치 | 용량 | 상태 |
|---|---|---|---|---|
| qwen3:14b | 로컬 코딩·초안 (2순위) | ollama | 9.3 GB | 사용중 |
| gemma4:12b | 로컬 코딩·초안 (2순위) | ollama | 8.0 GB | 사용중 |
| qwen2.5-coder:14b | 코딩 | ollama | 9.0 GB | 미확인 |
| my-coder:latest | 자체 커스텀 코더 | ollama | 9.0 GB | 미확인 |
| qwen3-vl:8b | 비전 | ollama | 6.2 GB | 미확인 |
| qwen3.5:9b | 범용 | ollama | 6.6 GB | 미확인 |
| FunAudioLLM CosyVoice2-0.5B | TTS | `models_audio\` | 미확인 | 보류 |
| Qwen3-TTS-12Hz-1.7B (Base·CustomVoice·VoiceDesign) | TTS | `models_audio\` | 미확인 | 사용중 |
| m-a-p YuE-s1-7B / s2-1B / xcodec_mini_infer | 음악 생성 | `models_audio\` | 미확인 | 보류 |
| Depth-Anything-V2-Small-hf | 깊이 | `models_depth\` | 미확인 | 보류 |
| ComfyUI 모델 일체 | §2 참고 | `D:\ComfyUI\…\models` | 약 80G 이상 | 사용중 |
| HuggingFace 캐시 폴더 | - | 확인 안 함 | 미확인 | 미확인 |

## 6. 기타 클론·포터블 오픈소스 폴더

| 이름 | 용도 | 위치 | 상태 |
|---|---|---|---|
| `Test\docu_tools` : OpenMontage, reelkit, revideo, kaestral, fr | 다큐·영상 도구 시험 | `D:\shorts-maker\Test\` | 보류 |
| `Test\design_engines` : html-ppt-skill, motionforge, sphyrex-vox-skill, explainer-video | 디자인 엔진 시험 | 위와 같음 | 보류 |
| `Test\gui_engines` : cua, ufo2 | GUI 에이전트 | 위와 같음 | 보류 |
| `Test\deskdive\omniparser\repo` | OmniParser | 위와 같음 | 보류 |
| `Test\real_oss_run` : ev, mf, ppt, vox | OSS 실행 시험 | 위와 같음 | 보류 |
| `Test\all_oss_examples` | OSS 예제 카탈로그(`catalog_meta.json`·`index.html`) | 위와 같음 | 사용중 |
| `Test\gh_top18_custom` | 깃허브 인기 18개 커스텀 계획 | 위와 같음 | 보류 |
| `Test\blender_lab_v2` | 블렌더 실험(vendor 포함) | 위와 같음 | 보류 |
| `Test\applio`, `cosyvoice2`, `depth_pilot`, `earshot_smoke`, `mobile_agent`, `treegen`, `takt_pilot`, `mapcast` | 개별 파일럿 | 위와 같음 | 보류 |
| `tools\vendor` | echarts.min.js 만 있음 | `D:\shorts-maker\tools\` | 사용중 |
| `video-analyzer` | 영상 분석 스크립트 | `D:\shorts-maker\video-analyzer` (사본: `D:\tools\video-analyzer`) | 사용중 |
| `external_studios` : hildegard, opsis, shotforge | 외부 스튜디오 클론 | `D:\shorts-maker\` | 보류 |
| `D:\tools` : ACE-Step-1.5, CosyVoice, DiffRhythm, OpenVideoHarness, Anything2Explainer, liveportrait, toonflow 등 | 외부 클론 | `D:\tools\` | 미확인 |
| `D:\` 루트 : botty-0.8.1, rockylab, storygen-studio, hypit-lab, patch-manager, roblox-deck-survival, note-app 등 | 개별 프로젝트·클론 | `D:\` | 미확인 |
| `third_party\` | 폴더 없음 | - | 해당 없음 |

## 스킵·미확인 / 리스크
- 설치된 Blender 애드온의 정확한 버전, 시스템 Python 패키지, 일부 모델 용량, `D:\` 루트 프로젝트 내용은 시간 때문에 확인하지 못했다(`미확인`).
- `Arrietty` 폴더는 못 찾았다. `OmniParser`·`VoxCPM2` 는 `Test\` 아래에서 확인했다.
- 오픈소스 라이선스는 확인하지 않았다. 3D 에셋 CC0 기록만 `assets\_licenses` 에 있다.
