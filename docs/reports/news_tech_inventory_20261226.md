# 뉴스 활용 가능 기술 전수 목록 (2026-12-26)

> 범위: 차트·모션·영상·3D·음성·게이트. 실제 파일 경로 기준으로 확인한 것만 적었다.
> 확인 방식: 파일 존재와 docstring/주석 머리말 확인. **렌더 실행으로 재검증한 것은 아님**이라 "바로 사용 가능"은 "코드가 있고 문서상 쓰인 적 있음"을 뜻한다.
> 상태: 바로 사용 가능 / 수정 필요 / 미검증

## 1. 차트·데이터 시각화

| 분류 | 기술/컴포넌트 | 실제 파일 경로 | 뉴스 활용처 | 상태 |
|---|---|---|---|---|
| 차트 | ECharts SSR(Remotion, 프레임별 SVG, 축 눈금 없음) | `studio/fusion/remotion/src/components/echartsSsr.tsx` | 컷당 1포인트 차트, 막대·선 등 | 바로 사용 가능 |
| 차트 | ECharts v2 정적 변형 차트(Bloomberg 절제 팔레트, 출처 필수) | `studio/charts/echarts_v2.py`, `tools/vendor/echarts.min.js`, `tools/variant_charts_sheet_v2.py` | 시안·썸네일·정적 컷 | 바로 사용 가능 |
| 차트 | 변형 차트 5종(순수 SVG, 800x600) | `studio/charts/variant_charts.py`, `docs/specs/econ_variant_charts.md`, `tools/variant_charts_sheet.py`, `assets/variant_charts_samples/` | 경제 쇼츠 변형 차트 | 바로 사용 가능 |
| 차트 | 실측 시각화: gauge(상승 델타)·area(일별 선+핀)·weekly(주간 막대)·curve(수익률 곡선) | `.../components/NewsDataViz.tsx` | 금리·지수 뉴스 실측 그래프 | 바로 사용 가능 |
| 차트 | 뉴스판 차트 카드(컷당 1차트, 축 숫자 없음, 값 라벨·출처) | `.../components/StoryGenNewsChart.tsx` | StoryGenNews 컷 내 차트 | 바로 사용 가능 |
| 차트 | 실측 차트 패널 | `.../components/RealChartPanel.tsx` | 실데이터 패널 | 미검증(머리말 설명 없음) |
| 차트 | 선 드로잉(우하향 폴리라인, 머리점 추적) | `.../components/GraphLine.tsx` | 하락·추이 강조 | 바로 사용 가능 |
| 차트 | 타임라인 패널 | `.../components/TimelinePanel.tsx` | 사건 경과 | 미검증 |
| 차트 | 비교표 / 분할 비교 | `.../components/CompareTable.tsx`, `SplitCompare.tsx` | 전후·A vs B | 미검증 |
| 차트 | 다이어그램 | `.../components/Diagram.tsx` | 구조·흐름 설명 | 미검증 |
| 차트 | 숫자 스탯 행(카운트업류) | `.../components/NewsStatRow.tsx` | 핵심 수치 나열 | 미검증 |
| 차트 | matplotlib 프레임 시퀀스: bars·donut·gauge·line·kpis (1920x1080) | `stats_longform/chart_animator.py` | 롱폼 통계 차트 | 바로 사용 가능(롱폼용, 9:16 쇼츠는 수정 필요) |
| 차트 | 롱폼 카드·빅넘버·KPI 타일·스파크 막대(PIL) | `studio/pipeline/cards.py` | 롱폼 카드 | 바로 사용 가능 |
| 차트 | 그래프 컷 삽입 | `stats_longform/graph_cut_insert.py` | 롱폼에 그래프 삽입 | 미검증 |
| 차트 | 3D 경제 차트(Three.js 스테이지) | `studio/fusion/remotion/src/three3d/EconStage3D.tsx`, `Econ3DVideo.tsx`(`Econ3D` 컴포지션), `docs/specs/394_three3d_econ_chart.md` | 3D 막대·디오라마형 지표 | 수정 필요(1920x1080 240프레임 고정) |
| 차트 | **LayerRevealChart** | 설계 문서만: `docs/reports/chart_apply_plan_20261225.md` §2. `.tsx` 파일 없음 | 레이어 순차 공개 차트 | **미구현**(제안 위치 `components/LayerRevealChart.tsx`) |

## 2. 영상·모션·레이아웃/템플릿

