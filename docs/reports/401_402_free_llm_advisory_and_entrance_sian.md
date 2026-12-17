# #401·#402 무료 모델 자문 + 현관 가림막 토끼 5컷 시안 — 실행 보고

2026-12-17 13:35~13:48 (집 PC 워커), 요청: "도그들에게(모델들에게) 물어봐줘".

## 무엇을 했나
| 주문 | 스크립트 | 결과 |
|---|---|---|
| `claude_task_401_light_free_llm_advisory.txt` | `scripts/free_llm_advisory.py` (신규) | 제공자 4곳 중 3곳 답변 (173초) |
| `claude_task_402_light_rabbit_entrance_sian.txt` | `scripts/shotkit_sian_html.py` | 1차 시안 5컷·17초, ok (21초) |
| `claude_task_403_light_exaone_advisory_retry.txt` | `scripts/free_llm_advisory.py` (`--providers exaone --max-tokens 16000`) | 실패 — 120초 read timeout |
| `claude_task_404_light_rabbit_entrance_sian_v2.txt` | `scripts/shotkit_sian_html.py` (스펙 `402b`) | 2차 시안 5컷·18초, ok |

## 1) 자문 결과 요약 (원문: `out/401_free_llm_advisory.md`, 드라이브 `ref_reports/401_free_llm_advisory.md`)
| 제공자 | 모델 | 시간 | 글자 | 결론 |
|---|---|---|---|---|
| groq | `openai/gpt-oss-120b` | 3.5초 | 1,259 | ① 고정 자산 팩 + 번호 선택 |
| nvidia | `qwen/qwen4-35b-a3b` | 64.4초 | 2,057 | ① (가장 구체적) |
| exaone | `k-exaone` | 91.5초 | 430 | ① — `MAX_TOKENS` 로 잘림 |
| openrouter | `meta/muse-ember-1.1:free` → `google/gemma-4-31b-it:free` | 0.4초 | 0 | 404(무료 슬러그 종료)·429 |

공통 근거: 12GB에서 Wan 2.2가 이미 GPU를 점유 / 생성형 캐릭터 시트는 컷마다 귀·눈·볼이 어긋남 /
리깅 수작업 비용 / shotkit 표에 컷 번호가 이미 있어 LLM은 자산 번호만 고르면 됨.

추천 오픈소스(모델 주장): kohya_ss LoRA · AnimateDiff(groq), Qwen-Image-Edit · kijai `ComfyUI-WanVideoWrapper`(nvidia).
외부 확인: AnimateDiff 라이선스 파일 Apache-2.0이나 README 에 "released for academic use" 문구 → 상업 사용 확인 필요.
Qwen-Image-Edit Apache 2.0·20B, GGUF Q4 1024×1024 피크 약 12.4GB(추정) → 12GB는 오프로드 전제의 경계선.

## 2) 시안 (원본: 드라이브 `ref_reports/sian_rabbit_entrance_curtain_living.html` / `..._v2_living.html`)
- v1(17.0초, 5컷): 컷4 주의 문구 없음, 훅이 ECU(얼굴만), 자막이 해설식("커튼을 설치하는 장면").
- v2(18.0초, 5컷): 훅 MS(문 전체+토끼 전신), 자막 5개 모두 시청자 시점, 컷4에 `커튼봉은 따로고 아래 틈은 남아요`(kicker `주의`), CTA `프로필에서 27번 보세요` + `프로필 → litt.ly [27번]`.
- v2 원문에 모델이 흘린 러시아어/중국어 토큰 2개(`пред判`·`行动`)가 있어 사본에서만 고쳤다.

## 알아둘 것
- 네 주문 모두 `DIRECT_SCRIPT` 직행(0원) 레인이 아니라 클로드 haiku 레인으로 실행됐다(건당 $0.01, 합계 약 $0.04, #399·#405 보고와 같은 증상). 스크립트 자체는 `studio.gemini_text` 무료 체인만 호출한다.
- K-EXAONE 재질의는 토큰을 늘리자 120초 타임아웃 → 완전한 세 번째 의견은 미확보.
- 신규 파일: `scripts/free_llm_advisory.py`, `tests/test_free_llm_advisory_401.py`(5개 통과), `docs/specs/401_free_llm_advisory_prompt.md`, `docs/specs/402_rabbit_entrance_curtain.json`, `docs/specs/402b_rabbit_entrance_curtain.json`, `studio/direct_lane.py` 허용목록 등록.
