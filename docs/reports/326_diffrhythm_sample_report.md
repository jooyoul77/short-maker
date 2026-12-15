# #326 DiffRhythm 코지 로파이 샘플 보고서

## ① 결과
- 설치 성공(`D:\tools\DiffRhythm`, 격리 venv). 생성 성공: `DiffRhythm-1_2-full`, 285초, 2곡. 드라이브 업로드 완료(`G:\내 드라이브\shorts-queue\cozy_audio_compare\` mp3 2개 + `들어보기_326.txt`).
- mp3: `cozy_lofi/audio/samples/cozy_sample_diffrhythm_1.mp3`, `_2.mp3`

## ② 파일
| 곡 | seed | 길이 | LUFS(검증) | 비트레이트 | 크기 |
|---|---|---|---|---|---|
| 1 | 7801 | 284.96초 | -16.26 | 192k, 44.1kHz 스테레오 | 6.84MB |
| 2 | 7802 | 284.96초 | -16.27 | 192k, 44.1kHz 스테레오 | 6.84MB |
- 실행: `D:\tools\DiffRhythm\.venv\Scripts\python.exe cozy_lofi\audio\diffrhythm_sample.py --seeds 7801 7802 --audio-length 285 --tag full` (2패스 loudnorm I=-16 TP=-1.5 LRA=11 linear, 측정 input_i -13.17 / -14.51)
- DiffRhythm 커밋 `28ad63c add music prompt keywords dict` · Python 3.10 · torch 2.6.0+cu124 · 모델 `ASLP-lab/DiffRhythm-1_2-full`
- 설치 중 고친 것: `py3langid` 0.4.0 → **0.2.2** 고정(LangSegment 호환), espeakng-loader DLL 데이터 경로 오류 → 스크립트가 `ESPEAK_DATA_PATH` 를 `espeakng_loader.get_data_path()` 로 지정.

## ③ 사실 비교표
| 항목 | 값 |
|---|---|
| 곡당 제작 시간 | 31.6초 / 29.5초 (모델 로드 제외) |
| VRAM 피크(torch 할당) | 6.2GB |
| 원본 wav | 47.9MB ×2 (커밋 안 함) |
| 설정 | steps 32, cfg 4.0, chunked, audio-length 285, 가사 없음 |
| 프롬프트 | `Lo-fi chillhop, warm Rhodes electric piano, soft boom-bap drums, cozy rainy night, relaxing` |
| 실패 | 없음(재시도 2회는 위 설치 문제) |

## ④ 남은 것
- 주열님 청취 후 채택 결정 / 10시간 본편 반영 여부. 음질은 판정하지 않았다.
- 라이선스: 코드·DiT 는 Apache-2.0, **VAE 가중치(`ASLP-lab/DiffRhythm-vae`)는 Stability AI Community License**(연 매출 1M USD 미만 상업 무료·등록과 "Powered by Stability AI" 표기 의무, 초과 시 종료). 수익화 전 확인 필요. 이번엔 등록·표기 안 함.

## ⑤ 로그
커밋 후 `git log --oneline -3` 참조(이 파일 커밋 시점).

## ⑥ 실패 시 다음 한 수
해당 없음(성공).
