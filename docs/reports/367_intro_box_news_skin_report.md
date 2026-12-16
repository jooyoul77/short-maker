# #367 도입 수치 박스 확대 + theme 스킨 분리 — 보고 (렌더 보류)

1. C1 도입 컷 `816.28원` 금색 카드 + 빨간 `최저` 배지, 태그·레일·헤드라인 확대 완료(두 톤 스틸 육안 확인: 잘림·이탈 없음).
2. `theme: info | news_studio` 스킨 분리 완료(storyboard `theme`·`style.skins`, props `--theme`, 컴포넌트 `sk` 토큰). 기본값 `info`.
3. **`news_studio` G5 12칸이 18% 미만 → 지시서대로 렌더 중단**(`RESULT.ok=false`, `blocked: "G5 news_studio <18"`).

시작 HEAD `ea9d87b` · 끝 HEAD: 커밋 참고(푸시 안 함) · 테스트 24 PASS · `tsc --noEmit` 0줄 · 렌더 0회

## 바꾼 것
| 대상 | 내용 |
|---|---|
| storyboard C1 | rail `[48,20,1824,56]`(font 30), tag `[64,176,156,76]` 48, l1 `[64,258,1176,110]`, l2 `[64,372,1184,126]` 100, highlight→`number_card`, motion `keybox_in` 12→24 |
| storyboard 상단 | `theme:"info"`, `style.skins.{info,news_studio}` 26키 동일 |
| props.py | `theme` 출력 + `--theme` |
| remotion | `skin()`·`sk` 토큰(NewsPanel/Rail/NewsChiron/NewsTicker/Frame/FusionVideo), 속보 플래그, `number_card` 가지 |
| tests | test_19~24 추가(기존 18개 그대로) |

## 스킨 토큰(info vs news_studio)
`docs/specs/storyboard_364_fusion_news.json` `style.skins` 에 지시서 값 그대로 수록. 단 `news_studio.scrim_extra` 는 0.12→**0.10**(G5 재시도 1회, 효과 없음).

## G5 12칸 사전검사(%, 행=상·중·하)
info: 최소 **19.2**(f168 r3c3) → PASS. 
news_studio(scrim 0.10 재측정): f168 최소 16.3(r3c3), f327·f340 최소 **14.6**(r1c4) → **FAIL**. 0.12 때와 거의 같아 scrim 만으로는 못 올림.
추정 원인: `top_gradient`(상단 300px 어두운 그라데이션)+각진 어두운 패널이 우상단(r1c4)·하단 칸의 변화량을 줄임. 후보: top_gradient 높이/강도 축소, 패널 alpha 하향 — 이는 지시서 범위 밖이라 적용 안 함.

## 게이트·4-zero
G1~G13: 렌더 안 해서 미측정(QA 미실행). 4-zero: 새 숫자·팩트·facts/format/audio 변경 0, C2~C4 좌표 변경 0, 렌더 0.

## 남은 일
- 주열님 결정: news_studio 의 `top_gradient` 약화/제거 또는 패널 alpha 조정을 허용할지.
- 허용 시: 스틸 재측정 → G5≥18 확인 → 렌더(1회) → QA → 드라이브 `director_compare_367/`.

RESULT: {"ok":false,"blocked":"G5 news_studio <18","theme_default":"info","themes":["info","news_studio"],"frames":569,"density":{"info_min_cell_pct":19.2,"news_min_cell_pct":14.6},"intro_box":{"tag_font":48,"headline_l2_font":100,"badge":"최저"},"render_count":0,"drive":"not_uploaded"}
