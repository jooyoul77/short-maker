# shorts-maker — 작업 규칙 (모든 코딩 AI 공통)

기준 문서(영상 작업 전에 읽는다):
- `BRAND_DESIGN_SYSTEM.md`: 색·자막·훅·배지·효과음·대본·제목의 단일 기준
- `STANDARDS.md`: 제작 전 1차 필터 기준선(첫 컷 0.6~1.2초·평균 0.9~1.7초, 1편=1개념, AI 손 클로즈업 금지, 1포인트 차트, 블로그 200자 1인칭)
- `docs/SCRIPT_HUMANIZER_RULES.md`: 대본 AI 티 빼기 5원칙(훅·7~12자 입말·생활 비유 1개·단점 1개·시그니처 마무리)
- docs/HUMANIZE_KR.md: 한국어 AI 티 제거(im-not-ai) 설치·보존 검수

- 코드 위치·호출 관계를 찾을 때는 grep 전수 탐색보다 Graphify 지도를 먼저 본다. 지도는 studio\graphify-out\graph.json · stats_longform\graphify-out\graph.json 이고, 그 폴더 안에서 graphify query "질문" --budget 600 · explain · path 로 묻는다. 사용법·갱신은 docs/GRAPHIFY.md.

## 공통
- 새 영상은 주문서 JSON(`shorts-queue\orders\`)만으로 만든다. 규칙을 바꾸면 코드(프리셋·템플릿)와 `BRAND_DESIGN_SYSTEM.md` 를 함께 고친다.
- TTS 대본의 가격·수량은 한글 읽기 + 단위 띄어쓰기(`이만 삼천팔백 원`). `focus_short.make_voice()` 가 `studio/pipeline/number_ko.py` `normalize_tts_text` 로 변환, `voice_info.json`·리포트에 `tts_text`. 사진 배분 `assign_shots`(전체 사용량 최소 + 4컷 재사용 금지, `photo_usage`·`photo_min_gap_cuts`).
- 대본: 짧은 구어체, AI 번역투(`~을 통해`·`~측면에서`·`~제공합니다`) 금지, CTA 는 "링크" 대신 "설명란·고정댓글", 영어 혼입 금지. 검수 `python -m ai_gateway.anti_ai_check "대본"` / `POST /v1/script/check`(`script_hook` 생성 시 자동).
- 제목: 숫자·혜택 후보 3개(`title_candidates`) → 1개 선택.
- 자막: 넷플릭스 한국어 지침(한 줄 16자 이내·가급적 한 줄, 줄 끝 마침표 없음, 초당 12자 이하).
- 텍스트 파일은 UTF-8(BOM 없이)로 읽고 쓴다. 워커의 클로드 서브프로세스는 `PYTHONUTF8=1`.

## 제품 쇼츠 (`product_short`)
- 가드 기본 `real_photo_mode: true` + `no_i2v: true` → `studio/pipeline/focus_short.py`: 실사진(없는 장면만 FLUX.2 klein 50mm 무인물·무손 `stills`, 보조 3~4장까지) + 줌/패닝·디테일 크롭 + `shot_plan` + 첫 컷 0.9~1.2초·평균 1.2~1.6초 + Qwen3-TTS 소희·마스터링(-14 LUFS) + `kinetic_subs` + `kitchen_snap`. `"real_photo_mode": false` 는 예전 I2V 방식.
- 단독 `python -m studio.pipeline.focus_short 주문서.json [--reuse] [--no-upload]`, 예시 `docs/orders/wrap_cutter_v1_real.json`·`product_frame_v1_test.json`, 규칙 `BRAND_DESIGN_SYSTEM.md` §6-3.
- 작동·조리·세척 장면은 I2V 대신 before→after 컷: `"before_after": [{"match": "그 문장"}]` 또는 씬 `"mode": "before_after"`/`"action_type": "mechanical"`(0.7~0.9초 교차 + `snap`). Wan/LTX 는 물리 인과를 뭉갠다.
- 배지: 이미지 id `before*`/`after*` → `BEFORE`/`AFTER`(노랑=AFTER), 스펙 `"badges": {"before","after","spec"}`(훅 뒤). 둘 다 있으면 마지막 3초(`compare_sec`) `BEFORE vs AFTER` 분할(`"compare": false` 로 끔, `"compare": {"before","after"}` 로 지정). 코드 `apply_compare`·`badge_overlays`.
- 외부 클립: 드라이브 `shorts-queue/clips/` + `"external_clips": [{"id","path"}]` + `shot_plan` 에 id → `studio/pipeline/external_clips.py` 워터마크 크롭(가로=가운데 9:16, 3:4=하단 6.5%·좌상단 피한 9:16 또는 `"crop": "585:1040:85:0"`, 9:16=각 변 6%, 회전 메타 반영).
- 실사진 모드: `"reference_images": [...]` 면 AI 제품 생성·I2V·RIFE 없이 9:16 맞춤(흐린 배경) + Ken Burns + 리듬 컷(훅 0.9~1.2초·본문 1.2~1.6초, 2컷마다 `kitchen_snap`). 코드 `studio/pipeline/real_photo.py`, §6-2, 리듬 `ai_gateway/presets/coupang_rhythm.json`(`tools\coupang_rhythm.py --extract --verify [--publish]`).

## 경제·통계 채널
- 카툰: `econ_cartoon\episodes\<id>.json` 만 바꿔 `econ_cartoon/render.py --ep <id>`(`--preview-only` 먼저). FLUX 그림에 글자·숫자 금지(한글은 Pillow/ASS). 새 주문서는 `"layout": "fullbleed"`(기존 `"classic"`) + 씬마다 `"cuts"`(또는 `"split"`, 컷당 강조 2개 이하) 50초 8~10컷, `BRAND_DESIGN_SYSTEM.md` §15. 차트 효과음·BGM 시험 빌드 `--variant v2`.
- 앵커 PIP 기본 ON(`vtuber_overlay` `pip=True`, `--no-vtuber`/`"vtuber": false` 로 끔), TTS 말속도 `ECON_TTS_SPEED=1.17`(1.2 초과 금지), `STANDARDS.md` §11. 검증 `tools\vtuber_pip_test.py`.
- 통계 롱폼: `python -m stats_longform.longform_render [--reuse] [--only-chapters ch5] [--no-upload]`. I2V 없음. 숫자는 국가데이터처 발표 FACTS 만(`check_numbers`). `facts/<에피소드>/research_facts.json` 이 없거나 근거 밖 숫자면 렌더 중단(`ai_gateway/fact_check.py`).

## 업로드
- 유튜브 `youtube_uploader.py`(`*_final.mp4` + `*_meta.txt` 의 `[제목]·[설명]·[고정댓글]`, 게이트용 `--order`/`--script`/`--qc-landscape`): 집 PC 프로필 `chrome_youtube_profile/`(커밋 금지), 최초 `--login-check`, 시험 `--dry-run`. 로그인 풀림·2단계 인증이면 재시도 없이 `needs_login`. 리포트 `rendered/{episode}_upload_report.json`(+ 드라이브 `shorts-queue/rendered/`).
- 네이버 클립 `python -m studio.uploaders.naver_clip_uploader --spec docs/clip_specs/<이름>.json`(`--dry-run`·`--qa-only`): `AI 활용 설정` ON, `eye_checked`·STT(≥0.80) 필수, 하루 1편(우회 없음), 주문서에 `product_number` 금지, 게이트용 스펙 `"order"`. 로그인 풀리면 `clip_upload_blocked`(종료 2). 결과는 naver.me URL(`rendered/naver_clip_upload_report.json`).
- 블로그 `naver_blog_poster.py`: 프로필 `C:\point-bot\chrome_profile`(`--profile`/`NAVER_PROFILE`, 잠기면 `naver_profile_copy/`·커밋 금지), `--draft` 기본·`--publish`(전체공개·검색허용), `--dry-run`, `--watch [--once]`(`shorts-queue/blog_drafts/`). 원고는 JSON(`title·category·body·images[]·tags[]·mode`) 또는 머리말 마크다운, 리포트 `rendered/naver_blog_poster_report.json`. 본문 `{{link:URL}}`=링크 카드, `{{img:0}}`=이미지, 머리말 `category_no`. 로그인 풀리면 재시도 없이 `needs_login`(종료 2). 검수 `tools\naver_blog_verify.py URL…`, 배너 `tools\naver_blog_banner.py --image 배너.png [--no-apply]`.

## 품질 게이트 (`ai_gateway/quality_gate.py`)
- 제작 전 `check_shorts_order`: 평균 컷 >1.8초·첫 컷 >1.5초·AI 손 프롬프트(실사진 모드 제외)·지표/주제 2개 이상·첫 3초 훅 누락이면 FAIL → `rendered/gate_rejected_<id>.json`, 주문서 `failed/`.
- 업로드 전 `run_upload_gate` PASS 일 때만 업로드(아니면 `qc_failed`; 주문서 경로가 있으면 `number_ko.respace_tts_text` → `tts_text_override` 로 1회 자동 재렌더). 단독 `python -m ai_gateway.quality_gate --video x.mp4 --order 주문서.json`. `frame_audit`(해상도·검은 화면·여백·자막 잘림) + `audio_stt_audit`(유사도 ≥0.80·숫자 누락률 ≤20%, 문장별 숫자·단위, 음절 뭉개짐, 자막 타이밍 ±1초). 문제 컷 1개라도 있으면 불합격, 부분 재합성 최대 2회(미지원 렌더러는 중단), 실패 시 `{영상}_error_cuts.json`.
- 발음 사전 `studio/pipeline/pronunciation_dict.json`: 귀로 확인한 것만 옮긴다(후보 `output/qc/pronunciation_candidates.json`).
- 롱폼: `failed_cuts`·`scan_longform_frames`·`check_ui_overlap`, `STANDARDS.md` §12.

## 모델·라우팅 (`ai_gateway/`)
- 새 모델은 파이프라인이 아니라 `ai_gateway/registry.py` 에 1줄(라이선스·`commercial_ok`) → `python -m ai_gateway.bench --list`, 비교 `--publish`. 교체는 `routing_config.json` 만, 배정표 `python -m ai_gateway.router`(`ai_gateway/router.py`)·`POST /v1/route`.
- 대용량 모델 자동 다운로드 금지(`scripts\download_models.bat`·`download_audio_anima.bat` 는 사용자가 실행, curl URL 직접 조립 금지).
- 기본값: 실사 `z_image_turbo`, 카툰 `flux2_klein_4b`, 입말 `gemma4:12b`, JSON `qwen3.5:9b`, 내레이션 `qwen3_tts`→`edge_tts`(`speak()`, `tts_venv/`). Wan 미설치 시 켄번즈.
- 이미지 보정 payload: `"realism": "film_realism"`|`"deep_focus_realism"`, `"style": "webtoon_pro"`, `"hires_fix": true`, `"model": "anima"`|`"illustrious_xl"`.
- 라이선스: YuE2(비상업)는 수익 채널 BGM 금지. `external_studios/` 는 설치하지 않고 라이선스 확인 후 참고. `DASHSCOPE_API_KEY` 하드코딩 금지.
- 레퍼런스 분석(`studio_v2/rhythm_extractor.py`)은 내용이 아니라 리듬만 참고. 분석 도구 `tools\analyze_real_short.py URL… [--publish]`, `tools\kindhan_curriculum.py --publish`.

## cozy_lofi
- `cozy_lofi/voxel_attic.py preview|full|selftest`, `cozy_lofi/stargaze_episode.py preflight|preview|full|selftest`, 규칙 `cozy_lofi/README.md`.

## 워커·테스트·비밀
- 무인 워커 `studio/worker.py` `--model`: 일반 task `sonnet`(`CLAUDE_BRIDGE_MODEL`), `light` task `haiku`(`CLAUDE_BRIDGE_LIGHT_MODEL`, 불가 시 일반 모델). 턴 상한 `CLAUDE_MAX_TURNS`=50·`CLAUDE_LIGHT_MAX_TURNS`=15. `CLAUDE_BRIDGE_ARGS` 를 주면 인자를 통째로 대체. 진척률 `shorts-queue/rendered/progress.json`(`check_progress.bat`).
- 테스트(네트워크·GPU 불필요): `studio\.venv\Scripts\python.exe -m pytest tests`, 같은 파이썬으로 `tools\selftest_phase24.py`·`tools\selftest_phase23.py`·`econ_cartoon\selftest.py`·`tools\selftest_uploader.py`·`tools\selftest_naver_blog.py`·`tools\selftest_phase37.py`.
- 비밀·커밋 금지: `studio/.env`, `chrome_youtube_profile/`, `models_*`, `tts_venv/`, `external_studios/`, `kits/`, 토큰 파일. 값 출력 금지.

과거 경위·실험 수치: `docs/CLAUDE_HISTORY.md`
**작업 완료 보고는 3줄 이내 쉬운 한국어로 요약한다** (긴 코드·학술 용어 설명 생략).
