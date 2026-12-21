# 한국어 TTS 교차 조사 (2026-12-21, 조사 전용: 설치·코드 수정 없음)

## 결론
- **1안: Gemini 3.8 Flash TTS(Kore)를 채널 성우로 고정한다.** 목표 품질이 Gemini 자체이고 이미 연동돼 있다(`studio/pipeline/gemini_tts.py`). 무료 한도를 넘으면 같은 모델을 유료로 쓴다.
- **2안: Google Cloud Chirp 3: HD(`ko-KR-Chirp3-HD-Kore`)를 A/B 청취 후보로 둔다.** 월 100만 자 무료라 분량 걱정이 없다. Gemini Kore 와 같은 소리인지, 억양이 비슷한지는 **미확인**이다.
- **로컬 12GB 모델 중에는 "Gemini 급"이라고 확인된 것이 없다.** 오프라인 예비용으로만 본다. 이미 설치한 CosyVoice2 를 쓰고, 다음에 시험한다면 VoxCPM2 다.
- 이번 조사에서는 새 음성을 만들거나 들어 보지 않았다. 자연스러움 최종 판단은 청취로 해야 한다.

## 성우가 바뀌는 지점 (일관성 목적에서 가장 중요)
- `gemini_tts.MODELS` 는 3.8 Flash → 2.5 Flash → 3.8 Flash-Lite 순서로 넘어가고, 모두 실패하면 Edge SunHi 로 폴백한다. 한도가 차면 모델이나 성우가 바뀔 수 있다.
- 경제 채널 기본은 Edge SunHi, 리빙픽은 Qwen 소희다(`BRAND_DESIGN_SYSTEM.md`). Gemini 로 통일하려면 코드와 규칙 문서를 함께 고쳐야 한다(이번 범위 밖).
- 권장: 모델 1개를 고정하고, 실패하면 다른 성우로 바꾸지 말고 대기하거나 유료로 처리한다.

## 비용
| 항목 | 값 |
|---|---|
| Gemini 무료 (저장소 실측 2026-12-03) | 모델당 프로젝트당 하루 10회. 대본 전체를 1회로 합성하므로 모델 고정 시 하루 10편 |
| Gemini 3.8 Flash TTS 유료, 음성 출력 100만 토큰 | $9 → **2027-01-01 부터 $18** |
| 50초 쇼츠 1편 (초당 25토큰, 계산값, 입력 텍스트 비용 제외) | 약 $0.011 → 2027년 약 $0.023 |
| Chirp 3: HD | 월 100만 자 무료, 이후 100만 자당 $30. 쇼츠 1편 400자 가정 시 월 약 2,500편 |

- 무료 티어에 보낸 내용은 Google 제품 개선에 쓰이고 사람이 검토할 수 있다. 유료는 쓰지 않는다.
- **다중 키 로테이션은 권하지 않는다.** 한도는 키가 아니라 프로젝트 단위라 같은 프로젝트 키는 효과가 없다. 프로젝트·계정을 늘려 한도를 피하는 것은 Google API 약관 2.d(한도 우회 금지)에 걸려 계정이 제한될 수 있다.
- 유료 전환과 Cloud 결제계정 등록은 결제 항목이라 컨펌이 필요하다.

## 자체 실측 (#340·#341b, 새로 측정한 것 아님)
| 항목 | Gemini 3.8 Flash (Kore) | CosyVoice2 0.5B zero-shot |
|---|---|---|
| STT CER | 0.0 | 0.0054 |
| F0 표준편차(억양 폭) | 64~69 Hz | 39~47 Hz |
| 블록 간 F0 차 | 13.0(2회 호출) / 5.4(1회 호출) | 14.0 |
| 결함 | 끝부분 합성 버스트(후처리로 제거) | 지시문 방식은 지시문을 읽어 버림 |

