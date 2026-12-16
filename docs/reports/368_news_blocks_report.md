# #368c 화면 구성 4블록 보고
1. 4블록(실측 차트·기사 카드·좌우 비교·타임라인) 배선 완료, 기사 카드 사진·128f 조기 등장으로 G5 통과.
2. news_studio 렌더 1회: 569f, QA 12/13 (G3 TTS 쉼만 FAIL), 징글 +7.3dB.
3. 무료 체인은 JSON 형식 3턴 실패 2회 → 클로드 최소 패치(ArticleHighlight 약 35줄).

시작 HEAD b4827e6 · 구현 커밋 4f0f551

## 경로 표
| 파일 | 경로 | 비고 |
|---|---|---|
| RealChartPanel / SplitCompare / TimelinePanel / FusionVideo 배선 | 이미 main 에서 tsc 0줄(체인 불필요) | 체인 시도 chart 2회 모두 openrouter muse-ember 7턴, JSON 형식 실패 |
| ArticleHighlight | claude_patch ≈35줄 | 사진·캡션·headline_font·props 추가, 가로 패딩 64 |
claude_patch_lines ≈ 37

## G5 (news, 4시점) 최저 18.4% PASS · QA 셀 최저 {2.0:50.6, 5.6:23.4, 10.9:34.3, 16.8:26.2}
참고치: f150 최저 0.0(기사 등장 직전 빈칸) · f200 18.3 · f232 18.0 · f340 33.0 · f420 23.3 · f470 23.5. info 테마 게이트 19.7 PASS.

## 오디오
1.6~2.0s 믹스 -11.6dB vs 나레이션 -18.9dB (+7.3dB) · 2.4~3.0s 차이 0.3dB · max -0.7dB.

## G1~G13
G1 569f · G4 정지 0 · G6 0 · G9/G12/G13 PASS · G3 FAIL(알려진 TTS 쉼).

## 정직 보고
- f232 스틸: 줌 1.25 에서 기사 카드 좌측 글자 1~2자가 잘림(패딩 64 로도 해소 안 됨). 계약대로 두고 보고.
- f150 은 기사 등장 전 참고치 0.0.
- push: queue/state.json 미커밋 변경 때문에 git_push_locked 가 리베이스 거부.

RESULT {"ok":true,"frames":569,"gates":"12/13","fail":["G3"],"density":{"news_gate_min":18.4,"info_gate_min":19.7},"jingle":{"mean_1.6_2.0":-11.6,"mean_2.4_3.0":-14.3,"delta_db":7.3},"chain":[{"file":"RealChartPanel","provider":"openrouter","model":"meta/muse-ember-1.1:free","turns":7}],"claude_patch_lines":37,"render_count":1,"drive":"director_compare_368"}
