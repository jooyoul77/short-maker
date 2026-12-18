# 426 - 3D 디오라마 1컷(금리 인상) 실측 렌더 보고서 (v2 구도)

- 성공: 1차(A) 150장 렌더·검수 모두 통과, 1차 프레임당 중앙값 0.285초, 총 43.9초(상한 1800초의 2.4%).
- 알파: 흰/검 배경 후광 0픽셀, 안전영역 5개 띠 침범 0픽셀, 해상도 1080x1920 RGBA 150장 연속.
- 2차(B, 같은 scene.blend 재사용) 총 44초(렌더 42.2초), scene.blend 변경 없음. 구도 눈검수는 금떵이·주열님 몫.

## 1. HEAD
- 시작 HEAD: d418f8d / 끝 HEAD(보고서 커밋 전): d418f8d
- 인터프리터: studio/.venv (numpy 2.5.5, Pillow 13.0.0), ffmpeg/ffprobe 9.1 있음

## 2. 1차 컷(A)
| 항목 | 값 |
|---|---|
| RC / ok | 0 / true |
| render.stats | count 150, min 0.267, median 0.285, mean 0.293, p95 0.316, max 1.045(첫 프레임), total 43.924 |
| wall_seconds / over_budget | 43.924 / false |
| engine / samples | BLENDER_EEVEE / 32 (폴백 없음) |
| view_transform | Standard (sRGB) |

## 3. 카메라·구도 (A)
distance 13.7035, azimuth 28.5 -> 35.5, elevation 30.0, focal 42mm, lens_shift [-0.0049, 0.0237], projected_bbox_px [63, 639, 1020, 1495], inside_subject_window true (창 x48-1032, y520-1620), safety_shrinks 1.

## 4. 장면
오브제 9개(삼각형): island 24, bank 644, rate_stack 146, house 54, house_arrow 110, factory 1232, factory_weight 24, coins 324, road 12. 사람 캐릭터 0. 조명 3개(key/fill/rim).

## 5. 검수 (qc.json) ok=true
- 프레임 150장, 1~150 연속. 해상도 1080x1920 RGBA.
- edge_vs_opaque_ratio: frame1 0.9412 / frame76 0.9086 / frame150 0.9172. straight_alpha_like true, alpha_edge_ok true. (비율 자체가 0이 아니라 안티앨리어싱 가장자리 픽셀이 있다는 뜻이며, 스크립트 판정은 통과.)
- 후광: 흰 배경 어두운 ring 0, 검은 배경 밝은 ring 0 (frame 1/76/150 모두, ring 약 8.6k px).
- 안전영역 띠별 알파 픽셀: progress_bar 0, kicker 0, headline 0, chiron 0, ticker 0 (합계 0).
- 참고: qc.json `passed.bbox_first` 는 false 로 기록됨(합격 판정 항목 아님, ok 에는 영향 없음).
- preview mp4(ffprobe): 1080x1920, 30fps, 5.0초, 150프레임, yuv420p, 439,697바이트.

## 6. 2차 컷(B, 재사용)
| 항목 | A(1차) | B(2차) |
|---|---|---|
| 프레임 수 | 150 | 150 |
| 프레임당 중앙값(초) | 0.285 | 0.273 |
| 총 렌더초 | 43.924 | 42.243 |
| 셸 기준 CUT2_SECONDS | - | 44 (30분 이내 O) |
| 안전영역 침범 px | 0 | 0 |
| azimuth | 28.5 -> 35.5 | 105 -> 111 |
| elevation / focal | 30 / 42mm | 25 / 48mm |
| distance | 13.7035 | 13.7122 |
| bbox_px | [63,639,1020,1495] | [48,636,1031,1504] |

- B 의 inside_subject_window true, safety_shrinks 0. QC ok=true(후광은 --skip-halo), edge ratio 0.9519 / 0.9672 / 0.9746. mp4 5.0초 451,728바이트.
- scene.blend 는 실행 전후 140,718바이트·수정시각 14:55:38 그대로(덮어쓰기 없음).

## 7. 드라이브 업로드 (G:\내 드라이브\shorts-queue\3d_exp)
diorama_rate_preview.mp4 439,697 / diorama_rate_preview_cut2.mp4 451,728 / diorama_rate_grid.png 674,907 / diorama_rate_grid_cut2.png 649,143 / diorama_rate_safety.png 471,679 / diorama_rate_manifest.json 22,979 / diorama_rate_manifest_cut2.json 22,289 / diorama_rate_qc.json 5,093 / diorama_rate_frame0001.png 984,699 / frame0075.png 986,105 / frame0150.png 984,512. 모두 업로드 성공.

## 8. 오류/경고
manifest·manifest_cut2 의 errors/warnings 모두 비어 있음. qc errors 비어 있음.

## 9. 다음 단계
이 컷을 StoryGenNews 슬롯에 얹어 자막·헤드라인과 실제 합성하는 1편을 만든다.

RESULT {"ok":true,"frames150":true,"edge_ok":true,"bands_px":0,"cut1_median_s":0.285,"cut2_seconds":44,"mp4_ok":true}
