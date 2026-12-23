# 다큐·데이터 영상 오픈소스 레퍼런스 조사 (MIT/Apache 우선)

작성: 2026-12-23 · 지시 #94530 · 코드 수정 없음 · 조사만

## 0. 신뢰도 (먼저 읽기)
- 확인함(2026-12-23 GitHub·공식 문서 열람): 라이선스, 스타 수, 문서 내용.
- **확인 못 함**: 최근 커밋 날짜(페이지에 안 나옴), 각 도구로 만든 **실제 유튜브 영상 URL**(검색으로 검증된 건 없음). §5 는 "공식 데모·쇼케이스가 존재하는 곳"만 적었고, 영상 사례는 별도 실측이 필요하다.
- d3-geo 라이선스는 이번에 원문 확인 실패. 알려진 바는 ISC(일부 BSD 고지)이나 **채택 전 LICENSE 확인**.
- 우리 환경 가능 여부(RTX 4070/CPU)는 공식 문서 기준 추정이다. 실제 렌더 시험은 안 했다.

## 1. 영역별 후보

### ① 금융·경제 데이터 애니메이션
| 프로젝트 | 라이선스 | 스타 | 비고 |
|---|---|---|---|
| Apache ECharts | Apache-2.0 | 68.0k | 차트 엔진. Remotion 어댑터는 못 찾음(직접 프레임 시계 연결 필요) |
| reactvideoeditor/remotion-templates | MIT(README 명시, LICENSE 파일 없음) | 329 | 템플릿 81개, "Charts & Data" 9종. 외부 차트 라이브러리 없이 React+Remotion 훅 |
| nexu-io/html-video (frame-data-rollup) | Apache-2.0 | 5.0k | 엔진은 Hyperframes. Remotion 은 "계획" 상태 |
| Jannchie/anichart.js | MIT | 1.1k | 막대 레이스 등 캔버스 차트 영상. 짝 템플릿(anichart-remotion-template)은 라이선스 미표기·3★ → **제외** |
| Observable Plot | ISC | 5.5k | 정적 차트 중심. 애니메이션은 직접 구현 |

### ② 지도·지정학
| 프로젝트 | 라이선스 | 스타 | 비고 |
|---|---|---|---|
| MapLibre GL JS | BSD-3-Clause | 12.4k | Remotion 공식 문서에 지도 렌더 가이드 있음(`--gl=angle --concurrency=1`, Turf.js 로 대원 항로) |
| Remotion `map-flyover` element | 문서에 라이선스 명시 없음 | - | A→B 비행 연출. 타일은 NASA GIBS(출처 표기 필요) |
| deck.gl | MIT | 14.9k | 3D 데이터 레이어(호·히트맵). 영상용은 직접 프레임 캡처 |
| d3-geo | ISC 추정(미확인) | 1.1k | SVG 지도 투영. 우리 BlankMap(PD) 흐름과 가장 잘 맞음 |
| mapcast(21prnv) | 미확인 | 33 | 쇼츠용 지도 영상 도구. 라이선스 확인 전 사용 금지 |

### ③ 수식·구조도·인과 도해
| 프로젝트 | 라이선스 | 스타 | 비고 |
|---|---|---|---|
| Manim Community | MIT (+3b1b LLC 이중 표기) | 44.7k | 파이썬, CPU 렌더, 수식·그래프·화살표에 강함. PyPI 최신 0.22.1 |
| Motion Canvas | MIT | 21.5k | TS 제너레이터 기반 애니메이션. 2024-03 GPL 전환 논의가 있었으나 **무기한 연기**(저장소는 MIT 유지). 향후 변경 가능성 주시 |

### ④ 실전 조합 레퍼런스
- Remotion 문서 maps 가이드 + map-flyover: 지도 항로 영상의 가장 구체적인 공식 예제.
- Manim: 3Blue1Brown 계열 해설 영상이 대표 사례(도구 자체 기원). 라이선스 MIT.
- Motion Canvas: 공식 사이트 예제·쇼케이스(영상 URL 별도 확인 필요).
- 실제 조회수 검증된 한국어 경제 영상 사례는 **이번에 확보 못 함** → 후속 조사 필요.

