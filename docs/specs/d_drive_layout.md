# D: 드라이브 폴더 규칙 (2026-12-30, 주열님 "개발환경·캐시·로그를 D: 한 곳에, 난잡함 정리")

## 1. 최상위 구성 (24개)
| 구분 | 폴더 | 내용 |
|---|---|---|
| 코드(3계) | `shorts-maker`(Prod) · `shorts-maker-qa` · `shorts-maker-test` | 코드·큐·프로필. `docs/specs/STANDARD_CODE_ARCHITECTURE.md` §17 |
| 모델 | `ai-cache` | Hugging Face(`hf`)·`rembg`·`torch` 모델 캐시 |
| 모델 | `ollama_models` | 로컬 LLM |
| 모델 | `ComfyUI` | 이미지·영상 생성 엔진과 모델 |
| 캐시 | `cache` | `pip`·`uv`·`npm`·`puppeteer`·`huggingface`(구) |
| 도구 | `tools` | 3D 스튜디오·TTS·음악 실험 도구 |
| 산출물 | `shorts_preview` | 검수용 완성본(`tools/preview_copy.py`) |
| 공용 | `shared_assets` · `chrome_debug_profile` · `shorts-bridge` · `hypit-lab` · `storygen-studio` · `patch-manager` · `backup` · `_scratch` | 코드가 직접 경로로 참조하는 것 |
| 취미·랩 | `rockylab` · `urbackuptest` · `vm` · `RGBMoCap` · `roblox-deck-survival` | 본업·개인 실험 |
| 보관 | `_archive\scratch` · `_archive\misc` | 임시·시험·참조 없는 폴더. 필요 없으면 통째로 지워도 됨 |

## 2. 규칙
1. **새 임시·시험 폴더는 `D:\_archive\scratch` 안에 만든다.** `D:\` 최상위에 `tmp_*`·`test*`를 만들지 않는다.
2. **캐시 위치는 환경변수로 D:에 고정한다**(사용자 변수): `PIP_CACHE_DIR`·`UV_CACHE_DIR`·`npm_config_cache`(→`D:\cache`), `HF_HOME`(→`D:\cache\huggingface`)·`TORCH_HOME`(→`D:\cache\torch`)·`U2NET_HOME`(→`D:\ai-cache\rembg`), `PUPPETEER_CACHE_DIR`(→`D:\cache\puppeteer`).
3. **참조가 있는 폴더는 이름·위치를 바꾸지 않는다.** 코드와 설정이 `D:\ComfyUI`·`D:\ai-cache`·`D:\cache`·`D:\tools`·`D:\shared_assets`·`D:\shorts_preview` 절대 경로를 쓴다(폴더별 참조 수 조사 2026-12-30: shorts-maker 273, tools 234, shorts_preview 175, shared_assets 85, cache 64, ComfyUI 47, ai-cache 41).
4. 새 도구 설치 경로는 D:로 고른다. 파이썬·Node 본체(C:)는 가상환경이 묶여 있어 옮기지 않는다.
5. 렌더 산출물은 업로드 확인 후 지운다. 10시간 영상(15GB급)은 렌더 후 바로 올리고 로컬은 정리한다.

## 3. 이동 내역 (2026-12-30)
- 참조 0건이던 51개 폴더를 `_archive`로 이동(`tmp*`·`_test_*`·`test*`·`aa`·`frames` 등 → `scratch`, `project`·`record`·`note-app`·`whisper-env`·`LDPlayer` 등 → `misc`).
- 삭제: `cozy_lofi\output` 전체(53GB), 시험 폴더·가상환경·압축본(48GB), `pip`·`uv`·`npm` 캐시(C: 25GB), Docker 데이터, CapCut.