| 분류 | 기술/컴포넌트 | 실제 파일 경로 | 뉴스 활용처 | 상태 |
|---|---|---|---|---|
| Remotion | StoryGenNews 뉴스판 렌더(떨림 없음, 씬 1개=1회 렌더) | `studio/fusion/remotion/src/components/StoryGenNews.tsx`, `src/storygenNews.ts`, `econ_cartoon/news_engine.py`, `scripts/news_bridge_to_html.py` | 경제 쇼츠 기본 엔진 | 바로 사용 가능 |
| Remotion | CNN 스킨(레드/화이트/딥네이비, 로어서드·티커) | `.../components/StoryGenNewsCnn.tsx` | 방송 뉴스 포맷 | 바로 사용 가능 |
| Remotion | 뉴스 부품: Ticker·Chiron·Panel·Headline·Frame·Rail | `.../components/NewsTicker.tsx`, `NewsChiron.tsx`, `NewsPanel.tsx`, `Headline.tsx`, `Frame.tsx`, `Rail.tsx` | 하단 바·속보 띠·헤드라인 | 바로 사용 가능 |
| Remotion | 기사 하이라이트(형광펜) / 마커 붓칠 | `.../components/ArticleHighlight.tsx`, `MarkerSwipe.tsx` | 기사 인용 강조 | 바로 사용 가능 |
| Remotion | 앵커 캐릭터(포즈 4종 + 깜빡임) | `.../components/Anchor.tsx`, `public/anchor/{explain,question,relief,warn}.png` | 앵커 진행 | 바로 사용 가능 |
| Remotion | 컴포지션: `FusionVideo`, `Econ3D`, `StoryGenNews`, `ProductShots` | `.../src/Root.tsx`, `FusionVideo.tsx`, `ProductShots.tsx` | 템플릿 진입점 | 바로 사용 가능 |
| 파이프 | Fusion 파이프라인(스토리보드·props·QA·GPU·미리보기 HTML) | `studio/fusion/{storyboard,props,render,qa,facts,assets,gpu,preview_html}.py`, `docs/specs/364_news_layout.md`, `spec_368_news_blocks.md`, `storyboard_364_fusion_news.json` | 뉴스 컷 자동 조립 | 바로 사용 가능 |
| 파이프 | 2단 로어서드·이슈 뱃지·L1/L5 프레임 합성(RGBA) | `studio/pipeline/news_frame.py` | 롱폼/뉴스 프레임 | 바로 사용 가능 |
| ffmpeg | 렌더·전환·xfade·자막 합성·오버레이 | `studio/pipeline/{ffmpeg,render,overlay,scenes}.py`, `econ_cartoon/render.py`(`final_mux`) | 최종 합성 | 바로 사용 가능 |
| ffmpeg | PIP/비포-애프터 빠른 컷 전환 | `studio/pipeline/before_after.py` | 전후 대비 | 바로 사용 가능 |
| 자막 | 동적 강조 자막(말하는 어절 옐로+팝업, .ass) | `ai_gateway/kinetic_subs.py` | 자막 연출 | 바로 사용 가능 |
| 자막 | 숫자·핵심어 색 강조 ASS 태그 | `studio/pipeline/highlight.py` | 숫자 강조 | 바로 사용 가능 |
| 자막 | 단어 정렬(whisper/qwen) | `studio/pipeline/align.py`, `align_qwen.py`, `edge_words.py` | 싱크 | 바로 사용 가능 |
| 컷 | `transition_frames`(컷 전환 프레임, 경제 CNN 표준 10프레임) | `docs/reports/chart_apply_plan_20261225.md`, props 계약 | 컷 전환 | 바로 사용 가능 |
| 영상 | 이미지→영상 I2V(ComfyUI 래퍼) + RIFE 보간 24→60fps | `studio/pipeline/i2v.py`, `tools/comfy_i2v.py`, `studio/pipeline/interp.py`, `tools/comfy_rife.py` | 정지 컷 생동감 | 수정 필요(GPU 유휴 확인 필요) |
| 영상 | 업스케일 4x-UltraSharp/Real-ESRGAN + 마지막 프레임 추출 | `studio/pipeline/upscale.py`, `tools/selftest_upscale_mock_comfy.py` | 저화질 사진 개선 | 바로 사용 가능 |
| 영상 | 실제 사진 모드(AI 새로 그리지 않음) | `studio/pipeline/real_photo.py` | 실제 장소·인물 사진 컷 | 바로 사용 가능 |
| 영상 | 컷 사진 배분(재사용 최소·4컷 금지) | `studio/pipeline/focus_short.py` `assign_shots` | 사진 배분 | 바로 사용 가능 |
| 템플릿 | 뉴스 템플릿 5종 시트 | `scripts/make_news_templates_5_sheet.py`, `studio/templates/overlay`, `product_short.json` | 시안 비교 | 미검증 |
| 레이아웃 | `layouts.py`(롱폼 L1~L5) | `stats_longform/layouts.py`, `thumb_template.py` | 롱폼 레이아웃 | 바로 사용 가능 |

## 3. 3D·이미지·배경

