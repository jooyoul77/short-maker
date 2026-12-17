[OK] naver_1030 published https://blog.naver.com/ohjooyoul/224520148369

① 결과: state=published, url=https://blog.naver.com/ohjooyoul/224520148369
② 사전 확인: RSS에 근로장려금 없음(미발행 확인). 해시: cover/scene_1/table_compare/scene_2 일치. manuscript.md 는 autocrlf(CRLF)로 해시가 달라 보였으나 커밋 blob 은 승인 해시(70027eee…)와 동일 → `git show HEAD:` 바이트로 복사해 일치시킴. 옛 폴더는 `20261217_naver_1030__backup_shikdang` 로 백업.
③ 실행: `python -m blog_auto.run --slot naver_1030 --date 2026-12-17 --approve` 1회, 13:13:17~13:13:39, 로그 output/blog_auto/logs/20261217_approve_naver.{out,err}.log
④ 포스터: status=published, images_inserted=4, tags_added=5, source=output/blog_auto/drafts/20261217_naver_1030/manuscript.md, screenshot=output/naver_blog_poster/20261217_131336_published.png. (리포트 chars=1875, 사전 안내 1,489자와 차이 있음 — 참고)
⑤ 외부 확인: RSS 에서 근로장려금 확인(3건 매치), PostTitleListAsync 에서도 확인.
⑥ state 커밋: approve 가 남긴 2e34aa9 `[blog_auto] 2026-12-17 10:30 published`, origin/main 과 동기화됨.
