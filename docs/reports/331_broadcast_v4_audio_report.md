# #331 방송국 v4 음성 보고서 (#339)

## 1. 결과
- mp3 broadcast_331_v4_audio.mp3 · 47.938초 · 1,152,045B · mp3 · LUFS -13.73 · seeds [202] · 게이트 불합격 · 검사 ['발음 게이트 불합격 — 사유는 voice.gate.reasons']

## 2. 바꾼 파일
| 파일 | 내용 |
|---|---|
| tools/broadcast_331_demo.py | REPAIR_SEEDS=(202,) · BGM_ON=False · export_audio · --audio 분기 |
| tests/test_broadcast_331.py | 신규 3개(끝에만 추가) |
| docs/reports/331_broadcast_v4_audio_report.md | 이 보고서 |

## 3. 블록
| id | 장면 | 문장 | 합성초 | seed | 시도 | 정렬 | CER | 숫자 누락 | 게이트 |
|---|---|---|---|---|---|---|---|---|---|
| b1 | 1 | ['s1', 's2'] | 11.06 | 202 | 1 | whisper_align | 0.0091 | [816.0] | False |
| b2 | 2 | ['s3', 's4', 's5'] | 17.815 | 202 | 1 | whisper_align | 0.0168 | [] | True |
| b3 | 3 | ['s6', 's7', 's8'] | 16.513 | 202 | 1 | whisper_align | 0.0112 | [] | True |

게이트 사유: ['b1 CER 0.0091 · 누락 [816.0]']

## 4. 앰비언스 없음
- bgm = {'status': 'off', 'offset_db': None, 'ratio_db': None, 'clipped_samples': 0} · BGM_ON=False · mix_ambience 호출 0회
- 영상 경로는 `BGM_ON=True` 로 되돌리면 v3 와 동일.

## 5. 합본 STT 전문

100엔 2816원까지 내려왔습니다. 19년 만에 가장 낮은 값이에요. 다만 11일에는 822원으로 6원 가까이 되돌렸습니다. 17일과 18일 일본은행이 금리를 또 올릴 것으로 보입니다. 31년 만에 가장 높은 금리가 되는데도 애화는 오히려 약해졌습니다. 816원 19년 만 최저 31년 만 금리 인상 새 숫자만 기억하세요. 10만엔이면 81만 6 ,280원, 822원이던 11일보다 6천원 적습니다. 여행 가시는 분은 유리하고 일본에서 버시는 분은 분리합니다. 다음 주 일본은행 결정 816원 선이 지켜지는지 함께 보시죠.

## 6. 무변경 함수
render_clips · assemble · join_clips · build_ass · build_frames · black_frames · xfade_offsets · write_report · selftest 는 고치지 않았다.

## 7. 실패·미확인
- ['발음 게이트 불합격 — 사유는 voice.gate.reasons']
- 영상은 렌더하지 않았다.
