[ALERT:blocked] #310 업로드 게이트 qc_failed(컷4 '엔화는→애는' 0.615, 컷6 숫자 816 못 들음) — 쇼츠 미공개. 다음에 필요한 것: 컷4·컷6 대본/읽기 변경 또는 게이트 기준 조정 = 주열님 결정.

# #305·#307 일본 2편 공개 결과 (2026-12-15)

## ① 원인 파일 (§2)
| 항목 | 값 |
|---|---|
| 대상 | `ch4_017_48k_x1.00.wav` (길이 4.02초) |
| 꼬리 프로파일 | 말 끝 약 2.0초 지점, 이후 p90 -40.4 → -53.1 → -40.7 dB (룸톤 꼬리 약 2초) |

## ② trim_tail (`stats_longform/longform_render.py`)
- 기본 -35 dB 는 4.02→4.02(안 먹음). 지시서 §3-2 대로 꼬리 p90 -41 +10 ≈ **-30 dB** 로 1회 재측정 → 4.02→**2.44초**. 기본값 -30.0 으로 확정.
- `py_compile` OK. §1 테스트 52 passed.

## ③ 롱폼 (공개)
| 항목 | 값 |
|---|---|
| duration_sec | 686.0 (이전 690.03) |
| chapters | 140.5 / 131.9 / 145.0 / 131.8 / 136.8 → 00:00·02:20·04:32·06:57·09:09 |
| 컷 123 SRT | 271+272 = 8:02.350~8:05.025 (2.675초, 이전 4.255초) |
| 게이트 | PASS · ratio 0.975 · number_miss_rate 0.0 · error_cuts 없음 · frames problems 없음 · 1920x1080 |
| 엔진 | qwen3_tts_clone · anchor_v2 · 폴백 없음(edge_sunhi 0건) |
| URL | https://www.youtube.com/watch?v=2532AKxMbp4 (published·public·고정댓글 badge 확인) |
- 첫 렌더 시도 1회는 백그라운드 제한(10분)을 잘못 줘 초반(FLUX 단계)에 직접 중단, 이어서 2시간 제한으로 다시 실행해 1회 완주.

## ④ 쇼츠 (미공개 — 막힘)
- 사전 줄: `"100엔이": "100엔, 이"` 추가. 읽기 `백 엔, 이 팔백십육 원, 이천칠년 이후 십구년 만에 최저죠.` 일치.
- 길이: 처음 43.5초(불합격) → `pauses {"sentence":0.45,"topic":0.55}`(1단계) → **41.9초**.
- 음성 게이트 전체 pass, 7컷 모두 pass, critical 없음. 4컷: cer 0.0 · heard `100엔 이 816원, 2007년 이후 19년 만에 최저죠.`
- 영상 선검증(렌더 단계): `fail: frames`(정지 화면 34.3초 > 4초 허용) · KPI ②컷 길이·⑤소리 X. 음성과 무관한 영상 구조 문제. 업로더 QC 는 시도 전에 가드에서 멈춤.
- 메타 `{LONGFORM_URL}` → 새 롱폼 URL 치환 완료(0건 남음).
- 업로드: `이미 업로드됨 https://youtube.com/shorts/fjEilUhhkDA` (이전 보고 status=published/public로 기록, 지시서는 비공개로 인지). 지시대로 `--force` 없이 중단, 기록 파일은 지우지 않음.

## ⑤ 고정댓글
- 롱폼: 업로드 시 메타 기본 고정댓글 등록됨(쇼츠 URL 없음). §7-2(쇼츠 URL 포함) 미실행.
- 쇼츠 → 본편: 미실행. `--pin-check` 미실행.

## ⑥ 남은 것
1. 기존 쇼츠 `fjEilUhhkDA` 처리 결정(실제 공개 상태 확인 → 교체면 `--force` 승인).
2. 영상 선검증 `frames` 실패(정지 화면 34초) 해소 여부 판단 — 쇼츠 시각 구조 문제.
3. 쇼츠 업로드 후 §7-1·7-2·7-3 상호 고정댓글.

