# cinetic · popost 격리 검토 (2026-12-22)

- 방식: `D:\_test_skills\{cinetic,popost}\repo` 에 shallow clone 후 SKILL.md·references·scripts 정독만. 설치·실행·유료 호출 없음. Prod 무변경.

## 1. Leonxlnx/cinetic v3 (MIT, `cinetic-studio`)
| 항목 | 내용 | 우리 적용 |
|---|---|---|
| 연출 원칙 | 첫 2초에 보이는 변화, 음소거로도 의미 전달, 한 화면 한 줄 자막(화면높이 5~8%), 한 passage 안에 시각 전개 2~3회, 3초 이상 같은 구도 금지 | STANDARDS.md 첫 컷·평균 컷 길이 기준과 일치. "3초 정체 금지"·"음소거 가독" 항목만 체크리스트에 추가 가치 |
| 합성 효과 8종 (`scripts/fx.py`, numpy/PIL) | resolution cut(coarse_cut), advancing matte, open seam(split), moving bands, ink transfer, focus(rack), passing images, light on contact(spill) | Python+FFmpeg 쪽에 이식 가능(프레임 단위 numpy). 전환 6~30프레임 타이밍표 참고용. 경제 CNN 6컷·전환 10프레임 표준과 충돌하지 않게 "전환 후보"로만 |
| 검수 자동화 | `tempo.py`(100ms 샘플, 200ms 간격 프레임 변화율 → 약한 구간 2곳 보고), `review.py`(길이·디코드 프레임수·타임스탬프·해상도·시크·오디오), 웹용 -15~-14 LUFS·-1 dBTP | **가장 채택 가치 큼**: tempo.py 는 quality_gate 에 "정체 구간" 지표로 추가 가능. LUFS/TP 목표는 우리 기준과 대조 |
| 한계 | 영문 중심, 60fps·1920x1080 가정, 런치/제품광고 지향(경제 쇼츠와 결이 다름), 음악 라이선스 선곡 절차는 불필요 | 통째 도입 X |

## 2. PopostAI/popost v4.6 (SKILL + CLI `popost`)
| 항목 | 내용 | 비고 |
|---|---|---|
| $0 로 도는 부분 | `popost video doctor`, 레퍼런스 장면 분할·구조 분석(ffmpeg), 로컬 전사기(CPU, 계정 불필요), 프로젝트 manifest, 로컬 렌더(Chromium)·편집 Studio, CC0 효과음 카탈로그, 모든 `quote`(무료) | 유료: `link parse`·클라우드 전사·AI 영상 생성(HappyWan 등)·음악·업스케일. 전부 `--confirm --max-credits` 게이트 |
| 구조 | step0 환경 → 1 읽기 → 2 구조 → 3 내용 → 4 대사 → 5 장면 → 6 음성 → 7 납품. 편집 가능한 프로젝트(JSON+템플릿)로 변환 | reverse-video 의 teardown/style spec/복제 계획과 같은 목표 |
| 한계 | 스킬이 popost.ai 계정·크레딧 경로를 "필수 route"로 강제(`Never substitute FFmpeg pipeline`), npm 전역 설치·로그인 전제, AI 생성 영상 모델 중심 | 우리 공장(주문서 JSON → focus_short)과 철학 충돌 |

### 리빙픽 / reverse-video 와 비교
- 겹침: 레퍼런스 분석→구조 보존→새 내용 치환→검수. 우리 reverse-video(전부 로컬 무료, 컷 실측·SFX·음악·loudness 측정)가 분석 정밀도는 같거나 우위.
- popost 가 나은 점: (a) 분석 결과를 곧바로 "편집 가능한 프로젝트(장면 템플릿+타임라인)"로 굳히는 단계 구분(step2 구조 보존 → step3 내용 치환 → step4 대사), (b) 단계별 렌더 후 `sheet --compare`(참고 위·결과 아래 한 장 대조), (c) 비용 견적 선행 습관.
- 우리가 나은 점: 주문서 JSON 단일 입력, 무료 5단 LLM 체인, 한국어 TTS·자막 규칙, 품질 게이트·업로드 게이트.

## 결론 (1~2줄)
- **채택**: cinetic `tempo.py`식 정체구간 측정 + 음소거 가독/3초 정체 금지 체크, popost 의 "참고 위·결과 아래 비교 시트"와 구조보존→내용치환 단계 분리를 reverse-video/리빙픽 흐름에 아이디어로만 이식(코드 복사 시 MIT/라이선스 확인, 구현은 fallback_coder).
- **버림**: cinetic 영문 런치광고 연출·음악 선곡·60fps 가정, popost 클라우드 크레딧·AI 영상 생성·전역 설치·계정 연동 일체.
