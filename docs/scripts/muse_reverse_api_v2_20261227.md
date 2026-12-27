# 뮤즈 reverse-api-engineer v2 (원문)

- 수신: 2026-12-27 · 방식: S10+ ADB 스크롤 덤프 회수(복사 실패→화면 텍스트 이어붙임)
- README 확인: kalil0321/reverse-api-engineer 실제 README 확인함(설치 `uv tool install reverse-api-engineer`, 실행 `reverse-api-engineer`, 예제 `fetch all apple jobs from their careers page`)
- 주의: 쇼츠 대본이 뮤즈 원문상 짧음(약 4문장, 60초 분량 미달). 컷 큐는 2개 — 보강 필요

---

산출물 1: 유튜브 쇼츠 60초 대본

브라우저로 사이트를 돌아다니면, 코드가 자동으로 만들어집니다.

reverse-api-engineer를 실행하고, 애플 채용 페이지에서 일자리 가져오라고 입력하면 되는데요. 브라우저로 사이트를 탐색하면 트래픽을 캡처해서 파이썬 API 클라이언트를 만들어줍니다.

화면 큐: 터미널에 명령어 입력, 브라우저 탐색, 결과 폴더 생성 장면

결과는 scripts/apple_jobs_api 폴더에 api_client.py, README.md, example_usage.py로 나옵니다. 모드는 manual, agent, engineer 세 가지예요.

설치 명령어와 예제는 프로필 블로그에 정리해 뒀습니다.

산출물 2: 구글 블로거 원고

제목: reverse-api-engineer, 브라우저 탐색을 파이썬 코드로 바꾸는 도구

설치는 이렇게 합니다.

uv tool install reverse-api-engineer

또는 pip install reverse-api-engineer 입니다.

실행은 reverse-api-engineer를 입력한 뒤, fetch all apple jobs from their careers page 라고 입력하면 됩니다. 브라우저로 사이트를 탐색하면 트래픽(HAR)을 캡처하고, 모델이 파이썬 등 API 클라이언트를 생성합니다.

결과는 ./scripts/apple_jobs_api/ 에 api_client.py, README.md, example_usage.py 로 저장됩니다.

핵심 표

| 항목 | 내용 |
|---|---|
| 설치 | uv tool install reverse-api-engineer |
| 실행 | reverse-api-engineer |
| 예제 입력 | fetch all apple jobs from their careers page |
| 결과 폴더 | ./scripts/apple_jobs_api/ |
| 모드 | manual, agent, engineer |

실사용 팁

처음에는 예제 명령어 그대로 따라 해보세요. 결과 폴더의 example_usage.py부터 열어보면 구조가 빨리 보입니다. 이용약관이 제한하는 사이트에는 쓰지 마세요.

실행 장면은 유튜브 쇼츠에서 보실 수 있습니다.
