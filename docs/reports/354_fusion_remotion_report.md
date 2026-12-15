# #354 퓨전 Remotion 구현 보고

1. **시범편 렌더는 못 했다(`final.mp4` 없음, 게이트 0/11 측정).** Remotion `npm install` 이 실패해서 §3 규칙대로 멈췄다.
2. 막힌 이유: 하위 의존성 `@babel/helpers@^7.29.20` 이 npm 레지스트리에 없다(ETARGET). 지시서가 install 을 1회로 막아 재시도하지 않았다.
3. 주열님 결정 필요: `package.json` 에 `overrides` 를 넣고 install 을 한 번 더 해도 되는지. 승인되면 나머지(stills→갤러리→렌더→QA)를 이어서 한다.

- 시작 HEAD `06ff5d0` · 끝 HEAD 는 커밋 후 `RESULT.commit`
- 에러 원문: `npm error code ETARGET` / `No matching version found for @babel/helpers@^7.29.20.` / 로그 `out/fusion_351/logs/npm_install.log`
- 스킬: `threejs-*` 13개를 `~/.claude/skills_disabled/` 로 이동(삭제 아님). 지시서 기대치는 45→32였으나 실측은 **49→36**(시작 시점 개수가 달랐다).

## 엔진 전환
| 폐지 | 유지 |
|---|---|
| Reveal.js·ECharts·Mermaid, Chrome headless 캡처, Pillow 프레임 페인터 | 검증·자산·시안 게이트·QA 계약, `ack_v1`, G1~G11, 4-zero, `-b:v 2.2M` |

## 만든 것
| 구분 | 파일 | 상태 |
|---|---|---|
| 파이썬 | `studio/fusion/{storyboard,facts,assets,props}.py` | 실행·검증 완료 |
| 파이썬(미작성) | `preview_html.py`·`render.py`·`qa.py` | 못 만듦(stills·렌더 의존, 체인 위임도 안 함) |
| Remotion | `remotion/{package.json,remotion.config.ts,tsconfig.json}`, `src/{index,Root,FusionVideo,data,util,fonts}.ts(x)`, `src/components/{Frame,Rail,Headline,MarkerSwipe,Anchor,GraphLine,CompareTable,Diagram}.tsx` | **작성만, 한 번도 컴파일·렌더 못 함** |
| 테스트 | `tests/test_fusion_{facts,storyboard,props}.py` (10개 통과) | `test_fusion_preview.py` 는 모듈이 없어 생략 |
| 자산 | 배경 4장(z_image_turbo, 시드 3510~3513, 1920×1080)·`manifest.json` | 완료, 커밋 안 함(gitignore) |
| 문서 | 청사진 §2-4 1곳 수정 | 완료 |

## 실측
- storyboard sha256 `ff1838279805538a8630f0859146e2669214329af23fcabb7f895ea2a64a34ac`, 컷 구조 위반 0, 팩트 위반 0(G6·G8 의 스토리보드 쪽 사전 확인).
- 앵커 4포즈 해시 ↔ lock JSON 불일치 0(G11 일부). 음성 sha256 일치.
- G1~G5·G7·G9·G10: **미측정**. 4-zero·교차검증(Whisper·OpenCV·VLM): **미측정**.
- 설계 결정(스토리보드와 다름): 캐릭터 노출 ≤3초/컷을 맞추려고 `char_window` C1 36~123·C3 310~398·C4 480~569 를 props 에 추가했다.
- `graph_cut.py --check`·`graph_cut_spec.json` 은 렌더 단계 몫이라 안 돌렸다.
- 플레이트 그림은 눈으로 확인하지 않았다(글자 섞임·얼굴 여부 미검).

## 남은 일
1. install 재시도(overrides 승인) → `remotion browser ensure` → 컴파일 오류 수정 → stills 8장 확인.
2. `preview_html.py`·`render.py`·`qa.py` 작성, ack(`order_354`), 렌더, G1~G11.
3. C4 `chart_note`(1420,840)와 앵커(1400,700,300×260)가 겹칠 수 있다 — stills 에서 확인.
4. F1 출처 URL 없음 → `url:""`, `F1:"partial"`. 업로드 전 실제 출처 필요.
5. 열린 결정: 캐릭터 이름·C2 비중·롱폼 시안 보관.

## 롤백
`git revert <sha>` + `rm -rf studio/fusion/remotion/node_modules out/fusion_351` + `~/.claude/skills_disabled/threejs-*` 를 `~/.claude/skills/` 로 복귀.

RESULT {"engine":"remotion","head_start":"06ff5d0","head_end":"see commit","modules":4,"components":8,"plates":4,"anchor":"match","frames":569,"bitrate_mbps":0.0,"bytes":0,"gates_pass":"0/11","zero4":false,"ack_source":"order_354","render":"not_reached","blocked":"npm ETARGET @babel/helpers@^7.29.20","cross":{"whisper":"skipped","opencv":"skipped","vlm":"skipped"},"drive":"ok","skills":"49->36","commit":"pending"}
