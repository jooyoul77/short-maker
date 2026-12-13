# #268 Cohere Nano 검수 게이트 벤치마크

작성 2026-12-13 · 대상: 검수(텍스트) 게이트 `audio_stt_audit` 의 STT 엔진. 타이밍 소스(align·kinetic_subs)는 범위 밖.

## 결론
**기준 3/6 통과 → `SHORTS_GATE_STT` 플래그 연결 안 함.** 정확도·숫자·게이트 판정은 nano 가 낫거나 같지만, 속도(RTF)·VRAM·타임스탬프 p90 이 기준에 못 미친다. 기준은 결과를 본 뒤 바꾸지 않았다.

## 환경
- GPU: NVIDIA GeForce RTX 4070 SUPER (12GB, 측정 시작 시 1.4GB 사용 중, 다른 작업 없음)
- torch 2.11.0+cu128 · transformers 5.28.0.dev0 · `.venv-cohere` **기존** 사용(재설치 없음)
- 모델: `CohereLabs/cohere-transcribe-2.0-nano` · license apache-2.0 · safetensors 456,018,823 파라미터 · lastModified 2026-12-11 (HF `model_info` 실측)
- 모델 다운로드 약 0.9GB(bf16/fp16 456M 파라미터 기준 추정, HF 캐시 `~/.cache/huggingface` 에 저장됨 — 정확한 바이트는 미측정), nano 로드 2.9초(캐시 후), VRAM 로드 직후 약 1.1GB
- 비교 대상: faster-whisper `small`(게이트 기본, `kinetic_subs.transcribe_words`, 프롬프트 없음)
- 표본: S1 Edge SunHi 10.2초 / S2 Qwen Sohee 11.7초(둘 다 `ECON_SPOKEN`, 읽기 대본) / S3 `output/focus_short/insulation_bubble_wrap_v1/narration.wav` 50.4초(`voice_info.json` `spoken_text`). **S3 는 mp4 가 아니라 wav**(대본 옆 `.txt` 가 붙은 최근 mp4 없음) — 컷 감사 결과가 mp4 와 다를 수 있음.
- 측정: 엔진당 4회(첫 회 워밍 제외 3회 중앙값). whisper→nano→whisper 순서, whisper 는 두 번 측정해 합쳐 중앙값. whisper 두 차례 전사 텍스트는 동일.
- VRAM: nvidia-smi 100ms 폴링. `로드 직후 증가량 + 전사 중 최대 증가량`(두 엔진 같은 방식). 브리지 `peak_torch_mb`(torch allocated): nano 약 940~1120MB.

## 표 1 — 정확도·속도·VRAM
| 표본 | 엔진 | 전사(앞 200자) | ratio | numbers_ok | 빠진 숫자 | CER(참고) | infer_sec 중앙값 | RTF | VRAM(MB) | load_sec |
|---|---|---|---|---|---|---|---|---|---|---|
| S1 | whisper | 미국 10년 물국체의 금리가 4 .88 %까지 올랐는데 육아는 오히려 7 % 넘게 극락했습니다. 이유는 단 하나 공급 과인 우려 때문입니다. | 0.903 | False | ['4.88'] | 0.097 | 0.342 | 0.0336 | 769 | 1.14 |
| S1 | nano | 미국 10년물 국채 금리가 4.88%까지 올랐는데 유가는 오히려 7% 넘게 급락했습니다. 이유는 단 하나 공급 과잉 우려 때문입니다. | 1.0 | True | - | 0.0 | 0.411 | 0.0403 | 1156 | 2.87 |
| S2 | whisper | 미국 10년 물 국지 금리가 4 .88 %까지 올랐는데 육관은 오히려 7 % 넘게 금락했습니다 이유는 단 하나 공급 과잉 우려 때문입니다 | 0.911 | False | ['4.88'] | 0.089 | 0.327 | 0.028 | 801 | 1.14 |
| S2 | nano | 미국 10년물 국채 금리가 4.88%까지 올랐는데 유가는 오히려 7% 넘게 급락했습니다. 이유는 단 하나 공급 과잉 우려 때문입니다. | 1.0 | True | - | 0.0 | 0.52 | 0.0445 | 1103 | 2.87 |
| S3 | whisper | 12월 밤? 창가에 발만대도 실이죠. 남방을 올려도 유리를 열이 계속 빠져나가요. 그런데 혼유리창에 창틀까지 덮었더니 열 손실이 30 % 줄었어요. 실내쪽 유리에 물만 뿌려붙이고 보면 그냥 떼면 돼요. 폭 1m, 길이 10m 한 놀이면 큰 창도 한 번에 돼요. 커피 두 장 값으로 보일러 한 칸 아끼는 셈이죠. 단 철망 들어간 망입유리는 붙이지 마세요. 열에 | 0.919 | True | - | 0.142 | 1.191 | 0.0236 | 808 | 1.14 |
| S3 | nano | 12월 밤 창가에 발만 대도 실이죠. 난방을 올려도 유리로 열이 계속 빠져나가요. 그런데 혼유리창에 창틀까지 덮었더니 열 손실이 30% 줄었어요. 실내 쪽 유리에 물만 뿌려 붙이고 봄엔 그냥 떼면 돼요. 폭 1미터, 길이 10미터 한 롤이면 큰 창도 한 번에 돼요. 커피 두 장 값으로 보일러 한 칸 아끼는 셈이죠. 아 단 철망 들어간 망임 유리는 붙이지 마 | 0.961 | True | - | 0.079 | 1.354 | 0.0269 | 1283 | 2.87 |

