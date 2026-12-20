# Test·QA·Prod 3계 환경 + 시안↔오픈소스↔실사 매칭 점검 (2026-12-20, 읽기 전용)

범위: 파일·버전 조회만 했다. 설치·수정·발행 없음. 관련 주문 `#7881350525`(sm/ remotion 정렬, 커밋 99aed4a7)의 후속 점검.
"확인"은 이번에 직접 조회한 것, "추정"은 코드·문서에서 읽은 것이다.

## 1. 3계 환경 점검

| 항목 | Prod `D:\shorts-maker` (main 96b3ac9f) | QA `D:\shorts-maker-qa` (detached 733e494f) | Test |
|---|---|---|---|
| Remotion 프로젝트 `studio/fusion/remotion` | 4.0.550, node_modules 153개, echarts 6.1.0 설치 | package.json 있으나 **node_modules 없음**. 매니페스트에 **echarts·`still:news` 없음**(구버전) | **전용 worktree 없음**. `SM_ENV=test` 로 Prod 트리 공유 |
| `sm/engines/remotion` 매니페스트 | 4.0.550 / echarts 6.1.0 / three 0.187.0 / react 18.3.1 로 고정 | 미조회(구 커밋) | — |
| `sm/engines/remotion/node_modules` | **remotion 4.0.250 (127개)** → 매니페스트(4.0.550)와 **불일치** | 없음 | — |
| Python venv `studio/.venv` | 3.12.10, faster-whisper 1.2.1, scenedetect 0.7.3, opencv 5.1.0.95, pillow 13.0.0, yt-dlp 2026.11.23, edge-tts 7.4.2 | **venv 없음**(문서상 Prod 의 venv 를 절대경로로 빌려 씀) | 동일(Prod) |
| FFmpeg / Node | 시스템 전역 ffmpeg 9.1-full(gyan), node v24.14.0 | 같은 PC 전역 → 동일 | 동일 |
| 정션 | — | `shared_assets → D:\shared_assets` 하나뿐 | — |
| 코드 레인 worktree `D:\shorts-maker-code-lane` | **없음**(CLAUDE.md 는 있다고 전제) | — | — |
| InsightCharts | 어디에도 **패키지 없음**(node_modules·소스 grep 0건) | 없음 | 없음 |

### 불일치 요약 (심각도 순)
1. **코드 레인 worktree 부재**: `git worktree list` 에 main·qa 둘뿐. `_code_` task 가 갈 `D:\shorts-maker-code-lane` 이 없다. 워커가 자동 생성하는지 확인 필요(추정: 첫 실행 때 생성).
2. **QA 가 Prod 보다 한 커밋 뒤가 아니라 "옆"**: QA HEAD 733e494f 는 sm 후기 분류 커밋이고 Prod main 은 그 뒤다. QA 의 remotion package.json 에 echarts 가 없어 **QA 에서 StoryGenNews 스틸이 실패**한다(정렬 커밋 99aed4a7 미반영 또는 node_modules 미설치).
3. **QA node_modules 없음**: `npx remotion still` 불가. 4.0.550 을 다시 받지 말고 정션으로 공유 권장(아래).
4. **`sm/engines/remotion/node_modules` 4.0.250 잔재**: 매니페스트는 "실제 렌더는 studio/fusion/remotion" 이라 했으므로 이 폴더의 node_modules 는 렌더에 안 쓰인다. 그러나 `src/index.jsx` 가 4.0.250 으로 돌면 버전 혼선 위험. → 삭제하거나 정션으로 교체.
5. **InsightCharts**: 주문서가 언급했으나 실재하지 않는다. 현재 차트는 **echarts 6.1.0 단일**. 주문 의도가 echarts 인지 별도 라이브러리인지 주열님 확인 필요(코드는 건드리지 않음).
6. venv·ffmpeg·node 는 PC 전역/Prod 단일이라 3계 "동일"이 사실상 보장됨(대신 격리 안 됨).