| 분류 | 기술/컴포넌트 | 실제 파일 경로 | 뉴스 활용처 | 상태 |
|---|---|---|---|---|
| Blender | blender_kit 코어: schema·events·extensions·guard·judge(gemma4 비전 심판)·qa_gate·qa_measure·visual_analyzer·nodekit | `studio/blender_kit/*.py`, `studio/blender_kit/data/{acceptance.yaml,blender_node_schema.json,extensions.json}` | 3D 건물·디오라마 품질 검증 | 바로 사용 가능 |
| Blender | nodekit 라이브러리 6모듈(curve·materials·motion·post·scatter·shapes) | `studio/blender_kit/vendor/nodekit_skill/library/` | 절차적 3D 지오메트리 | 바로 사용 가능 |
| Blender | nodekit 템플릿 5종(curve_fence·growth_sim·parametric_house·surface_scatter·wind_bunting) | `studio/blender_kit/vendor/nodekit_skill/templates/` | 집·울타리·성장 시뮬 | 바로 사용 가능 |
| Blender | 레시피 TOP 15 | `scripts/blender_recipes/{dump,verify}_recipes.py`, 스킬 `blender-chanok-recipes` | 쿠션·재질·조명 | 미검증 |
| Blender | 비평 루프 / ghibli 카드 | `scripts/blender_critic_loop.py`, `scripts/ghibli_card_blender.py` | 렌더 자동 개선 | 미검증 |
| Blender | 3D 규격 | `3D_BUILDING_SPEC.md`, `docs/reports/426_3d_diorama_rate_report.md`, `427_3d_diorama_v3_report.md` | 금리 디오라마 | 바로 사용 가능 |
| OSM | 여의도 실건물 OSM 추출·도로·시티블록 설치 | `scripts/three3d_osm_yeouido_fetch.py`, `three3d_osm_yeouido_roads.py`, `three3d_osm_city_block_install.py` | 실제 지형 기반 도시 3D | 수정 필요(여의도 1곳만) |
| ComfyUI | 로컬 ComfyUI I2V·RIFE | `tools/comfy_i2v.py`, `tools/comfy_rife.py` | 이미지 생성·영상화 | 수정 필요 |
| 에셋 | 고정 에셋 킷(캐릭터·세트장·소품 바이블) | `assets/studio_kit/`, `studio/asset_kit/`, `scripts/asset_kit.py`, `docs/specs/393_asset_kit.md` | 일관된 캐릭터·세트 | 바로 사용 가능 |
| 에셋 | 로컬 에셋 폴더(앵커·카툰·B-roll·CC0 모델·BGM·SFX 등) | `assets/{anchor,anchor_cartoon_v1,broll,cc0_models,bgm,sfx,vtuber,voice_ref}` | 배경·소품·BGM | 바로 사용 가능 |
| 에셋 | 뉴스 시안 실사 사진(국회·NYSE·재무부 등) | `studio/fusion/remotion/public/news_*` | 금리·증시 뉴스 배경 | 바로 사용 가능(기사별 라이선스 확인 필요) |
| 이미지 | 이미지 게이트 | `studio/pipeline/image_gate.py` | 생성 이미지 불량 거르기 | 바로 사용 가능 |
| 썸네일 | 썸네일·커버 | `studio/pipeline/cover.py`, `stats_longform/thumb_*.py` | 썸네일 | 바로 사용 가능 |

## 4. 음성·사운드·팩트·품질 게이트