## ⑦ 모션 보완(#308)
- 원인: 배경 42초 동안 5% 완만 줌 + 카드 팝인 후 완전 정지 → `freezedetect` 가 컷 전체를 정지로 판정(34.3초).
- 변경 파일 `stats_longform/shorts_02.py`: `CAM_ZOOM=(1.015,0.045)`·`CAM_PAN_PX=16`·`CARD_GROW=0.03`·`GRAIN=3`(커밋 06e3fe2).
- 재렌더 1회(`--reuse`, TTS 0회): 길이 41.87초 · `still` 0.0초 `ok True` · `영상 선검증: pass` · 음성 게이트 pass 7컷 · 오디오 md5 전후 동일.
- 옛 기록 이동: `rendered/issue_20261214_japan_rates_trailer_upload_report_pre299.json` (url `youtube.com/shorts/fjEilUhhkDA`, status published, visibility public(기록상)).
- 메타 `{LONGFORM_URL}` → `2532AKxMbp4` 치환(2건, 잔존 0).
- 업로드(`--force`, public): **`qc_failed`** — STT 유사도 0.968 · 숫자 누락 0.0 · `qc.frames.problems` 없음. error_cuts: 컷 4 `mispronounced` `엔화는→애는`(similarity 0.615). 지시서 §7 에 따라 재업로드 안 함. 새 쇼츠 URL 없음.
- 고정댓글(§8): 쇼츠 미업로드라 롱폼→쇼츠·`--pin-check` 모두 미실행.
- 남은 것: 컷 4 발음(대본·사전·음성은 #308 규칙상 손대지 않음) 처리 후 업로드 → 상호 고정댓글. 옛 비공개 `fjEilUhhkDA` 정리는 주열님 결정.


## ⑧ 컷4 재합성(#309)
- 바꾼 것: 주문서 `payload.emphasis` 한 줄(`[null,null,"엔화는",...]`). 2차로 사전 `"엔화는": "엔 화는"` 한 줄을 시도했으나 **되돌림**(최종 변경은 emphasis 한 줄뿐). 둘 다 큐 워커 스냅샷 `ab9e705` 에 포함됨.
- 1차(emphasis): 강조 ×1.10 +1.5dB 적용, 41.93초, still 0.0 ok, 음성 게이트 7컷 pass(컷3 CER 0.045 `앤화는`). `fc` 결과 b02 관련 파일(b02·b02_48k·신규 b02.raw)만 변함, 나머지 6컷 동일. 단 업로드 게이트 선검 `qc_failed`: ratio 0.979 · mincut 0.889 · 컷4 `엔화는→애는`(0.615) 그대로 · 컷6 `816` 숫자 못 들음(nummiss 0.083, 이번에 새로 걸림).
- 2차(사전): 강조가 `미정렬`로 건너뜀, 합성 후 발음 선검증이 컷4 불합격으로 렌더 중단(RuntimeError). 최종 mp4 는 1차 결과 그대로. 사전 줄 되돌리고 b02 는 백업(`voice_pre309`)에서 복구.
- 결과: 업로드·고정댓글 미실행(게이트 우회 금지). 영상 `cKfvzAAhlgo`·`fjEilUhhkDA` 그대로.
- 참고: 컷4 "엔화는" 은 음성 합성 문제가 아니라 STT 가 늘 `애는` 으로 적는 쪽에 가깝다(WORD_SIM_MIN 0.65 vs 0.615). 기준 조정은 지시서 §9 대로 주열님 결정.

## ⑨ #310 결과 (공개 시도 → 정지)
- 재사용 판정: **C**(b02 해시가 백업과 동일, emphasis 는 주문서에 이미 있음 → 추가 안 함).
- #309 중단 원인: 재렌더가 메타를 주문서에서 다시 만들어 `{LONGFORM_URL}` 이 되살아남(재렌더 직후 2건 확인). 업로더 `validate_meta` 는 이를 막지 않음.
- 1차 렌더(emphasis, `--reuse`): 강조 ×1.10 적용 · 음성 41.9초 · 영상 선검증 pass · 6컷 동일(b02 관련만 변경) · edge_sunhi 없음.
- 메타 치환(§4): 2건 → `{LONGFORM_URL}` 0건 · `2532AKxMbp4` 2건. 길이 41.93초 · still 0 ok True.
- 게이트 선검(§6): `qc_failed` ratio 0.979 · nummiss 0.083 · mincut 0.889 · 컷4 `엔화는→애는`(0.615) · 컷6 `816` 못 들음(#309 와 동일 결과).
- 폴백(§6-1, 사전 `"엔화는": "엔 화는"`): 합성 후 발음 선검증이 컷4 불합격 → RuntimeError 로 렌더 중단. 사전 줄 되돌림, b02 는 백업으로 복구(해시 동일 확인).
- 업로드·고정댓글·pin-check 미실행. 영상 `cKfvzAAhlgo`·`fjEilUhhkDA` 그대로. 게이트 우회 없음.
- 현재 `_final.mp4` 는 1차 렌더 결과(emphasis 반영)이고 voice/clone 은 백업(emphasis 미반영) 상태 — 다음 렌더는 `--reuse` 전 b02 상태 확인 필요.

