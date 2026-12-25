# mobile_agent 귀가 후 3분 연결 체크리스트
코드: `Test/mobile_agent/` (눈 `uiautomator dump`, 손 `input tap/swipe/text/keyevent`, 루팅 불필요)

1. **adb 설치(PC, 최초 1회)**: `winget install Google.PlatformTools` → 새 터미널.
2. **폰**: 설정 → 휴대전화 정보 → 빌드번호 7번 탭 → 개발자 옵션 → **USB 디버깅 ON**. (선택: 절전 해제·화면 항상 켜짐)
3. **USB 연결** → 폰의 "USB 디버깅 허용" 팝업 → **항상 허용** 체크 후 확인.
4. **확인**: `python Test/mobile_agent/mobile_backend.py check` → `adb: True`, `devices: ['시리얼']`.
5. **드라이런**: `python Test/mobile_agent/mobile_backend.py run point_attendance --dry`  → `ok`
6. **실기기(폰 확인 후)**: `... run blog_app_draft --set title=테스트 --set body=본문` (임시저장까지만).

안전선: 결제·구매·주문·발행·게시·탈퇴 정적 차단 / 캡차·2단계 인증·로그인 풀림 → 즉시 중단(`needs_login`) / 기록 `Test/mobile_agent/logs/process_events.jsonl`(domain gui_infra).
스킬(드라이런 스키마): blog_app_draft · web_research_collect · public_asset_download · point_attendance. 앱 패키지명·버튼 글자는 실기기에서 dump 로 확인 후 조정.
테스트: `studio\.venv\Scripts\python.exe -m pytest Test\mobile_agent\tests -q`
