# 무료 다큐·편집 오픈소스 4종 공식 예제 샘플 비교 (2026-12-23)

격리 설치 위치 `Test/docu_tools/` (실전 코드 무변경). 샘플 `D:\shorts_preview\oss_samples\` (mp4 4개 + 대표 프레임 png 4장). 전부 도구의 실제 엔진·공식 예제로 렌더했고, 손 코딩 SVG 대체는 없다.

## 1:1 비교
| 항목 | OpenMontage | Revideo | Kaestral | ReelKit |
|---|---|---|---|---|
| 실행한 것 | 정식 repo `OpenMontageInc/OpenMontage`의 Remotion 공식 데모 `world-in-numbers`(제목·숫자·막대·도넛). 23초 원본에서 9초 구간 추출 | `midrender/examples`의 공식 `github-stars-celebration` (엔진 0.10.3) | npm `kaestral` 1.0.5 MCP 엔진(HTTP)에 `compose_motion` → `export_project` 호출 | 공식 템플릿 `paper-cutout-bar-chart`(Green cutting mat), 브라우저 Download MP4 |
| 라이선스 | AGPL-3.0 | MIT | GPL-3.0 | 미표기(상용 사이트, 무료·무가입·무워터마크 주장) |
| 설치용량 | 851MB(repo 163MB + node_modules) | 엔진 1.4GB + 예제 370MB | 469MB(npm, whisper 포함) | 0 (브라우저) |
| 렌더시간 | 63초(23초 영상, 1920x1080) | 8.7초(6초 영상) | 21초(9초 영상, 엔진 렌더 포함) | 64초(8초, 720p, 헤드리스 SwiftShader) |
| 결과 | 9초 1080p30 | 6.07초 1080p30 | 9초 1080p30 | 8초 720p30 |
| 품질 | 상(차트·도넛·카운터가 깔끔한 데이터 영상) | 하(차트 아님, 로켓+자막 데모) | 중(네온 차트 2종, 다크 테마) | 상(종이 오리기 질감, Vox 풍 막대 차트) |
| S.6088 적합도 | 중상: 차트·숫자 컴포넌트와 JSON 입력, 쇼츠는 9:16 props 확인 필요 | 하: 공식 차트 템플릿이 없어 직접 코딩해야 함 | 중: MCP로 자동화 가능, 스키마 파악 필요 | 상(수동): 시각은 맞지만 자동화 API 없음 |
| 한계 | AGPL(서버 서비스 시 소스 공개 의무). 에이전트 풀파이프라인은 외부 API 키 필요 | 아래 참고 | 아래 참고 | 한 번에 영상 1개 수동 조작. 헤드리스 export 가능하나 느림 |

## 못 하거나 고친 것 (정확한 사유)
1. **요청한 OpenMontage URL은 쓰지 않음**: `OpenMontage-desktop/OpenMontage`는 소스 없이 README와 `.7z` 설치 파일 링크만 있는 비공식 껍데기 저장소(올린 사람은 원작자가 아님). 바이너리는 실행하지 않았고 정식 `OpenMontageInc/OpenMontage`를 받았다. HyperFrames 렌더는 안 함(Remotion 데모 1개로 충족).
2. **Revideo**: 공식 차트·데이터 템플릿이 존재하지 않는다(템플릿 목록: default, saas, marketing, stars-celebration 등). 가장 가까운 `github-stars-celebration`을 돌렸고 차트 영상이 아니다. 두 가지 설정 보정: (a) 번들 Chrome이 `--single-process` 때문에 즉시 크래시해 `executablePath`를 시스템 Chrome으로 지정, (b) 예제가 참조하는 로고 URL(S3)이 404라 로컬 `earth.png`로 교체. 길이는 템플릿 원본 6초라 8~10초 기준 미달.
3. **Kaestral**: 릴리스 v1.0.5에는 설치 `.exe`가 없다. 자산이 `.exe.sig`와 `latest.json` 두 개뿐이라 GUI 설치·스크린샷은 불가. 대신 npm MCP 엔진(`npx kaestral --http`)이 동작함을 직접 확인했다(툴 52개, 자동화 가능). 템플릿 라이브러리는 없고 `compose_motion`(SceneSpec JSON)으로 만든다. 내가 넣은 차트 `data`·카운터 값이 스키마에 안 맞아 기본 샘플값(Jan~Apr, 0.0%)이 나왔다. 정확한 props 스키마를 읽어야 맞출 수 있다. 출력은 1080p 가로 타임라인에 9:16 클립이 들어간 형태.
4. **ReelKit**: 내보내기는 1080p 기본이지만 헤드리스에선 오래 걸려 720p로 받았다(첫 시도 9분 대기는 내보내기 창만 열린 것). 데이터 수정·신문 헤드라인 매치컷은 시도하지 않았고 기본 데이터("Illustrative print shop orders")다.

## 결론 (S.6088)
- 1순위 OpenMontage Remotion 컴포넌트: 코드·JSON 자동화에 가장 적합, 품질 좋음. 라이선스 AGPL만 주의.
- ReelKit은 시각 레퍼런스·수동 컷용. Kaestral은 MCP 자동화 후보이나 모션 품질 검증이 더 필요. Revideo는 직접 차트를 코딩할 때만.