## 로컬 오픈소스 (RTX 4070 SUPER 12GB)
| 모델 | 한국어 근거 | 클로닝 | VRAM | 상업 이용 | 판단 |
|---|---|---|---|---|---|
| CosyVoice2 / 3 | 지원. 위 실측(2) | zero-shot | 12GB 에서 실행 확인(2) | Apache-2.0 | 예비용. 억양 폭이 좁음 |
| Qwen3-TTS 1.7B | 외부 WER 3.18 | 3초 | 현재 사용 중 | Apache-2.0 | AI 티 불만의 당사자. 클로닝(Base) 방식은 별도 청취 필요 |
| VoxCPM2 | 외부 WER 3.44 | 가능, 스타일 지시 | 약 8GB | Apache-2.0 | 다음 시험 후보 |
| GPT-SoVITS v2ProPlus | 지원 | 1분 음성 학습 | 추론 4.5~6GB | **미확인** | 학습 품이 듦. 라이선스 먼저 확인 |
| Chatterbox Multilingual V3 | 지원 | 가능 | 미확인 | MIT | 2026-08 부터 유지보수 중단 |
| Supertonic 3 | 외부 WER 2.69 | 없음 | CPU 가능 | OpenRAIL-M | 고정 성우로는 가능. 억양은 청취 필요 |
| Fish-Speech 1.5 | 지원 | 가능 | 미확인 | **불가**(CC-BY-NC-SA) | 제외 |
| F5-TTS | 미확인 | 가능 | 미확인 | **불가**(가중치 CC-BY-NC) | 제외 |

WER 은 발음 정확도이며 억양의 자연스러움이 아니다. 출처마다 순위가 다르다.

## 클라우드 API
| 서비스 | 한국어 | 비용 | 비고 |
|---|---|---|---|
| Gemini TTS | 실측 양호 | 위 비용 표 | 1안 |
| Chirp 3: HD | ko-KR 공식 지원 | 월 100만 자 무료 | 2안. 결제계정 필요 |
| Chirp 3 Instant Custom Voice | ko-KR 공식 지원 | 100만 자당 $60, 무료분 없음 | 성우 복제 필요할 때만. 본인 동의 녹음 필요 |
| ElevenLabs | 한국어 품질 미확인 | 1,000자당 $0.08~0.10(자료 상충) | 무료 플랜 상업 조건 미확인 |
| 타입캐스트 API | 국내 서비스, 품질 비교 안 함 | 월 15,000자 무료, $15=20만 자 | 상업·출처표기 조건 확인 필요 |
| 수퍼톤 Play | 국내 서비스, 품질 비교 안 함 | $14.99=10만 크레딧(약 150분) | 제3자 자료, 공식 확인 필요 |

## 다음 단계 (승인 시)
1. 같은 대본 2개를 Gemini Kore 와 Chirp3-HD Kore 로 뽑아 블라인드 청취.
2. Gemini 채택 시 모델 고정 + 다른 성우 자동 폴백 제거.

## 작성 방식·출처
- 1차 표 초안: 무료 체인(nvidia `qwen/qwen4-35b-a3b`). 출력이 중간에 잘려, 최종 표는 클로드가 조사 자료로 다시 작성했다.
- 웹 조사는 클로드가 직접 했다. 가격·약관은 공식 페이지를 요약 도구로 읽은 것이고, 모델 정보 상당수는 제3자 자료다.
- [Gemini 가격](https://ai.google.dev/gemini-api/docs/pricing) · [Gemini 약관](https://ai.google.dev/gemini-api/terms) · [Google API 약관](https://developers.google.com/terms) · [Gemini 한도](https://ai.google.dev/gemini-api/docs/rate-limits)
- [Cloud TTS 가격](https://cloud.google.com/text-to-speech/pricing) · [Chirp 3 HD](https://docs.cloud.google.com/text-to-speech/docs/chirp3-hd) · [Instant Custom Voice](https://docs.cloud.google.com/text-to-speech/docs/chirp3-instant-custom-voice)
- [한국어 TTS 리더보드](https://paperswithcode.co/benchmark/open-tts-leaderboard-korean) · [오픈 TTS 비교](https://quantacloud.net/guides/open-source-tts-models)
- [GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS/wiki) · [Chatterbox](https://github.com/resemble-ai/chatterbox) · [F5-TTS](https://github.com/SWivid/F5-TTS) · [Fish-Speech 1.5](https://huggingface.co/fishaudio/fish-speech-1.5)
- [ElevenLabs API 가격](https://elevenlabs.io/pricing/api) · [타입캐스트](https://typecast.ai/kr/learn/professional-tts-cost-commercial-use-2026/) · [수퍼톤 Play](https://supertone.ca/en/play)
