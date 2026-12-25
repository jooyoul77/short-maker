---
name: video_qa_and_audio
description: 영상 QA·음성 표준 체크리스트. Audio-First, VoxCPM2+clean_ref.wav, tts_text 이중 대본, 30ms/15ms/-45dB, jitter<=3.0%, QA 우회 금지.
---

# video_qa_and_audio

| 칸 | 내용 |
|---|---|
| **목적** | 음성이 깨지거나 QA 를 우회해 나간 영상이 발행되는 일을 막는다. |
| **필수 입력** | 주문서 JSON · 대본(`script`) + 읽기용 `tts_text` · `clean_ref.wav` · 렌더 산출 mp4 · `voice_info.json` |
| **통과 기준** | 아래 체크리스트 전부 PASS + `ai_gateway/quality_gate.py` PASS |
| **자주 터지는 실패 Top 3** | ① 대본 수정 후 voice 폴더를 안 비워 옛 wav 재사용 ② 숫자·단위를 한글 읽기로 안 바꿔 TTS 오독 ③ 컷 경계 클릭·무음 구간 노이즈(보호/페이드 누락) |

## 체크리스트
1. **Audio-First**: 음성을 먼저 확정(길이·컷 타이밍 기준)한 뒤 영상·자막을 맞춘다. 영상에 음성을 끼워 맞추지 않는다.
2. **영구 음성 표준**: `VoxCPM2 + clean_ref.wav`. 다른 화자·레퍼런스로 바꾸려면 주열님 컨펌.
3. **이중 대본**: 화면 자막용 `script` 와 읽기용 `tts_text`(`이만 삼천팔백 원` 식 한글 읽기+단위 띄어쓰기)를 분리. `voice_info.json` 에 `tts_text` 가 남았는지 확인.
4. **오디오 처리**: 컷 경계 보호 **30ms** · 페이드 **15ms** · 무음/바닥 노이즈 **-45dB 이하**.
5. **싱크**: 자막·음성 `jitter <= 3.0%`. 초과하면 FAIL(`ai_gateway/jitter_check.py`, 실패 코드 `jitter_fail` — `docs/reason_codes.md`). 3.0% 는 주열님 지시값이며 코드 임계값과 일치하는지 미확인.
6. 대본을 고쳤으면 voice 폴더(기존 wav)부터 비우고 재생성.
7. 검수본은 `python tools/preview_copy.py 파일...` 로 `D:\shorts_preview\` 에 복사.
8. **자막 가독성(2026-12-25, 다음 제작분부터 적용)**: 자막 y≈1425 하단 안전 위치 유지(`short_28_real_v3` 검증값 15.5%→1.51%). 한 줄당 핵심 숫자·키워드 **딱 1단어만** 강조색(노랑/빨강), 나머지는 기본색. 화면 중앙 큰 자막 금지. 기존 영상 재렌더·재합성은 하지 않는다.

## 중단 규칙
- **QA 우회 금지**(게이트 스킵·임계값 완화·수동 PASS 처리 금지).
- 같은 영상이 **2회 연속 QA 실패하면 중단**하고 실패 항목·로그 경로·추정 원인만 보고한다. 3회째 재시도 금지.
