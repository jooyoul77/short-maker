# CLAUDE.md 이력

이 문서는 규칙이 아니라 **이력**이다. 작업 기준은 `CLAUDE.md`·`STANDARDS.md`·`BRAND_DESIGN_SYSTEM.md`.
각 항목: ① 한 줄 요약 ② 근거(지시서 번호·커밋) ③ 지금도 유효한가. #169 에서 `CLAUDE.md`(`bf3d113` 판)로부터 옮겼다. 원문 전체는 `git show bf3d113:CLAUDE.md`.

## Phase 46 — 1등 모델 라우팅·Wan 2.2 첫 시험
- ① 실사=`z_image_turbo`, 카툰=`flux2_klein_4b`+흰 테두리 방지 꼬리말(`prompt_suffix`), 입말=`gemma4:12b`, JSON=`qwen3.5:9b`. 별칭은 `routing_config.json` `aliases`.
- ② #39 `e9d902c`
- ③ 유효: `CLAUDE.md` 모델·라우팅

## Phase 47 — Wan 2.2 5B 고해상도·깜빡임 억제
- ① `tools\wan22_test.py` 기본 704x1216 → OOM 시 576x1024 폴백, 2.5초 61프레임, 28스텝, VAEDecodeTiled. `twinkling`·`flicker` 자동 제거, 깜빡임·카메라 흔들림·직선 휘어짐 네거티브 상시.
- ② #40 `fb79be1`
- ③ 유효(Wan 실험용). 제품 쇼츠는 Phase 80 `no_i2v` 로 대체됨

## Phase 48~51 — 실사 질감·팬포커스 프리셋
- ① `film_realism`(35mm 그레인·직물·종이 질감 + plastic/CGI 네거티브, `ai_gateway/presets/realism_presets.json`), `deep_focus_realism`(+ `soft bokeh`·`blurred` 문구 자동 제거(조각 안 단어까지) + f/11 팬포커스·배경 흐림 네거티브). `4x-UltraSharp` 4배 업스케일 → 1080x1920 다운샘플(미설치 시 PIL 언샤프). A/B `tools\realism_ab_test.py`(`--v3`).
- ② #41~#44 `2601514`·`8b3cd63`·`05e15b5`·`facd1e0`
- ③ 유효: payload `"realism"`

## Phase 52 — 필름 후보정
- ① `ai_gateway/postprocess.py` `apply_film_finish(in, out, strength=0.6)`: 할레이션(오렌지 번짐 12% Screen)·S-커브+블랙 리프트·코닥 웜 톤·미세 그레인, 로컬 0.5초. 영상은 `get_ffmpeg_film_filter()` 를 `-vf` 로. A/B `--v5`.
- ② #45 `90391ae`
- ③ 유효(선택 후보정)

## Phase 53 — Hires.fix 2차 재묘사
- ① 뭉개진 구석 디테일은 UltraSharp 로 못 살린다 → `"hires_fix": true`(768x1344 → 1152x2016 확대 → VAEEncode → KSampler denoise 0.38·6스텝, dict 로 변경). UltraSharp·Hires.fix·FLUX.2 klein 3자 비교 `--v6`.
- ② #46 `f3d3601`
- ③ 유효: payload `"hires_fix"`

## Phase 54 — 50mm 표준 화각
- ① `deep_focus_realism` 에 50mm 화각·직선 유지, 광각·어안 왜곡 네거티브 추가. 검증 `tools\realism_ab_test.py --v7`.
- ② #47 `d882cad`
- ③ 유효

## Phase 55 — 상위 카툰 `webtoon_pro`·오디오/애니 설치 준비
- ① `"style": "webtoon_pro"`(=`realism` 키): 상업 웹툰급 선화·셀 명암·림 라이트, `flat cel shading` 류 자동 제거(A/B `--webtoon`). `scripts\download_audio_anima.bat`: revision 고정·sha256, 5=상업 안전 전부, 6=YuE2 시험용, `-DryRun`, `models_audio/`. 점검표 `python -m ai_gateway.audio_anima_audit --publish`. YuE2 는 CC-BY-NC·24GB 권장 → YuE v1 jp-kr(Apache-2.0). Anima 는 모델 비상업, 생성 그림은 상업 OK.
- ② #48 `4dd6736`
- ③ 유효

## Phase 56 — 다운로더를 huggingface_hub 로 전환
- ① `scripts\hf_audio_anima_fetch.py`(snapshot_download·hf_hub_download, 미설치 시 자동 pip). 검증 `--verify --report docs\audio_anima_dl_fix_report.json`. curl URL 직접 조립 폐지.
- ② #49 `10cacc9`
- ③ 유효

## Phase 57 — Anima·Qwen3-TTS 실측
- ① `tools\audio_anima_bench.py`(`--only image|tts|yue`, `--no-upload`). Anima Turbo v1.2 = registry `anima`(CFG 1·10스텝·er_sde·`prompt_prefix`), 라우터가 건너뛰므로 `"model": "anima"` 강제. Qwen3-TTS 는 `tts_venv/`(torch cu128 + qwen-tts, sdpa) + `tools\qwen3_tts_worker.py`. 결과 `audio_anima_bench_report.json`·`anima_vs_webtoon_pro_grid.png`·`qwen3_tts_sample.wav`·`edge_tts_sample.wav`.
- ② #50 `3f322d5`
- ③ 유효

## Phase 58 — 내레이션 TTS 게이트웨이
- ① `tts_voice`(별칭 `narration`·`tts`) = `qwen3_tts`(1.7B, Sohee, Apache-2.0) → `edge_tts`(SunHi) 폴백. `speak("대사", "out.wav", instruct="차분하게")`·`POST /v1/tts/generate`. 후보 A/B `tools\vtuber_analyst_ab.py`.
- ② #51 `3a573b8`
- ③ 유효: 교체는 `routing_config.json` chain

## Phase 59 — Illustrious-XL
- ① registry `illustrious_xl` = `OnomaAIResearch/Illustrious-XL-v2.0`(OpenRAIL-M, 상업 OK, 6.94GB). 768x1344·CFG 5·24스텝·dpmpp_2m+karras·`default_negative`. 받기 `download_audio_anima.bat` 7번, 8번 v0.1 은 FAIPL(비교용). FLUX.2 klein·Anima 와 3파전.
- ② #52 `6f43bce`
- ③ 유효

