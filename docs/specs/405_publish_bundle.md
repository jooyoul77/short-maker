# #405 리빙픽 쇼츠 통합 발행(publish_bundle) — 설계

목적: `short_NN` 한 편이 완성된 뒤 **유튜브 공개(+고정댓글·재생목록·AI 사용 라벨)** 와 **리틀리 카드([NN]·subId·썸네일)** 를 집 PC에서 한 번의 명령으로 끝낸다. 지금까지 이 세 가지는 매번 사람이 원격 브라우저로 손으로 처리했다(short_20 = `jECRXDOuzyo`, 2026-12-17).

원칙:
- **토큰 0**: 클로드·LLM 호출 없음. 집 PC 크롬 프로필(`chrome_youtube_profile`·`chrome_littly_profile`)의 로그인 세션과 기존 스크립트만 쓴다.
- **기본은 계획**: `--approve` 가 없으면 네트워크·브라우저를 한 번도 건드리지 않고 "무엇을 할지/무엇이 막는지"만 낸다(종료 0/3).
- **기존 자산 재사용**: 업로드·고정댓글은 `youtube_uploader.py`, 리틀리 블록은 `scripts/littly_sync.py`. 새 CLI는 설계·가드·순서만 담당한다.

## 1. 구성

| 파일 | 역할 |
|---|---|
| `scripts/publish_bundle.py` (신규) | 계획·가드·단계 오케스트레이션·원장. `--approve` 로만 실행 |
| `youtube_uploader.py` (확장) | `--playlist`·`--ai-label`·`--paid-promo`(업로드 창), `--fix-extras [--read-only]`(올라간 영상 값 확인·보정) |
| `scripts/littly_sync.py` (확장) | `--image-file`(cdn.litt.ly 업로드), subId 자동(`lpNN`), `--no-subid` |
| `studio/direct_lane.py` (확장) | 직행 레인 허용 목록에 `scripts/publish_bundle.py` 추가(클로드 0원 실행) |
| `90_publish_bundle_plan.bat` / `91_publish_bundle_approve.bat` | 집 PC 더블클릭용(계획 / YES 확인 후 발행) |

## 2. 단계

1. **encode** — 원본이 20MiB 이상이면 `h264 CRF 23~25 · preset slow · aq-mode 3 · 오디오 96k · faststart` 로 `upload/<episode>_upload.mp4` 생성(원본 보존). 20MiB 미만이면 그대로.
   - 근거: short_20 원본 28.4MB → 16.65MB(PSNR 46.65dB). 브라우저 업로드 한도 20MiB.
2. **youtube** — `youtube_uploader.py --channel "오늘의 리빙픽" --visibility public --playlist "오늘의 리빙픽 제품 쇼츠" --ai-label yes --paid-promo no`. 업로드 창에서 아동용 아니요(기존 로직) → 재생목록 → 고급 설정 → 유료 프로모션 아니요 → AI 사용 예 → 태그 → 공개 → 게시 → 고정댓글 등록·고정(기존 로직).
   - 세 항목(재생목록·AI·유료)은 **실패해도 업로드는 계속**하고 `extras`·`extras_missing` 으로 리포트에 남긴다.
3. **littly** — `littly_sync.py --number N --title "[NN] 🚪 이름 (가격원)" --url <쿠팡링크?subId=lpNN> --price P --image-file <썸네일>`. 블록은 배너 바로 아래·번호 내림차순 위치에 들어간다(기존 로직).
4. **studio_check** — 올라간 영상의 세부정보 화면을 열어 재생목록·AI 라벨·유료 프로모션 값을 **읽어** 기대와 비교(`--fix-extras`). 다르면 그 자리에서 고치고 저장한다(`--check-only` 면 읽기만). 증빙 스크린샷은 `output/youtube_uploader/`.

## 3. 안전 가드(오발행·중복 방지)

