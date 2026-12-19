# 환경·릴리스 재현 도구 계획 (설계만, 프로덕션 무변경)

작성 2026-12-19 · 원칙: 토큰 절약, Phase 2-A 방해 금지, 오늘 18:30 prod 무변경.
현황: `justfile`(test/qa/promote/link-assets) 있음, `D:\shared_assets` 정션 있음, `uv`·`winget`·`docker` 설치됨.
없는 것: `pyproject.toml`/`uv.lock`, Node 잠금, winget 매니페스트, 에셋 해시 매니페스트.

## 1. 비교와 결론

| 영역 | 후보 | 판단 |
|---|---|---|
| Python | **uv + uv.lock** | 채택. 해시 고정, venv 재현이 빠르다. 현 `studio/.venv`는 그대로 두고 lock만 먼저 뽑는다 |
| Node | `package-lock.json` + `.nvmrc`(Node 버전 한 줄) | 채택. fnm/mise는 도구가 늘어 보류 |
| 런타임 관리자 | mise | 보류. uv(Python)+winget(Node)로 충분 |
| 윈도우 SW | **winget export/import JSON** | 채택. 이미 설치돼 있고 추가 설치 0 |
| 윈도우 SW | Scoop | 보류. winget과 겹침 |
| 에셋 | **해시 매니페스트(자체, sha256+크기 JSON)** | 채택. 지금 바로 가능, 의존성 0 |
| 에셋 | DVC | 보류. git 연동·원격 저장소 설정이 무겁다 |
| 백업 | **restic**(또는 rclone) → 외장/NAS | 채택(2순위). 중복제거·암호화·스냅샷. 클라우드 필요 시 rclone 대상으로 |
| 컨테이너 | Docker | **불필요**. Blender·ComfyUI·GPU·Chrome 프로필이 윈도우 네이티브라 이득이 적다. CI식 순수 테스트용으로만 나중에 고려 |

## 2. 지금 바로 붙일 최소 조합 (3계: Test/QA/Prod 공통, 읽기 전용 산출만)

1. `uv lock` 대신 먼저 **동결 스냅샷**: `uv pip freeze` → `env/requirements.lock.txt` (venv 변경 없음).
2. `winget export -o env/winget.json` (FFmpeg·Blender·Node·Git 등 목록 확보).
3. `node --version`, `ffmpeg -version`, Blender 버전을 `env/VERSIONS.md` 한 장에 기록.
4. 에셋 매니페스트 스크립트 `tools/asset_manifest.py` : `D:\shared_assets` → `env/assets.manifest.json`(경로·크기·sha256·mtime). 5MB 초과 파일은 git 제외, **매니페스트만 커밋**.
5. 백업: restic 저장소 1개(외장 드라이브). 대상은 `shared_assets`·`.env`(암호화)·`chrome_youtube_profile` 제외 목록 확인 후. 주 1회 작업 스케줄러.

규칙: 비밀(`studio/.env`·토큰·프로필)은 매니페스트에 경로만, 값·해시 파일은 커밋 금지. 모두 별도 `env/` 폴더에만 추가하고 기존 코드는 건드리지 않는다. prod 승격 흐름(`just promote`)은 변경 없음.

## 3. Phase 2 이후 `just setup` 적용 순서

1. `just env-snapshot` : 위 1~4를 한 번에 갱신 (읽기 전용, 안전)
2. `pyproject.toml` + `uv.lock` 도입 → `uv sync`로 venv 재현. `just test`를 uv 경유로 전환(QA에서 먼저 검증)
3. `just setup` 신규: ① `winget import env/winget.json` ② `uv sync` ③ `npm ci` ④ `just link-assets` ⑤ `assets-verify`(매니페스트 대조, 누락분 restic restore)
4. `just doctor` : 버전·해시·정션 불일치 보고 (`just assets-check` 확장)
5. 새 PC 리허설: 빈 윈도우/VM에서 `just setup && just qa` 통과가 합격선. 통과 후에만 Prod 계에 적용.
6. 비밀·로그인 프로필은 수동 이전(1탭 컨펌 대상), 자동화하지 않는다.

## 4. 위험·메모
- Python 3.14라 일부 휠이 없을 수 있다 → lock 시 `requires-python` 고정하고 QA에서 먼저 확인.
- GPU 드라이버·CUDA·Blender 애드온은 winget으로 안 잡힌다 → `VERSIONS.md` 수동 기록.
- 대용량 모델(`models_*`)은 DVC 대신 매니페스트 + restic으로 충분. 필요 커지면 DVC 재검토.
- 무료/로컬 LLM 의견은 받지 않음(설계가 단순해 불필요, 토큰 절약).
