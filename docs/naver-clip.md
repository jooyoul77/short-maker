# 네이버 클립 업로더 (`tools/naver_clip_uploader.py`)

리빙픽 쇼츠 mp4 + 제목·본문·태그를 네이버 클립(clipcreators.naver.com)에 올리는 도구다.
블로그 자동 발행이 쓰는 집 PC 크롬 프로필(`C:\point-bot\chrome_profile`)의 네이버 로그인 세션을 그대로 쓴다.
**기본은 게시 안 함.** `--publish` 가 없으면 검토 화면에서 멈춘다. (현재 카테고리 셀렉터 미확인이라 `--publish` 도 막혀 있다.)

## 사용 예
```
python tools/naver_clip_uploader.py --login-check
python tools/naver_clip_uploader.py --video rendered/x_final.mp4 --meta docs/orders/wrap_cutter_v1_real_meta.txt --dry-run
python tools/naver_clip_uploader.py --video <mp4> --title "<제목>" --description-file <txt> --tags "#주방꿀템,#리빙픽"   # 검토 화면에서 멈춤
```
`--dump` 를 더하면 현재 화면 구조를 `output/naver_clip/dump_*.json|png` 로 저장한다.

## 종료 코드
| 코드 | 뜻 |
|---|---|
| 0 | 성공(`login_ok`·`dry_run_ok`·`review_ready`) |
| 1 | 실패(`failed_step`·`selector_unknown` 가 리포트에 남음) |
| 2 | needs_login (로그인 화면·프로필 없음) |
| 3 | needs_verification (2단계 인증·캡차) |
| 4 | blocked (접근 제한) |
| 5 | timeout (`--timeout`, 기본 300초) |

리포트: `output/naver_clip/naver_clip_uploader_report.json` (+드라이브 `shorts-queue/rendered/` 사본).

## 화면 구조(실측 2026-12-13, `/web/upload`)
- **제목 입력칸이 없다.** 설명(필수, `0/3,000`)이 전부 → 제목은 설명 첫 줄로 합치고 해시태그는 설명 끝에 둔다(`clip_text`). 고정댓글은 안 쓴다.
- 파일을 고르면 곧바로 업로드가 시작되고(25초 안에 폼 열림) 폼이 나타난다: 설명·커버 선택(필수, 썸네일 6개)·카테고리 1차/2차(필수)·AI 활용 설정·광고/협찬 설정·정보 태그(쇼핑커넥트 등)·콘텐츠 링크·재생목록·공개 설정·재생국가·댓글 허용·`취소`/`임시저장`/`등록`.
- 상단 `+업로드` → 메뉴(`동영상 업로드`/`새 재생목록`) → `/web/upload` (파일 선택기는 안 뜬다).
- 대시보드 진입 때 공지 팝업이 뜨면 페이지가 inert 라 클릭이 막힌다 → `닫기`(aria-label)만 누른다(`다시 보지 않기`는 누르지 않는다).

## 화면에 적힌 영상 제한 원문
> 파일 포맷: mp4, avi, mov, mpg, mpeg, asf, wmv, webm, mkv, flv, m4v, 3gp, vob, ts, m2ts, swf
> 비디오 코덱: av1, avs, flv1, h261, h263, h264, hevc, mpeg1video, mpeg2video, mpeg4, rv10, rv20, rv30, rv40, theora, vc1, vp6, vp7, vp8, vp9, wmv1, wmv2, wmv3
> 오디오 코덱: aac, ac3, dts, eac3, flac, mp1, mp2, mp3, opus, pcm_alaw, pcm_mulaw, ra_144, ra_288, truehd, vorbis, wmav1, wmav2
> 위 목록은 서비스 지원 기준이며, 사용 중인 브라우저의 종류 및 버전에 따라 일부 업로드가 제한될 수 있습니다.

길이·용량 제한 문구는 화면에 없었다 → `MAX_BYTES`·`MAX_SECONDS` 는 `None`(검사 안 함).

## `SEL` (실측한 셀렉터, 2026-12-13)
| 키 | 셀렉터 | 용도 |
|---|---|---|
| popup_close | `button[class*=AnnouncementPopup_closeButton]` | 공지 팝업 닫기 |
| entry | `button[class*=UploadButton_trigger]` | `+업로드` |
| entry_menu | `[class*=UploadButton_menuItem]:has-text('동영상 업로드')` | 메뉴 항목 |
| file_input | `input[type=file]` | 숨김 input |
| description | `textarea[name=description]` | 설명 |
| ai_use | `button[role=switch][aria-label='AI 활용 설정']` | AI 토글 |
| draft / publish | `button[class*=ClipDetailForm_saveDraftBtn]` / `button[class*=ClipDetailForm_submitBtn]` | 임시저장 / 등록 |

`ai_use`·`draft`·`publish`·`description` 은 화면 덤프에서 본 값이지만 **자동 입력·클릭으로는 아직 검증하지 않았다**(dry-run 은 파일 선택 전 화면까지).

## 건너뛴 필드 (`skipped_fields`)
`title`(UI 없음) · `hashtag`(설명에 포함) · `category`(필수, 드롭다운 옵션 미조사) · `cover`(썸네일 셀렉터 미확인, 기본 선택 유지) · `product`(쇼핑커넥트 패널 미조사).
dry-run 리포트의 `missing_elements` 중 `description`·`ai_use`·`draft`·`publish` 는 파일 선택 뒤에만 나타나는 요소라 정상이다.

## 로그인 만료 시
주열님이 집 PC 크롬(프로필 `C:\point-bot\chrome_profile`)에서 네이버에 한 번 로그인 → `--login-check`. 도구는 비밀번호·인증번호·캡차를 절대 입력하지 않고 exit 2/3 으로 끝난다.

## 아직 안 한 것
- **실제 게시(`등록`)는 한 번도 하지 않았다.** 카테고리·커버·쇼핑커넥트 태그 셀렉터를 실측한 뒤 첫 실게시는 주열님이 정한다.
- 파일 선택 후 폼 동작(설명 입력·AI 토글)과 `review_ready` 는 실행해 보지 못했다.
