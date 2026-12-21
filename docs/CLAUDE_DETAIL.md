# CLAUDE.md 상세 (2026-12-12 #239 다이어트로 옮김)

이 문서는 규칙이 아니라 참고 상세다. 판단 기준은 `CLAUDE.md`·`STANDARDS.md`·`BRAND_DESIGN_SYSTEM.md`. 필요한 절만 읽는다(통독 금지).

## 제품 쇼츠 (`product_short`)
- 가드 기본 `real_photo_mode: true` + `no_i2v: true` → `studio/pipeline/focus_short.py`: 실사진(없는 장면만 FLUX.2 klein 50mm 무인물·무손 `stills`, 보조 3~4장까지) + 줌/패닝·디테일 크롭 + `shot_plan` + 첫 컷 0.9~1.2초·평균 1.2~1.6초 + Qwen3-TTS 소희(훅 임팩트 B4: 첫 문장 분리 합성·마스터 뒤 +3.5dB·0ms 팝, `voice_hook_impact:false` 로 끔)·마스터링(-14 LUFS) + `kinetic_subs` + `kitchen_snap`. `"real_photo_mode": false` 는 예전 I2V 방식.
- 단독 `python -m studio.pipeline.focus_short 주문서.json [--reuse] [--no-upload]`, 예시 `docs/orders/wrap_cutter_v1_real.json`·`product_frame_v1_test.json`, 규칙 `BRAND_DESIGN_SYSTEM.md` §6-3.
- 작동·조리·세척 장면은 I2V 대신 before→after 컷: `"before_after": [{"match": "그 문장"}]` 또는 씬 `"mode": "before_after"`/`"action_type": "mechanical"`(0.7~0.9초 교차 + `snap`). Wan/LTX 는 물리 인과를 뭉갠다.
- 배지: 이미지 id `before*`/`after*` → `BEFORE`/`AFTER`(노랑=AFTER), 스펙 `"badges": {"before","after","spec"}`(훅 뒤). 둘 다 있으면 마지막 3초(`compare_sec`) `BEFORE vs AFTER` 분할(`"compare": false` 로 끔, `"compare": {"before","after"}` 로 지정). 코드 `apply_compare`·`badge_overlays`.
- 외부 클립: 드라이브 `shorts-queue/clips/` + `"external_clips": [{"id","path"}]` + `shot_plan` 에 id → `studio/pipeline/external_clips.py` 워터마크 크롭(가로=가운데 9:16, 3:4=하단 6.5%·좌상단 피한 9:16 또는 `"crop": "585:1040:85:0"`, 9:16=각 변 6%, 회전 메타 반영).
- 실사진 모드: `"reference_images": [...]` 면 AI 제품 생성·I2V·RIFE 없이 9:16 맞춤(흐린 배경) + Ken Burns + 리듬 컷(훅 0.9~1.2초·본문 1.2~1.6초, 2컷마다 `kitchen_snap`). 코드 `studio/pipeline/real_photo.py`, §6-2, 리듬 `ai_gateway/presets/coupang_rhythm.json`(`tools\coupang_rhythm.py --extract --verify [--publish]`).