### 동기화 방안 (적용은 하지 않음, 무컨펌 범위라 다음 주문에서 실행 가능)
- QA: `git -C D:\shorts-maker-qa checkout --detach main` 후 `mklink /J D:\shorts-maker-qa\studio\fusion\remotion\node_modules D:\shorts-maker\studio\fusion\remotion\node_modules` (Prod node_modules 정션 공유 → 버전 100% 동일, 디스크 0).
- Test: 별도 worktree 를 만들지 말고 `SM_ENV=test` 가 Prod 트리를 읽기 전용 공유한다는 점을 문서화(현 `remotion_still.ALLOWED_ENV=("test","qa")` 와 일치).
- `sm/engines/remotion/node_modules` 삭제 또는 위 정션으로 교체. 점검 스크립트 한 개(`tools/env_sync_check.py`: 3계 package.json 해시 + `remotion/package.json` version 비교, 불일치 시 exit 1)를 `quality_gate` 사전 단계에 추가 권장.
- 코드 레인 worktree 는 `git worktree add D:\shorts-maker-code-lane main` + 같은 방식의 `.venv`·node_modules 정션(CLAUDE.md: `.venv`·`.env` 없음 → 절대경로 사용).

## 2. 기존 오픈소스의 sm/ 연결 점검

| 오픈소스·자산 | 위치 | sm/ 연결 | 판정 |
|---|---|---|---|
| Remotion 4.0.550 + echarts 6.1.0 + three 0.187.0 | `studio/fusion/remotion` | `sm/engines/remotion_engine.py`·`remotion_still.py` 가 PROJECT 로 직접 지정 | 연결됨 |
| faster-whisper / Qwen3 강제정렬 | `studio/.venv`, `studio/pipeline/align.py` | `sm/plugins/voice_studio.py`, `sm/core/tts_cache.py` 경유(추정) | 연결됨 |
| edge-tts, Qwen TTS | `studio/.venv`, `tts_venv/` | `voice_studio.py` | 연결됨 |
| scenedetect, opencv | `studio/.venv` | `sm/analyzers/video_axes.py`(추정) | 부분: 실사 후보 컷 검증용으로는 **미연결** |
| yt-dlp·youtube-transcript-api | `video-analyzer/` | `sm/analyzers/hook_research.py`(추정) | 연결 추정 |
| `ai_gateway` (router·quality_gate·anti_ai_check·audio_mastering) | `ai_gateway/` | `sm/engines/gate.py` 는 ffprobe 규격만 보고 **ai_gateway.quality_gate 를 부르지 않는다** | **누락**: 이중 게이트 필요 |
| `studio/fusion/qa.py`·`props.py`·`storyboard.py` | `studio/fusion/` | `remotion_engine.py` 에서 props 연결 | 연결됨 |
| `tools/commons_search.py`(Wikimedia Commons, 라이선스·작가 메타 수집) | `tools/` | sm 미연결 | **누락**(실사 수집기로 바로 쓸 수 있음) |
| `studio/pipeline/external_clips.py`(워터마크 구역 크롭 검사) | `studio/pipeline/` | sm 미연결 | **누락**(불량 컷 거르기에 재사용) |
| `ai_gateway.audio_mastering` (loudnorm) | `ai_gateway/` | sm 미연결 | 누락(주간 OSS 보고의 -14 LUFS 점검과 연결) |

## 3. 시안 → 오픈소스 1:1 고정 매핑표

시안 계약서 `sian_contract.json`: `renderer=StoryGenNews`, `character_allowed=false`, 컷마다 `chart.type`·`real_media.slot/source` 필수(`sm/engines/gate.py:check_sian_contract`). 파일 자체는 저장소에 아직 없다(테스트 `tests/test_sm_sian_still_gate.py` 가 딕셔너리로 검증).

