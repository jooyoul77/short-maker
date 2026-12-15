# #340 음성 엔진 비교 — Gemini TTS vs CosyVoice 2

| 엔진 | 모델/버전 | 블록 | 초 | F0 중앙(Hz) | F0 IQR | LUFS | CER | 숫자 누락 | STT 들은 말 |
|---|---|---|---|---|---|---|---|---|---|
| Gemini TTS | gemini-3.8-flash-tts (voice Kore) | b1 | 7.82 | 197.5 | 88.4 | -16.04 | 0.0 (raw 0.2198) | 없음 | 원엔 환율이 100엔당 816원까지 내려왔습니다. 19년 만에 가장 낮은 값이에요. |
| CosyVoice2 | 0.5B (실행 실패) | b1 | - | - | - | - | - | - | 합성 못 함 |
| Gemini TTS | gemini-3.8-flash-tts (voice Kore) | b2 | 11.56 | 210.5 | 92.8 | -15.69 | 0.0 (raw 0.25) | 없음 | 다만 11일에는 822원으로 6원 가까이 되돌렸습니다. 다음 주 일본은행 결정, 816원 선이 지켜지는지 함께 보시죠. |
| CosyVoice2 | 0.5B (실행 실패) | b2 | - | - | - | - | - | - | 합성 못 함 |

CER 은 대본·STT 를 둘 다 `canon`(숫자·한글수사 표준형)으로 맞춘 뒤 잰 값이다. raw 는 한글 수사 그대로 비교한 값(STT 가 숫자로 적어 부풀려짐).

## ΔF0 (b2 − b1)
- Gemini = +13.0Hz (197.5 → 210.5)
- CosyVoice2 = 측정 불가(합성 실패)
- 참고: v4 Qwen `188 → 197` (+9Hz)

## 합본 (Gemini)
- 길이 19.98초 · 용량 481005바이트 · LUFS -16.19 (목표 -16.0 대비 -0.19) · 48kHz mono mp3 192k, 블록 사이 0.6초 무음
- CosyVoice2: 없음

## Gemini 설정
- 모델 `gemini-3.8-flash-tts` (두 블록 모두 같은 모델, 블록별 1회 호출 = 총 2회), 태그 `[calm and clear]`, style_dropped = False
- 프롬프트 앞 40자: `[calm and clear] 원엔 환율이 백엔당 팔백십육 원까지 내려왔`

## CosyVoice 2 설치 결과 (실패)
- 단계: §4-6(로드)에서 중단. 1~5단계(repo clone, py3.10 venv, torch 2.3.1+cu121, 최소 패키지, 모델 다운로드)는 성공.
- python 3.10 · torch 2.3.1+cu121 (CUDA 사용 가능) · GPU RTX 4070 SUPER 12GB(사용 약 1.9GB).
- 모델 경로 `D:	ools\CosyVoice\pretrained_models\CosyVoice2-0.5B` (약 6GB 내외). modelscope 속도 약 1~2MB/s, 10분 제한으로 두 번 끊겨 이어받음. 설치 총 소요가 60분 상한을 넘겼다(대부분 다운로드).
- 마지막 오류: `ModuleNotFoundError: No module named 'whisper'` (CosyVoice 2 코드 import 시). `pip install openai-whisper` 로 풀릴 가능성이 있으나 상한 초과라 시도하지 않았다(추측이며 미확인).
- GPT-SoVITS 는 통합팩 여부를 확인하지 않았고 시도하지 않았다.

## 사실만(수치 근거)
- Gemini 는 블록 간 F0 중앙이 +13Hz, IQR 은 88.4/92.8 로 비슷하다. 두 블록 모두 STT 에서 숫자 누락 없음.
- 블록 간 음색이 같은지는 사람이 들어서 판단한다.

## 실패·미확인
- CosyVoice 2 샘플 없음(위 원인). 설치 이어서 하려면 venv 에 whisper 설치 후 `python tools/voice_compare_340.py --cosy --export --verify --upload`.
- F0 자기상관 측정은 블록별 loudnorm 이득을 합본 기준으로 적용한 48kHz wav 에서 쟀다.

RESULT {"gemini": "ok gemini-3.8-flash-tts", "cosyvoice2": "failed: missing module whisper after 60min install cap", "cosy_seconds": 0, "drive": "voice_compare_340"}
