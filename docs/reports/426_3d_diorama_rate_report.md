# 426 3D 디오라마 1컷(금리 인상) 실측 렌더 보고서

- 성공: 1차(A) 150장 렌더 51.3초(프레임당 중앙값 0.263초), QC 통과, MP4 5.0초.
- 안전영역 5개 띠 알파 픽셀 침범 0, 후광 검사 ring 픽셀 0. 알파 검사 통과(단 edge_vs_opaque_ratio 0.92~0.93, 아래 8번 참고).
- 2차(B, 다른 각도 재사용) 총 42초(렌더 40.7초), 30분 이내, scene.blend 변경 없음.

## 1. HEAD
시작 a662736 / 끝(보고서 커밋 전) a662736. 인터프리터: studio/.venv python (numpy 2.5.5, Pillow 13.0.0). ffmpeg/ffprobe 9.1 있음.

## 2. 1차 컷(A)
RC=0, ok=true, engine BLENDER_EEVEE, samples 32, view_transform Standard(sRGB), CPU(compute NONE).
render.stats: count 150 / min 0.253 / median 0.263 / mean 0.342 / p95 0.292 / max 11.608(첫 프레임 워밍업) / total 51.295초. wall 51.295초, over_budget=false (상한 1800초 대비 약 2.9%).

## 3. 카메라·구도 (A)
distance 13.7035, azimuth 28.5 -> 35.5, elevation 30.0, focal 42mm, lens_shift [-0.0049, 0.0237], projected_bbox_px [63,639,1020,1495], inside_subject_window=true.

## 4. 장면
오브제 9개(삼각형): island 24, bank 644, rate_stack 146, house 54, house_arrow 110, factory 1232, factory_weight 24, coins 324, road 12. 사람 캐릭터 0. 조명 key/fill/rim 3개, 재질 15개.

## 5. 검수 (qc.json)
- 프레임 150장, 1~150 연속, 1080x1920 RGBA.
- edge_vs_opaque_ratio: f0001 0.9293, f0076 0.9198, f0150 0.9300 (straight_alpha_like=true).
- 후광(흰/검 배경): white_ring_dark_px 0, black_ring_light_px 0 (3프레임 모두).
- 안전영역 띠(progress_bar/kicker/headline/chiron/ticker) 알파 픽셀 모두 0, bands_total_in=0.
- diorama_rate_preview.mp4: 1080x1920, 30fps, 5.0초, 150프레임, yuv420p, 444,243 B.
- bbox_first 항목은 passed=false(정보성 항목, QC 전체 ok=true에는 영향 없음). bbox_first (69,669)-(997,1454).

## 6. 2차 컷(B, 재사용)
CUT2_SECONDS=42(30분 이내). render.stats: count 150 / median 0.264 / mean 0.271 / p95 0.281 / max 1.009 / total 40.722초.
카메라: distance 13.7122, azimuth 105.0 -> 111.0, elevation 25.0, focal 48mm, lens_shift [-0.0184, 0.0099], bbox_px [48,636,1031,1504], inside_subject_window=true.
scene.blend 실행 전후 140,888 B / 14:48 그대로(덮어쓰기 없음).

| 항목 | 1차 A | 2차 B |
|---|---|---|
| 프레임 수 | 150 | 150 |
| 프레임당 중앙값(초) | 0.263 | 0.264 |
| 총 렌더(초) | 51.295 | 40.722 |
| 안전영역 침범 px | 0 | 0 |
| edge_vs_opaque_ratio(f1/f76/f150) | 0.929/0.920/0.930 | 0.963/0.966/0.974 |
| MP4 | 5.0초 ok | 5.0초 ok |

2차 QC는 --skip-halo 로 후광 검사를 하지 않았다.

## 7. 드라이브 업로드 (G:\내 드라이브\shorts-queue\3d_exp)
diorama_rate_preview.mp4 444,243 / diorama_rate_grid.png 674,005 / diorama_rate_safety.png 468,260 / diorama_rate_manifest.json 22,987 / diorama_rate_qc.json 5,090 / diorama_rate_frame0001.png 980,266 / frame0075.png 982,062 / frame0150.png 982,722 / diorama_rate_preview_cut2.mp4 455,956 / diorama_rate_grid_cut2.png 656,916 / diorama_rate_manifest_cut2.json 22,280. 전부 성공.

## 8. 오류/경고
errors·warnings 모두 빈 배열(두 컷). 주의: edge_vs_opaque_ratio 가 0.92~0.97 로 높게 나온다(edge 픽셀 수가 불투명 픽셀 수에 가까움). 스크립트 판정은 통과지만 지표 정의를 확인해 볼 만하다. 눈으로 본 검수는 하지 않았다(금떵이·주열님 몫).

## 9. 다음 단계
이 컷을 StoryGenNews 슬롯에 얹어 자막과 실제 합성하는 1편을 만든다.

RESULT {"ok":true,"frames150":true,"edge_ok":true,"bands_px":0,"cut1_median_s":0.263,"cut2_seconds":42,"mp4_ok":true}