| 분류 | 기술/컴포넌트 | 실제 파일 경로 | 뉴스 활용처 | 상태 |
|---|---|---|---|---|
| 음성 | VoxCPM2 + clean_ref(참조 음성 클론) | 사용 기록: `docs/skills/econ_script/SKILL.md`, `docs/skills/video_qa_and_audio/SKILL.md`, `docs/specs/voice_studio_ab_plan.md`, `docs/reports/sian_20261225_jp_defense/build.py`, 미리보기 `public/news_econ_us10y_20261224_voxcpm2_preview/voice.wav` | 앵커 내레이션 | 미검증(이번에 코드 경로는 직접 열지 않음) |
| 음성 | TTS(qwen/gemini)·경제 음성·숫자 한글 읽기 | `studio/pipeline/tts.py`, `gemini_tts.py`, `ai_gateway/econ_tts.py`, `econ_voice.py`, `tts_numbers.py`, `studio/pipeline/number_ko.py`, `pronunciation_dict.json` | 가격·수치 낭독 | 바로 사용 가능 |
| 음성 | 아나운서 마스터링(EQ+컴프+-14 LUFS) | `ai_gateway/audio_mastering.py` | 방송 음질 | 바로 사용 가능 |
| 음성 | 성우 고정 게이트 | `ai_gateway/voice_guard.py` | 성우 일관성 | 바로 사용 가능 |
| 사운드 | 0원 효과음·BGM 합성 + 믹스, 효과음 자동 배치(절제 규칙) | `studio/pipeline/audio_kit.py`, `sfx.py`, `loudness_peaks.py`, `assets/sfx`, `assets/bgm` | 효과음·BGM | 바로 사용 가능 |
| 게이트 | **layout_safe_gate**: 1080x1920 안전 영역·텍스트 클리핑 | `tools/layout_safe_gate.py` | 자막·박스 침범 | 바로 사용 가능 |
| 게이트 | **locked_assets_gate**: 확정 컷 sha256 잠금 | `tools/locked_assets_gate.py` | 리빌드 시 컷 변조 방지 | 바로 사용 가능 |
| 게이트 | **broll_clean_gate**: B-roll 앞뒤 검은 슬레이트·타이틀 카드 | `tools/broll_clean_gate.py` | B-roll 트림 | 바로 사용 가능 |
| 게이트 | 오디오 드롭아웃(50ms RMS) | `tools/audio_dropout_gate.py` | 음성 끊김 | 바로 사용 가능(Test 계 전용) |
| 게이트 | 지터(위상 상관) | `ai_gateway/jitter_check.py` | 줌·팬 떨림 | 바로 사용 가능 |
| 게이트 | STT 의심 분류 / 벤치 | `ai_gateway/stt_suspects.py`, `cohere_stt.py`, `scripts/bench_stt_gate_268.py` | 낭독 오류 검출 | 바로 사용 가능 |
| 게이트 | 품질 게이트 통합 | `ai_gateway/quality_gate.py`, `tools/quality_gate_report.py` | 최종 PASS/FAIL | 바로 사용 가능 |
| 팩트 | 출처 숫자 화이트리스트(research_facts.json) | `ai_gateway/fact_check.py`, `studio/fusion/facts.py`, `stats_longform/facts/`, `econ_cartoon/facts/` | 대본·차트 숫자 근거 | 바로 사용 가능 |
| 팩트 | `verified_facts.json` | 코드에서 파일 확인 못함. 문서 언급만(`Test/sian_20261226_us10y5/` 등) | 검증된 사실 목록 | 미검증(`research_facts.json` 과 같은 것인지 확인 필요) |
| 팩트 | 반증 게이트(무료 체인, 실패해도 막지 않음) | `ai_gateway/claim_check.py`, `docs/specs/396_claim_check.md` | 대본 반증 | 바로 사용 가능 |
| 대본 | AI 티 검수·휴머나이즈 | `ai_gateway/anti_ai_check.py`, `humanize_preserve.py`, 스킬 `humanize-korean` | 대본 윤문 | 바로 사용 가능 |

## 개수 요약
- 차트·시각화 16개 (미구현 1: LayerRevealChart)
- 영상·모션·템플릿 23개
- 3D·이미지·배경 12개
- 음성·사운드·게이트·팩트 17개
- 합계 약 68개. "바로 사용 가능" 약 50개, "수정 필요" 약 5개, "미검증" 약 12개, "미구현" 1개

## 확인 못한 것 (지시서와 다른 점)
- "blender_kit 11종": 폴더에서 11개를 찾지 못했다. 확인한 건 코어 모듈 9개 + nodekit 라이브러리 6모듈 + 템플릿 5종이다.
- `LayerRevealChart`는 설계서뿐이고 구현 파일이 없다.
- `verified_facts.json`은 코드에서 못 찾았다. 실제로 쓰이는 건 `research_facts.json`이다.
- 실제 렌더로 재검증하지 않았다. 상태 칸은 파일·문서 근거다.

## 아직 v2/v3에서 안 꺼내 쓴 아까운 기술 TOP 5
1. **LayerRevealChart**: 설계서만 있고 미구현이다. 레이어를 순서대로 공개하면 한 컷 한 포인트 규칙 안에서 변화를 보여줄 수 있다. 무료 체인(`fallback_coder`)에 구현을 맡기면 된다.
2. **OSM 실건물 3D 시티블록**: 여의도 추출이 있다. 뉴스 장소(국회·재무부·거래소 등)에 맞춰 지역만 바꾸면 실제 지형 디오라마가 된다. 현재는 사진 컷 위주다.
3. **I2V(ComfyUI) + RIFE 60fps**: 정지 사진 컷에 미세 움직임을 줄 수 있다. 뉴스판은 정지 사진+줌이 중심이라 안 쓰였다.
4. **kinetic_subs(단어별 강조 자막)와 highlight 숫자 강조**: 뉴스 핵심 수치(4.03% 등)를 말하는 순간에 맞춰 팝업할 수 있다.
5. **locked_assets_gate + layout_safe_gate + broll_clean_gate 묶음**: 뉴스 v2→v3 리빌드에서 확정 컷이 바뀌는 사고와 안전 영역 침범을 자동으로 막는다. 렌더 후 수동 확인에 의존하지 않아도 된다.
