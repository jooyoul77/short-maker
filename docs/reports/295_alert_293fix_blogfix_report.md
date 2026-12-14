# #295 결과 (2026-12-14)

① 커밋: 026710b(alerts) · f11249a(blog) · stats 대본 수정 커밋(이 보고와 함께)
② 새 파일: studio/alerts.py, queue/alerts/README.md, blog_auto/prompts/repair.md, tests 5개(alert_295·worker_gate_alert_295·blog_auto_repair_295·blog_auto_keywords_295 + 확장 4개)
③ 테스트: alert 6 · queue_store 14 · worker_auto_upload 6 · gate_alert 1 · upload_report_285 8 · repair 4 · keywords 3 · blog_auto_run 신규 1 통과(전체 파일 일괄 실행은 기존 test_llm_unavailable 이 실제 서킷 safe 지터 대기로 느려 개별 실행)
④ latest.json 예시: test_alert_295 가 tmp_path 에 만든 것(실제 queue/alerts/latest.json 은 코드 실행 때만 생성)
⑤ restart.flag: output/worker/restart.flag 에 `295 alert` 기록함
⑥ #293: 불합격 5컷 문장 수정(11: 세 번 제거, 24: 문장 분리, 39: 7월 말, 72: 빚으로 제거, 164: 기준일 문장). fact_check PASS(158개), 7개 테스트 통과. **재렌더(`--episode 07`)는 백그라운드 진행 중, 게이트·업로드 미실행.**
   주의: 일본 편은 `--episode 07`(06 은 FOMC). 06 으로 한 번 잘못 돌려 work/stats_05_fomc 임시 파일만 덮였고 rendered/ 는 무사.
⑦ 트레일러: 미실행
⑧ 10:30 원고 370자: 2라운드 revise 가 길이를 못 늘림 → repair 1회 추가. 실검증은 Gemini 503(llm_unavailable)로 불가, 단위 테스트만 통과.
⑨ keyword 원인: 키는 3개 모두 있음. 시드 "생활용품 추천"의 공백 때문에 검색광고 API 가 HTTP 400(hintKeywords) → 0행. 공백 제거로 13행 수신. 경고는 api_off / api_error:<코드> / pool_empty:<행수> 3분류, 행수<20이면 하한 50.
⑩ 못 한 것: #293 게이트·롱폼 업로드·트레일러·상호 고정댓글·blog 드라이런 성공 확인(Gemini 503)·알림 실제 가동 확인.
다음: 렌더 완료 후 `youtube_uploader.py --video rendered\stats_longform_06_jp_rates.mp4 ...`(§2-4)부터. 렌더 결과를 rendered\ 로 복사 필요.
