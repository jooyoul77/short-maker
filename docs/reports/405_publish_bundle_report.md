# #405 리빙픽 쇼츠 통합 퍼블리셔 — 결과 보고 (2026-12-17)

> **정정(2026-12-18)**: 아래 ③의 리틀리 카드 문구는 `[NN] 🚪 이름` 이다 — 제목에 가격을 넣지 않고 리틀리 실시간 가격 배지에 맡긴다. 근거 `docs/reports/littly_card_title_no_price_20261218.md`.

## ① 결과

`short_NN` 한 편을 **유튜브 공개(+고정댓글·재생목록·AI 사용 라벨)** + **리틀리 카드([NN]·subId·썸네일)** 까지 집 PC에서 한 명령으로 끝내는 통합 퍼블리셔를 만들어 `main` 에 올렸습니다. **실제 발행은 하지 않았습니다**(승인 전).

- 커밋: `2de20ae` (본체) · `9a15c16` (스튜디오 실측 셀렉터 반영) · `5656025`(이 보고서) · `cea8a86`(리틀리 단독 재시도 가드) · 검증 주문 `1681587`(405b)
- 새 파일: `scripts/publish_bundle.py` · `tests/test_publish_bundle.py` · `docs/specs/405_publish_bundle.md` · `90_publish_bundle_plan.bat` · `91_publish_bundle_approve.bat`
- 확장: `youtube_uploader.py`(`--playlist`·`--ai-label`·`--paid-promo`·`--fix-extras [--read-only]`) · `scripts/littly_sync.py`(`--image-file`·subId 자동) · `studio/direct_lane.py`(직행 허용 목록)

## ② 쓰는 법 (short_21부터)

```
# 1) 계획 — 브라우저·네트워크 0회, 막는 것만 확인
python scripts/publish_bundle.py --video output/focus_short/<kit>/out/<kit>_final.mp4 \
  --meta output/focus_short/<kit>/out/<kit>_meta.txt --number 28 \
  --card-title "까르데코 현관문 가림막 커튼" --emoji 🚪 \
  --url https://link.coupang.com/a/xxxx --price 11520 --image-file input/<kit>/coupang_main.jpg

# 2) 발행 (사람 승인)
... --approve
```

집 PC 더블클릭용: `90_publish_bundle_plan.bat <같은 인자>` → `91_publish_bundle_approve.bat <같은 인자>` (계획을 먼저 보여 주고 `YES` 를 입력해야 발행).
이미 올라간 영상 값 확인·보정: `--only studio --video-url <주소> --check-only`(읽기만) / `--approve`(다르면 고쳐 저장).

단계: ①20MiB 이상이면 CRF 23~25·preset slow·aq-mode 3·오디오 96k로 `upload/<episode>_upload.mp4` 재인코딩(원본 보존) ②`youtube_uploader.py`로 공개 + 재생목록 `오늘의 리빙픽 제품 쇼츠` + `AI 사용 예` + `유료 프로모션 아니요` + 고정댓글 ③`littly_sync.py`로 `[NN] 🚪 이름 (가격원)` 카드 + `subId=lpNN` + 썸네일 ④세부정보 화면 읽기 확인(다르면 보정).

## ③ 검증 (실측)

- **단위 테스트**: `tests/test_publish_bundle.py` 34개 통과. 기존 업로더·리틀리 테스트 포함 44~60개 통과(`pytest tests/test_publish_bundle.py tests/test_uploader_*.py tests/test_upload_report_285.py tests/test_product_meta.py`).
  - 가드: `--approve` 없으면 러너 호출 0회 / 업로드 리포트 중복 / 원장 중복 / 리틀리 번호 중복 / 메타 오류 → 종료 3
  - 단계: 20MiB 경계 재인코딩 · CRF 23~25 클램프 · subId 부여 · 카드 문구 · 로그인 필요 시 리틀리 중단(종료 2) · 리틀리 실패만으로 종료 4 · `--check-only` 는 원장에 안 남김
