# short-maker

AI 쇼츠 제작용 소재·대본 보관소입니다. 1호 소재는 **코멧 스프레이 밀대걸레**입니다.

## 1호 제품 — 9,300원! 코멧 스프레이 밀대걸레

- 판매가: **9,300원** (70% 할인, 만 원 미만)
- 구성: 본체 + 극세사 패드 5장 + 클리너
- 리뷰 4만 개 이상
- 파트너스 링크: https://link.coupang.com/a/i7SiU9JQZh

> 이 글/영상은 쿠팡파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.

## 폴더 구조

```
input/
  01_mop_video.mp4   물걸레질 장면 영상 소재
  02_mop_photo.png   제품 사진 (본문용)
  03_mop_kit.png     밀대걸레 구성품 컷 (커버용)
script.json          내레이션 대본과 제품 정보
```

## script.json

| 필드 | 내용 |
| --- | --- |
| `product` | 제품명 (`9,300원! 코멧 스프레이 밀대걸레`) |
| `narration` | 쇼츠 내레이션 대본 전문 |

## 사용 방법

```bash
git clone https://github.com/jooyoul77/short-maker.git
cd short-maker
```

- `script.json`의 `narration`을 그대로 TTS로 읽히거나 자막으로 얹으면 됩니다.
- 영상은 `input/01_mop_video.mp4`를 배경으로, 제품 컷은 `input/02_mop_photo.png`·`input/03_mop_kit.png`를 인서트로 사용합니다.
- 고정댓글·설명란에 위 파트너스 링크와 대가성 문구를 함께 넣어 주세요.

## 주의

- 올린 파일에는 개인정보가 없습니다.
- 가격·할인율은 2026-12-01 기준이며 특가 종료 시 달라질 수 있습니다.

## 로컬 I2V (ComfyUI)

상품 사진 1장을 3~5초 클립으로 바꾸는 RTX 4070(12GB) 로컬 세팅은 [COMFYUI_LOCAL_GUIDE.md](COMFYUI_LOCAL_GUIDE.md)를 참고하세요.

## 프리미어 스타일 로컬 스튜디오 (전체 파이프라인)

Flow 없이 대본에서 1080×1920 MP4까지 끝내는 설계서와 Claude Code 실행 프롬프트는 [PREMIERE_OPEN_SOURCE_SPEC.md](PREMIERE_OPEN_SOURCE_SPEC.md)에 있습니다. 위 I2V 가이드가 "한 조각"이라면, 이 문서는 그 조각을 포함한 "전체 시스템"입니다.

## 바이럴 튜닝(Phase 11) — 기존 킷에 적용하기 (GPU 없이 가능)

```
python -m studio.cli preset --kit mop --preset-subtitle viral --preset-export viral_30fps
python -m studio.cli tts --kit mop            # +15%·무음 정리 (CPU·네트워크)
python -m studio.cli align --kit mop          # 자막 타이밍 다시
(GPU 렌더가 끝난 뒤 사용자가 직접) build → render
```

숫자·가격·핵심어는 노란색으로 자동 강조되고(viral 자막 프리셋), 훅은 첫 1.5초 팝업으로 뜹니다. 무음 정리를 끄려면 `tts --no-silence-trim`.

## 매일 떡상 DB 수집(Phase 13)

