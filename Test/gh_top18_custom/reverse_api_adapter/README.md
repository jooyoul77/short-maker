# reverse_api_adapter

HAR → 재사용 수집기 스켈레톤. 사용 순서:
1. **먼저 공식 API/RSS 가 있는지 확인**(있으면 HAR 불필요). 대상 사이트의 약관·robots.txt 확인.
2. 브라우저 DevTools 에서 공개 페이지를 한 번 열고 HAR 저장(로그인 상태로 저장하지 않는다).
3. `generate(har, allow_hosts={"..."}, tos_ok=True)` → 수집기 코드. 허용 호스트의 GET·JSON/XML 200 만 통과.
4. 생성물은 쿠키·인증 헤더를 포함하지 않는다. 로그인이 필요한 응답이면 대상에서 제외한다(우회 금지).

대상 예시(미확인, 도입 전 개별 확인 필요): 한국은행 ECOS·통계청 KOSIS 공식 오픈 API(키 필요 → 키는 `.env` 에서만, 코드·HAR 에 넣지 않음), 공개 RSS.
