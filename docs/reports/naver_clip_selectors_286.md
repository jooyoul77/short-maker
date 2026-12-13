# #286 네이버 클립 셀렉터 실측 요약 (2026-12-14)

- 정식 진입점 `studio/uploaders/naver_clip_uploader.py` 로 단일화. `tools/naver_clip_uploader.py` 는 deprecated 래퍼. 정본 리포트 `rendered/naver_clip_upload_report.json`.
- 브라우저 3회(로그인+콘텐츠 목록 2회 / dump-form 1회) 실행. 로그인 유지(`needs_login` 없음). `등록`·`임시저장` 클릭 0회, `--publish` 실행 0회.
- 실측 덤프(모두 `output/naver_clip/`, 커밋 제외): `dump_20261214_012721_dashboard`(팝업·사이드바), `…012900_dashboard`·`…012901_entry_menu`·`…012901_upload_page`(업로드 진입), `…012907_form_top`(폼 전체·footer), `…012908_category_panel`(1차 옵션 41개), `…012911_category_after_1`(커버 6개).
- 핵심 속성: 업로드 버튼 class `UploadButton_trigger__NK5Ik`; 메뉴항목 role=menuitem `UploadButton_menuItem__xUuSK`; 설명 `textarea[name=description]`(aria-required); 1차 `ClipDetailForm_dropdownPrimary__6ZbSU`/옵션 `ClipDetailForm_dropdownOption__KunGJ`; 2차 `…dropdownSecondary__2ebKr`(초기 disabled); 커버 `ClipDetailForm_coverItem__jEB5r`(선택 `…coverSelected__oTHTm`, 6개·기본 3번째); AI 스위치 aria-label `AI 활용 설정`(aria-checked=false); 쇼핑커넥트 `ClipDetailForm_tagBtn__6yUvA`; footer `…cancelBtn__2rl_s`/`…saveDraftBtn__vY1gN`/`…submitBtn__8PUrw`(필수값 전 disabled).
- 발견: (1) 파일 선택 즉시 서버 초안 생성(`/web/draft/2588715`). (2) 1차 카테고리에 `라이프`가 없음(`리빙, 홈`·`쇼핑`·`라이프스타일`) → 예시 스펙 수정. (3) 콘텐츠 목록 `/web/contents/clips`, 기존 초안 `bag_sealer_v1_before_after_final.mp4` 1건이 원래 있었음(건드리지 않음).
- 미확인: 2차 카테고리 옵션, 쇼핑커넥트 패널(`product_pick`), 설명 입력·커버 클릭·AI 토글 동작, 취소 확인창 문구. → `publish_allowed()` 게이트 닫힘(`publish_blocked_selectors`).
- 계정에 남음: 초안 `vtuber_overlay_test_v2_9x16.mp4`(`/web/draft/2588715`) — 마지막 실행이 예외로 중단돼 정리하지 못했고, 브라우저 상한으로 남아 있는지 재확인도 못 함. 주열님 확인·삭제 필요.
