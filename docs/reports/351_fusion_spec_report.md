# #351 퓨전 규격 검증 · 스킬 3종 설치 (설계 전용)

**요약:** `claude-animation-skills`(MIT, HEAD `e225238`)에서 3종만 복사했고, 커밋된 설계서·스토리보드 기계 검증은 통과했습니다. 시작 HEAD `38b956b`(`[queue] processing …`)이며 끝 HEAD는 커밋 후 아래 RESULT의 `commit`입니다.

## 2. 설치
| 스킬 | 파일 수 | 크기 | SKILL.md name | kit 의존 |
|---|---|---|---|---|
| vox | 4 | 736K | vox | 있음(`../../kit`, 미설치) |
| kurzgesagt | 3 | 20K | kurzgesagt | 있음 |
| stick-figure | 23 | 2.3M | stick-figure | 있음 |

- 이번 설치는 **문법 참고용**입니다. `kit` 복사·npm 설치를 하지 않았으니 `/vox` 등은 실행되지 않습니다(의도).
- 실제 렌더 경로는 `studio/fusion/` + Pillow(§8 계약)입니다.
- LICENSE는 `THIRD_PARTY_claude-animation-skills_LICENSE` 1개로 추가했습니다. `ALREADY_EXISTS`는 없었습니다.

## 3. 개수
- `~/.claude/skills` 폴더: **46 → 49** (지시서 예상은 45 → 48. 시작 전 실측이 46이라 +3은 일치).
- 복사 안 한 13개: anthropic, breakdown, dan-koe, graph, low-poly, map-route, minecraft, minimalistic-graphics, ps2, roblox, sims, zach-3d-films, zach-d-films.

## 4. 설계서 검증
| 항목 | 결과 |
|---|---|
| 프레임 합 | 569 == 569 |
| 컷 타입 순서 | cartoon_hook, documentary, compare, diagram |
| 도해 컷 `?` | True |
| 비교표 행 수 | 2 |
| 화이트리스트 미포함 문구 | 0건 |
| 품질 게이트 | G1~G11, 11종 존재 |

## 5. 발견·리스크
1. `kit`(Node/WebGL) 미설치라 스킬 실행은 불가합니다. Pillow 경로로만 구현합니다.
2. 배경 4장+캐릭터 5종을 Z-Image-Turbo로 만듭니다(장당 12~15초). 인물·글자가 나오면 재생성합니다.
3. H.264 2.2Mbps 재인코딩이 필요합니다(#348 3.62, #350 3.91Mbps는 G10 초과).
4. `stats_longform`은 어댑터로만 연결하고 내부는 수정하지 않습니다.
5. `?`·비교표 2행 assert를 렌더 코드에 넣어야 합니다(G8).
6. 사전 실측 지시값(45개)과 실제(46개)가 달랐습니다. 동작에는 영향이 없습니다.

## 6. #352 인계
1. `studio/fusion/` 구현 → 2. `anchor_cartoon_v1` 시트 생성·승인 → 3. 배경 4장 → 4. 569프레임 렌더 → 5. `qa_351.json` → 6. 드라이브 `shorts-queue/director_compare_351/`

## 7. 안 한 것
코드 0줄 · 이미지 0장 · 렌더 0회 · 드라이브 0회 · TTS 0회 · 유료 0원

RESULT {"skills_copied":3,"skills_count":[46,49],"head":"e225238","spec_check":"pass","kit_dependency":"missing(by design)","code_lines":0,"images":0,"render":0,"drive":0,"commit":"70529fd"}
