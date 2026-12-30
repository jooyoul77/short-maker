# 정리·점검 내역 (2026-12-30) — 피클 전달용

> 비밀값(키·토큰·`.env`)은 적지 않았다. 확인한 것은 "직접확인", 못 한 것은 "미확인"으로 구분했다.

## 1. 디스크 결과
| | 시작 | 끝 |
|---|---|---|
| C: 여유 | 66GB | 119GB |
| D: 여유 | 86GB | 221GB |

## 2. 삭제한 것 (영구 삭제)
- **D:** `cozy_lofi\output` 전체 53GB(10시간 영상 3개 포함), `Test\applio`·`.venv-cohere`·`stt_test_cohere`·`test2`·`sm_teardowns_tmp`·`work\anchor_lipsync`·`comfyui_portable.7z`(합계 약 48GB), `tools`의 `DiffRhythm`·`CosyVoice`·`muse_glimmer_test`(약 35GB). `Test\cosyvoice2`·`Test\voxcpm2`는 git에 올라간 스크립트만 남김.
- **C:** `pip`·`uv`·`npm` 캐시 약 25GB, `Temp` 1.3GB, `Downloads\.tmp.driveupload` 구글 드라이브 업로드 찌꺼기(실제 약 10GB), Docker 데이터(`AppData\Local\Docker`·`.docker`), CapCut. faster-whisper 사본 2개(D:에 같은 모델 있음).
- **지우지 않은 이유가 있는 것:** `tools\tts_compare`(VoxCPM2 음성 작업 환경 + 표준 기준 음성 `out\clean_ref.wav`, Test 스크립트 10개 이상이 경로를 직접 씀), `tools\ACE-Step-1.5`(cozy_lofi 사용), `urbackuptest`(본업 백업 랩), ComfyUI `diffusion_models` 4개(엔진 모델), `Claude-Data`(앱 데이터, 삭제 금지 안내문 있음), `pagefile.sys`(C: 21.5GB가 실제 사용 중, 최고 10.3GB).

## 3. 옮긴 것
- 참조 0건이던 폴더 51개를 `D:\_archive\scratch`(임시·시험)와 `D:\_archive\misc`(기타)로 이동. `D:\` 최상위 약 100개 → 24개.
- 캐시 `rembg`→`D:\ai-cache\rembg`, `puppeteer`→`D:\cache\puppeteer`, `torch`→`D:\ai-cache\torch`(소량).

## 4. 환경변수 (사용자 변수, 새로 연 프로그램부터 적용)
`PIP_CACHE_DIR=D:\cache\pip`, `UV_CACHE_DIR=D:\cache\uv`, `npm_config_cache=D:\cache\npm`, `U2NET_HOME=D:\ai-cache\rembg`, `PUPPETEER_CACHE_DIR=D:\cache\puppeteer`.
- `HF_HOME`·`TORCH_HOME`은 원래 `D:\cache\huggingface`·`D:\cache\torch`였는데 실수로 덮어썼다가 **원래 값으로 복구**했다.

## 5. 새로 만든 것
- 개발환경 전체 목록은 같은 폴더의 `env_map_20261230.md` 참고(런타임·가상환경·모델·캐시 변수).
- `docs/specs/d_drive_layout.md` — D: 폴더 규칙(새 임시 폴더는 `D:\_archive\scratch`).
- `tools/env_inventory.py` + `tests/test_env_inventory.py`(6개 통과) — 설치 현황을 직접 읽어 `docs/env_map.md` 한 장으로 생성. 갱신 명령 `python tools/env_inventory.py`. (설계서 `docs/specs/env_inventory.md`, 구현은 무료 체인 gemini-3.5-flash-lite)

## 6. 이번에 확인된 사실
- **Test/QA/Prod**: 폴더(`shorts-maker-test`·`-qa`)는 있으나 12-20·12-21 커밋에서 멈춤. 실제 개발과 발행은 모두 Prod(`D:\shorts-maker` main)에서 함. 채널·로그인 프로필도 분리돼 있지 않음(라이브 테스트는 `[TEST]` 제목 더미).
- **Remotion**: `studio/fusion/remotion`은 선언·설치 모두 4.0.550(정상). `sm/engines/remotion`은 선언 4.0.550·설치 4.0.250(불일치)이나 실행 코드에서 쓰이지 않음.
- **Playwright 브라우저**: 구버전 4개(chromium-1228, headless_shell-1228·1248, ffmpeg-1011, 약 1GB)를 지움. 현재 패키지(1.65.3)와 짝인 1255 계열만 남김. 지운 뒤 브라우저 실제 기동 확인(정상).
- **기존 문서와 어긋난 곳**: `master_playbook_20261230.md`는 네이버 클립 `live`·유튜브 어댑터가 미구현이라 했으나, 클립 공개·수정·삭제는 승인 큐(`tools/channel_ops.py`, `scripts/approved_publish.py`)로 4채널 라이브 검증을 마침(`[TEST]` 제목일 때만 허용). 오픈소스 목록 문서들은 오늘 지운 항목이 그대로 남아 있어 **낡았다**. 디스크 수치도 정리 전 값.

## 7. 남은 일·결정 대기
- 미니PC로 발행·자동화 이전 여부(포인트 확장부터 시작 권장). 미니PC 사양·OS 미확인.
- `sm/engines/remotion` 정리 여부(실행 코드에서 쓰이지 않음).
- 페이지 파일 조정(현재 유지), `Claude-Data` 10.8GB(앱 설정의 저장 공간 메뉴로만).
- 포인트 확장: 며칠 돌려 이력(`options` 화면의 실행 이력)을 본 뒤 `mission-detail` 어댑터 작성. 실제 적립 여부는 아직 미확인.
- 다이브 개선(입력 감지 가드·폴백 차단)은 단위 테스트만 통과, 실기 검증 전.
