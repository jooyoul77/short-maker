# 네이버 클립 업로더 (#286 단일화)

## 진입점
| 구분 | 경로 |
|---|---|
| **정식** | `python -m studio.uploaders.naver_clip_uploader` (`studio\.venv\Scripts\python.exe`) |
| 래퍼(deprecated) | `tools/naver_clip_uploader.py` — 첫 줄에 deprecated 안내만 찍고 정식 모듈 `main()` 으로 넘긴다. 플레이라이트·SEL·리포트 없음 |
| 정본 리포트 | `rendered/naver_clip_upload_report.json` (+ 드라이브 `shorts-queue/rendered/`). `output/naver_clip/` 에는 **스크린샷·DOM 덤프만** 둔다 |

## 모드 (`resolve_mode`)
| 모드 | 명령 | 하는 일 |
|---|---|---|
| login_check | `--login-check` | 로그인만 확인 |
| dry_run | `--dry-run` | 업로드 화면까지, 요소 존재만 센다(폼 요소는 원래 안 보임) |
| dump_form | `--dump-form --video x.mp4` | 파일을 골라 폼 DOM 을 단계별로 덤프(`output/naver_clip/dump_<시각>_<단계>.json/.png`). **등록·임시저장 클릭 안 함**, 끝에 `취소` |
| review | `--spec 스펙.json` (또는 `--video`+`--meta/--title`) | 폼을 채우고 검토 화면에서 멈춤. `status=review_ready`, `published=false` |
| publish | `--spec 스펙.json --publish` | `publish_allowed()` 게이트 통과 시에만 `등록`. 검수(4프레임·Whisper)·하루 1편 필수 |
| qa | `--qa-only --spec …` | 검수만 |

`--spec` 단독은 **게시하지 않는다.** `skip_qa: true` 스펙은 review 에서만 검수를 건너뛴다(publish 에서는 무시).

### `--publish` 게이트
`category1`·`category2`·`cover`·`publish` 가 모두 `SEL` 에 있고 `skipped_fields` 에 `category`·`cover` 가 없을 때만 `등록` 을 누른다. 하나라도 없으면 `status=publish_blocked_selectors`(exit 1)로 끝나고 클릭하지 않는다. **현재는 `category2` 옵션을 열어 보지 못해 게이트가 닫혀 있다.**

### 안전 규칙
- `등록`·`임시저장`·`발행`·`게시`·`다시 보지 않기`·`오늘 하루…` 는 `safe_click` 이 어떤 모드에서도 거부한다(publish 모드의 `등록`만 예외).
- 폼은 `취소`(확인창이면 `나가기/폐기/그만두기/중단/확인/예`)로만 닫는다.
- 비밀번호·인증번호·캡차 입력 없음. 덤프 JS 는 DOM 속성만 읽는다(쿠키·localStorage·input value 안 읽음).
- **주의(실측): 파일을 고르는 순간 서버에 초안(`/web/draft/<id>`)이 생긴다.** `취소`/브라우저 닫기만으로는 콘텐츠 목록에서 안 사라질 수 있다 → 매 실행 전후로 `/web/contents/clips` 줄을 비교해 `cleanup.leftover` 에 남기고, 우리가 만든 초안(파일명 일치·업로드 전 목록에 없음)만 삭제를 시도한다.

## 종료 코드
| 코드 | 뜻 |
|---|---|
| 0 | 성공(`login_ok`·`dry_run_ok`·`dump_form_ok`·`review_ready`·`published`·`qa_pass`) |
| 1 | 실패(`failed_step`·`selector_unknown`·`upload_form_timeout`·`publish_blocked_selectors`·`qc_failed`·`limit_reached`·`invalid_spec`) |
| 2 | needs_login (로그인 화면·프로필 없음, 상태 `clip_upload_blocked` 포함) |
| 3 | needs_verification (2단계 인증·캡차) |
| 4 | blocked (접근 제한) |
| 5 | timeout (`--timeout`, 기본 300초, dump-form 600초) |

## 리포트 키 (한 파일, 없으면 null)
`mode, status, ok, published, finished_at, url, page, selector_map, found_elements, missing_elements, skipped_fields, payload, steps[], qa, public_url, cleanup{contents_before, contents_after, cancelled, dialog_text, deleted[], leftover[]}, screenshots[], dumps[], elapsed_s`. 게시 안 한 실행은 항상 `published:false`.

## 화면 구조(실측, `/web/upload` → 파일 선택 → `/web/draft/<id>`)
- 제목 입력칸 없음. 설명(필수, `0/3,000`)이 전부 → 제목은 설명 첫 줄, 해시태그는 설명 끝. 고정댓글 안 씀.
- 파일을 고르면 곧바로 업로드가 시작되고(실측 6초 안에 폼) 서버 초안이 생긴다. 폼: 설명·커버 선택(필수, 썸네일 6개, 기본 3번째 선택)·카테고리 1·2차(필수)·AI 활용 설정·광고・협찬 설정·정보 태그(장소/쇼핑/쇼핑커넥트…)·재생목록·전체 공개·재생국가·댓글·`취소`/`임시저장`/`등록`(필수값 전에는 `등록` disabled).
- 상단 `+업로드`(aria-label=업로드) → 메뉴(role=menu: `동영상 업로드`/`새 재생목록`) → `/web/upload` (파일 선택기는 안 뜬다).
- 대시보드 공지 팝업은 `닫기`(aria-label)만 누른다.
- 1차 카테고리 옵션(41개, 2026-12-14): 플레이스·여행·푸드·일상기록·엔터·음악·뷰티·패션·프로스포츠·아웃도어, 운동·미술·경제·과학·**리빙, 홈**·동물·라이프스타일·테크·문학·인문, 교양·이슈·건강, 의학·게임·유머·교육·어학, 외국어·자동차·**쇼핑**·법·전쟁·범죄·재난·종교·정치·커리어·커뮤니케이션·생산성·지도, 네비게이션·라이프 이벤트·시상식, 행사·장르. (예전 스펙 예시의 `라이프` 1차는 없다 → `리빙, 홈`.) 2차 옵션은 아직 못 열어 봤다.
- 콘텐츠 목록: `/web/contents/clips`(대시보드 사이드바 `콘텐츠` → `/web/contents`).

