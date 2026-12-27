# SKILL: Gemini DemoLab 패턴 — `숫자로 읽는 세상` 시안·블로그 이미지

> **출처 확인 결과**: `google-gemini/demolab` (Apache-2.0, README 원문 확인). 실제 스킬 4종은 `deep-research`(원문 검증 리서치) · `gemini-frontend-design`(탈-AI 프론트 디자인) · `nano-banana-parallax`(2.5D 시차, 투명 PNG + Playwright 대비 QA) · `research-visuals`(근거 기반 차트·다이어그램, 표는 네이티브 유지). 사용자 요청의 "그래프 이미지 재열람 검수"는 별도 스킬이 아니라 `research-visuals` 의 검증 정신에 해당한다고 **해석**했다. 스킬 본문(SKILL.md)은 열람하지 않았고 README 만 봤다. 아래는 자체 규칙이다.

## ① 원문 수치·출처 교차검증 (코드: `demolab_lint/demolab_lint.py::verify_claims`)
- 대본·차트의 모든 숫자는 `{id, value, unit, source_id}` 로 적고, 출처는 `{value, unit, url, date}`.
- 1차 출처(통계청·한국은행·공식 보도자료) 우선. 2차 기사만 있으면 "미확인" 표기하고 쓰지 않는다.
- 단위 불일치(% vs %p, 억 vs 조)·수치 불일치·출처 날짜 누락은 모두 FAIL.
- 숫자 읽기 표기는 `studio/pipeline/number_ko.py` 규칙 그대로.

## ② 산출물 재열람 체크리스트 (차트/표 PNG 를 만든 뒤 반드시 다시 열어 확인)
1. 이미지에 찍힌 숫자 = `claims` 의 value (눈으로 1:1 대조, 단위 포함)
2. 축 라벨·범례·제목 오타, 조사(을/를) 어색함
3. 줄바꿈이 숫자·단위를 쪼개지 않는가 (`3.5` / `%` 분리 금지)
4. 한 차트 = 1포인트 (STANDARDS.md)
5. 출처·기준일 문구가 하단에 보이는가
6. 9:16 안전영역(상하 UI 여백) 안인가
- 하나라도 실패하면 재생성. 통과 후 `D:\shorts_preview\` 복사 규칙은 기존 그대로.

## ③ 탈-AI 디자인 (CNN/딥네이비 시안) — 코드: `lint_html`
- **폰트 크기 3단계 이하** (예: 헤드라인 / 본문 / 출처)
- 금지: 그라디언트 텍스트, 보라 그라디언트, 이모지 불릿, 글래스모피즘(blur), 네온 글로우
- 딥네이비 배경 + 흰 텍스트 + 강조색 1개. 카드 남발·균일 3열 그리드 금지, 한 화면 한 메시지.
- 기준은 `BRAND_DESIGN_SYSTEM.md` 가 우선. 이 가이드와 충돌하면 브랜드 문서를 따른다.

## ④ 시차(Parallax) — 시안 단계는 HTML/CSS 만
- 레이어 3~4장(배경/중경/숫자/전경)을 CSS `transform: translate3d` 로 속도 차 이동. Remotion·Blender 호출 금지(시안 규칙).
- `nano-banana-parallax` 의 투명 PNG 레이어 생성은 Gemini 유료/외부 호출이 필요하므로 **이번엔 적용하지 않음**(미적용). 대신 SVG 레이어로 대체.
- 움직임 뒤 텍스트 대비(WCAG 4.5:1) 확인은 다음 단계에서 Playwright 로 추가.
