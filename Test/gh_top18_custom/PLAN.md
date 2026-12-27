# GH TOP18 중 1·2·3번 맞춤 이식 계획 (격리: `Test/gh_top18_custom/`)

기존 Prod 코드·진행 중 경제 쇼츠 작업은 수정하지 않았다. 아래 파일만 추가.

## 저장소 확인 결과 (정직 표기)
| # | 요청 명칭 | 실제 확인 | 라이선스 | 비고 |
|---|---|---|---|---|
| 1 | Reverse API Engineer | `kalil0321/reverse-api-engineer` (PyPI 존재) | MIT (PyPI·제3자 요약, LICENSE 원문 미열람) | HAR/브라우저 트래픽 → API 클라이언트 생성 |
| 2 | "NVIDIA Code2Video" | **`showlab/Code2Video` (NUS Show Lab)** — NVIDIA 아님, Blender 아님(Manim) | MIT (제3자 요약, 원문 미열람) | 요청서의 NVIDIA/Blender 전제는 오류. 루프 구조만 차용 |
| 3 | Gemini DemoLab 4스킬 | `google-gemini/demolab` README 직접 열람 | Apache-2.0 | 실제 4종: deep-research / gemini-frontend-design / nano-banana-parallax / research-visuals. SKILL.md 본문은 미열람 |

원 저장소 코드는 가져오지 않았고 모두 자체 최소 구현이다. 영상(MHJD9Sz4ouc)은 열람하지 못했다.

## 1) Reverse API adapter — `reverse_api_adapter/`
- 적용 위치: 경제지표·공개 피드 수집(현재 LLM 웹조회 → 고정 Python 수집기).
- 기대 절감: 반복 조회마다 쓰던 LLM 토큰 0 (수집 자체). 실측치는 없음 — 추정이며 미측정.
- 보안/약관: 허용 호스트·GET·JSON/XML·200 만, 쿠키·인증 제거, `tos_ok=True` 명시 필수, 로그인/봇차단 우회 없음. API 키는 `.env` 전용.
- 다음 단계: 실제 대상 1곳(공식 오픈 API 우선) 선정 → 약관 확인 → HAR → 수집기 → 스키마 테스트.

## 2) Code2Video 로컬판 — `SKILL_CODE2VIDEO_LOCAL.md`, `qa_check/`
- 적용 위치: `Test/cinematic_city_pilot/`, `scripts/blender_critic_loop.py` 와 합류.
- 기대 절감: 구도/가림/픽셀 결함 비평을 이미지 입력 LLM 대신 숫자 QA 로 → 루프당 이미지 토큰 0 (추정, 미측정).
- 주의: 마스크(Object Index) 출력 미구현, Blender 실렌더 미실행. GPU 유휴 확인 후 실행.
- 다음 단계: `pilot_still.py` 에 Object Index 패스 추가 → `check_still` 연결 → 실스틸 1장 검증.

## 3) DemoLab 로컬판 — `SKILL_DEMOLAB_SHORTS.md`, `demolab_lint/`
- 적용 위치: `숫자로 읽는 세상` 9:16 HTML 시안, 네이버 블로그 표/차트 PNG.
- 기대 절감: 수치 오류·AI 티 레이아웃 재작업 감소(정량 미측정).
- 주의: 투명 PNG 시차(nano-banana)는 외부 유료 호출이 필요해 미적용. 시안은 HTML 전용 규칙 준수.
- 다음 단계: `lint_html` 을 시안 생성 직후 호출하는 훅 연결(Prod 변경이므로 별도 승인), Playwright 대비 QA.

## 테스트
`studio\.venv\Scripts\python.exe -m pytest Test/gh_top18_custom -q` → 9 passed.
