[ALERT:review_failed] blogger_0800 재발행 실패 — 로컬 리뷰(qwen3:14b)가 AI 말투·F-002 제목·표·태그 지적, chars=1540 (글자수는 정상)

## ② 패치
- 바꾼 파일: blog_feedback_rules.json/.md(F-041 1,300~2,000), blog_auto_schedule.json, slot_econ.md, repair.md, checks.py, draft.py, publish_naver.py, run.py
- pytest: 398 파일 16 passed, 회귀 70 passed
- 커밋: 1ac6e61 (main push 완료)
- 구현 중 설계서 외 1건: `_repair_once` 의 {min}/{max} 를 콤마 형식(1,300)으로 치환(테스트 요구).

## ③ 재발행 (1회만)
- 명령: `python -m blog_auto.run --slot blogger_0800 --publish --force` (Git Bash, PowerShell 은 도구가 막음)
- 시작 12:29:56 / 종료 12:32:34 (158.0s), pid 14296
- 로그: output/blog_auto/logs/20261217_retry3_blogger_0800.out.log / .err.log (err 비어 있음)
- status.json: state=review_failed, url="", chars=1540, error_code=review_failed, gen_provider=groq, review_model=qwen3:14b
- error: AI 말투·금지어 '할 수 있습니다'; F-002 제목 키워드 맨 앞; F-005 비교표 1개 필수; F-006 태그 정확히 5개

## ④ 외부 확인
- 발행 없음(url 공란)이라 블로거 피드 확인 생략. published.md 에 신규 줄 없음.

## ⑤ 원인 판단
- 길이 규칙은 해결됨(842→1540자, CHK-LEN 통과). 남은 차단은 규칙·프롬프트 쪽: groq 초안이 표·태그 5개·제목 순서를 못 지킴. API 장애는 아님(생성·리뷰 모두 응답).
- 재실행하지 않음(지시 §0-7). 다음 시도는 사람이 판단.
