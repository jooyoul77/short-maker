# 합작회사 뼈대 설계안 — 클로 판정 (2026-12-12)

기준: main afb7257 (지시서 기준 해시. 검토 중 main 이 8f8d14d 까지 진행됨) · 검토만, 코드·설정 수정 없음 · GPU 0회

## 붙여넣기용 5줄 요약
- Q1: 제안 폴더는 현 구조(`studio/`·`stats_longform/`·`econ_cartoon/`·`cozy_lofi/`·`blog_posts/`)와 대응되며 경로는 `ROOT` 상대이나, 업로드 기본값 `G:\` 가 실행 코드 2곳에 박혀 있다. 폴더를 새로 만들 필요는 없다.
- Q2: 공유 기술은 이미 `ai_gateway/` 패키지 import(29개 파일)로 돌고 있어 import 방식이 덜 손댄다. 피클 대안(B 를 별도 폴더)은 가능하지만 venv·`.env`·산출물 경로가 A 트리에 묶여 깨진다.
- Q3: §5 지시서에는 기준 해시·롤백·GPU 사용·비밀 금지 항목이 없고, 실행 보고에서 seed·CER·숫자 누락률이 리포트 JSON 에 안정적으로 안 뽑힌다.
- 가장 큰 걸림돌: 집 PC 의 모든 venv·모델·`.env`·`kits/` 가 한 `ROOT` 아래 gitignore 로 흩어져 있어, 폴더를 나눠도 B 쪽에서 재현할 방법이 문서화돼 있지 않다.
- 먼저 할 일 1개: 지시서 §5 에 "기준 해시·GPU 사용·롤백 없음·queue/·.env 불가침" 4줄과 보고 필드 목록을 추가한 지시서 양식 1장을 `docs/direct-run.md` 옆에 만든다(코드 변경 없음).

## Q1. 폴더 구조·경로 하드코딩
- 실제 루트에는 `studio/`·`stats_longform/`(롱폼·통계)·`econ_cartoon/`(경제 카툰)·`cozy_lofi/`·`ai_gateway/`·`blog_posts/`·`docs/` 가 이미 있다.
- 제안 매핑: `economy-shorts/` ≈ `econ_cartoon/`+`stats_longform/`, `cozy-lofi/` = `cozy_lofi/`, `blogs/` ≈ `blog_posts/`, `livingpick/` = 대응 모듈 미확인(이름은 블로그 원고 md 와 CLAUDE.md 에만 보임).
- `work/`·`output/` 은 gitignore 이고 코드가 `ROOT/output/focus_short` 등으로 직접 쓴다. 제안 `track-*` 아래 산출물을 두면 워커 산출 경로와 이원화된다.
- 경로 해석 자체는 상대식이라 양호하다. 단 드라이브 업로드는 `G:\내 드라이브\shorts-queue` 가 코드 기본값으로 박혀 있다.
- 하드코딩 건수(위 grep 범위, 주석·문서 포함): `studio/` 10건/9파일 · `scripts/` 8건/6파일 · `stats_longform/` 3건/3파일 · `cozy_lofi/` 2건/2파일 · `econ_cartoon/`·`config/` 0건. 합계 23건/20파일.

대안: 폴더를 새로 나누지 말고 `config/workspace.json` 하나로 채널→폴더 매핑만 두고, 드라이브 경로 2곳(`focus_short.py:42`·`external_clips.py:30`)을 설정에서 읽게 바꾼다.

## Q2. shared-core 공유 방식
- 공유 라이브러리는 이미 있다: `ai_gateway/` 를 studio·stats_longform·econ_cartoon·cozy_lofi 의 29개 파일이 `import` 한다. 패키지 import 가 데이터 파일 방식보다 지금 코드에 덜 손댄다.
- 발음 사전은 `studio/pipeline/pronunciation_dict.json` 1개만 있다. 제안의 `pronunciation_registry.json` 은 미존재라 이름부터 맞춰야 한다.
- 피클 대안(A 유지 + B 별도 폴더)은 가능하나, B 가 A 를 import 하면 `ROOT`(`studio/core/paths.py:11`)가 A 기준이 되어 B 산출물(`work/`·`output/`·`kits/`·`assets/`)이 A 트리에 쌓인다.
- 깨질 지점: `studio/.venv`·`.venv-align`·`.venv-cohere`·`tts_venv/` 는 gitignore 라 B 폴더에 복사되지 않는다. `studio/.env` 는 A 에만 있다(`studio/env.py` 가 드라이브에서 복사). `.venv-align/hf` 는 A 상대 경로다.
- 미확인: B 폴더에서 `python -m` 실행 시 ROOT 가 어디로 잡히는지는 실행하지 않아 판단 못 했다(읽기만).

대안: B 를 별도 폴더로 두지 말고 환경변수 `SHORTS_ROOT` 로 `paths.py:11` 의 ROOT 를 바꿀 수 있게 하는 1줄 변경을 제안한다(미실행).

## Q3. 지시서·보고 형식
- §5 에 없는 입력: 기준 해시 필드(지시서 `afb7257` 과 실제 HEAD 가 검토 중 달랐다), GPU 사용 여부(`docs/direct-run.md:12` 는 `heavy_lock` 1개 제약만 있음), 실패 시 롤백(문서에 없음, `docs/direct-run.md:38` 은 "재시도 없음"만), `queue/`·`.env`·`kits/` 불가침 조항, pytest 기준선 명령(`studio\.venv\Scripts\python.exe -m pytest tests`, CLAUDE.md 기재).
- 계약은 `direct_run_v1` fail-closed 가 이미 있다(`docs/direct-run.md:14-25`, 모르는 키는 실패). 지시서 양식에 이 규칙을 넣으면 충분하다.
- 뽑히는 수치: `focus_short` 리포트의 `cuts.first_cut_sec`·`avg_cut_sec`·`in_target`, `audio.narration_loudness`·`final_loudness`, `subtitles.whisper.device`, `image_sources.images[].model/prompt` (`studio/pipeline/focus_short.py:856-895` 구간).
- 안 뽑힘: 정지컷 `seed`(생성은 `focus_short.py:179·183`, 리포트 항목에는 없음), 컷별 CER·숫자 누락률(`ai_gateway/quality_gate.py:1105-1110` 에서 계산, focus_short 리포트 필드로 들어가는지 미확인), 기준 커밋·pytest 결과·GPU 사용 시간(리포트에 없음).

대안: 실행 보고 JSON 에 `base_commit`·`seed`·`cer`·`number_match`·`gpu_used`·`pytest_result` 6개 필드를 §5 양식에 명시하고, 뽑히지 않는 항목은 "안 뽑힘"으로 적게 한다.

## 근거 (본문 5줄 제한 밖)
- `studio/core/paths.py:11` — `ROOT = Path(__file__).resolve().parents[2]` (상대 루트, 양호)
- `studio/pipeline/focus_short.py:42` — `DRIVE_OUT = Path(r"G:\내 드라이브\shorts-queue\rendered")` (실행 기본값 하드코딩)
- `studio/pipeline/external_clips.py:30` — `DRIVE_CLIPS = Path(r"G:\내 드라이브\shorts-queue\clips")` (실행 기본값 하드코딩)
- `studio/tools/voice_design_lab.py:340` — 드라이브 문자 `GHIJK` 순회 탐색 (하드코딩 회피 예)
- `.gitignore:14` — "`kits/<kit>/project.json` 은 커밋한다" vs CLAUDE.md "`kits/` 비밀·커밋 금지" — 규칙 충돌, 미해결. 현재 `kits/` 는 untracked
- `docs/direct-run.md:12`, `:14-25`, `:38` — heavy_lock 제약, direct_run_v1 계약, 재시도 없음
- `ai_gateway/quality_gate.py:1105-1110` — 컷별 similarity·cer·number_match 산출
- `studio/pipeline/focus_short.py:179`, `:183`, `:260`, `:856-895` — seed 생성, 반환 worst_cer, 리포트 필드
- 절대경로 건수 (검색 범위: `studio/`·`scripts/`·`stats_longform/`·`cozy_lofi/`·`econ_cartoon/`·`config/`, `.py·.ps1·.bat`, `.venv` 제외, 주석·문서 포함):
  - `D:\`: 기본값 코드 0건 · 문서 예시 `D:/ComfyUI` 1건(`scripts/hf_audio_anima_fetch.py:16`)
  - `G:\`: 코드 기본값 2건(`focus_short.py:42`, `external_clips.py:30`) · 문서·주석 약 8건 (`G:\\` 이중 백슬래시 포함)
  - `C:\`: 기타 — `studio/uploaders/naver_clip_uploader.py:7` 문서의 `C:\point-bot` 프로필, `stats_longform/common.py:38`·`shorts_render.py:405` 는 `WINDIR` 환경변수 우선 fallback
  - 전체 정규식 매치 23건/20파일(위 Q1 참조)
- 미확인: `queue/` 는 이름만 확인(`git ls-files` 90개, 내용 미열람 — 지시서 준수). `.env` 는 열지 않음. `livingpick` 대응 모듈, ROOT 실행 결과, 리포트 CER 필드 유무.
