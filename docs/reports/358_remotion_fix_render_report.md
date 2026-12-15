# #358 Remotion 설치 교정 + 18.97초 시범편 렌더 보고

1. `final.mp4` 나옴(569f·2.21Mbps·5.24MB). 게이트 **8/11 통과** (G3·G4·G5 실패 — 아래).
2. 막힌 것 없음(install 1회 성공). 실패 3건은 자동 수정 금지 규칙대로 **고치지 않고** 기록.
3. 볼 곳: 드라이브 `director_compare_351\` (`final.mp4`·`storyboard_preview.html`·`qa_351.json`).

시작 HEAD `da43f86` · 끝 HEAD 커밋 후 RESULT 참고.

## ETARGET 원인·처방
| 항목 | 내용 |
|---|---|
| 원인 | `@babel/core@7.29.20` → `@babel/helpers@^7.29.20` 미배포(최신 7.29.19) |
| 처방 | package.json `overrides` 로 `@babel/core`·`@babel/helpers` 7.29.19 고정 |
| install | 1회 성공, 247 패키지, `npx remotion --version` 4.0.550, 브라우저 ensure OK |

## 만든·고친 파일
| 파일 | 이유 |
|---|---|
| remotion/package.json | overrides 1키 |
| remotion/tsconfig.json | `resolveJsonModule` 1줄(defaultProps.json import) |
| fusion/props.py | C4 `chart_note` y 840→650: 앵커와 겹침(8~16px 한도를 넘는 이동이라 예외, 스토리보드 원본 무수정) |
| fusion/{preview_html,render,qa}.py, tests/test_fusion_preview.py | 신규 |
src/ 는 수정 없음(런타임 예외 0).

## G1~G11 실측
| G | 결과 | 값 |
|---|---|---|
| G1 | PASS | 1920x1080 30fps 569f |
| G2 | PASS | start_time 0/0 |
| G3 | **FAIL** | black0 freeze0 silence1 = 음성 7.35~8.03s 쉼(0.68s, 재사용 TTS의 문장 사이 쉼, 영상 결함 아님) |
| G4 | **FAIL** | 움직인 쌍 52.5%(통과) · 최장 정지 2.8s(f161–245, f253–311, f336–398; C2 후반·C3) |
| G5 | **FAIL** | 최소칸 t2.0 25.2 / t5.6 16.7 / t10.9 14.1 / t16.8 42.2 — C2 좌측 회색 빈 구역, C3 하단 |
| G6~G10 | PASS | 팩트 위반0·금지효과0·C1/C4/`?`/2행·결정성 3장 동일·2.21Mbps/5.24MB |
| G11 | PASS | 해시 일치, emphasis→explain 대체 |
G5 측정은 "칸 중앙색 대비 >12 차이 픽셀 %"로 해석(지시서 "채널차" 정의가 모호).
4-zero: 흰 스윕0·롤링0·싱크 0.000 OK, 2초 이상 정지는 **있음**(G4).

## 교차검증
| 종류 | 결과 |
|---|---|
| Whisper small | 816·822·19 전사 존재 |
| OpenCV | G4·G5와 동일 수치 |
| VLM | skipped: model_absent |

## 남은 일
C2 우측 정보 편중·좌측 빈칸, C2 후반·C3 정지 구간에 컷 단위 모션 추가(컷만 재렌더), 캐릭터 이름·롱폼·시안 보관·F1 출처 URL. ack_source=order_358.

## 롤백
`git revert <sha>` + `rm -rf studio/fusion/remotion/node_modules out/fusion_351`.