## Phase 61 — 아나운서 마스터링·워커 Sonnet
- ① `ai_gateway/audio_mastering.py` `master_announcer_voice`: 80Hz 하이패스·200Hz·3.5kHz·컴프레서·-14 LUFS. 시험 `tools\announcer_audio_test.py`. CosyVoice2-0.5B 는 가중치만 있고 코드·의존성이 없어 미가동(별도 venv 필요, `announcer_audio_report.json`). 워커 `--model sonnet`.
- ② #54 `3646018`
- ③ 유효. 워커 인자는 #169 로 확장

## Phase 62·65 — 네이버 블로그 업로더
- ① 스마트에디터 ONE 자동 입력, JSON/머리말 마크다운 원고. 65: 링크 카드·`category_no`·GIF 실패 시 `{이름}_640.gif` 재시도·대표이미지=첫 사진·대문 배너(높이 350).
- ② #55 `843e8e9`, #58 `3819daf`
- ③ 유효: `CLAUDE.md` 업로드

## Phase 64 — 진척률·Qwen4 API
- ① `progress.json`(`{task, percent, stage, status, updated_at}`, `studio/progress.py`). `ai_gateway/adapters/qwen4_api.py`(DashScope): `qwen4_api_plus`=qwen3.5-plus, `qwen4_api_35b`=qwen4-35b-a3b, `qwen4_api_max`=qwen-max. 키가 있을 때만 `script_hook`·`structured_json` upgrade, 실패 시 Ollama. 스모크 `tools\selftest_phase64.py [--live]`.
- ② #57 `9729a85`
- ③ 유효

## Phase 66 → 72 → 80 — 실사진 제품 쇼츠
- ① 66 `real_photo_mode` 도입(AI 제품 생성·I2V·RIFE 생략, Ken Burns) → 72 쿠팡 리듬·포커스 이동(`focus_short.py`) 기본화 → 80 `no_i2v` 고정, 배지·마지막 3초 비교.
- ② #59 `26e218f`, #66 `41bca83`, #76 `6d519f0`
- ③ 유효: `CLAUDE.md` 제품 쇼츠 한 벌

## Phase 67 — 실사용 쇼츠 분석
- ① yt-dlp → PySceneDetect → `gemma4:12b` 비전(`TextRequest(images=[경로])`, base64) → `real_short_storyboard_v1`(`camera_angle·subject_action·text_overlay_pos·reusable_for_real_photo`). 랩 커터기 2편 `--wrap-cutter --publish` → `rendered/wrap_cutter_real_storyboard.json`. `--no-vision` 은 컷 분할만.
- ② #60 `2d3d32f`
- ③ 유효(도구)

## Phase 69 — 차트 강의 커리큘럼
- ① 친절한 재승씨 목록 → 키워드별 최대 25편 → 자막만(`work/kindhan_subs/`) → `qwen3.5:9b`(폴백 `gemma4:12b`) 4천 자 메모 → 1편=1개념(제목·1줄 규칙·동그라미 1곳·예외 1개) → `rendered/kindhan_chart_curriculum.json·.md`. `--skip-subs`·`--list-only`.
- ② #62 `7f51b84`
- ③ 유효(도구)

## Phase 70 — 제작 전 1차 필터
- ① `quality_gate.check_shorts_order`·`STANDARDS.md`. 컷 길이는 주문서 `cut_durations`. 시험 `tools\quality_gate_report.py --publish`.
- ② #63 `5aa6e9e`
- ③ 유효

## Phase 73·75 — 외부 클립 워터마크 크롭
- ① Dreamina·Hailuo 클립의 비율별 크롭을 맞춰 가며 확정. 75 에서 3:4 안전 크롭 반영. 예시 `docs/orders/bubble_blanket_v1.json`·`winter_gift_vol1_v1.json`.
- ② #67 `d69db95`, #69 `ae662f1`
- ③ 유효: 현재 크롭 규칙은 `CLAUDE.md`

## Phase 87·89·90 — cozy_lofi 별자리·복셀
- ① 87: 동쪽(+X) 창 청사진 `cozy_stargaze_attic`·무드 `stargaze_attic`(채팅 게임룰 3개 false + 맑음)·`--sky-rate`(밤 14000→22000, 일출 22500→24000)·`--preset stargaze_piano`, 12분 밤 루프 반복 + 5분 일출. 90: 게임 없이 `assets/cozy_voxel_attic_v2.png` + OpenCV(랜턴 4개·벽난로·호흡 4.5초·눈·별·일출), 미리보기 `rendered/cozy_ep04_voxel_preview_30s.mp4`·`cozy_ep04_report.json`.
- ② #92 `a9dcfe7`, #93 `77be0ec`, #94 `2a99769`
- ③ 유효: 실행 명령은 `CLAUDE.md`

## Phase 39·40 — 벤치마크·라우터·리듬 분석기
- ① 같은 시드·프롬프트 비교 결과 `output/bench/bench_report.json`·`bench_grid.png`. 라우터 작업 성격 `script_hook`·`structured_json`·`image_product`·`image_cartoon`·`video_motion`(`cozy_scene`·`script_tone` 별칭). 리듬 분석 출력 `rhythm_blueprint_v1`(컷 길이·3초 훅 전환·구도·오디오 피크·자막 호흡).
- ② #32 `c0197aa`, #33 `0a64c97`
- ③ 유효

## 지시서별 변경 이력

| 지시서 | 커밋 | 무엇이 바뀌었나 |
|---|---|---|
| #54 | `3646018` | 아나운서 마스터링 추가, 무인 워커 모델 `sonnet` |
| #76 | `6d519f0` | 제품 쇼츠 `no_i2v` 기본·배지·마지막 3초 비교 |
| #91 | `dde0d05` | 경제 채널 앵커 PIP 기본 ON, 말속도 1.17 |
| #92 | `a9dcfe7` | cozy_lofi 별자리 다락방·일출 템플릿 |
| #94 | `2a99769` | 게임 없는 2D 복셀 다락방 파이프라인 |
| #102 | `012c727` | 네이버 클립 + 쇼핑커넥트 업로더 |
| #103 | `d918e96` | 업로드 전 4프레임·STT 품질 게이트(불합격 시 `respace_tts_text`·`tts_text_override` 로 1회 재렌더, `--script`/`--qc-landscape`) |
| #110 | `9de4a2f` | 컷 단위 숫자·발음·타이밍 게이트(컷 자모 유사도 <0.75, 3음절↑ 단어 <0.65, 사전 `replace`/`stt_equiv`, `focus_short`·3호기 `finalize_auto_ev` 재합성) |
| #111 | `76c6501` | 롱폼 3종 게이트(컷 최저점·전수 스캔·숫자 잠금) |

