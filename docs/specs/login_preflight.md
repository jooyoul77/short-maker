# login_preflight 설계 (2026-12-28, 클로 설계 · 구현은 free_chain)
목적: 새벽 업로드 전에 5곳 로그인 세션을 읽기 전용으로 점검 → 풀렸으면 PC 다이브(`Test/gui_agent_v1/skill_runner.py run login_<key>`)로 복구 시도 →
그래도 안 되면(캡차·OTP·2FA·비밀번호 필요) `needs_login` 딱 1줄 텔레그램. 전부 OK 면 무음.
대상 key: naver_blog, naver_clip(clipcreators.naver.com), blogger, youtube(studio.youtube.com), coupang_partners(partners.coupang.com)
공개 API(tools/login_preflight.py): SERVICES, classify(key,url,body)->"ok"|"needs_login",
check_all(fetch)->{key:status}, recover(key,runner,dry_run)->dict, build_alert(results)->str|None,
run(dry_run,do_recover,fetch,runner,notify,out_path)->(report,rc), main(argv).
상태: ok / needs_login / error(점검 실패=needs_login 으로 취급). rc: 모두 ok=0, 아니면 2.
안전: --dry-run 은 복구·알림 호출 0, 비밀번호·캡차 입력 금지, 결제·발행 없음.
