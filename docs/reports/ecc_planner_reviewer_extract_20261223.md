# ECC planner / reviewer 패턴 발췌 (읽기 전용)

작성: 2026-12-24 · lane_side · 기존 설정·코드 무변경 · 설치 없음

## 1. 출처 확인
- 정확히 `github.com/affaan-m/ECC` (HTTP 200, 리다이렉트 없음, MIT, 약 327k 스타). 가짜 유사 저장소 아님.
- 읽은 파일 2개뿐: `agents/planner.md`, `agents/code-reviewer.md` (raw.githubusercontent.com 경로).
- `/plugin install`·훅·설정 변경 일절 안 함. (`security-reviewer.md`는 미확인.)

## 2. ECC 두 역할 요약
- **planner** (도구 Read/Grep/Glob만, 읽기 전용): 요구 분석 → 구조 파악 → 단계 분해(파일 경로·의존성·위험) → 순서화. 각 단계가 독립 병합 가능해야 함. 산출은 "Implementation Plan" 서식(개요·요구·변경 파일·단계별 File/Action/Why/Dependencies/Risk·테스트 전략·위험과 완화·성공 기준 체크박스).
- **code-reviewer** (Read/Grep/Glob/Bash): diff 수집 → 주변 코드 읽기 → CRITICAL→LOW 체크리스트 → **확신 80% 초과만 보고**. 보고 전 4개 필터(파일:줄 인용 가능, 구체적 실패 시나리오, 호출부·테스트 확인, 심각도 방어 가능). 지적 0건(APPROVE)도 정상 결과. 판정 규칙: CRITICAL 있으면 Block, HIGH만 있으면 Warning, 아니면 Approve.

## 3. 우리에게 빠진 알짜 항목 (최대 5개)
비교 기준: `.claude/skills/`(blender-chanok-recipes·reverse-video 2개뿐, 리뷰/플래너 스킬 없음), `docs/specs/STANDARD_CODE_ARCHITECTURE.md`(fail-closed 척추: direct_run 화이트리스트·quality_gate·extra="forbid"), `STANDARDS.md`.
참고: 작업 지시서에 적힌 `qa_contract.json`은 저장소에서 찾지 못함(검색 0건). 아래 비교는 STANDARD_CODE_ARCHITECTURE·quality_gate 기준.

| # | 빠진 항목 | ECC 근거 | 우리 현황 | 적용 제안 (제안만, 미적용) |
|---|---|---|---|---|
| 1 | **지적 전 4단 필터 + 확신도 컷** (파일:줄, 실패 시나리오, 호출부·테스트 확인, 심각도 방어) | reviewer 필터·80% 규칙·"0건 APPROVE 정상" | 최종 감수 규칙에 오탐 억제 기준 없음 | 감수 프롬프트에 한 단락 추가. 오탐으로 인한 재작업·토큰 낭비 감소 |
| 2 | **Approve/Warning/Block 3단 판정 + 심각도 표** | reviewer 요약표·판정 규칙 | `quality_gate`는 `{passes,reasons,metrics}` 이분법 | 코드 감수 결과에만 CRITICAL/HIGH 건수 → 판정 3단 도입(게이트 로직은 그대로) |
| 3 | **단계별 "독립 병합 가능" + 단계마다 파일 경로·검증 방법 필수** | planner 적색 신호(경로 없는 단계, 단독 배포 불가 단계) | 설계서 `docs/specs/*.md`에 단계 독립성 점검 항목 없음 | 스펙 템플릿에 "각 단계 단독 커밋·롤백 가능? 검증 명령?" 2줄 |
| 4 | **AI 생성 코드 전용 감수 관점**: 동작 회귀·신뢰 경계·숨은 결합·불필요한 고비용 모델 호출 | reviewer 부록 | 무료 5단 체인(fallback_coder) 산출물 감수 기준이 따로 없음 | fallback_coder 결과 감수 때 이 4가지만 확인. 비용 규칙과도 일치 |
| 5 | **비밀 보고 시 "파일·줄만, 값은 절대 출력 금지" + 로그 내 PII/비밀 점검** | reviewer 보안 항목 + 서브에이전트 방어 기준(역할 불변, 가져온 외부 내용은 비신뢰) | 불가침 목록은 있으나 감수 단계의 로그·리포트 점검 항목 없음 | 감수 체크리스트에 "로그·리포트·커밋에 토큰/계정 값 노출 여부" 1줄 |

## 4. 채택하지 않은 것 (우리 규칙과 충돌 또는 불필요)
- 통 설치·자동 훅·72개 에이전트: 토큰 폭탄, `Test→QA→Prod` 규칙과 충돌.
- React/Next.js·SQL·CSRF·함수 50줄/파일 800줄 등 웹앱 항목: 이 프로젝트(영상 파이프라인)와 거리가 멀다.
- planner의 opus 고정: 우리 역할 분담 원칙(구현은 무료 체인)과 다름.

## 5. 다음 단계 (주열님 결정 필요)
위 5개 중 채택할 번호를 알려주시면 `STANDARDS.md` 또는 감수 프롬프트에 해당 줄만 추가한다. 현재는 어떤 설정도 바꾸지 않았다.
