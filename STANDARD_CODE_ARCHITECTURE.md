# 3계 분리 체계 설계서

## 테스트계
- `wip/` 브랜치 + code-lane worktree에서 모델 구현·`pytest` 실행(운영 무영향).

## QA계
- 2분 컷 스모크 테스트 + dry-run 게이트 + 클로드 `diff` 감수 통과.

## 프로덕션계
- QA 통과분만 `main` 머지 → `studio.daemon` 자동 재기동, 실행 이상 시 `prod-last-good` 직전 안정 커밋으로 즉시 자동 롤백.