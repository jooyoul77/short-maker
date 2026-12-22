# H3 식 이미지 처리·비주얼 검수 — 얇은 이식 계획 (1장)

작성 2026-12-22 · 설계·비교표만(구현·유료 API·Prod 변경 없음) · 선행 UrBackup·Bareos+ReaR 는 커밋상 완료로 확인.
전제: H3 모델 자체는 한국 상업 이용 제한으로 제외(`401_free_llm_advisory_prompt.md`). **기법 아이디어만** 차용하고 전부 로컬 OpenCV·Pillow·ffmpeg + `gemini-3.5-flash-lite`(무료 쿼터)·로컬 qwen3-vl:8b(`376_ref_vision_design.md`)로 만든다.
교차 검토 상태: 이 문서는 클로드 단독 초안이다. Groq·Gemini·로컬 LLM 의견 수합은 아직 안 돌렸다(§4 에 칸만 둠).

## 1. 즉시 이식 TOP 5
| # | 기법 | 어디에 붙일지 | 구현 시간 | 토큰 비용 |
|---|---|---|---|---|
| 1 | **글자 겹침·여백·색상 대비 게이트** — 렌더 프레임을 샘플링(컷당 1장)해 자막 박스와 피사체/다른 텍스트 bbox 겹침, 안전영역(위 25%·아래 UI) 침범, 자막-배경 WCAG 대비(≥4.5) 계산. 모호할 때만 비전 1회 | `ai_gateway/quality_gate.py` 에 `check_frame_layout(frames)` 추가, `blog_auto/images.py` 카드·`contact_sheet` 결과에도 호출 | 3~4h | 0원(규칙은 순수 Pillow·numpy, 비전은 예외 시 flash-lite) |
| 2 | **가짜 이미지·환각 차단** — AI 생성컷 대비 실사 컷: (a) 손·글자·로고 깨짐 비전 질의 1문항(예/아니오), (b) 상품컷은 원본 사진과 pHash·ORB 매칭으로 "다른 제품" 차단 | `quality_gate.py`(기존 `check_hands` 의 후단 실검수) + `blog_auto/parity.py`·`checks.py` 이미지 슬롯 | 4~5h | 저비용(컷당 flash-lite 1콜, 로컬 qwen3-vl 폴백 시 0원) |
| 3 | **썸네일·시안 자동 점수화** — 얼굴/피사체 크기, 텍스트 대비, 라플라시안 선명도, 색 수, 중심 쏠림을 0~100 점수로, 후보 3~4장 중 1등 선택. 비전 감상은 `reason` 한 줄만 | 시안은 `scripts/shotkit_sian_html.py`, 커버는 `tools/preview_copy.py` 앞단, `title_candidates` 와 짝 | 3h | 0원(점수는 로컬), 선택 이유만 저비용 |
| 4 | **B-roll 자동 선별** — 후보 클립/스틸에서 키프레임 추출→ 흔들림·블러·워터마크·중복(pHash 거리) 제거→ 대본 컷 의도와 임베딩/비전 일치도로 순위 | `studio/pipeline/focus_short.assign_shots`(이미 사용량 최소·4컷 재사용 금지) 앞에 후보 필터로, `ref_vision.extract_keyframes` 재사용 | 5~6h | 0~저비용(필터는 로컬, 일치도는 배치 1콜) |
| 5 | **MBuild 4방향 검수 루프** — Blender 렌더를 정면·좌·우·위 4장 스틸로 뽑아 3D 점검표(`3D_BUILDING_SPEC.md`: 창 비율·층 Array·유리·옥탑)와 비전 대조, 실패 항목만 수정 지시로 되돌림(최대 2회) | `scripts/mbuild_pilot_scene.py` 뒤 `--still N` 재사용, 결과는 `docs/skills/mbuild-3d-scene` 점검표에 연결 | 4h | 저비용(4장 1콜 × 최대 2회, 무료 쿼터 내) |

공통 규칙: 비전 호출은 규칙 게이트 통과 후 의심 건에만, 컷당 1콜·배치 우선. 실패는 조용히 PASS 가 아니라 `warn` 으로 남긴다(게이트가 거짓 PASS 를 내면 안 된다).

## 2. 과감히 버릴 것
- H3 모델 자체·유료 비전/영상 API: 상업 제한·유료. 
- 영상 전체 프레임별 비전 판독(8컷 키프레임 샘플로 충분, 토큰 낭비).
- 생성형 업스케일·인페인팅 후처리(ComfyUI Wan2.2 재생성 비용, GPU 렌더와 충돌).
- 별도 임베딩 서버·벡터DB(B-roll 은 pHash+샘플 비전이면 충분).
- 자동 얼굴 교정·스타일 전이(`STANDARDS.md` 의 AI 손/얼굴 클로즈업 금지와 중복·충돌).
- Remotion/ECharts 쪽 별도 시각 회귀 도구 신설(Playwright 스크린샷 + 항목 1 로 대체).
- 자체 미학 점수 모델 학습(규칙 점수 + 사람 최종 1탭으로 충분).

## 3. 12/23~12/24 추천 실행 순서 (2일)
**12/23 (구현은 무료 체인 `fallback_coder`, 클로드는 스펙·테스트 계약만)**
1. 오전: `blog_auto 6단` — 항목 2(이미지 슬롯 가짜·불일치 차단)와 항목 1 을 `images.py` 출력 검수로 같이 연결(같은 파일 군이라 한 번에).
2. 오후: `voice_studio` 는 이미지 무관 → 건드리지 않고 병렬 대기. 대신 `quality_gate` 에 항목 1·3 의 순수 함수만 추가(테스트 `tests/test_frame_gate.py`).
3. 저녁: `Prod 승격` 전 점검 — 새 게이트는 **warn 모드**로만 넣고 PASS/FAIL 판정에는 12/24 이후 반영(Prod 동작 불변).

**12/24**
4. 오전: `MBuild 1호기` — 항목 5 의 4방향 스틸 + 점검표 대조(1호기 건물 1개로만 검증).
5. 오후: `주간 롱폼` — 항목 4(B-roll 필터)를 롱폼 후보 클립에 시험, 항목 3 으로 롱폼 썸네일 점수화.
6. 마감: warn→fail 승격 여부를 샘플 10편 결과로 판단, 관련 pytest 1~2개 파일만 실행, 커밋·푸시(`tools/git_push_locked.py`).

리스크: 비전 무료 쿼터 소진 → 로컬 qwen3-vl 폴백(GPU 렌더 유휴 확인 후). 대비·겹침 규칙의 오탐 → 처음 2일은 warn 만.

## 4. 교차 검토 칸(미수합)
| 검토자 | 의견 | 상태 |
|---|---|---|
| gemini-3.5-flash-lite | - | 미실행 |
| Groq | - | 미실행 |
| 로컬 LLM | - | 미실행 |