whisper 의 S1·S2 `4.88` 누락은 "사점 팔팔"을 STT 가 `사점팔팔` 등으로 받아 숫자로 못 읽은 것이다(게이트 본체에서는 컷 단위 구제 대상). nano 는 `4.88%` 로 바로 받았다.
S3 에서 nano 도 "시리죠→실이죠", "홑유리→혼유리", "두 잔→두 장" 같은 오인식이 있다(ratio 는 whisper 보다 높음).

## 표 2 — 단어 타임스탬프 (비교 기준 = whisper, 사람 정답 없음 → **엔진 간 상대 비교**)
- 지원 **함**: `generate(..., return_alignment_logits=True)` → `processor.align_word_timestamps(texts, out.alignment_logits, attention_mask, language, audio_chunk_index=...)` (torchaudio 필요, 이미 설치). 반환 `chunks[{text, timestamp:[start,end]}]`. 구현: `tools/cohere_stt_ts_probe.py`.
- 짝짓기: 두 엔진 전사를 글자 단위 `difflib` 로 맞추고, **양쪽 모두 어절 첫 글자인 짝**만 |Δstart| 계산(어절 분할이 달라 일부 짝 누락).

| 표본 | 짝 수 | 중앙값 \|Δstart\| | p90 | 100ms 이내 |
|---|---|---|---|---|
| S1 | 15 | 0.04s | 0.14s | 0.733 |
| S2 | 16 | 0.03s | 0.6s | 0.625 |
| S3 | 74 | 0.04s | 0.44s | 0.689 |

## 표 3 — 게이트 판정 (S3 wav, `audio_stt_audit(..., cohere_rescue=False)`, nano 는 텍스트만 주입)
| 엔진 | ok | ratio | number_miss_rate | failed_cuts | 최저 컷 유사도(컷) |
|---|---|---|---|---|---|
| whisper | True | 0.919 | 0.0 | 0 | 0.784 (컷 5) |
| nano | True | 0.961 | 0.0 | 0 | 0.913 (컷 5) |

## 판정 (§4)
| # | 기준 | 결과 | 근거 |
|---|---|---|---|
| 1 | 텍스트 정확도 비열등 | **통과** | S1 1.000/0.903, S2 1.000/0.911, S3 0.961/0.919 (nano/whisper) |
| 2 | 숫자 안전 | **통과** | whisper 가 numbers_ok 인 표본은 S3 뿐, nano 도 True. 새로 빠진 숫자 0 |
| 3 | 게이트 판정 유지 | **통과** | S3 ok 둘 다 True, failed_cuts 둘 다 0, 최저 컷 유사도 0.784→0.913 |
| 4 | 속도(RTF) | **실패** | nano 0.0403/0.0445/0.0269 vs whisper 0.0336/0.0280/0.0236. 모든 표본에서 nano 가 느림(약 1.1~1.6배) |
| 5 | VRAM ≤ whisper+200MB | **실패** | nano 1156/1103/1283MB vs whisper 769/801/808MB (차이 +350~+475MB) |
| 6 | 타임스탬프 | **실패** | 중앙값 0.03~0.04s 는 통과, p90 0.14/0.60/0.44s 중 S2·S3 이 0.30s 초과 |

**최종: 3/6 → 플래그 연결 안 함.** `ai_gateway/quality_gate.py`·테스트·문서는 수정하지 않았다.

## 한계·다음 결정거리
- 표본 3개(S1·S2 는 같은 문장). 일반화 금지.
- 속도·VRAM 은 nano 가 약간 불리하지만 절대값은 작다(50초 음성 1.4초). 기준(4·5)을 완화할지는 주열님 판단 사항이며, 이번 작업에서는 완화하지 않았다.
- nano 의 장점은 숫자·한글 수사 인식(`4.88%`). 이 이점만 쓰려면 기준 4·5 를 재논의하거나, 현행 whisper + 2b 구제(`cohere_rescue`)를 유지하는 쪽이 현 기준에서는 안전하다.
- 원자료: `rendered/cohere_gate_268/bench_268.json`·`nano_raw.json` (커밋 제외).