## Phase 78 — 통계 롱폼 1호기 제작 경로
- ① `episodes_01.py`(팩트 시드·차트 spec) → `script_builder.py`(`qwen2.5:14b`→`qwen3:14b`→`gemma4:12b`→Gemini) → `curated_script_01.py`(손질본, `work/stats_01/script.json`) → `longform_render.py`(FLUX 배경 + `chart_animator.py` + `tools/qwen3_tts_batch_worker.py`/edge-tts + 16자 자막 + BGM). 결과 `rendered/stats_01_wealth_gap.mp4`·`stats_01_thumb.png`.
- ② 커밋 `130d5e3` (CLAUDE.md 표기는 Phase 78)
- ③ 유효: 실행 명령·숫자 규칙은 `CLAUDE.md`

## Phase 41 — 외부 스튜디오·카메라 프리셋
- ① hildegard(`presets/`·`comfy-nodes/` 만 Apache-2.0, 앱 AGPL)·opsis(Apache-2.0)·shotforge(라이선스 없음, 참고만). 점검 `python -m ai_gateway.external_audit --publish`. 프리셋 `ai_gateway/presets/camera_presets.json` `compose_prompt(id, subject)`. 모델은 `scripts\download_models.bat`(Wan 2.2 5B·FLUX.2 klein 4B·Z-Image Turbo, sha256, `-DryRun`).
- ② #34 `bddb8ca`
- ③ 유효

## 기존 테스트 목록 메모
- ① `pytest tests` 에 test_ai_gateway·test_studio_v2·test_camera_presets·test_anti_ai_check·test_real_photo·test_quality_gate·test_focus_short·test_external_clips·test_stats_longform·test_naver_clip_uploader·test_upload_gate·test_tts_cut_audit·test_longform_gate111 포함.
- ② #169
- ③ 유효

## #170 draft_module_llm 수리
- 코드펜스 줄 단위 파싱, 호출 타임아웃·폴백(`--source auto`·`--budget`), pytest 실패를 다음 라운드로 전달.

## #171 script_pronounce_guard (LLM 초안)
- `4.00%`→`사 퍼센트`, `18명`→`열여덟 명` 같은 TTS 구어체 변환 + 숫자 보존 검사 독립 모듈. 2라운드 만에 pytest 통과(1라운드 qwen3:14b 는 테스트 3개 계약 위반, 통과본은 Gemini `gemini-3.8-flash` 작성).
- 파이프라인 미연결(실험 모듈). 스펙 `specs/script_pronounce_guard.md`.
- 2026-12-10 #172 uploader --visibility(public/unlisted/private) 추가, tests/test_uploader_visibility.py

## #184 발음·자막 4단 파이프라인 (2026-12-11)
- `voice_plan`(화면/음성 분리)·`script_pronounce_guard` 보강·`voice_precheck`(컷별 STT·잠금) → `focus_short.make_voice`·`shorts_02.make_voice` 연결, 불합격이면 렌더 전 중단.
- `voice_info.tts_text` 는 게이트용(숫자 표기 유지), 실제 TTS 입력은 `spoken_text` — '열여덟 명'·'시월'은 게이트 자막 숫자 검사에서 불합격 나기 때문.
- 선검증은 컷 평균(CER 0.18)이라 긴 문장의 한 글자 뭉개짐은 통과한다(업로드 게이트가 잡는 몫).
- 2026-12-11 #186 pronunciation_dict CPI·AI·S&P + 라틴 키 경계 매칭, tests/test_pronunciation_latin.py

## #185 실사 뉴스 앵커 아이들 루프 (2026-12-11)
- `studio/pipeline/anchor_loop.py`(PIL 5초 루프·오프닝 3.6초·PIP d340), `shorts_02 --anchor {none,opening,pip}`(기본 none).
- LTXV I2V 시도는 육안 불합격(고개 숙임·입 벌어짐·끝 겹침) — PIL 루프 사용. `--i2v` 는 기본 출력 경로를 덮으니 `--out` 지정.
- ffmpeg 9.1: 모노 + 앞 무음 + `-b:a 192k` 는 인코딩이 멈춘다(스테레오로 회피). yuv420p 에서 홀수 크롭 → rawvideo 밀림.

## #189 핵심어 자모 CER·발음 프로브·배치 해시 (2026-12-11, 게이트 연결은 보류)
- 선검증이 핵심어(`voice_metrics`·`critical_terms.json`·발음 사전)를 따로 검사: 컷 0.18, 숫자+단위 0.0, 2음절 이하 0.15, 3음절 이상 0.25. `pronunciation_probe` + 레지스트리, 배치 워커는 `<wav>.hash` 가 같을 때만 건너뜀.
- S&P 는 `에스 앤 피` 로 띄움(ㄴ+ㅍ 연음으로 'SMP'처럼 들림). 공백은 검사에서 지우므로 게이트 통과와는 무관한 발음용 교정.
- 보류: 게이트의 3음절 단어 검사(0.65)를 핵심어 검사로 교체하면 목록 밖 뭉개짐이 통과한다(`test_cut_audit_still_detects_mispronunciation`). 유지+추가 안은 `work/189_gate_C.patch`. → #197 에서 통일(3음절 단어 검사는 유지).
- 남은 것: edge-tts 폴백은 여전히 존재 파일 skip, #189 이전 `voice_manifest.json` 잠금은 새 검사를 거치지 않음.

## #190 GitHub 단일 큐 · 독립 워치독 (2026-12-11)

- 증상: 새벽 워커 정지(06:50~07:45), 드라이브 동기화 누락·미픽업.
- 큐 원본을 저장소 `queue/` 로 통일(10분 lease·idempotency·3회 실패 dead_letter). 드라이브 주문은 읽기 전용 import. 되돌리기 `--no-git-store`.
- 워치독 `shorts-queue-watchdog`(1분)이 워커 밖에서 heartbeat 확인, 텔레그램 3종. 상태 파일은 기존 감시와 겹쳐 `queue_watchdog_state.json` 사용.
- 규칙은 `queue/README.md`.

## #193 도입부 훅 변주·고정댓글 자동 생성 (2026-12-11)

