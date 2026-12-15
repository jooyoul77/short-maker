# #329 DiffRhythm v1.2-full 튜닝 2곡 (cfg 6.5 · steps 40)

## ① 결과
- 생성 성공: DiffRhythm-1_2-full, 285초(284.96) 1회로 완료(OOM 없음, 190/95 폴백 미사용).
- mp3: `cozy_lofi/audio/samples/cozy_sample_diffrhythm_tuned_1.mp3`, `…_tuned_2.mp3`
- 드라이브 업로드: 완료(`G:\내 드라이브\shorts-queue\cozy_audio_compare\`, `들어보기_329.txt` 포함)
- 길이 284.96초 ×2
- 참고: HEAD 는 `4ae36e9`(기준 `a062f4f` 이후), 스크립트에 `--cfg` 있음.

## ② 파일 표
| 곡 | seed | 프롬프트 | 길이(초) | LUFS(input_i) | 비트레이트 | 크기(byte) |
|---|---|---|---|---|---|---|
| tuned_1 | 7901 | Lo-fi chillhop, clean Rhodes electric piano, crisp boom-bap snare and kick, warm bassline, 80 bpm, clear studio mix, instrumental | 284.96 | -16.27 | 192k | 6840679 |
| tuned_2 | 7902 | Jazzhop lo-fi beats, bright acoustic piano chords, tight dusty drums, soft vinyl crackle, 82 bpm, balanced clear mix, instrumental | 284.96 | -16.27 | 192k | 6840679 |

- 실행: `diffrhythm_sample.py --seeds 7901 7902 --audio-length 285 --tag tuned --cfg 6.5 --steps 40 --prompts "<위 2개>"`
- 마스터링: 2패스 loudnorm(I=-16 TP=-1.5 LRA=11, linear), 측정값 tuned_1 I=-14.31/TP=-0.00/LRA=2.20/thresh=-24.37, tuned_2 I=-12.73/TP=0.16/LRA=4.90/thresh=-22.91, offset=-0.04, 44.1kHz 192k.
- DiffRhythm 커밋: `28ad63c add music prompt keywords dict`

## ③ 사실 비교표
| 파일 | 설정 | 제작 시간(초) | VRAM 피크(GB) | 스펙트럼 중심(kHz) | 2kHz↑ | BPM | 리듬 펄스 |
|---|---|---|---|---|---|---|---|
| #326 seed 7801 | cfg 4.0·steps 32 | (#326 기록 참조) | 6.2 | 1.01 | 0.70% | 83.4 | 0.153 |
| #326 seed 7802 | 〃 | 〃 | 6.2 | 0.565 | 0.52% | 191.4 | 0.173 |
| #329 seed 7901 | cfg 6.5·steps 40 | 39.2 | 6.2 | 2.046 | 0.64% | 161.5 | 0.473 |
| #329 seed 7902 | 〃 | 35.9 | 6.2 | 0.39 | 0.14% | 40.1 | 0.467 |
| ACE-Step 1.5 (참고) | — | — | — | 1.483 | 1.24% | 78.3 | 0.67 |

생성 JSON:
```
{"seed": 7901, "seconds": 39.2, "length": 284.96, "steps": 40, "cfg": 6.5, "vram_peak_gb": 6.2}
{"seed": 7902, "seconds": 35.9, "length": 284.96, "steps": 40, "cfg": 6.5, "vram_peak_gb": 6.2}
```
measure_mix 원문:
```
[{"centroid_khz": 2.046, "hf_ratio": 0.0064, "bpm": 161.5, "pulse": 0.473, "file": "…diffrhythm_tuned_1.mp3"}, {"centroid_khz": 0.39, "hf_ratio": 0.0014, "bpm": 40.1, "pulse": 0.467, "file": "…diffrhythm_tuned_2.mp3"}, {"centroid_khz": 1.01, "hf_ratio": 0.007, "bpm": 83.4, "pulse": 0.153, "file": "…diffrhythm_1.mp3"}, {"centroid_khz": 0.565, "hf_ratio": 0.0052, "bpm": 191.4, "pulse": 0.173, "file": "…diffrhythm_2.mp3"}, {"centroid_khz": 1.483, "hf_ratio": 0.0124, "bpm": 78.3, "pulse": 0.67, "file": "…acestep_1.mp3"}]
```
- 사실: tuned_1·2 의 loudnorm 검증값이 같은 -16.27 로 나왔다. 추정 BPM 은 온셋 자기상관 기반이라 배수(161.5≈2×80, 40.1≈½×80)로 잡혔을 수 있다.

## ③-2 독립 검증 (금떵이, 2026-12-15 12:52 — 드라이브에서 내려받은 mp3 직접 재측정)
- **무결성**: 드라이브 사본 md5 = 리포 blob md5 (`b1fd2316c65091fcfb0f94120e28b3ac` tuned_1 / `0386cfce53e8ffb4335249d0b259a4f5` tuned_2). 업로드된 파일이 리포와 같은 파일이다.
- **포맷**: 284.96초 · 44.1kHz 스테레오 · 192,049bps · 6,840,679바이트 ×2 · LUFS **-16.27** ×2 (TP -2.43 / -3.33 dBTP, LRA 2.10 / 5.00).
- **다른 곡 맞음**: 앞 60초 파형 상관계수 tuned_1 vs tuned_2 **-0.016**, tuned_1 vs `#326`_7801 **+0.000**, tuned_2 vs `#326`_7802 **+0.002**.
- **측정 구간을 바꿔도 같은 방향인지**(같은 도구·120초 창 3개):

| 파일 | 0–120초 | 90–210초 | 165–285초 |
|---|---|---|---|
| `#326` seed 7801 | 1.01 kHz · 펄스 0.15 | 1.02 kHz · 0.19 | 1.89 kHz · 0.39 |
| `#326` seed 7802 | 0.57 kHz · 0.17 | 0.63 kHz · 0.14 | 0.65 kHz · 0.20 |
| `#329` seed 7901 | **2.05 kHz · 0.47** | **1.99 kHz · 0.52** | **2.00 kHz · 0.44** |
| `#329` seed 7902 | **0.39 kHz · 0.47** | **0.42 kHz · 0.57** | **0.64 kHz · 0.65** |
| ACE-Step 1.5 (120초 곡) | 1.48 kHz · 0.67 | — (곡 길이 밖) | — |

- 전체 길이(285초)로 재도 같은 방향: tuned_7901 1.99 kHz·펄스 0.44 / tuned_7902 0.50 kHz·0.57 / `#326`_7801 1.38 kHz·0.27 / `#326`_7802 0.62 kHz·0.17 / ACE-Step 1.48 kHz·0.67.
- **BPM 추정치는 쓰지 않는다**: 온셋 자기상관이 배수·반박자(40.1≈½×80, 161.5≈2×80)로 잡혀 곡·구간마다 40/160으로 요동한다. 리듬은 '펄스' 값으로만 본다.
- 2kHz 이상 에너지 비율은 tuned_7901 0.64~0.65%로 `#326`_7801(0.63%)과 거의 같다 — 스펙트럼 중심이 2배로 올라간 것은 **0.5~2 kHz 중고역 에너지가 올라간 것**이지 2 kHz 위가 늘어난 것이 아니다.
- **가사**: `#326`과 같은 빈 lrc 경로(보컬 토큰 0)로 생성했다. 구조상 가사·발성 토큰이 모델에 들어가지 않았고, 실제로 허밍·숨소리가 섞였는지는 청취로만 확인 가능(미확인).
- **사실 요약**: seed 7901은 cfg 6.5·새 프롬프트에서 밝기·리듬이 둘 다 크게 올라갔고(1.01→2.05 kHz, 0.15→0.47), seed 7902는 리듬은 올라갔지만(0.17→0.47) 밝기는 오히려 조금 내려갔다(0.57→0.39~0.64). 좋고 나쁨은 판정하지 않는다.

## ④ 남은 것
- 주열님 청취 후 채택 결정, 10시간 본편 반영 여부.
- 라이선스: 코드·DiT Apache-2.0, VAE 가중치 `ASLP-lab/DiffRhythm-vae` 는 Stability AI Community License(연 매출 1M USD 미만 무료·등록과 "Powered by Stability AI" 표기 의무). 이번에 등록·표기 하지 않음.

## ⑤ 로그
(커밋 후 `git log --oneline -3` / `git status --short` 는 커밋 메시지·PR 로 대체)

## ⑥ 실패 시 다음 한 수
해당 없음(성공). 청취 후 불만이면 cfg·프롬프트만 바꿔 같은 명령 재실행.