## 경제·통계 채널
- 기본 성우 = `ai_gateway/econ_voice.py` **Edge SunHi +15%·+3Hz + 앵커 마스터**(#267). 이슈 쇼츠 주문서 `tts_engine`(`edge_sunhi` 기본·`anchor_v2`·`qwen`)으로만 바꾼다. 리빙픽은 소희 그대로. 앵커 스튜디오 미리보기 오디오도 `python -m ai_gateway.econ_voice --text … --out work/anchor_studio_267/audio_11s.wav` 로 만든 SunHi 파일을 쓴다(고정 파일 `schema.AUDIO` 는 historical base).
- 카툰: `econ_cartoon\episodes\<id>.json` 만 바꿔 `econ_cartoon/render.py --ep <id>`(`--preview-only` 먼저). FLUX 그림에 글자·숫자 금지(한글은 Pillow/ASS). 새 주문서는 `"layout": "fullbleed"`(기존 `"classic"`) + 씬마다 `"cuts"`(또는 `"split"`, 컷당 강조 2개 이하) 50초 8~10컷, `BRAND_DESIGN_SYSTEM.md` §15. 차트 효과음·BGM 시험 빌드 `--variant v2`.
- 앵커 PIP 기본 ON(`vtuber_overlay` `pip=True`, `--no-vtuber`/`"vtuber": false` 로 끔), TTS 말속도 `ECON_TTS_SPEED=1.17`(1.2 초과 금지), `STANDARDS.md` §11. 검증 `tools\vtuber_pip_test.py`.
- 통계 롱폼: `python -m stats_longform.longform_render [--reuse] [--only-chapters ch5] [--no-upload]`. I2V 없음. 숫자는 국가데이터처 발표 FACTS 만(`check_numbers`). `facts/<에피소드>/research_facts.json` 이 없거나 근거 밖 숫자면 렌더 중단(`ai_gateway/fact_check.py`).

## 업로드
- 유튜브 `youtube_uploader.py`(`*_final.mp4` + `*_meta.txt` 의 `[제목]·[설명]·[고정댓글]`, 게이트용 `--order`/`--script`/`--qc-landscape`): 집 PC 프로필 `chrome_youtube_profile/`(커밋 금지), 최초 `--login-check`, 시험 `--dry-run`. 로그인 풀림·2단계 인증이면 재시도 없이 `needs_login`. 리포트 `rendered/{episode}_upload_report.json`(+ 드라이브 `shorts-queue/rendered/`).
- 네이버 클립 `python -m studio.uploaders.naver_clip_uploader --spec docs/clip_specs/<이름>.json`(`--dry-run`·`--qa-only`·`--dump-form`(폼 DOM 덤프, 게시 안 함)): `--spec` 단독은 검토 화면에서 멈추고 `--publish` 는 `publish_allowed` 게이트(카테고리·커버 셀렉터 실측) 통과 시에만 `등록`. 구 `tools/naver_clip_uploader.py` 는 deprecated 래퍼. `AI 활용 설정` ON, `eye_checked`·STT(≥0.80) 필수, 하루 1편(우회 없음), 주문서에 `product_number` 금지, 게이트용 스펙 `"order"`. 로그인 풀리면 `clip_upload_blocked`(종료 2). 결과는 naver.me URL(`rendered/naver_clip_upload_report.json`).
- 블로그 `naver_blog_poster.py`: 프로필 `C:\point-bot\chrome_profile`(`--profile`/`NAVER_PROFILE`, 잠기면 `naver_profile_copy/`·커밋 금지), `--draft` 기본·`--publish`(전체공개·검색허용), `--dry-run`, `--watch [--once]`(`shorts-queue/blog_drafts/`). 원고는 JSON(`title·category·body·images[]·tags[]·mode`) 또는 머리말 마크다운, 리포트 `rendered/naver_blog_poster_report.json`. 본문 `{{link:URL}}`=링크 카드, `{{img:0}}`=이미지, 머리말 `category_no`. 로그인 풀리면 재시도 없이 `needs_login`(종료 2). 검수 `tools\naver_blog_verify.py URL…`, 배너 `tools\naver_blog_banner.py --image 배너.png [--no-apply]`.

## 품질 게이트 (`ai_gateway/quality_gate.py`)
- 제작 전 `check_shorts_order`: 평균 컷 >1.8초·첫 컷 >1.5초·AI 손 프롬프트(실사진 모드 제외)·지표/주제 2개 이상·첫 3초 훅 누락이면 FAIL → `rendered/gate_rejected_<id>.json`, 주문서 `failed/`.
- 업로드 전 `run_upload_gate` PASS 일 때만 업로드(아니면 `qc_failed`; 주문서 경로가 있으면 `number_ko.respace_tts_text` → `tts_text_override` 로 1회 자동 재렌더). 단독 `python -m ai_gateway.quality_gate --video x.mp4 --order 주문서.json`. `frame_audit`(해상도·검은 화면·여백·자막 잘림) + `audio_stt_audit`(유사도 ≥0.80·숫자 누락률 ≤20%, 문장별 숫자·단위, 음절 뭉개짐, 자막 타이밍 ±1초). 문제 컷 1개라도 있으면 불합격, 부분 재합성 최대 2회(미지원 렌더러는 중단), 실패 시 `{영상}_error_cuts.json`.
- 발음 사전 `studio/pipeline/pronunciation_dict.json`: 귀로 확인한 것만 옮긴다(후보 `output/qc/pronunciation_candidates.json`).
- 롱폼: `failed_cuts`·`scan_longform_frames`·`check_ui_overlap`, `STANDARDS.md` §12.
- 대본 말맛·음성 감수(#298): `studio/script_naturalness.py`(생성 단계 차단·렌더 단계 경고), `studio/audio_judge_gemini.py`(제미나이 무료 1콜, 실패는 skip), 규칙 `STANDARDS.md` §16. 끄기 `--no-natural`·`SHORTS_NATURAL=0`·`SHORTS_AUDIO_JUDGE=0`.

## 모델·라우팅 (`ai_gateway/`)
- 새 모델은 파이프라인이 아니라 `ai_gateway/registry.py` 에 1줄(라이선스·`commercial_ok`) → `python -m ai_gateway.bench --list`, 비교 `--publish`. 교체는 `routing_config.json` 만, 배정표 `python -m ai_gateway.router`(`ai_gateway/router.py`)·`POST /v1/route`.
- 대용량 모델 자동 다운로드 금지(`scripts\download_models.bat`·`download_audio_anima.bat` 는 사용자가 실행, curl URL 직접 조립 금지).
- 기본값: 실사 `z_image_turbo`, 카툰 `flux2_klein_4b`, 입말 `gemma4:12b`, JSON `qwen3.5:9b`, 내레이션 `qwen3_tts`→`edge_tts`(`speak()`, `tts_venv/`). Wan 미설치 시 켄번즈.
- 이미지 보정 payload: `"realism": "film_realism"`|`"deep_focus_realism"`, `"style": "webtoon_pro"`, `"hires_fix": true`, `"model": "anima"`|`"illustrious_xl"`.
- 라이선스: YuE2(비상업)는 수익 채널 BGM 금지. `external_studios/` 는 설치하지 않고 라이선스 확인 후 참고. `DASHSCOPE_API_KEY` 하드코딩 금지.
- 레퍼런스 분석(`studio_v2/rhythm_extractor.py`)은 내용이 아니라 리듬만 참고. 분석 도구 `tools\analyze_real_short.py URL… [--publish]`, `tools\kindhan_curriculum.py --publish`.


## 셀프테스트 목록
- 테스트(네트워크·GPU 불필요): `studio\.venv\Scripts\python.exe -m pytest tests`, 같은 파이썬으로 `tools\selftest_phase24.py`·`tools\selftest_phase23.py`·`econ_cartoon\selftest.py`·`tools\selftest_uploader.py`·`tools\selftest_naver_blog.py`·`tools\selftest_phase37.py`.

- 렌더 전 사전 검증(#296): 길이 `studio/preflight_audio_timing.py`, 표기/발음 분리 `studio/phonetic_normalizer.py`(기본 `safe`, `SHORTS_PHONETIC_MODE=off|safe|full`).
- 끄기: `--no-preflight`·`SHORTS_PREFLIGHT=0`, Edge 단어경계 `SHORTS_EDGE_WORDS=1`일 때만 수집.
- 설계·감리 문서: `docs/architecture/AUDIO_PRONUNCIATION_SHIFT_LEFT_20261214.md`

- 제품 쇼츠 합성 엔진(기본 Remotion `ProductShots`, `studio/pipeline/product_engine.py`): 롤백 `focus_short --engine ffmpeg`·주문서 `video_engine`·env `SHORTS_VIDEO_ENGINE`. 보고 `docs/reports/product_short_remotion_engine.md`.

- 블렌더(5.2.6) 스크립트 작성 전: `docs/reports/blender_5_2_node_recipes.md` 를 먼저 읽는다(노드명·소켓·조명 수치 검증본, 덤프 `scripts/blender_recipes/`).

## 경제 CNN 쇼츠 렌더 표준 (주열님 지시 2026-12-21)
- `K자형/나스닥` 표준 고정: 섹션(S1~S6) 6컷 그대로(문장 경계 분할·구도 변경 금지), `transition_frames=10`, 시안 props 의 연출·애니메이션 그대로(`static_numbers` 안 씀). 기준 스크립트 `scripts/render_ant_ndx_cnn_v4.py`. 임시 스크립트로 임의 변경하지 않는다.
