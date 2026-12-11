# 후보 2번(seed202) 아나운서 톤 강화 A/B/C — #207 (2026-12-12)

## 1) 결론

- 기준점 `candidate_2_seed202` 은 work/voice_design_lab 경로의 파일을 **읽기만** 했다(sha256 `8ee409f2c8bdbd2b`, 덮어쓰기·삭제 없음).

**아나운서 느낌이 부족한 원인(실측):** 피치 중앙이 231.9Hz 로 목표(서연 222.2Hz)보다 +9.7Hz 높고 F0 흔들림 폭이 192Hz(p05~p95)·사분위 70Hz 라 밝고 가볍게 들린다. 문장 끝 쉼이 300ms 로 목표 790ms 의 38% 이고 첫 문장("경제 소식입니다.") 뒤 쉼도 312ms 뿐이라 문장 경계가 붙어 뉴스의 단락감이 없다. 속도는 332.3음절/분(대본 음절 기준)으로 목표 300~350 안에 있다 — 이번에 건드릴 변수는 속도가 아니라 음높이·쉼·발음이다.

- 후보 A/B/C 는 **seed 202 고정·같은 문장·프롬프트만** 다르게 뽑았다(샘플링 temperature 0.9·top_k 50 고정).
- seed 202 고정에서 프롬프트 차이가 수치로 확인돼 seed 를 바꾸지 않았다(약함 판정 기준 |ΔF0|<3.0Hz·|Δ쉼|<40.0ms·|Δ속도|<12.0음절/분).

## 2) 기준점 실측 (후보 2번, seed202)

