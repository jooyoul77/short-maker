# shorts-maker — 작업 규칙 (Claude Code · 안티그래비티 등 모든 코딩 AI 공통)

- 쇼츠의 색·자막·훅·배지·효과음·대본·제목 규칙은 **`BRAND_DESIGN_SYSTEM.md`** 가 단일 기준이다. 영상 관련 작업 전에 먼저 읽는다.
- 영상을 매번 코딩하지 않는다: 새 영상은 주문서 JSON(`shorts-queue\orders\`)만으로 만든다. 규칙을 바꿀 때는 코드(프리셋·템플릿)와 `BRAND_DESIGN_SYSTEM.md` 를 함께 고친다.
- 대본: 짧은 구어체, AI 번역투(`~을 통해`, `~측면에서`, `~제공합니다`) 금지, CTA 는 "링크" 대신 "설명란·고정댓글", 영어 혼입 금지.
- 대본 AI 티 빼기 5원칙(훅·7~12자 입말·생활 비유 1개·단점 1개·시그니처 마무리): `docs/SCRIPT_HUMANIZER_RULES.md`. 검수 `python -m ai_gateway.anti_ai_check "대본"` / `POST /v1/script/check`, `script_hook` 생성 시 자동 삽입·검수.
- 제목: 숫자/혜택이 들어간 후보 3개 → 1개 선택 (`title_candidates`).
- 자막: 넷플릭스 한국어 지침(한 줄 16자 이내·가급적 한 줄·줄 끝 마침표 없음·초당 12자 이하).
- 장면(`product_short`): **기계 작동·조리 변화·세척 결과 장면은 억지 I2V 대신 `before → after` 빠른 컷 전환을 사용한다** (주문서 `"before_after": [{"match": "그 문장"}]` 또는 씬 `"mode": "before_after"`/`"action_type": "mechanical"`, 0.7~0.9초 교차 + 전환마다 `snap`). Wan/LTX I2V 는 '당기면 다져진다·거품으로 변한다' 같은 물리 인과를 만들면 뭉개진다.
- 경제 카툰 쇼츠(`econ_cartoon/`): 주문서 `econ_cartoon\episodes\<id>.json` 1개만 바꿔 `econ_cartoon\render.py --ep <id>` (먼저 `--preview-only` 로 씬 1 대표 컷 확인). FLUX 그림에는 글자·숫자를 넣지 않고 한글은 전부 Pillow/ASS 로 합성한다. 지표 차트는 왼쪽→오른쪽 그려지는 애니메이션 + 효과음·BGM 자동(시험 빌드 `--variant v2`). 새 주문서는 9:16 풀스크린(`"layout": "fullbleed"`, 기본) + 씬마다 `"cuts"`(세로 컷 또는 `"split"` 웹툰 2컷, 한 컷 강조 2개 이하)로 50초 8~10컷을 만든다 (기존 주문서는 `"classic"`). 규칙은 `BRAND_DESIGN_SYSTEM.md` §15.
- 유튜브 업로드(`youtube_uploader.py`): 집 PC 전용 크롬 프로필(`chrome_youtube_profile/`, 커밋 금지)로 `*_final.mp4` + `*_meta.txt` 의 `[제목]·[설명]·[고정댓글]` 을 올린다. 최초 1회 `--login-check`, 시험은 `--dry-run`. 로그인 풀림·2단계 인증이면 재시도하지 않고 `needs_login` 리포트만 남긴다. 결과는 `rendered/{episode}_upload_report.json`(+ 드라이브 `shorts-queue/rendered/`).
- 새 AI 모델 시험(`ai_gateway/`): 파이프라인 코드를 고치지 말고 `ai_gateway\registry.py` 에 모델 1줄(라이선스·`commercial_ok` 포함) 추가 → `python -m ai_gateway.bench --list` 로 설치 확인 → `python -m ai_gateway.bench --publish` 로 같은 시드·프롬프트 비교(`output/bench/bench_report.json`·`bench_grid.png`). 대용량 모델 자동 다운로드 금지.
- 역할별 모델 배정(`ai_gateway/router.py`): 작업 성격(`script_hook`·`structured_json`·`image_product`·`image_cartoon`·`video_motion`)만 주면 `routing_config.json` 규칙으로 설치된 모델을 고른다. 모델 교체는 코드가 아니라 `routing_config.json`(chain·upgrade 스위치)만 고친다. `python -m ai_gateway.router` 로 배정표 확인, 서버는 `POST /v1/route`. Wan 2.2 5B 는 미설치 시 켄번즈 폴백.
- 외부 숏필름 스튜디오(`external_studios/`, 커밋 금지): hildegard·opsis·shotforge 는 clone 만 해 두고 우리 venv·ComfyUI 에 설치하지 않는다. 점검표 `python -m ai_gateway.external_audit --publish`. 재사용은 라이선스대로(hildegard 는 `presets/`·`comfy-nodes/` 만 Apache-2.0, 앱은 AGPL / opsis 는 Apache-2.0 / shotforge 는 라이선스 없음 → 참고만). 카메라·조명·렌즈 프리셋은 `ai_gateway/presets/camera_presets.json`(`compose_prompt(id, subject)`). 모델은 사용자가 `scripts\download_models.bat` 더블클릭으로 직접 받는다(Wan 2.2 5B·FLUX.2 klein 4B·Z-Image Turbo, sha256 검사, `-DryRun` 시험).
- 컷 리듬 분석(`studio_v2/rhythm_extractor.py`): 로컬 MP4 → `rhythm_blueprint_v1` JSON(컷 길이·3초 훅 전환·구도·오디오 피크·자막 호흡). 레퍼런스는 내용이 아니라 리듬만 참고한다.
- 테스트: `studio\.venv\Scripts\python.exe -m pytest tests` (test_ai_gateway·test_studio_v2·test_camera_presets·test_anti_ai_check) + `studio\.venv\Scripts\python.exe tools\selftest_phase24.py` + `tools\selftest_phase23.py` + `econ_cartoon\selftest.py` + `tools\selftest_uploader.py` + `tools\selftest_phase37.py` (네트워크·GPU 불필요).
- 비밀: `studio/.env`(GEMINI_API_KEY 등)는 커밋·출력 금지.
- **작업 완료 보고는 3줄 이내 쉬운 한국어로 요약한다** (긴 코드·학술 용어 설명 생략).