| 시안 요소 | 오픈소스(고정) | 실행 위치 | 산출·검증 |
|---|---|---|---|
| 레이아웃·모션 | Remotion 4.0.550 + React 18.3.1 (`StoryGenNews` composition) | `studio/fusion/remotion/src/storygenNews.ts` | `remotion still --frame` → 컷별 PNG |
| 차트 | ECharts 6.1.0 (SVG/Canvas 렌더, 컷당 1포인트) | `FusionVideo`/`StoryGenNews` 내부 | `chart.type` 비어 있으면 QA_FAILED |
| 3D 요소(건물·지도) | three 0.187.0 | `components/three3d/` | `3D_BUILDING_SPEC.md` 수치 준수 |
| 프리뷰(시안 확인) | Remotion `still` (SM_ENV test/qa 전용) + `studio/fusion/preview_html.py` | `sm/engines/remotion_still.py` | prod 환경 호출 시 PermissionError |
| 폰트 | `@remotion/fonts` 4.0.550 | `fonts.ts` | — |
| 음성 | Qwen TTS(1순위, `tts_venv`) / edge-tts 7.4.2(보조) + `normalize_tts_text`(숫자 한글 읽기) | `studio/pipeline/focus_short.make_voice` | `voice_info.json` 에 `tts_text` |
| 자막 타이밍 | Qwen3 강제정렬 → faster-whisper 1.2.1 → 비례 폴백 | `studio/pipeline/align.py` | 16자·초당 12자 규칙 |
| SFX | 로컬 `assets/sfx/plink/*.wav`(ding·pop·snap·whoosh) + FFmpeg 9.1 믹스 | 에셋 + ffmpeg | `ai_gateway/audio_mastering` loudnorm(-14 LUFS 권장) |
| 합성·인코딩 | FFmpeg 9.1 | 파이프라인 | `gate.check`: 1080x1920·3~60초·50MB |
| 실사 사진·영상 | Wikimedia Commons API / 외부 무료 클립 브리지(아래 §4) | `tools/commons_search.py`, `external_clips.py` | `real_media.source` 필수 |
| 컷 검출·품질 | scenedetect 0.7.3, opencv 5.1 | `studio/.venv` | 아래 §4 필터 |
| 캐릭터 | **금지**(`character_allowed=false`) | — | 계약서 검사 |

## 4. 사진·영상 매칭 설계 (대본 L1~L6)

현재 코드에서 **실제로 있는 것**: Wikimedia Commons 검색(라이선스·작가·페이지 URL 반환), 외부 클립 워터마크 크롭 검사. **없는 것**: Pexels·Pixabay·Openverse 등 다른 수집기, 얼굴·글자 깨짐 판정. 아래는 설계안이다(구현은 `fallback_coder` 로 다음 주문).

### 4-1. 줄별 검색 규칙
| 줄 | 역할 | 검색어 만들기 | 선호 소스 |
|---|---|---|---|
| L1 훅 | 숫자·혜택 한 장면 | 대본 명사 1~2개 + 장면 어휘(영문 변환은 로컬 LLM) | Commons 사진 → 없으면 Pexels 영상 |
| L2 문제·맥락 | 상황 설명 | 장소·사물 명사 | Commons/Openverse 사진 |
| L3 근거 수치 | 차트가 주인공 | 실사는 배경 1장 | Commons 사진(저채도로 깔기) |
| L4 대비·비교 | 두 대상 | 대상마다 1장, 같은 구도 | Commons |
| L5 행동 | 사용·사례 | 행위 명사 + "hands" 제외 | Pexels 영상(손 클로즈업 금지: `STANDARDS.md`) |
| L6 CTA | 마무리 | 실사 불필요, 로고·텍스트 카드 | 없음 |
공통: 줄당 후보 12개 → 필터 → 상위 1개 채택 + 대체 2개를 `real_media.alt` 로 보관. 같은 사진은 4컷 안에 재사용 금지(`assign_shots` 규칙 유지).

