# 안정화 이후 할 일 (2026-12-30)

주열님이 오픈소스·도구를 모으는 목적은 "영상·시안 템플릿 재료"다. 프롬프트는 확률적으로 원하는 결과를 내므로 성공 확률로 보고, 도구별로 잘하는 기능을 뽑아 템플릿화한 뒤 섞어서 영상·시안에 이식한다. `Test/` 아래 OpenMontage·revideo·디자인 엔진 등은 정리 대상이 아니라 기능을 뽑아 올 원본이다(내가 "쌓인 일회성 파일"로 같이 묶어 말한 것은 오류였다).

**Why:** 재료(오픈소스 목록, 피클 문서)는 있으나 "도구 → 뽑은 기능 → 템플릿 → 성공 확률" 연결표가 없고, 성공률 누적 기록이 있는지 미확인.
**How to apply:** 새 기능을 얹기 전에 안정화·정리가 우선. 오픈소스 목록 대조는 위 연결표(기능 대장)의 첫 재료로 쓴다. 기존 템플릿·성공 기록(`studio/asset_kit`, `sm/engines`, quality_gate 결과)을 먼저 읽기 전용으로 조사하고 있으면 확장한다.

## 오늘(2026-12-30) 끝난 것
- 테스트 실패 19건 → 0, 전체 QA 6분20초 → 약 3분10초(pytest-xdist `-n 6`), `ruff`·`gitleaks` 도입.
- 승격 3회(main `ba7ef1b5`, 롤백 태그 `prod/20261230-1~3`), 푸시 없음.
- `is_idle`을 워커 `output/worker/status.json` 기준으로 변경(고아 파일 때문에 승격이 막히던 문제).
- 워커 스냅샷에서 잠금 파일 제외, 10초 넘는 git 호출 로그(`[git] 느림`).

## 남은 할 일 (안정화 다음 순서)
1. 폴 80초+ 지연 확인: `output/worker/worker.log`의 `[git] 느림`·`poll 느림` 기록을 며칠 본다.
2. `queue/processing`의 고아 파일 5개 — 워커가 등록하지 않은 파일. `queue/`는 워커 전용이라 내가 지우지 않는다. 정리 방법은 주열님·워커 쪽에서 결정.
3. QA 작업 폴더 `D:\shorts-maker-qa`(`01bf5ba8`)를 main에 맞추고 정식 3계(Test→QA→promote) 흐름 정상화. prod 폴더(`D:\shorts-maker-prod`)가 없어 `just promote`는 그대로 못 쓴다(오늘은 main fast-forward로 대체).
4. 오픈소스 목록(피클 문서) 대조 → 기능 대장 첫 재료. 읽기 전용.
5. 기존 템플릿·성공률 기록 위치 조사(위 How to apply).
6. 텔레그램 분리: 알림은 `tools/telegram_notify.py` 창구 하나(40개 파일이 사용)라 쉽다. 직접 API 호출 운영 코드 3개(`studio/queue/notify.py`, `tools/queue_live_board.py`, `tools/build_oss_sheet.py`)를 창구로 옮긴다. 명령 수신(`telegram_bridge`+`tg_*` 8개)은 병행 후 교체. ntfy·시안 검수 웹 화면은 안정화 뒤.
7. 정리: `scripts/` 일회성 파일(단, `Test/`의 도구 원본은 제외), `studio/tools` vs 루트 `tools` 이름 충돌.
8. 알려진 한계: 오디오 끊김 26.75초 구간(-75dB·90ms, 기준 150ms 미만)을 검사기가 놓침 — 테스트에 한계로 표시만 했고 기준은 그대로.
9. `ruff` 규칙 확장(지금은 버그 종류만), `pre-commit`은 수동 실행 설정만 있음(Prod 기존 큰 파일 훅 보존을 위해 훅 미설치).

## 주의
- 푸시·`queue/` 파일 삭제·외부 발행은 하지 않는다(규칙). 승격(main fast-forward)은 매번 주열님 확인을 받는다.
- 코드 수정은 Test에서만(`D:\shorts-maker-test`, 브랜치 `test/main-20261230`).
