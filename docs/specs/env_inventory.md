# env_inventory — 설치 현황 자동 지도 (2026-12-30)

목적: 손으로 쓴 인벤토리는 정리 뒤 곧 낡는다. 기존 도구 출력(`pip list`·`npm ls -g`·`ollama`·`winget list`)을 모아 표 1장(`docs/env_map.md`)을 생성한다. 읽기 전용, 새 프로그램 설치 없음, 비밀값 출력 금지.

## 실행
`python tools/env_inventory.py [--out docs/env_map.md]`

## 수집 항목 (모두 "직접확인" 표시, 실패는 "미확인"+사유)
1. **런타임**: python(시스템·3.12)·node·npm·git·ffmpeg 버전 1줄, Blender 실행 파일 존재 여부(`D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe`).
2. **가상환경**: `VENVS` 목록(`studio/.venv`, `tts_venv`, `.venv-align`, `.venv-graphify`, `control_tower_mvp/.venv`, `D:/tools/tts_compare/venv`, `C:/point-bot/.venv`)에서 `Scripts/python.exe -m pip list --format json` 실행 → 패키지 수, 핵심 패키지 버전(`KEY_PKGS`: torch·voxcpm·playwright·selenium·faster-whisper·opencv-python·pillow·pytest), 폴더 용량(GB).
3. **전역 Node**: `npm ls -g --depth=0 --json` → 패키지명·버전.
4. **Ollama**: `http://127.0.0.1:11434/api/tags` → 모델명·크기(GB). 꺼져 있으면 미확인.
5. **캐시 환경변수**: `CACHE_VARS`(PIP_CACHE_DIR·UV_CACHE_DIR·npm_config_cache·HF_HOME·U2NET_HOME·TORCH_HOME·PUPPETEER_CACHE_DIR)의 사용자 값과 경로 존재 여부. 값은 경로뿐이라 출력해도 된다.
6. **디스크**: C:·D: 사용/여유(GB).

## 출력 형식
마크다운 표 4개(런타임 / 가상환경 / 모델 / 캐시변수) + 맨 위 생성 시각 + 맨 아래 "미확인 목록". 각 행 끝에 상태 열(`직접확인`|`미확인: 사유`).

## 금지
- `.env`·토큰·키 값 읽기·출력 금지. 환경변수는 CACHE_VARS 에 적힌 것만 읽는다.
- 외부 네트워크 호출 금지(ollama 는 127.0.0.1 만).
- 각 외부 명령은 타임아웃 30초, 실패해도 전체는 계속.

## 계약 함수 (tests/test_env_inventory.py 가 검증)
- `parse_pip_list(text: str) -> dict[str,str]` — pip JSON → {이름(소문자): 버전}. 잘못된 JSON 이면 `{}`.
- `key_packages(pkgs: dict, keys=KEY_PKGS) -> dict` — keys 중 있는 것만.
- `fmt_gb(nbytes: int) -> str` — `"12.3"`(소수 1자리).
- `render_markdown(data: dict) -> str` — data 키: `generated`, `runtimes`, `venvs`, `models`, `cache_vars`, `disk`, `unknown`.
- `collect() -> dict` — 위 키를 채워 반환(실제 시스템 접근, 테스트에서는 호출하지 않음).
