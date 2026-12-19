# 제품 쇼츠 기본 합성 엔진 Remotion 전환 (2026-12-19)

## 변경
- 새 Remotion 컴포지션 `ProductShots` (`studio/fusion/remotion/src/components/ProductShots.tsx`): 정지컷은 CSS transform 서브픽셀 줌/팬(smoothstep, `kb` 의미 = 구 `segment_args` 와 동일), 외부 클립은 OffthreadVideo + 마지막 프레임 유지.
- `studio/pipeline/product_engine.py`: 컷 목록 → props → 1회 렌더(`video_noaudio.mp4`). 컷 잠금(#197)용 `seg/seg_NNN.mp4` 는 프레임 정확히 잘라 둔다.
- `focus_short.render_segments`: 기본 `remotion`. 자막(kinetic_subs·#FFE500)·배지·72px CTA·BGM/SFX·LUFS(-14) 는 기존 `mux` 가 그대로 처리 → 주문서 필드 변경 없음.
- 컷 전환은 하드컷 유지(자막·효과음 싱크가 컷 경계 기준이라 크로스페이드를 넣지 않음).

## 롤백 (즉시)
우선순위: CLI `--engine ffmpeg` > 주문서 `"video_engine": "ffmpeg"` > 환경변수 `SHORTS_VIDEO_ENGINE=ffmpeg` > 기본 remotion.
컷 잠금 재렌더(`lock`)와 Remotion 렌더 실패(노드 없음 등)는 자동으로 FFmpeg 경로로 떨어진다(워커 무중단).

## 스모크
| 항목 | 결과 |
|---|---|
| `pytest` (test_product_engine·test_real_photo·test_361_speed_opt) | 52 통과 |
| `short_24_order.json` 재합성 (`--reuse --no-upload`) | 36컷·49.8s·-14.43 LUFS, `quality_gate_passed: true`, `video_engine: remotion` |
| 동일 3컷 합성 프레임 수 | remotion 180 = ffmpeg 180 |

## zoompan 대비 개선 (격자 이미지, 줌인 컷 60프레임 격자선 서브픽셀 추적)
| 지표 | remotion | ffmpeg zoompan |
|---|---|---|
| 궤적 5차 다항 적합 잔차 rms | 0.071px | 0.225px |
| 최대 잔차 | 0.20px | 0.55px |
| 프레임 가속도 std | 0.153 | 0.517 |
→ 떨림 약 3배 감소. 측정: `scripts/product_engine_jitter.py <폴더>` (`<폴더>/remotion|ffmpeg/video_noaudio.mp4`).
렌더 시간: 3컷 기준 remotion 13s(기동 비용 포함) vs ffmpeg 3.7s. 36컷은 전체 파이프라인 3분 36초.

## 참고 (이번 스모크에서 확인된 기존 사항)
KPI ⑤(무음 구간·음량 편차)는 엔진과 무관한 TTS 쪽 기존 항목.
