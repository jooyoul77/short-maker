[OK] naver_1030 published https://blog.naver.com/ohjooyoul/224520057724

# #397 naver_1030 재발행 보고

① 결과: status=published, url=https://blog.naver.com/ohjooyoul/224520057724, error=null
② 사전 확인: 원고 manuscript.md 있음(MANUSCRIPT_OK), RSS 에 식당마스크 없음 → 진행. 기존 리포트는 rendered/naver_blog_poster_report__20261217_115241.json 으로 보존.
③ 실행: `studio\.venv\Scripts\python.exe naver_blog_poster.py --post output\blog_auto\drafts\20261217_naver_1030\manuscript.md --publish --attempts 1` (1회, 종료 12:00:46). 로그 output\blog_auto\logs\20261217_retry2_naver_poster.{out,err}.log
④ 외부 확인: PostTitleListAsync 응답에 새 logNo/식당마스크 확인됨(1건).
⑤ 기록 보정: ledger(published 줄)·status.json·published.md 에 URL 기입. 보정 명령이 같은 날 naver_1030 의 failed 줄(EM효소)에도 URL 을 넣어서 그 줄은 빈 값으로 되돌림.
