# 한국어 AI 티 제거 (im-not-ai)

1. **설치**: 플러그인 `humanize-korean@im-not-ai` v2.5.4 (user scope, `claude plugin install`). 캐시 `~/.claude/plugins/marketplaces/im-not-ai`, upstream 커밋 `06e8c3d63007343b04bc2640420b551dce3d27c0`. MIT.
2. **쓰는 법**: 새 세션에서 `/humanize-korean` 또는 "이 글 AI 티 없애줘".
3. **우리 흐름**: 블로그 원고·쇼츠 대본 초안 → 윤문 → `python -m ai_gateway.humanize_preserve --before 초안 --after 결과` 또는 `anti_ai_check --file 결과 --reference 초안` 으로 숫자·인용·서법 보존 확인 → 발행.
4. **갱신**: `claude plugin marketplace update im-not-ai` 후 `claude plugin update humanize-korean@im-not-ai`.
5. **되돌리기**: `claude plugin uninstall humanize-korean@im-not-ai` (필요하면 `claude plugin marketplace remove im-not-ai`).
6. 규칙 이식본은 `ai_gateway/humanize_preserve.py`(런타임에 upstream import 없음). 상세 `docs/SCRIPT_HUMANIZER_RULES.md`.

범위 밖(백로그): 발행 파이프라인에 자동 차단 게이트로 넣기 — 오탐 1건이 발행을 막기 때문에 지금은 수동 확인만.