## 화면에 적힌 영상 제한 원문
> 파일 포맷: mp4, avi, mov, mpg, mpeg, asf, wmv, webm, mkv, flv, m4v, 3gp, vob, ts, m2ts, swf
> 비디오 코덱: av1, avs, flv1, h261, h263, h264, hevc, mpeg1video, mpeg2video, mpeg4, rv10, rv20, rv30, rv40, theora, vc1, vp6, vp7, vp8, vp9, wmv1, wmv2, wmv3
> 오디오 코덱: aac, ac3, dts, eac3, flac, mp1, mp2, mp3, opus, pcm_alaw, pcm_mulaw, ra_144, ra_288, truehd, vorbis, wmav1, wmav2

길이·용량 제한 문구는 없었다 → `MAX_BYTES`·`MAX_SECONDS` 는 `None`.

## `SEL` 실측표 (2026-12-14 01:27~01:29, 덤프는 `output/naver_clip/`)
| 키 | 1순위 셀렉터 | 근거 덤프 | 상태 |
|---|---|---|---|
| popup_close | `button[aria-label='닫기'][class*=AnnouncementPopup_closeButton]` | `dump_20261214_012721_dashboard` | verified |
| entry | `button[aria-label='업로드'][class*=UploadButton_trigger]` | `dump_20261214_012900_dashboard` | verified(클릭 동작 확인) |
| entry_menu | `[role=menuitem][class*=UploadButton_menuItem]:has-text('동영상 업로드')` | `dump_20261214_012901_entry_menu` | verified(클릭 → `/web/upload`) |
| file_input | `input[type=file]` | `dump_20261214_012901_upload_page` | verified(`set_input_files` 성공) |
| description | `textarea[name=description]` | `dump_20261214_012907_form_top` | 요소 verified, **입력 동작은 미실행** |
| category1 | `button[class*=ClipDetailForm_dropdownPrimary]` | `…012907_form_top`, `…012908_category_panel` | verified(클릭 → 옵션 목록) |
| category_option | `button[class*=ClipDetailForm_dropdownOption]` | `dump_20261214_012908_category_panel` | verified(41개) |
| cover / cover_item | `button[class*=ClipDetailForm_coverSelected]` / `button[class*=ClipDetailForm_coverItem]` | `dump_20261214_012911_category_after_1` | 요소 verified(6개), **클릭 변화 미실행** |
| ai_use | `button[role=switch][aria-label='AI 활용 설정']` | `…012907_form_top` | 요소 verified(aria-checked=false), 토글 변화 미실행 |
| product_tag | `button[class*=ClipDetailForm_tagBtn]:has-text('쇼핑커넥트')` | `…012907_form_top` | 요소 verified, 패널 미실행 |
| cancel / draft / publish | `…cancelBtn` / `…saveDraftBtn` / `…submitBtn` | `…012907_form_top` | verified(존재·텍스트·disabled 상태, **클릭 안 함**) |
| category2 *(CANDIDATES)* | `button[class*=ClipDetailForm_dropdownSecondary]` | `…012907_form_top`(disabled) | unverified — 1차 선택 전 disabled, 옵션 못 열어 봄 |
| product_pick *(CANDIDATES)* | `button:has-text('선택')` | 없음 | missing — 쇼핑커넥트 패널을 못 열어 봄 |

실행 중 중단 사유: 3번째(마지막) 브라우저 실행에서 스펙 예시 값 `라이프` 를 1차 카테고리로 고르려다 옵션이 없어 실패 → 2차 클릭 대기 30초 타임아웃으로 예외 → (당시 코드는) 취소 정리 없이 종료. 이후 정리를 `finally` 성격으로 고쳤으나 **브라우저 3회 상한 때문에 재실행하지 못했다.**

## `skipped_fields` 와 사유
`title`(UI 없음) · `hashtag`(설명에 포함) · `category`(2차 옵션 미조사) · `product`(쇼핑커넥트 패널 미조사). `cover` 는 요소가 확인돼 목록에서 빠졌지만 클릭 동작은 미검증.

## 로그인 만료 시
주열님이 집 PC 크롬(프로필 `C:\point-bot\chrome_profile`)에서 네이버에 한 번 로그인 → `--login-check`. 도구는 비밀번호·인증번호·캡차를 입력하지 않고 exit 2/3 으로 끝난다.

## 리빙픽 연동(자동 발행은 꺼 둠)
- `focus_short ... --clip`: 렌더 뒤 `rendered/<name>_clip_spec.json` 만 만든다(브라우저 안 연다). `--clip-publish` 는 `clip_publish_locked` 로 거부.
- 워커: 주문서 `auto_upload_clip:true` → 스펙 생성 + `--spec`(review) 1회 호출, 결과 `rendered/<name>_auto_clip.json`. 주문서에 `clip_publish` 키가 있으면 실행 없이 `locked`. 기본은 skip.

## 아직 안 한 것
- **실제 게시(`등록`)는 한 번도 하지 않았다.** 첫 실게시 1건은 주열님이 정한다.
- 폼 입력(설명·카테고리 선택·커버 클릭·AI 토글) 리허설(`review_ready`) 은 브라우저 상한으로 못 돌렸다. 2차 카테고리 옵션·쇼핑커넥트 패널 덤프도 남아 있다.