### 4-2. 수집기 우선순위 (모두 무료·키 없음 또는 무료 키)
1. Wikimedia Commons(현재 구현, 라이선스 메타 정확) 2. Openverse API(CC 통합 검색) 3. Pexels·Pixabay(상업 사용 가능, 무료 키 필요 — 주열님이 키 발급·`.env` 등록해야 함) 4. 외부 클립 브리지(Dreamina 등, 워터마크 크롭 전제).
라이선스 허용: CC0, CC BY, CC BY-SA(영상 속 크레딧 표기 시), Pexels/Pixabay 라이선스. 금지: NC·ND·"all rights reserved"·라이선스 불명.

### 4-3. 출처 표기
- `real_media.source` 에 `{provider, title, author, license, page_url}` 전부 기록. 하나라도 비면 `check_sian_contract` 가 "실사 누락"으로 QA_FAILED(현행 규칙은 `slot`·`source` 만 보므로, 4필드 검사로 **강화 필요**).
- 유튜브 설명란·블로그에 크레딧 자동 목록 생성(CC BY 요구). 영상 내 자막 표기는 CC BY-SA 일 때만.

### 4-4. 불량 컷 거르기 (순서대로, 하나라도 걸리면 탈락)
1. **해상도·비율**: 짧은 변 ≥1080, 크롭 후 9:16 에서 해상도 손실 없을 것(ffprobe).
2. **워터마크**: `external_clips.watermark_zones/check` 로 모서리 4구역 겹침 0% 가 되는 크롭만 허용. 구역 안에 고대비 글자 에지가 남으면 탈락(opencv 에지 밀도 임계값).
3. **글자 깨짐·과다 텍스트**: 이미지 속 글자 영역 비율이 높거나 OCR 신뢰도 낮은 글자가 다수면 탈락(로컬 OCR; 현재 저장소에 OCR 의존성 없음 → 추가 설치가 필요한 부분이므로 주열님 확인).
4. **얼굴**: 사람 얼굴 정면 클로즈업(화면 대비 15% 초과)은 초상권·AI 손/얼굴 규칙상 탈락. opencv Haar/DNN 로 검출 가능(추가 설치 없음).
5. **흐림·노이즈**: Laplacian 분산 임계값 미만 탈락. 영상은 scenedetect 로 컷 경계가 1.0초 이내로 잘리는 클립 제외.
6. **중복**: 이미 쓴 사진과 perceptual hash 근접(같은 소스 재사용)이면 탈락.
7. 모든 탈락 사유를 `work/<id>/media_reject.json` 에 남겨 재현 가능하게 한다.

## 5. 후속 제안 (주열님 결정 필요 3건)
1. QA·코드레인 정션 동기화를 무컨펌으로 실행해도 되는가(권장: 예, 디스크 0).
2. InsightCharts 가 실제 필요한가, 아니면 echarts 로 확정할 것인가.
3. Pexels/Pixabay 무료 키 발급 및 OCR 도구 추가 여부(없으면 Commons+Openverse+얼굴·흐림 필터만으로 시작).

## 6. 대본 분담·기승전결 규칙 복구 (주열님 지시 2026-12-20)
- 분담 고정: 무료 API·로컬 LLM 이 팩트·수치·3축 패턴으로 1차 초안 → 클로드는 최종 대본·시안 설계만(`sian_contract.json` `script_pipeline`).
- 훅: 첫 3초, `question/warning/contrast/number` 중 하나, 직전 편(`prev_hook_style`)과 중복 금지.
- 10초 내 맥락·갈등·대가(`setup`) 압축, 흐름은 `그런데(반전) → 그래서(인과)`, 단순 `그리고` 나열 금지.
- 컷마다 화면 속 차트·영상을 직접 설명하는 대본(`screen_ref`). 모두 `gate.check_sian_contract` 가 검사(위반 시 QA_FAILED).
