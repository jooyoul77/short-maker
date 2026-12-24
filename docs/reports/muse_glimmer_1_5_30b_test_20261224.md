# Muse Glimmer 1.5 30B 격리 테스트 (2026-12-24)

## 환경
- 설치 위치: `D:\tools\muse_glimmer_test\` (bin / models / bench / logs). 기존 Ollama·Cline·gh-chat-worker 설정은 건드리지 않음.
- 엔진: `ggml-org/llama.cpp` b13678 Windows CUDA 12.4 (신규 설치, 기존 llama.cpp 없음)
- 모델: `AtomicChat/Muse-Glimmer-1.5-30B-GGUF` **RCO · IQ2_XXS_RL 9.80GB** (SHA256 일치). mmproj 제외(텍스트 전용).
  - 참고: 이 저장소 루트의 9.8GB 파일은 `RCO`(GSQ 없음). GSQ-RCO 9.8GB 는 `comparison/` 폴더에 따로 있으나 README 권장은 RCO RL 이라 이쪽 사용.
- 실행: `llama-server --jinja -ngl 99 -c 4096 -np 1 -fa on` (RTX 4070 12GB, 전 레이어 GPU)
- 비교 대상: `my-coder:latest`, `qwen3:14b` (Ollama, num_ctx 4096, think off). 모든 모델 temperature 0.3, 같은 프롬프트 1회씩.
- 측정 스크립트/원본 결과: `D:\tools\muse_glimmer_test\bench\` (`bench.py`, `evalr.py`, `results\*.json`, `gen\*`)

## 결과
| 항목 | Muse Glimmer 30B (reasoning low) | my-coder | qwen3:14b |
|---|---|---|---|
| 생성 속도 | **39.5 tok/s** | 44.8 tok/s | 43.6 tok/s |
| 첫 토큰 지연(핫) | 0.25~0.65s (※생각 토큰 포함) | 0.1s (콜드 6.6s) | 0.1s (콜드 7.2s) |
| 최종 답까지 총시간 한국어/py/bpy | 12.8 / 7.5 / 27.0s | 10.1 / 2.6 / 9.5s | 10.7 / 4.4 / 11.1s |
| VRAM 피크(전체) | 10.98GB (유휴 1.56GB → 증가 ~9.4GB) | 10.5GB | 10.75GB |
| ① 한국어 한자·일본어 혼입 | 0 | 0 | 0 |
| ① 한국어 요약 품질 | 3문장 지시 정확 준수, 구어체(~해요), 훅 2개 자연스러움 | 2문장+불필요한 1줄(지시 미준수) | 3문장 준수, 문어체(~한다) |
| ② Python 함수 (단위테스트 7개) | PASS | PASS | PASS |
| ② Blender 5.2.6 bpy 실행 | **실패**: `ArrayModifier.offset` 없는 속성(정답 `relative_offset_displace`) | 실패: `'EEVEE'` enum 오류(5.x 는 `BLENDER_EEVEE`) | 실패: 같은 `'EEVEE'` 오류 |

### 메모
- Muse 는 **reasoning 모델**: 기본(xhigh)으로 두면 1,500토큰을 생각에 다 써서 최종 답이 비어 나옴(ko·bpy). `chat_template_kwargs={"reasoning_effort":"low"}` 로 낮춰야 쓸 만함(`enable_thinking=false` 는 효과 없음). 생각 토큰 때문에 체감 응답이 느림(bpy 27초 vs 10초대).
- `-c 4096` 이라 high/xhigh 추론은 컨텍스트 부족. 길게 쓰려면 `-c 8192+`(KV 로 VRAM 여유 약 1.2GB 라 빠듯).
- bpy 3종 모두 실패 — 서로 다른 API 오류(Muse 는 EEVEE 엔진은 try/except 로 정확히 처리했으나 Array 속성명 오류). 1회 표본이라 우열 단정 불가.
- 한자 섞임 없음. 한국어 톤은 Muse 가 가장 구어체에 가까움(쇼츠 훅용으로 유망).
- 정리: 테스트 서버(`llama-server` :8099) 종료, VRAM 1.56GB 로 복귀 확인. 설치는 `D:\tools\muse_glimmer_test\`(11GB)에 보존, 자동실행 없음. (현재 보이는 `llama-server.exe` 는 Ollama 자체 런너.)
- 한계: 프롬프트 3개×1회, 샘플 작음, 2비트 양자화 품질 손실 가능.

## 추천: **보류 (교체 안 함, 유지)**
- 속도·응답시간·코딩 정확도에서 기존 `qwen3:14b`/`my-coder` 대비 이점이 없음(더 느리고 VRAM 한계 근접).
- 한국어 구어체 훅·요약은 장점이 있어, 필요하면 `reasoning_effort=low` 로 **한국어 대본 초안 후보**로만 재평가(샘플 10개+ 권장).