| 항목 | 기준점 | 서연 목표(#205) | 판정 |
| --- | --- | --- | --- |
| F0 중앙 | 231.9Hz | 222.2Hz | 높음 (9.7Hz) |
| F0 범위(p05~p95) | 155.3Hz~347.8Hz (폭 192.5Hz·사분위 70.1Hz) | — | — |
| 속도(대본 음절) | 332.3음절/분 | 319.7음절/분 | 목표 300~350 안 |
| 속도(봉우리 추정) | 300.6음절/분 | 280.3음절/분 | 추정치(과소) |
| 문장 끝 쉼 | 300.0ms | 790.0ms | **짧음** |
| 첫 문장("경제 소식입니다.") 뒤 쉼 | 312ms | — | — |
| 끝 억양 하강 | 26.3Hz / 3.5dB | 31.8Hz | 하강 |
| LUFS | -27.9 | — | — |

## 3) 후보 A/B/C (프롬프트만 변경 · seed 202 고정)

| 후보 | 파일 | seed | 바꾼 변수 | 프롬프트 |
| --- | --- | --- | --- | --- |
| A 음높이·안정감 | `candidate_3_seed202_pitch` | 202 | mid-low timbre + steady and authoritative + falling sentence endings + short pause after each sentence | A Korean woman in her late 20s, professional news anchor, mid-low timbre, steady and authoritative, calm and trustworthy, clear pronunciation, moderate measured pace, falling sentence endings, short pause after each sentence, not breathy, not sleepy, no drawn-out vowels |
| B 속도·쉼 | `candidate_4_seed202_pause` | 202 | slightly slower than conversational speed + deliberate short pauses before key words and after each sentence | A Korean woman in her late 20s, professional news anchor, mid-low timbre, calm and trustworthy, clear pronunciation, slightly slower than conversational speed, deliberate short pauses before key words and after each sentence, falling sentence endings, not breathy, not sleepy |
| C 발음·선명도 | `candidate_5_seed202_clear` | 202 | crisp consonants + precise enunciation + clear pronunciation of numbers and proper nouns | A Korean woman in her late 20s, professional news anchor, mid-low timbre, calm and trustworthy, crisp consonants, precise enunciation, clear pronunciation of numbers and proper nouns, moderate measured pace, falling sentence endings, not breathy, not sleepy |

대조군 `control_seed202_206prompt`: 같은 seed 202·같은 문장을 #206 프롬프트로 한 번 더 뽑아 프롬프트 변경분만 남겼다(후보 아님).

## 4) 비교표 — 실측 + STT + 아나운서 점수

| 후보 | seed | 길이 | F0 중앙 | F0 범위(폭·사분위) | 속도(음절/분) | 문장끝 쉼 | 첫문장 뒤 | 끝 하강 | 숫자STT CER | 아나운서 점수(수치) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A 음높이·안정감 | 202 | 7.36s | 235.3Hz | 122.1~333.3 (211.2·96.3) | 285.3 | 910ms | 896ms | 13.7Hz | 0.000 | 19.0 / 25 (5/5항목) |
| B 속도·쉼 | 202 | 7.12s | 197.5Hz | 120.9~250.0 (129.1·58.9) | 294.9 | 880ms | 880ms | 26.6Hz | 0.000 | 22.0 / 25 (5/5항목) |
| C 발음·선명도 | 202 | 7.12s | 238.8Hz | 153.1~326.5 (173.5·69.5) | 294.9 | 700ms | 704ms | 15.2Hz | 0.000 | 20.0 / 25 (5/5항목) |
| 기준점(seed202) | 202 | 6.32s | 231.9Hz | 155.3~347.8 (192.5·70.1) | 332.3 | 300ms | 312ms | 26.3Hz | - | 16.0 / 25 (4/5항목) |
| 대조군(seed202·#206 프롬프트) | 202 | 8.72s | 179.8Hz | 117.3~290.9 (173.7·51.6) | 240.8 | 830ms | 1064ms | -28.9Hz | - | 12.0 / 25 (4/5항목) |

점수는 지시서 3(목표 5개)을 수치로만 매긴 루브릭(1~5점×5항목)이며 **청취 평가가 아니다**. 항목별 근거:

- A 음높이·안정감: 1_중저음·안정 2(F0 235.3Hz(목표 222.2) · 사분위 폭 96.3Hz), 2_또박한_발음 5(숫자 문장 CER 0.000), 3_문장_끝_내리막 3(문장 끝 F0 하강 +13.7Hz), 4_숨·문장경계 5(문장 끝 쉼 910ms(목표 790ms) · 첫 문장 뒤 896.0ms), 5_측정된_속도 4(285.3음절/분(목표 300~350))
- B 속도·쉼: 1_중저음·안정 3(F0 197.5Hz(목표 222.2) · 사분위 폭 58.9Hz), 2_또박한_발음 5(숫자 문장 CER 0.000), 3_문장_끝_내리막 5(문장 끝 F0 하강 +26.6Hz), 4_숨·문장경계 5(문장 끝 쉼 880ms(목표 790ms) · 첫 문장 뒤 880.0ms), 5_측정된_속도 4(294.9음절/분(목표 300~350))
- C 발음·선명도: 1_중저음·안정 3(F0 238.8Hz(목표 222.2) · 사분위 폭 69.5Hz), 2_또박한_발음 5(숫자 문장 CER 0.000), 3_문장_끝_내리막 3(문장 끝 F0 하강 +15.2Hz), 4_숨·문장경계 5(문장 끝 쉼 700ms(목표 790ms) · 첫 문장 뒤 704.0ms), 5_측정된_속도 4(294.9음절/분(목표 300~350))
- 기준점(seed202): 1_중저음·안정 3(F0 231.9Hz(목표 222.2) · 사분위 폭 70.1Hz), 2_또박한_발음 -(숫자 문장 STT 전), 3_문장_끝_내리막 5(문장 끝 F0 하강 +26.3Hz), 4_숨·문장경계 3(문장 끝 쉼 300ms(목표 790ms) · 첫 문장 뒤 312.0ms), 5_측정된_속도 5(332.3음절/분(목표 300~350))
- 대조군(seed202·#206 프롬프트): 1_중저음·안정 3(F0 179.8Hz(목표 222.2) · 사분위 폭 51.6Hz), 2_또박한_발음 -(숫자 문장 STT 전), 3_문장_끝_내리막 1(문장 끝 F0 하강 -28.9Hz), 4_숨·문장경계 5(문장 끝 쉼 830ms(목표 790ms) · 첫 문장 뒤 1064.0ms), 5_측정된_속도 3(240.8음절/분(목표 300~350))

## 5) 숫자 문장 STT 게이트

- 문장: 원문 `금리는 4%로 동결됐습니다.` → 구어체 `금리는 사 퍼센트로 동결됐습니다.`
- 결과: **3/3 통과** · 평균 CER 0.000 (기준 CER ≤ 0.18 · 숫자 누락 0% · 숫자 표기 일치)

| 후보 | seed | STT가 받아쓴 것 | CER | 숫자 누락 | 숫자 표기 | 판정 |
| --- | --- | --- | --- | --- | --- | --- |
| candidate_3_seed202_pitch | 202 | 금리는 4%로 동결됐습니다. | 0.000 | - | - | **통과** |
| candidate_4_seed202_pause | 202 | 금리는 4%로 동결됐습니다. | 0.000 | - | - | **통과** |
| candidate_5_seed202_clear | 202 | 금리는 4%로 동결됐습니다. | 0.000 | - | - | **통과** |

## 6) 시드 고정 확인 · 프롬프트 효과

- 시드 재현성: `candidate_3_seed202_pitch` 를 같은 조건으로 한 번 더 뽑아 파형 최대차 **0.0** (`reproducible: true`).
- 프롬프트 효과: 수치 차이 확인됨 (기준 |ΔF0|<3.0Hz·|Δ쉼|<40.0ms·|Δ속도|<12.0음절/분).
- **주의:** 대조군(같은 seed·#206 프롬프트)이 기준점과 크게 다르게 나왔다(F0 -52.1Hz·속도 -91.5음절/분, 끝 하강도 -28.9Hz로 상승). 문장 차이(`주요 지수` vs `주요지수`)만으로도 샘플링 경로가 갈라져 다른 소리가 나온다는 뜻이다 — **후보 비교는 대조군 기준(Δ)으로 읽고**, #206 파일과의 차이를 프롬프트 하나의 효과로 보면 안 된다.

| 후보 | ΔF0 | Δ문장끝쉼 | Δ속도 | Δ끝하강 |
| --- | --- | --- | --- | --- |
| A 음높이·안정감 | 55.5Hz | 80.0ms | 44.5 | 42.6Hz |
| B 속도·쉼 | 17.7Hz | 50.0ms | 54.1 | 55.5Hz |
| C 발음·선명도 | 59.0Hz | -130.0ms | 54.1 | 44.1Hz |

## 7) 파일

- `A 음높이·안정감`: `candidate_3_seed202_pitch.wav` / `candidate_3_seed202_pitch.mp3`
- `B 속도·쉼`: `candidate_4_seed202_pause.wav` / `candidate_4_seed202_pause.mp3`
- `C 발음·선명도`: `candidate_5_seed202_clear.wav` / `candidate_5_seed202_clear.mp3`
- 대조군: `control_seed202_206prompt.wav` / `control_seed202_206prompt.mp3`
- 숫자 문장 candidate_3_seed202_pitch: `candidate_3_seed202_pitch_num.wav`
- 숫자 문장 candidate_4_seed202_pause: `candidate_4_seed202_pause_num.wav`
- 숫자 문장 candidate_5_seed202_clear: `candidate_5_seed202_clear_num.wav`

드라이브: `shorts-queue/rendered/voice_design_v2/`

## 8) 한계·다음

1. 11컷 전체 재합성은 하지 않았다(지시서 금지). 후보를 고른 뒤 그 seed 로 전체 컷을 검증한다.
2. 시드가 같아도 프롬프트가 달라지면 같은 파형이 아니다 — 시드 고정은 '같은 조건 재현'을 뜻하고, 이번 비교는 프롬프트만 다른 조건이다.
3. F0 범위는 자기상관 추정기 값이라 합성음에서 넓게 나온다(옥타브 점프 포함). 후보 간 비교용으로만 읽는다.
4. 음색·억양의 좋고 나쁨은 수치로 가릴 수 없다 — 주열님이 A/B/C 를 듣고 1개를 고르면 그 seed 만 잠근다(`locked:false` 유지).