## 2. TOP 5 비교표
| 순위 | 도구 | 라이선스 | 스타 | 로컬 실행(4070/CPU) | 강점 | 약점 |
|---|---|---|---|---|---|---|
| 1 | Apache ECharts | Apache-2.0 | 68.0k | CPU 가능(헤드리스 캔버스/SVG) | 차트 종류·완성도, 절제된 테마 | 영상 어댑터 없음, 프레임 단위 제어 직접 작성 |
| 2 | Manim Community | MIT | 44.7k | CPU 가능, GPU 불필요 | 수식·인과 도해, 프레임 결정적 렌더 | 파이썬 별도 환경, 한글 폰트 설정 필요 |
| 3 | Motion Canvas | MIT | 21.5k | 브라우저(Chromium) 렌더, GPU 없어도 가능 | 구조도·타임라인 코드 애니메이션 | 라이선스 변경 논의 이력, 주시 필요 |
| 4 | MapLibre GL JS | BSD-3 | 12.4k | WebGL 필요(ANGLE 옵션, 동시성 1) | 지도 카메라 이동, Remotion 공식 가이드 | 타일 출처·약관 별도, 지정학 경계 표기 주의 |
| 5 | d3-geo + Observable Plot | ISC(확인 필요) / ISC | 1.1k / 5.5k | CPU 가능 | PD 지도(BlankMap)와 직결, 가볍다 | 애니메이션은 직접 구현 |

(참고) deck.gl MIT 14.9k 는 5위권 밖: 3D 레이어가 필요할 때만.

## 3. S.6088 즉시 적용 TOP 2 추천
근거 시안: `docs/reports/longform_s6088_20261223/script_v3.md` (12컷: 지도 2·차트 4·실사 4·얼굴 2).

1. **ECharts (차트 4컷: S03 압박 링, S07 타임라인, S10 트리맵, S11 낙폭선)** — Apache-2.0, 기존 "ECharts 재제작" 커밋 흐름과 일치. 손 SVG 를 대체하는 가장 효과 큰 선택. 트리맵·낙폭선은 개념도이므로 수치 없는 상태 유지, 출처 푸터 필수.
2. **d3-geo + BlankMap(PD) (지도 2컷: S02 압박선, S08 삼성·SK 핀)** — 라이선스·PD 지도와 호환, 의존성 가볍고 CPU 로 충분. MapLibre 는 타일 약관·WebGL 설정 부담이 있어 이번 편엔 보류(항로 비행이 필요해지면 Remotion map-flyover 시험).

Manim/Motion Canvas 는 이번 편엔 해당 컷(수식·인과도)이 없어 보류. 인과 도해 컷이 생기면 Manim 먼저.

## 4. 금지/제외 라이선스 표기
| 구분 | 대상 | 이유 |
|---|---|---|
| **조건부(주의)** | **Remotion 자체** | MIT/Apache 가 **아님**. 개인·3인 이하 팀은 무료, 그 이상 영리 조직은 Company License(유료). 우리는 현재 개인 규모라 가능하나 "MIT 우선" 원칙상 대체 가능한 곳은 비Remotion 경로를 우선 |
| 제외 | 라이선스 미표기 저장소(anichart-remotion-template 등) | 재사용 권리 불명 |
| 제외 | LICENSE 파일 없는 README 선언만 있는 저장소 | 채택 시 원저자 확인 후에만 (remotion-templates) |
| 금지 | GPL/AGPL/SSPL/Commons Clause/비상업(CC-NC) | 영상 배포·코드 결합 시 전파·상업 제한 위험 |
| 주의 | 지도 타일(NASA GIBS 등) | 라이선스와 별개로 출처 표기 의무 |
| 주의 | mapcast 계열 | 라이선스 미확인 |

## 5. 후속 확인 필요 (미완)
- 각 저장소 최근 커밋·릴리스 날짜 (GitHub 페이지에서 안 잡힘).
- d3-geo LICENSE 원문, remotion-templates 원저자 라이선스 확인.
- 실제 유튜브 사례 URL과 조회수 (검색으로 검증 못 함).
- ECharts를 프레임 시계(`setOption` + 시간 함수)로 구동하는 PoC 1건, RTX 4070 에서 렌더 시간 실측.

## Sources
- https://github.com/reactvideoeditor/remotion-templates
- https://github.com/Jannchie/anichart.js
- https://github.com/nexu-io/html-video
- https://www.remotion.dev/docs/maps
- https://www.remotion.dev/elements/maps/map-flyover.md
- https://www.remotion.dev/docs/license/faq
- https://github.com/orgs/motion-canvas/discussions/1015
- https://github.com/motion-canvas/motion-canvas
- https://github.com/ManimCommunity/manim
- https://github.com/visgl/deck.gl
- https://github.com/maplibre/maplibre-gl-js
- https://github.com/observablehq/plot
- https://github.com/apache/echarts
- https://github.com/21prnv/mapcast
