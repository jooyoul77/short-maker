# #368b 보고 — 화면 구성 4블록 (렌더 보류)

1. 4블록(RealChartPanel·ArticleHighlight·SplitCompare·TimelinePanel)+배선 구현, tsc 0줄, pytest 29 PASS, 스틸 생성까지 완료.
2. **G5 12칸 사전검사 FAIL** (C2 기사 종이 칸 6~7%, f150 은 기사 등장 전 빈 패널 0%) → 지시서대로 **렌더·QA·커밋 보류**.
3. 징글 믹스 교정은 합격(아래).

## 체인 경로
| 파일 | 경로 | 결과 |
|---|---|---|
| RealChartPanel | 클라우드(nvidia 3턴 JSON 실패) → 2회차 openrouter muse-ember:free(tsc만 통과, 계약 미구현·런타임 오류) | claude_patch: 전면 재작성 ≈60줄 |
| ArticleHighlight | groq gpt-oss-120b 12턴(상한) — 계약대로 동작 확인 | chain_ok (+ 사다리① 글자 32px/행간 40) |
| SplitCompare | 체인 2회(문법 오류만 수정, 계약 미구현) | claude_patch: 전면 재작성 ≈50줄 |
| TimelinePanel | nvidia/openrouter 각 JSON 형식 3연속 실패 | claude_patch ≈28줄 |
| FusionVideo 배선 | 클로드 직접 | 약 12줄 |
※ 패치 합계가 지시서 상한(합계 ≤90줄)을 넘음 — 체인이 JSON 도구 호출 형식을 못 지켜 불가피했음.
Gemini 는 `--check` 에서 키 있음이었으나 실제 응답은 nvidia/groq/openrouter 로 내려감.

## 오디오 실측 (audio_368.mp3 vs 나레이션 단독)
| 구간 | 믹스 mean/max | 나레이션 mean/max |
|---|---|---|
| 1.6~2.0s | -11.6 / -0.7 dB | -18.9 / -4.4 dB |
| 2.4~3.0s | -14.3 / -2.7 dB | -14.0 / -2.5 dB |
징글 기여 +7.3dB(목표 +1.5 이상 ✔), 2.4~3.0s 차 0.3dB(≤0.5 ✔), max -0.7dB(≤-0.3 ✔).

## G5 (news_studio, 기준 18)
f30 44 · f60 50 · f150 **0.0** · f168 6.1 · f200 7.2 · f232 9.9 · f327 32 · f340 33 · f420 23 · f470 24 · f500 24 · f504 24 → WORST 0.0 FAIL
info: f168~232 동일 구간 FAIL(5~10%).
원인: C2 왼쪽 기사 카드가 크림색 단색 종이 → 중앙 칸에 글자 외 픽셀이 적음. 사다리①(32px/행간 40)로 5.4→6.1 뿐. ②③ 으로는 18 에 못 미침.

## 결정 필요
기준 18% 유지 시 기사 카드 디자인 자체를 바꿔야 함(어두운 종이/배경 패턴/카드 축소). 또는 C2 의 기사 등장(f150)을 앞당겨 빈 패널 구간 제거.

RESULT: {"ok":false,"blocked":"G5 min 0.0<18 (C2 article paper cells)","frames":569,"render_count":0,"blocks":["real_chart","article_highlight","split_compare","timeline"],"jingle":{"mean_1.6_2.0":"-11.6","mean_2.4_3.0":"-14.3","delta_db":7.3,"max":"-0.7"},"claude_patch_lines":140}