매일 03:30 `shorts-radar-daily` 가 `config\radar_targets.json` 의 키워드·채널을 자동 수집해 `data\viral_radar.db` 에 쌓고 `shorts-queue\backup\` 에 백업한다. 수동은 `40_radar_batch.bat`, 목록 변경은 `config\radar_targets.json` 또는 `--keywords`, 재등록은 `42_install_radar_task.bat`.
`python -m studio.radar_batch --dry-run`(호출 0회로 계획만) · `--force`(하루 1회 가드 무시) · `--only "키워드"`(1개만) · `--selftest`. 쿼터는 하루 9,000 units 안전선(`studio\state\radar_quota.json`)으로 막는다.

## 해외경제 롱폼 레이더(8~30분, #414)

쇼츠 레이더는 `videoDuration="short"` 라 8분 이상 영상이 검색 단계에서 잘린다. 그래서 롱폼만 보는 별도 CLI 를 둔다 — `config\radar_targets.json` 의 `longform` 블록(15키워드: KR/ko 6 · US/en 3 · GB/en 3 · JP/ja 3)을 읽어 `medium`+`long` 2회 검색(190일) 후 **480~1800초(8~30분)** 만 `data\longform_radar.db` 에 쌓고 `out\longform_latest.md`(상위 15편·키워드별 성적·언어권별·제목 문법·다음 단계)를 쓴다. 해외 다큐 채널 6곳(`@dwnews`·`@TheEconomist`·`@EconomicsExplained`·`@cnbc`·`@FinancialTimes`·`@NHKWORLDJAPAN`) 최신 업로드도 같이 본다.
`python -m studio.longform_radar`(수집+리포트) · `--dry-run`(API 0회) · `--list` · `--only "엔저 환율 전망" --force`(1키워드) · `--report`(DB 만으로 재생성) · `--selftest` · `--no-channels`. 수동은 `92_longform_radar.bat`, 점검은 `93_longform_radar_smoke.bat`, 스케줄 등록은 `install_longform_radar_task.ps1`(매일 04:10 `shorts-longform-radar`). 쿼터는 쇼츠와 같은 파일을 공유하고(예상 3,050 units/회), 설계·운영은 `docs/specs/414_longform_radar.md`.

## 화질 업스케일·컷 연속성(Phase 14)

`clip --upscale`/`upscale --kit` 로 I2V 클립을 4x-UltraSharp(또는 Real-ESRGAN)로 업스케일한 뒤 RIFE 로 넘긴다. 모델은 `upscale --ensure-model` 로 `ComfyUI\models\upscale_models` 에 자동 다운로드(약 64MB), ComfyUI 가 없거나 OOM 이면 ffmpeg lanczos 로 자동 폴백.
`clip --chain [--chain-scenes s02,s03]` 는 앞 컷의 마지막 프레임을 다음 컷 입력으로 이어 붙이며 기본 꺼짐(앞 프레임이 흐리면 오염이 전파되고 여러 컷을 잇으면 드리프트가 생기니 같은 공간·같은 피사체인 컷에만 권장).
주문서 키는 `upscale`, `chain_last_frame`(선택 `upscale_engine`). 프리셋 `export_quality_30fps` 는 업스케일을 켠 RIFE 30fps. 계획만 보려면 `clip --kit mop --plan --upscale --chain`, 단독 테스트는 `upscale --file in.mp4 --out out.mp4 --engine ffmpeg`.

## I2V A/B 비교와 자동 리포트(Phase 20)

`tools\ab_i2v.py --mode strength|cfg|shift --values 3.0,5.0 --kit ramen_bowl --scene s03` 로 같은 이미지·시드·프레임에서 값 하나만 바꿔 렌더하고 프레임 변화량·첫끝 차이·광류·SSIM 을 비교한다(`--shift-candidate 3.0` 은 cfg 모드에 max_shift 실행을 하나 더 붙임). 결과는 `output\_ab\<mode>_<시각>\` 에 남는다.
모든 실행이 끝나면 `ab_report_latest.md/json`, 비교 시트 png, 실행별 mp4 가 자동으로 `shorts-queue\rendered\ab_reports\` 로 내보내지고 이전 리포트는 `ab_report_<시각>.md/json` 으로 보존된다. 이미 끝난 실행의 리포트만 다시 내려면 `--report-only <폴더>`.
드라이브 내보내기는 `--no-export-drive` 로만 끈다(로컬 리포트는 항상 남음). 모든 실행에서 `--use-ck-attention` 은 끈다.
