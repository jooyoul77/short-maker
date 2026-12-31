# 다이브 크롬 디버깅(CDP) 두 번째 손 설계 (2027-01-01)

목적: 화면 크기·좌표·포커스에 안 흔들리는 브라우저 조작. UIA(이름 기반)가 1순위, CDP가 2순위 폴백, 사진 좌표는 최후.

## 제약(확인됨)
- 지금 쓰는 크롬은 디버그 포트 없음(9222 응답 없음). 크롬 136+ 는 **기본 프로필에 디버그 포트를 거부**한다 → 기본 프로필을 그대로 못 씀.
- `chrome_youtube_profile/` 는 불가침. 새 전용 프로필 `D:\shorts-maker\chrome_dive_profile\`(커밋 금지, .gitignore)을 쓴다.
- 이 프로필에서 네이버·구글 로그인은 **주열님이 1회 직접**(로그인은 1탭 사항). 이후 세션은 유지.
- 주열님이 쓰는 크롬을 닫거나 재시작하지 않는다. 디버그 크롬은 별도 창.

## 구성
- 기동: `chrome.exe --remote-debugging-port=9333 --user-data-dir=D:\shorts-maker\chrome_dive_profile --remote-allow-origins=http://127.0.0.1:9333` (DETACHED, 로그 파일 리다이렉션).
- 손: 설치된 `playwright`(studio venv)로 `connect_over_cdp("http://127.0.0.1:9333")`. 요소를 CSS/텍스트 역할로 찾아 클릭·입력(좌표 0).
- 모듈 `dive_cdp.py`: `connect()`, `page_by_url(substr)`, `click_text/role()`, `fill()`, `screenshot()`. 블로그/클립 스킬은 UIA 실패 시 CDP로 폴백.
- 안전: 발행·삭제 단어는 `user_ok` 필요(dive_do 규칙 동일), 로그인 화면 감지 시 `needs_login` 로 멈춤.

## 순서
1. 주열님이 디버그 크롬(전용 프로필)에서 네이버·구글 1회 로그인 (필요 시 알림).
2. 무료모델이 `dive_cdp.py` 구현(계약 테스트 먼저, 가짜 page 객체).
3. 블로그 임시저장을 CDP로 재현 → UIA와 결과 비교 후 폴백 연결.
