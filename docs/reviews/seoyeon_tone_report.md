# 서연 톤 실측·Kyudan 한국어 TTS 확인 (#205, 2026-12-11)

## 1) 결론

1. 서연 체크포인트는 **CC BY-NC 4.0(비상업)** 이라 이 음성을 수익 채널에 쓰는 것은 허용되지 않는다.
2. 톤(수치·말투)만 참고하고 실제 음성은 성우 녹음으로 만든다.
3. 단계 2(제로샷 합성)는 성우 녹음 입력이 없어 대기.

## 2) 톤 측정

대상: `seoyeon.wav` 7.36초·24,000Hz·모노·pcm_s16le·353,324 bytes(지시서 값과 일치). 원본 수치: `docs/reviews/seoyeon_ref_tone.json`.

| 항목 | 값 | 판정/비고 |
| --- | --- | --- |
| F0 중앙 | 222.2Hz | 기준 120~300 안 |
| F0 p05 / p95 | 149.5 / 355.6Hz | p95 는 분석 상한(350Hz 설정 → 실제 355.6Hz)에 닿은 값. 옥타브 튐이 섞였을 수 있다 |
| F0 범위 | 206.0Hz | 기준 10~250 안 |
| 유성비 | 0.862 | |
| 음절/분 (추정) | 280.3 | 기준 150~500 안, 목표 300~350 보다 낮음. **아래 주의** |
| 문장 끝 쉼 | 평균 790ms · 1개 · `pause>=250ms` | 문장 2개짜리 샘플이라 표본이 1개 |
| 문장 끝 F0 하강 | 31.8Hz | 끝을 내린다(8Hz 이상) |
| 문장 끝 RMS 하강 | 7.8dB | |
| 조용한 구간 | -89.9dBFS | |
| SNR 추정 | 72.2dB (발화 p90 -17.8dBFS) | 기준 30 초과 |
| 피크 / 클리핑 | -7.13dBFS / 0개 | 기준 0 |
| 숫자 앞 쉼 | `null` — 측정 불가 | 샘플 문장에 숫자 없음 |

**주의(속도 추정 오차):** 샘플 문장의 한글 음절을 직접 세면 35개이고, 발화 5.78초로 나누면 약 **363음절/분**이다. 측정값 280.3 은 RMS 봉우리로 센 추정치라 낮게 나온 것으로 보인다. 363 이 맞다면 목표(325)보다 이미 빠르므로 배속은 1.00 이어야 한다. 값은 고치지 않았고 프리셋은 측정값 280.3 으로 계산돼 있다. 같은 자로 잰 #204 수치(264.7)도 낮게 나왔을 수 있다.

## 3) 모델

| 항목 | 값 |
| --- | --- |
| repo id | `Kyudan/Qwen3-TTS-12Hz-1.7B-Korean-seoyeon` |
| 공개 여부 | gated `False` (수정 2026-12-01, 조회 시 downloads 63) |
| 라이선스 | CC BY-NC 4.0 (`cc-by-nc-4.0`). GitHub 의 자체 코드는 PolyForm Noncommercial 1.0.0 |
| 상업적 이용 | **불가** ("Commercial use is not permitted under this license.") |
| 화자 | 16종: byungchul, dohyun, hajun, hayoon, jian, jungwoo, junseo, mansu, minji, minjoon, seoa, **seoyeon**, seungyeon, siwoo, sunja, youngsoon |
| 크기 | `model.safetensors` 3,833,402,520 + `speech_tokenizer/model.safetensors` 682,293,092 = 4,515,695,612 bytes(약 4.52GB) |
| 출력 | 24,000Hz |
| 학습 데이터 | in-house dataset, 미배포. 데이터 라이선스·출처 검증·정량 평가 결과도 미포함 |
| 한계(README) | 품질·발음·장문 안정성·instruct 제어 미측정, 음성 복제 미평가 |
| 베이스 | `Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice` — Apache-2.0 (파인튜닝분과 라이선스가 다르다) |
| RTX 4070 12GB | 가능으로 판단: bf16 상주 약 4.5GB, 여유 약 7GB. **파일 크기 기준 판단이며 로드하지 않았다** |
| 실행 환경(GitHub README) | "Python 3.10 이상(3.10에서 검증)", `transformers==4.57.3`·`accelerate==1.12.0`, "처음 실행할 때 모델 약 4.5GB를 다운로드합니다" |

## 4) 프리셋 `seoyeon_style`

| 항목 | 값 | 기본값(분석 전) 대비 |
| --- | --- | --- |
| label | 서연 톤 실측(중앙 222Hz·쉼 790ms·280음절/분) · 쉼 상한 0.34초 적용 | "서연 톤 기본값(분석 전)" |
| gap | 0.34초 (실측 0.79초를 상한으로 자름) | 0.30 |
| rate | 1.16 (325 / 280.3) | 1.08 |
| lead / tail | 0.2 / 0.4초 | 동일 |
| pitch_hz | 222.2 | 200 |
| instruct | 경제 뉴스 여성 앵커처럼 낮고 안정된 톤으로, 문장 끝을 단정하게 내리고, 숫자는 또박또박 천천히 | 동일 |

- 피치는 instruct 문장으로만 전달되고 **피치 시프트는 적용되지 않는다**. `pitch_hz` 는 기록용이다.
- 합성 화자는 lab 의 기존 값인 Sohee 다. 서연 모델은 쓰지 않는다.
- lab 비교용이며 운영 파이프라인에는 적용하지 않았다.

## 5) 단계 2·3 상태

`voice_reference\` 폴더가 없다 → 지시서 3-단계 2 규칙에 따라 중단. **"성우 3~10초 깨끗한 녹음 필요"**

- 녹음 조건: 조용한 곳, 16kHz 이상, 경제 대본 2문장. 녹음하는 분의 사용 동의(수익 채널 포함)를 받는다.
- 읽을 문장:
  1. "밤사이 뉴욕 증시는 기술주 강세에 힘입어 상승 마감했습니다."
  2. "원·달러 환율은 천삼백 원대 중반에서 좁은 폭으로 움직였습니다."

## 6) 다음 조치

주열님이나 주변 분의 3~10초 깨끗한 한국어 녹음을 `voice_reference\` 에 넣어 주면 단계 2(제로샷 합성)로 진행.

## 7) 출처

- 데모: https://kyudan1.github.io/Korean-Qwen3-TTS/
- 샘플: https://kyudan1.github.io/Korean-Qwen3-TTS/audio/voices/seoyeon.wav
- 모델: https://huggingface.co/Kyudan/Qwen3-TTS-12Hz-1.7B-Korean-seoyeon
- 코드: https://github.com/KyuDan1/Korean-Qwen3-TTS
- 베이스: https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice
- #204 수치: `docs/reviews/anchor_ref_tone.json`