| 가드 | 규칙 | 결과 |
|---|---|---|
| 발행 승인 | `--approve` 없으면 계획만(브라우저·네트워크 0회) | 종료 0 |
| 중복 업로드 | `rendered/<episode>_upload_report.json` 에 실제 url 이 있으면 막음(`--force` 로 해제) | 종료 3 |
| 중복 발행 기록 | `state/publish_bundle_ledger.json` 에 같은 에피소드/번호가 있으면 막음(`--force`) | 종료 3 |
| 중복 번호 | 리틀리에 같은 `[NN]` 이 있으면 막음(고치려면 `littly_sync.py --edit NN`) | 종료 3 |
| 메타 검증 | `[제목]`·`[설명]` 길이·`<` `>` 문자 등 기존 업로더 규칙 | 종료 3 |
| 읽기 확인 | `--check-only` 는 저장·업로드 없이 값만 읽음(원장에 안 남김) | 종료 0/1 |
| 로그인 풀림 | 업로더·리틀리 모두 `needs_login` 이면 재시도 없이 중단 | 종료 2 |

종료 코드: 0 완료/계획 · 1 실패 · 2 로그인 필요 · 3 계획 오류(중복·메타·파일) · 4 일부 실패(유튜브는 됐고 리틀리·확인 실패 등).

## 4. 사용

```
# 계획(기본)
python scripts/publish_bundle.py --video output/focus_short/xxx/out/xxx_final.mp4 \
  --meta output/focus_short/xxx/out/xxx_meta.txt --number 28 \
  --card-title "까르데코 현관문 가림막 커튼" --emoji 🚪 \
  --url https://link.coupang.com/a/xxxx --price 11520 --image-file input/xxx/coupang_main.jpg

# 실제 발행(사람이 승인)
... --approve

# 이미 올라간 영상 값 확인(읽기만) / 보정
python scripts/publish_bundle.py --only studio --video-url https://youtube.com/shorts/XXXXXXXXXXX --check-only
python scripts/publish_bundle.py --only studio --video-url https://youtube.com/shorts/XXXXXXXXXXX --approve
```

집 PC 더블클릭: `90_publish_bundle_plan.bat <위 인자>` → `91_publish_bundle_approve.bat <위 인자>`(계획을 먼저 보여 주고 `YES` 를 입력해야 발행).
클로드 0원 큐 주문: `DIRECT_SCRIPT: scripts/publish_bundle.py` + `DIRECT_ARGS: [...]`.

## 5. 화면 셀렉터 (검증 상태)

업로드 창(2026-12-17 short_20 수동 발행 로그로 확인): 재생목록 드롭다운 → `오늘의 리빙픽 제품 쇼츠` → `완료`, `고급 설정 표시` → 유료 프로모션 `아니요` → `예, AI가 사용되었습니다`, 공개 라디오 → `게시`.

코드에 넣은 후보(다중 후보 중 먼저 보이는 것):
- 재생목록: `ytcp-playlist-editor #select-button` · `ytcp-playlist-editor ytcp-dropdown-trigger` · `#playlist-editor`
- AI 사용: `tp-yt-paper-radio-button[name='VIDEO_HAS_ALTERED_CONTENT_YES|NO']`
- 유료 프로모션: `tp-yt-paper-radio-button[name='VIDEO_HAS_PAID_PRODUCT_PLACEMENT_YES|NO']`
- 값 읽기: `read_details_state()` — 재생목록 텍스트·`aria-checked`·공개 상태

집 PC 실측(`--check-only`, `jECRXDOuzyo`)으로 후보가 실제 DOM 과 맞는지 확인하고, 어긋나면 이 표만 고친다. 자동 발행 전에 **반드시 한 번은 `--check-only` 로 읽기 확인**을 해 둔다.

## 6. 범위 밖

- 재생목록 순서 정렬(새 영상은 맨 끝에 붙는다 — 지금처럼 필요할 때 youtube.com 재생목록에서 `맨 위로 이동`).
- 네이버 클립 업로드(`studio/uploaders/naver_clip_uploader`).
- 예약 발행(현재는 `--visibility public` 즉시 공개).
