# 구글 공식 API 연결 — 클릭 5단계 (최초 1회)

목적: 유튜브·블로거를 브라우저 없이 공식 API로 올리고 고치기. 연결 전에는 기존 방식이 그대로 돕니다.

1. **프로젝트 만들고 API 켜기**
   [console.cloud.google.com](https://console.cloud.google.com) → 위쪽 프로젝트 선택 → **새 프로젝트**(이름 아무거나) →
   왼쪽 **API 및 서비스 → 라이브러리**에서 `YouTube Data API v3`, `Blogger API v3` 각각 검색해 **사용** 누르기.

2. **동의 화면 만들기**
   **API 및 서비스 → OAuth 동의 화면** → 사용자 유형 **외부** → 앱 이름·내 이메일 입력 → 저장.
   **테스트 사용자**에 주열님 구글 계정 이메일을 추가.

3. **⚠️ "프로덕션으로 게시" 꼭 누르기**
   같은 화면 맨 위 **게시 상태**가 `테스트`이면 로그인 승인이 **7일마다 만료**됩니다.
   **앱 게시(프로덕션으로 게시)** 를 눌러 `프로덕션`으로 바꾸세요. (검증 안 됐다는 경고가 떠도 본인 계정용이라 괜찮습니다.)

4. **client_secret.json 받기**
   **사용자 인증 정보 → 사용자 인증 정보 만들기 → OAuth 클라이언트 ID** → 유형 **데스크톱 앱** → 만들기 →
   **JSON 다운로드**. 받은 파일 이름을 `client_secret.json` 으로 바꿔
   `D:\shorts-maker\secrets\google\` 폴더에 넣기. (이 폴더는 커밋 금지, 내용 공유 금지)

5. **로그인 승인 1번 → token.json 생성**
   클로에게 "구글 API 승인 진행"이라고 말하면 브라우저 창이 한 번 뜹니다. 계정 선택 → **허용**(YouTube·Blogger 권한) 누르기.
   끝나면 같은 폴더에 `token.json` 이 생기고, 그 뒤로는 자동 갱신됩니다.

확인: `python -c "from tools.google_official_api import oauth_status as s; print(s())"` 가 `ready` 면 끝.
파일이 없으면 `needs_oauth` 와 빠진 파일 이름이 나옵니다.

안전: 삭제·수정은 기존처럼 제목 확인 가드를 통과해야 하고, 공개 발행(유튜브 `public`·블로거 `isDraft=false`)은 1탭 컨펌 뒤에만 합니다.