- ① 요약: 훅 4종 LRU 회전(`product_hooks.py`), 리틀리 번호·제품명·가격 고정댓글·설명란 자동 생성(`product_meta.py`)·업로더 연동.
- ② 근거 커밋: `feat(hooks)`·`feat(meta)` (#193 A·B).
- ③ 유효: 유효. `hook_fields` 없는 주문서는 기존 동작, 메타는 리틀리 번호가 있는 주문만 생성.

## #196 로컬 LLM 샌드박스 가드·Ollama VRAM 언로드·알림 쿨다운 (2026-12-11)

- ① 요약: `ai_gateway/local_llm_guard.py`(3회·600초, patch.diff 만, `docs/local-llm-guard.md`), `ai_gateway/vram_guard.py`(TTS·ComfyUI 진입 전 keep_alive 0), 알림 쿨다운을 종류→원인 단위로.
- ② 근거 커밋: `feat(guard)`·`feat(vram)`·`fix(alerts)` (#196 A·B·C).
- ③ 유효: 유효. 저장소 하위 폴더에서 `git apply` 는 patch 를 조용히 건너뛰므로 `GIT_CEILING_DIRECTORIES` 가 필수. 테스트는 `tests/conftest.py` 가 VRAM 언로드를 끈다.

## #197 소수 숫자 게이트·선검증/게이트 기준 통일·영상 5대 경량 룰 (2026-12-11)

- ① 요약: 소수 자릿수 잘림(`105.76`↔`105.7`)은 오탐으로 보지 않음(`voice_metrics.numbers_match`), 게이트 발음 판정을 선검증과 같은 자모 CER 0.18·unknown 규칙으로, `video_precheck.py` + `video_manifest.json` 컷 잠금(`docs/video-precheck.md`).
- ② 근거 커밋: `fix(gate)`·`refactor(gate)`·`feat(video)` (#197 A·B·C).
- ③ 유효: 유효. `_canon` 은 소수점을 지우므로 소수 판정은 원문 숫자로 한다.

## #198 이슈 쇼츠 영상 선검증·다음 편 예고·앵커 옵션·보이스 랩 (2026-12-11)

- ① 요약: `stats_longform` 렌더 뒤 `video_precheck` 자동 실행(`mode: spec`), `next_teaser`(마지막 3초), 이슈 쇼츠 `anchor: none|opening|pip`, `studio/tools/anchor_voice_lab.py`.
- ② 근거 커밋: `feat(shorts)` (#198 A·B·C)·`feat(voice)` (#198 D).
- ③ 유효: 유효. `shorts_render` 는 `lr.time_chunks` 등 8개 함수가 `longform_render` 에 없어 #198 이전부터 실행 불가(미수정).

## #199 품질감독 5대 KPI 성적표 (2026-12-11)

- ① 요약: 컷 리듬·첫 3초 훅·소리 3룰, `kpi_report` O/X 성적표(`video_kpi_report.json`), `strict_kpi`(기본 off), 이슈·제품 쇼츠 연결, issue_short 주문 `video_precheck`·`strict_kpi` 키 허용.
- ② 근거 커밋: `feat(video)` (#199 A·B)·`feat(shorts)` (#199 C)·`fix(queue)` (#199 D).
- ③ 유효: 유효. 3룰은 advisory(`strict_kpi` 일 때만 불합격). `shorts_render` 는 휴면이라 미연결.

## #201 내레이션 무음 검사·시장 신호 스캐너·shorts_render 정리 (2026-12-11)

- ① 요약: ⑤ 소리가 `narration.wav`(BGM 믹스 전)도 잰다, `studio/tools/market_signal_scanner.py`(무료 yfinance 4대 지표·훅 초안, `docs/market-signals.md`), `shorts_render` DEPRECATED 격리(`docs/deprecated-shorts-render.md`).
- ② 근거 커밋: `feat(shorts)` (#201 A)·`feat(stats)` (#201 B)·`chore(stats)` (#201 C).
- ③ 유효: 유효. 남은 일: 스캐너 JSON → 아침 주문서 자동 연결은 없음. `shorts_render` 렌더 본체 삭제는 카드 레이어를 분리한 뒤.

## #203 리빙픽 3초 CTA 72px·대본 끝 번호 안내 (2026-12-11)

- ① 요약: `focus_short.cta_text` → `프로필 → litt.ly [NN번]`(번호 없으면 `프로필 → litt.ly`), 배지 72px·y=1360, `cta_sec` 기본 4.0, `STANDARDS.md` §10 에 대본 끝 멘트 `프로필에서 [번호]번 보세요` 기록.
- ② 근거 커밋: `feat(shorts)` (#203).
- ③ 유효: 유효. 88px 이상은 폭 908px+ 로 오른쪽 UI 와 겹쳐 금지. 새로 만드는 영상부터 적용되고 기존 렌더는 그대로다.

## #204 참고 앵커 톤 실측·ref 프리셋 3종 (2026-12-11)

- ① 요약: 35초 클립 실측 중앙 224.8Hz·264.7음절/분, 문장끝 쉼·하강은 `null`(발화비 0.996, 쉼 미검출 → 프리셋은 기본값 300ms·12Hz 사용), F0 range 268.9Hz 는 검증 기준(10~250) 밖. ref 프리셋 gap/rate 0.30/1.00·0.33/0.97·0.27/1.05, 샘플 `shorts-queue/rendered/anchor_voice_samples/`(11.5·11.2·9.7초).
- ② 근거: `e2ae319`·지시서 #204.
- ③ 유효: **lab 비교용, 운영 파이프라인 미적용**. label 의 "쉼 300ms"는 실측이 아니라 기본값.

## #205 서연 톤 실측·seoyeon_style 프리셋·Kyudan 라이선스 (2026-12-11)

- ① 요약: 서연 7.36초 샘플 실측 중앙 222.2Hz·문장끝 쉼 790ms·F0 하강 31.8Hz·SNR 72dB, 속도는 봉우리 추정 280.3음절/분(과소)·대본 음절 기준 319.7음절/분 → `seoyeon_style` gap 0.34/rate 1.16(우리 TTS 1.0≈280 전제), Kyudan 서연 모델은 CC BY-NC 4.0 이라 수익 채널 사용 불가.
- ② 근거: `30b4b53`·지시서 #205 (`docs/reviews/seoyeon_tone_report.md`).
- ③ 유효: **lab 비교용, 운영 파이프라인 미적용 / 서연 모델은 비상업(NC)**. 성우 녹음(`voice_reference/`) 대기.

## #206 VoiceDesign 후보 3종·정규화 3컷 STT 게이트 (2026-12-11)

- ① 요약: seed 101/202/303, 프롬프트 `A Korean woman in her late 20s, news anchor, mid-low timbre, calm and trustworthy, clear pronunciation, moderate natural pace, not sleepy, not breathy, no drawn-out vowels, no long pauses`. 길이/LUFS/음절·분 = 7.44s/-19.6/282.0, 6.32s/-27.9/332.4, 8.72s/-23.1/240.6. seed 101 재현(`max_abs_diff` 0.0). 3컷×3후보 9/9 통과, 평균 CER 0.000/0.000/0.005. 단, 후보 3 cut1 은 "인상"이 "이상"으로 받아써졌는데 통과(CER 0.016). 규칙 체인은 `4.00~4.25%` → `사~사점 이오 퍼센트`(`~` 남음), `원·달러` 가운뎃점 남음.
- ② 근거: `7d1a3e2`·`fc1ccc3`(STT PyAV 충돌 회피·mp3 복사·테스트 경로)·지시서 #206·`docs/reviews/voice_design_config.json`·`docs/reviews/voice_design_stt_report.md`.
- ③ 유효: **lab 결과, 운영 파이프라인 미적용 / 후보 선택 전 잠금 없음(`locked:false`)** / 다음은 주열님 청취 선택.

## #208 유튜브 영상 분석 CLI(video-analyzer) (2026-12-12)

- ① 요약: `video-analyzer/`(video_analyzer.py·prompt.txt·requirements.txt·README.md), 프롬프트 v2(판단 기준 4줄), 테스트 cOwNaeR0vQY=나중에 검토 · 8vzrOFY-QzI=불가, 자막 경로 a(유튜브 한국어), 엔진 gemini-3.8-flash(v1 때는 Gemini 503 → qwen3:14b), 다운로드 제외 23.5·7.3초.
- ② 근거: `361f8f8`·지시서 #208·`video-analyzer/reports/*`.
- ③ 유효: **독립 폴더 실험 도구, 운영 파이프라인 미연결** / 남은 위험: 유튜브 자막 차단 가능성, STT 는 CUDA DLL(cublas64_12) 없어 CPU 폴백(6분 영상 423초), 요약에 자막 밖 추정이 섞일 수 있음 / 다음: 리포트 수치는 자막과 대조 후 사용.

## #207 후보 2번(seed202) 아나운서 톤 강화 A/B/C (2026-12-12)

- ① 요약: 기준점 F0 중앙 231.9Hz·332.3음절/분·문장끝 쉼 300ms·끝 하강 26.3Hz, 원인 = 피치 높음 + 문장 경계 쉼 부족. A/B/C(모두 seed 202) = 235.3Hz/285.3/910ms/19점 · 197.5Hz/294.9/880ms/22점 · 238.8Hz/294.9/700ms/20점(25점 만점 수치 루브릭, 청취 평가 아님). seed 이동 없음, 재현 `max_abs_diff` 0.0. 숫자 문장 3/3 통과(CER 0.000).
- ② 근거: `f39a3fe`·지시서(2026-12-12 아나운서 톤 강화)·`docs/reviews/anchor_tone_v2_report.md`·`docs/reviews/voice_design_config.json`(이 파일의 `anchor_score` 는 STT 전 4항목 값 14/17/15).
- ③ 유효: **lab 결과, 운영 파이프라인 미적용 / 후보 선택 전 잠금 없음(`locked:false`)** / 남은 위험: #206 문장은 `주요 지수`, #207 은 `주요지수`(띄어쓰기 차이)라 대조군이 기준점과 다르게 나옴(179.8Hz·240.8음절/분) / 다음은 주열님 청취 선택.

## #209 anchor_v2 잠금(후보 B) + 11컷 참조 음성 일관성·STT (2026-12-12)

- ① 요약: 잠근 원본 `studio/assets/voices/anchor_v2_seed202_pause.wav`(sha256 `ebe21090fd5b6980`, F0 197.5Hz), `Qwen3-TTS-12Hz-1.7B-Base`·`generate_voice_clone`(ICL). 11/11컷 통과·평균 CER 0.006·숫자 누락 0·재합성 없음(전부 seed 202). F0 중앙 192.8Hz(175.8~197.5)·표준편차 5.7 → 일관. 통합 mp3 66.562초·-20.5 LUFS.
- ② 근거: `ecfe9f5`·지시서 #209·`docs/reviews/anchor_v2_11cuts_report.md`·`docs/reviews/cut_manifest.json`·`docs/reviews/voice_design_config.json`.
- ③ 유효: **lab 검증, 운영 파이프라인 미연결** / 통과 컷만 manifest 에 잠금 / 남은 위험: 컷별 표본 1개, F0 는 청취 판단 보조 / 다음: 잠근 원본·manifest 를 운영 TTS 경로에 연결.

## #212 11컷 무음 트림·운영 속도 재조립 (2026-12-12)

- ① 요약: 잠근 11컷을 재합성 없이 앞뒤 무음 트림(운영 shorts_02 와 같은 필터·gap 0.30) → mp3 66.56초 → 54.70초(트림) → 47.28초(+atempo 1.17, 운영 리듬 정본). 무음 합 20.19초 → 7.6초.
- ② 근거: 지시서 #212 블록 B·`docs/reviews/anchor_v2_11cuts_trim_report.md`·`anchor_v2_lock_lab --assemble --trim`.
- ③ 유효: 트림본이 사전 실측(55.0~55.5초)보다 0.3초 짧음 / 문장 내부 쉼은 그대로(청취 판단).

## #212 anchor_v2 운영 연결·트림·정리 3종 (2026-12-12)

- ① 요약: `studio/tools/anchor_voice.py`(ANCHOR_V2_TTS=0 롤백·폴백) 를 `shorts_02` TTS 두 호출부에 연결, 스모크 engine=qwen3_tts_clone(F0 192.8Hz). 블로그 poster 중복 이미지·예약 수정 확정, 스캐너 200일선은 돌파·이탈·±3% 근접만 1점.
- ② 근거: `7d2191a`·`70a4496`·`9b8249b`·`623c140`(본체는 스냅샷 `ef72c5e`)·`4555020`.
- ③ 유효: pytest 837 통과·기존 실패 1건(`test_split_long_scenes`) 그대로 / 남은 위험: 롱폼 `_tts_batch` 는 아직 소희, 후보 0개(200일선 아래 종목 다수), 트림본 54.70초(기대보다 0.3초 짧음).

## #213 anchor_v2 운영 1.0배속·.env 롤백 (2026-12-12)

- ① 요약: anchor_v2 복제 엔진은 `atempo` 없이 무음 트림만(`tts_speed`·`cut_filter`), `ECON_TTS_SPEED` 명시 때만 오버라이드. `ANCHOR_V2_TTS=0` 을 `studio/.env` 에서도 읽음. 실측 gap 0.28 → 54.48초.
- ② 근거: `daeff6b`·`8067c24`(문서 커밋은 이어서).
- ③ 유효: pytest 845 통과·기존 실패 1건(`test_split_long_scenes`) 그대로 / 남은 위험: 운영 렌더 실측 전(손계산 55.09초), 폴백이면 1.17 적용.

## #214 video-analyzer 실전 분석 3편 (2026-12-12)

- ① 요약: 리포트 3편 `video-analyzer/reports/2026-12-12_{12vdkYE37dk,MruzW8_4_ZU,hb7BoGkT0jE}.md` 모두 판정 불가·자막 경로 a(유튜브 한국어 자막, 17775·7028·4564자)·엔진 gemini/gemini-3.8-flash(폴백 없음)·편당 총 32.6·33.0·36.8초.
- ② 근거: 커밋 해시는 로그 참조·주열님 요청 링크 3개(youtu.be/12vdkYE37dk·MruzW8_4_ZU·hb7BoGkT0jE)·`video-analyzer/reports/*`.
- ③ 유효: 도구 코드 무변경(prompt v2 그대로) / 남은 위험: 유튜브 봇 차단·자막 없음, 긴 영상 STT 시간.

## #215 video-analyzer 실전 분석 — 클리프 애스니스 AI·퀀트 인터뷰 (2026-12-12)

- ① 요약: 리포트 `video-analyzer/reports/2026-12-12_yXI04FUNxEE.md` 판정 불가·자막 경로 a(유튜브 한국어 자막, 14552자)·엔진 gemini/gemini-3.8-flash(폴백 없음)·총 31.1초.
- ② 근거: 커밋 해시는 로그 참조·주열님 요청 링크(youtu.be/yXI04FUNxEE)·`video-analyzer/reports/2026-12-12_yXI04FUNxEE.md`.
- ③ 유효: 도구 코드 무변경(prompt v2 그대로) / 남은 위험: 유튜브 봇 차단·자막 없음, 긴 인터뷰 STT 시간.

## #222 경제 쇼츠 자막·음성 분리·줄바꿈·쉼·앵커 기본값 (2026-12-12)

- 음성만 `to_spoken(natural=True)`(`삼 점 오`·`마이너스`·`억 원`), 자막은 원문 숫자 유지. `shorts_02.sub_lines` 어절·폭 균형 줄바꿈(12자 절단 폐지).
- 컷 쉼 `gaps_for`(주문서 `pauses: {sentence, topic}` 0.1~1.2), `issue_short` 기본 앵커 `pip`(끄려면 `"anchor":"none"`).
- 테스트 `tests/test_issue_subs_anchor_pauses.py`, 프리뷰 `rendered/issue_subs_preview_222.png`.

## #227 video-analyzer 실전 분석 — 딸깍해커 「클로드로 진짜 돈 들어온 방법 5가지」 (2026-12-12)

- 요약: `video-analyzer/reports/2026-12-12_2qGl88bTVtc.md` · 판정 불가(유료 광고비 50~60% 전제·TTS 쇼츠와 무관) · 자막 경로 a(유튜브 한국어 자막 3048자) · 엔진 Gemini gemini-3.8-flash · 총 58.9초.
- 근거: 커밋 da0e96c · 주열님 요청 링크 https://youtu.be/2qGl88bTVtc · 리포트 `video-analyzer/reports/2026-12-12_2qGl88bTVtc.md` (§6 방법 5줄).
- 유효: 도구 코드 무변경(prompt v2 그대로)·§6 부록만 수기 추가 / 남은 위험: 유튜브 봇 차단·자막 없음, v2 수치 혼입(run 로그 notes `unverified_numbers`).

## #228 경제 쇼츠 _v4 — 숫자 덩어리 자막·마무리 한 화면·진지 앵커 (2026-12-12)

- `shorts_02.num_atoms`: 숫자 덩어리('2조 6,918억원을')는 줄 중간에서 안 쪼갠다(2줄이 폭 920 초과면 3줄). 폭 1.12배 완화는 기존 테스트·게이트(자막 폭 960)와 충돌해 뺐다.
- `CLOSE_BLOCK`(이슈 쇼츠 기본 ON, `close_block:false`): 마지막 큐를 한 블록으로 CTA 구간까지 유지, SRT 는 줄별 항목 유지.
- `anchor_mood: serious|default` → `anchor_loop.loop_for`, 진지 루프 `rendered/anchor_real_desk_serious_loop_5s.mp4`(L1 진지원본 1.48 < 미소원본 2.39).
- 기존 `frames`·`sound` 선검증 불합격은 _v3 와 동일(이번 변경 무관). `direct_run` 이 아닌 CLI 직접 렌더.

## #230 video-analyzer 실전 분석 — AITOZ 「11월 깃허브 무료 도구 11개」 (2026-12-12)
- 요약: `video-analyzer/reports/2026-12-12_LtcUh6i9Pzo.md` 판정 '불가'(쇼츠 제작과 무관한 개발자 도구 모음). 자막 경로 a(유튜브 한국어 자막, 3629자), 엔진 Gemini `gemini-3.8-flash`(폴백 없음), 총 18.9초. 도구 11개 목록(§6)·붙일 만한 3개(§7, 모두 확인 필요)는 수기 부록.
- 근거: 커밋 이 항목과 같은 커밋(docs(video-analyzer): #230) · 주열님 요청 링크 https://youtu.be/LtcUh6i9Pzo · `video-analyzer/reports/2026-12-12_LtcUh6i9Pzo.md`.
- 유효: 도구 코드 무변경(prompt v2 그대로), §6·§7 부록만 수기 추가. 남은 위험: 유튜브 봇 차단·자막 없음, v2가 프로젝트 맥락 수치('30일 1만원'·'1일 1영상'·'11컷')를 본문에 섞음(run 로그 notes에 기록).

- #231 Graphify(0토큰 AST) 로 studio·stats_longform 코드 지도 생성, grep 대신 지도 우선 규칙. 실측 노드 수·소요초는 docs/GRAPHIFY.md.

## #233 im-not-ai 연동 — AI 티 패턴 8종 + 보존 게이트 (2026-12-12)
- `ai_gateway/humanize_preserve.py`(숫자·인용·서법·대구 보존 검사) 신규, `anti_ai_check.py` BANNED 8종·반복 warn 2종·`--reference`, `server.py` `reference`, 문서 `docs/HUMANIZE_KR.md`.
- 테스트 pytest 33 passed, selftest 6/6·5/5, 플러그인 humanize-korean 2.5.4 설치 · 커밋 d36df78 (upstream 06e8c3d).

## #234 앵커 음성 힘 강화 A/B/C 샘플 (2026-12-12)
- 새 랩 `studio/tools/anchor_power_lab.py`(끝맺음 A·강조 B·숫자 쉼 C, 잠근 anchor_v2 복제 3문장만 합성) + control 포함 4벌 −20 LUFS mp3, 리포트 `docs/reviews/anchor_power_abc_report.md`.
- 근거: 커밋 2760956 + 후속, 12컷 STT 전부 CER 0.0·숫자 누락 0, 창 바깥 최대차 3.1e-05(≤1e-3), 드라이브 `shorts-queue/rendered/voice_design_v2_locked/anchor_power_abc/`.
- 유효: 아직 잠그지 않았다(주열님이 A/B/C 중 1개 선택 대기, 조합 금지). 남은 위험: 3컷 기준이라 11컷 전체·쉼 규칙 반영은 선택 뒤, 청취 확인 전.

## #236 앵커 음성 B안(핵심 단어 강조) 잠금 (2026-12-12)
- `anchor_v2.emphasis_lock` 기록 + `studio/tools/anchor_emphasis.py`(×1.10·+1.5dB·피치 불변) 를 `anchor_voice.batch`·`shorts_02.EMPHASIS`·`issue_short.emphasis` 에 연결, 기본 쉼 0.35/0.6/0.8.
- 근거: 이번 커밋(feat/lock/docs 3개), 합성·재렌더 0회, 관련 pytest·`--selftest` 통과.
- 유효: B는 테스트 3컷 근거이고 운영 11컷 실측·청취는 다음 렌더에서 쌓인다. 남은 위험: 정렬 실패 컷은 비강조로 통과.
- 보강(#236 후속): 클론 워커는 `soundfile.write` 로 **float wav** 를 쓴다 — `anchor_emphasis` 가 s16 컷만 받던 게이트를 형식 무관으로 고쳤다(처리는 24000Hz mono, 결과는 원본 sample_rate·channels·sample_fmt 로 되쓰기). 이 수정 전에는 운영 컷이 전부 "형식 불일치"로 비강조 통과했다. `tests/test_anchor_emphasis.py::test_batch_applies_emphasis_on_clone_success` 가 float 컷·클론 성공 경로를 검사한다.

- #237 B안 강조 11컷 샘플: 운영 경로(anchor_voice.batch→anchor_emphasis)로 11컷 합성·합본 59.23초, 강조 11/11 적용, 컷 CER 최대 0.043, LUFS -20.4.
- 근거 커밋 62f9b51(#236). 랩 studio/tools/anchor_b_11cuts_lab.py, 리포트 docs/reviews/anchor_b_11cuts_report.md, 대조본(강조 전) 포함.
- 유효: STT 수치 통과. 남은 위험: 사람 귀 청취 미확인(주열님 판단 대기), 합본 전체 재전사 안 함.

- #238 im-not-ai 4단계: safe_rewrite·gate_script(쇼츠 게이트, 경고만)·CHANNEL_PROFILES·PROMPT_SUMMARY·블로그 발행 전 경고(output/anti_ai/*.jsonl)
- 게이트는 차단하지 않음. 윤문본에 숫자·인용 error 있으면 원본 사용. 자동 재윤문은 1주 오탐률 후 판단
- 테스트: tests/test_script_gate.py, tests/test_anti_ai_channel.py

- 2026-12-12 #239: CLAUDE.md 다이어트(7,330자 → 2,801자, 1차 2,605자에서 압축 누락분 복원). 상세는 docs/CLAUDE_DETAIL.md 로 이동, CLAUDE_HISTORY 통독 금지 규칙 추가.
- 근거: #235 토큰 낭비 진단 Top 2 (CLAUDE.md 매 호출 상주 6.5k토큰 × 18호출).
- 되돌리기: git revert <커밋>. 상세 원문은 그 커밋의 CLAUDE.md 에 그대로 있다.

- 2026-12-12 #248 앵커 립싱크 12초 미리보기(MuseTalk 1.5 격리 설치, 11.04초) + 5초 루프 기준선: 루프 통과, 립싱크는 수치 미달로 보류·눈고개 루프 추천
- 리포트 docs/reviews/anchor_lipsync_preview_report.md, 코드 변경 없음
- 추론 150초, nvidia-smi 피크 10134MiB, 입벌림-음성 상관 0.17

- 2026-12-12 #249 앵커 시선·손짓 테스트: 시선 루프 5초(mediapipe 홍채 이동, 1-A) 통과, FLUX 손 이미지는 손가락 4개로 폐기, 손짓 컷 없음.
- 12초 미리보기(영상 11.04초·B안 음성 11.05초)는 시선+그래프 컷+정지 구간으로 합성, 얼굴 SSIM 0.687·bbox 2.95%(기준 초과). 권고: 시선만 적용(판정 대기)
- 2026-12-12 #250 앵커 눈 깜빡임: 열별 세로 리매핑으로 눈꺼풀만 내림(홍채 무이동). 3프레임 생성, 왼눈 곡률 상관 0.68로 기준 미달 → 루프 미생성·다시 뽑기 추천.
- 산출 work/anchor_blink_250/ (eye_open·half·closed.png), 보고 docs/reviews/anchor_blink_250_report.md.
- 선택값 LOW_K=0.5(0.3/0.65 폐기). 코드 blink.py 는 work 안, 커밋 안 함.
- [251] 앵커 눈 깜빡임 5초 루프 렌더(LOW_K=0.5, 코너 이중선 평활, 반사 잔상 보정은 실측상 거의 무변화)
  산출: work/anchor_blink_250/anchor_blink_loop_5s.mp4 · Drive rendered/anchor_blink_250
  보고: docs/reviews/anchor_blink_251_report.md
- [2026-12-12] #252 앵커 튜닝 중간 도구: studio/anchor_tuner (슬라이더 UI·CLI·음성 타임라인·12초 미리보기·메타휴먼/LivePortrait 변환)
- 게이트: 기본값 SSIM 1.0, 재현 1.0, 눈 감김 홍채 0. mp4 기준 눈·입 밖 MAD 1.59(기준 1.0 미달)
- 미확인: UI 브라우저 조작, 실제 엔진 투입. 보고서 docs/reviews/anchor_tuning_252_report.md
- #253 앵커 스튜디오 1단계: MuseTalk 1.5 입 어댑터(mouth_musetalk.py)·곡선 눈꺼풀 이식(eyelid_curve.py)·LICENSES.md·12초 미리보기, 게이트 수치는 docs/reviews/anchor_studio_stage1_253_report.md
- #253 GPU: ComfyUI 가 켜진 채로 MuseTalk 실행, 피크 11,362MiB 는 전체 사용량(단독 아님)
- #253 schema 에 mouth 선택 키 추가(역호환), 설정 anchor_studio_stage1_v1.json
- 2026-12-12 #254 앵커 눈·시선 2·3단계: 다중 깜빡임(쉼 기반 3~5초)·시선 고개 마스크 워프·음성 타임라인 자동 배치·12초 미리보기, 게이트 4항목 미달(SSIM·p2p·홍채·입 t=4.0)
  - 설정 anchor_tuning_stage2_v1(새 이름), 리포트 docs/reviews/anchor_studio_stage2_254_report.md
  - 홍채 상대 이동 1.0~2.5px 미달(그래프 -1.0, 원고 +0.1~0.5) — 원인 미규명, 추천: 조정 후 재테스트
- 2026-12-13 #255 앵커 눈: 비대칭 깜빡임 blink_a3·쉼 전용 pick_blink_plan3·iris_shift 평탄부 확대(−2.4px)·A/B/C 12초 3종 렌더
- #255 게이트: 홍채 2.16px·얼굴 SSIM 0.948·p2p 식 #253 대비 미달(7.62/7.03 재현 안 됨 → 절대기준 철회)
- #255 결과물 rendered/anchor_studio_255/ · 리포트 docs/reviews/anchor_studio_stage3_255_report.md
- 2026-12-13 #256: eyelid_curve.blink_upper/frame_for_upper 추가(위꺼풀만 d=min(a*HS,H0) 하강, 아래 영역 원본 비트 동일). mouth.eyelid_mode="upper" 분기.
- 2026-12-13 #256: variants_upper.py 로 A(80%)·B(100%) 12초 렌더(bbox0, 각 156초), stage4_gates.py 게이트. 워프 전 아래꺼풀 diff 0, 그러나 경계행·래시 두께·이중선 게이트 일부 미달(리포트 참조).
- 2026-12-13 #256: 폴백(상단 band 평행이동)은 더 나빠 폐기. 설정 stage4_v1 신규, 기존 3개 무변경.

- 2026-12-13 #257 A안 눈썹 아래 상한(brow_floor)·눈꼬리 감쇠(upper_geom257 taper14/floor0.35) 새 함수 추가, stage5 설정·variants_polish·stage5_gates, 12초 1편
- 눈썹 밴드 mp4 max 5·평균 0.084(256A 34·2.0), 눈꼬리 2차 차분·코너 밖 px 일부 미달 → 추가 수정 필요 판정
- 리포트 docs/reviews/anchor_studio_stage5_257_report.md

- 2026-12-13 #258 GIF 자연 깜빡임 베이스(driving_258) + MuseTalk 입 싱크만, 코드 눈꺼풀 0 — variants_gifblink·stage6_gates 신규
- #258 결과: 규격·깜빡임 보존·워터마크 통과, 눈 SSIM 0.947/0.959·RMS 상관 0.226 미달, 판정 주열님
- #258 보고서 docs/reviews/anchor_studio_stage6_258_report.md
- 2026-12-13 #259b 데스크 정지+MuseTalk 입 싱크 재개(정지 확인 2층), 게이트 ②0.012·③⑵2.0·MOUTH 밴드 교정
  결과 rendered/anchor_studio_259 · 리포트 docs/reviews/anchor_studio_stage7_259_report.md
  쉼 입 닫힘·상관·워터마크 수치 미달, 육안 판정 대기
- 2026-12-13 [260b] studio/tools/video_motion_analyzer.py 신규(컷·눈·입·고개·몸·옷 분석, 재사용 도구) + LICENSES.md + 테스트 10개
- 참고 영상 gwi5TMO__7g 는 3컷 강의·옆얼굴 많음 → 얼굴 47.5%(게이트 미달), 눈·입·고개·어깨는 참고값 (docs/reviews/ref_motion_260_report.md)
- video_cut_blink_analyzer.py 는 호환 래퍼로 교체

- 2026-12-13 #261 참고 영상 4rCM3Y5YeXI(7:14, 강의): 43컷·평균 10.1초, 얼굴 6.9%라 눈·입·고개 n/a. 화면 속 방법(YouTube to NotebookLM 확장+5단계 벤치마킹 프롬프트) 정리, 도구 무수정. 리포트 docs/reviews/ref_motion_261_report.md
- 2026-12-13 #262 더 머니랩 17편 전수 정리: A 7편 방법 카드, 완성 예시 컷 실측(표본 2편), 리포트 docs/reviews/channel_262_analysis.md
- #262 가져오지 말 것: KARU·카카오 오픈채팅·AutoFlow 확장. 따라 해 보지 않음.

## #266 리빙픽 훅 임팩트 기본 + 경제 아나운서 후보 4종
- 요약: 리빙픽(focus_short)이 주문서 수정 없이 B4 방식(훅 분리 합성·앞무음 0.00초·loudnorm 뒤 첫 1.1초 +3.5dB·0ms 팝 -6dB)으로 나간다. 경제 여자 앵커 후보 4종 생성(rendered/voice_anchor_266).
- 근거 커밋: 이 지시서 커밋(feat(focus_short): #266), 도구 4246e92
- 유효 형식: 주문서 `voice_hook_impact`(기본 true)·`voice_hook_instruct`·`voice_hook_boost_db/sec`·`voice_hook_gap_ms`·`voice_open_pop`·`voice_pop_gain_db`. 끄기 `voice_hook_impact:false`.

## #267 경제 채널 기본 성우 잠금 — Edge SunHi +15% +3Hz + 앵커 마스터
- 요약: 경제 이슈 쇼츠·통계 롱폼(기본 `--engine edge`)·카툰(주문서에 voice 없을 때)의 기본 성우를 `ai_gateway/econ_voice.py` 한 곳에 잠금(SunHi +15% · +3Hz, 앞무음 0.00초, 마스터 `ECON_ANCHOR_FILTER`, 배속 1.0). `#266` 4번 승인 샘플과 같은 소리(10.19초·-13.97 LUFS).
- 근거 커밋: 이 지시서 커밋(feat(econ_voice): #267)
- 유효 형식: 이슈 쇼츠 주문서 `tts_engine` = `edge_sunhi`(기본) | `anchor_v2`(복제, 실패 시 SunHi 폴백) | `qwen`(소희 1.17배속). 그 밖은 ValueError. 카툰은 에피소드에 `voice`/`rate` 를 명시하면(InJoon 등) 기존 경로 그대로. 리빙픽(`focus_short`)·`ANNOUNCER_FILTER` 는 변경 없음.

- 요약: 네이버 클립 업로더 tools/naver_clip_uploader.py — 기존 크롬 세션 재사용, 로그인 확인·dry-run 실측(제목칸 없음·설명 3000자·카테고리 필수), 게시 기본 off.
- 근거 커밋: 이 지시서 커밋(feat(naver_clip): #275)
- 유효 형식: --login-check|--dry-run|--publish 배타, --dump, --timeout 300; exit 0/1/2 login/3 verification/4 blocked/5 timeout; --publish 없으면 검토 화면에서 멈춤.