- **집 PC 읽기 확인 1차**(`claude_task_405_publish_bundle_check`, 13:43): 실패 → `missing: [playlist, paid_promo]`. 원인 = 재생목록 셀렉터 오판 + 유료 프로모션 라디오 이름 오판.
- **스튜디오 DOM 직접 실측**(2026-12-17, `studio.youtube.com/video/jECRXDOuzyo/edit`, 오늘의 리빙픽 채널):
  - 재생목록: `ytcp-video-metadata-playlists` 텍스트 = `오늘의 리빙픽 제품 쇼츠`, 드롭다운 → `ytcp-playlist-dialog` → `[role=listitem]` → `[role=checkbox][aria-checked=true]` → `완료`
  - AI 사용: `tp-yt-paper-radio-button[name='VIDEO_HAS_ALTERED_CONTENT_YES']` = `true`
  - 유료 프로모션: `VIDEO_PAID_PRODUCT_PLACEMENT_NOTIFY`(예) / `VIDEO_PAID_PRODUCT_PLACEMENT_NO`(아니요, 선택됨) — 처음 추정한 `VIDEO_HAS_PAID_PRODUCT_PLACEMENT_*` 는 실제로 없음
  - 고급 설정: `ytcp-button#toggle-button` (aria-label `고급 설정 표시`, 안쪽 문구 `자세히 보기`)
  - 리틀리 이미지 업로드: 앱 번들에서 `uploadMedia("image", …)` → `POST /v0/media {pageId, type:"image"}` → S3 presigned POST → `cdn.litt.ly/images/<id>` 확인(타입 `image` 로 고정)
- **집 PC 읽기 확인 2차**(`claude_task_405b_publish_bundle_check2`, 13:49): **통과** — `status: done`, 재생목록 `오늘의 리빙픽 제품 쇼츠`, AI 라벨 `true`, 유료 프로모션 `false`, 공개 상태 `공개`, 스크린샷 `output/youtube_uploader/jECRXDOuzyo_read_only_134902.png`. 저장·클릭·업로드 0회.

## ④ 아직 확인 안 된 것

1. **업로드 창 안의 재생목록·AI·유료 라디오 클릭**(create 흐름). short_20 수동 발행 로그로 순서는 확인했고 후보 셀렉터를 넣었지만, 실제 클릭은 다음 실발행에서 처음 돌아간다. 실패해도 업로드는 진행되고 `extras_missing` 에 남고, ④ 세부정보 확인 단계가 같은 셀렉터(이번에 실측한 것)로 **다시 세팅·저장**하므로 이중 안전망이 있다.
2. **리틀리 썸네일 업로드**: `/v0/media` 타입 `image` 는 앱 번들 근거이고 실호출은 아직. 실패하면 **카드는 썸네일 없이 등록**되고 리포트 `image_note` 에 남는다(중단하지 않음). `--require-image` 를 주면 실패 시 중단.
3. 재생목록 순서 정렬(새 영상은 맨 끝에 붙음)과 네이버 클립은 범위 밖.

## ⑤ 부수 확인 (중요)

- **직행(DIRECT_SCRIPT) 레인이 집 PC에서 동작하지 않고 있습니다.** 401·402·405·405b 네 주문 모두 `usage: model=sonnet|haiku` 줄이 남아 **클로드가 실행**했습니다(405 $0.17, 405b $0.13, 402 $0.01). 주문 본문을 클로드가 읽고 스크립트를 대신 돌린 형태입니다. `studio/direct_lane.py`·`worker.process_task` 코드는 정상이므로, 집 PC 워커 프로세스가 #386 이전 코드로 떠 있는 것으로 보입니다 — 워커를 재시작(`24_restart_worker.bat`)하면 `DIRECT_SCRIPT` 주문이 클로드 0원으로 돌 것입니다. (제가 원격에서 워커를 재시작하지는 않았습니다.)
- 직행 허용 목록에 `scripts/publish_bundle.py` 를 넣었고 `--check-only` 누락도 채웠습니다(`direct_lane.parse_order` 로 파싱 확인).
