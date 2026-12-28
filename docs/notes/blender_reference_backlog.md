# Blender 참고 레퍼런스 백로그

## Prithvi-Web/cinematic-city-blender (2026-12-27 메모)
- 링크: https://github.com/Prithvi-Web/cinematic-city-blender (MIT, 2026-12-16)
- 구성: 외부 에셋 0개, 재질 49개, 옥상 소품 35개, 15챕터 가이드, `cinematic-blender-shots` 스킬 포함
- 주의: macOS / Blender 5.3 기준 → Windows에서는 통째 사용 말고 기법만 선별 이식 권장

### 핵심 이식 후보 3종
1. **Ch5** 부품별 미세 색 랜덤화
2. **Ch9** 안개·빛줄기 렌더 후처리 (노이즈 0, 고속)
3. **Ch10** 타일별 실제 픽셀 검수 QA

### 이식 완료 (2026-12-28) — `studio/blender_kit/cinema.py`
- MIT 라이선스·README 확인, 코드 복사 없이 재구현. 스펙 `docs/specs/cinema_port.md`, 테스트 `tests/test_cinema.py`(6건).
- Ch5 → `part_rnd`·`jitter_rgb`·`apply_part_jitter` / Ch9 → `apply_haze`(거리 안개+광선 행진 빛줄기, 노이즈 0) / Ch10 → `tile_boxes`·`check_tiles`·`save_tiles`.
- 스모크: `blender -b --python studio/blender_kit/cinema_smoke.py -- 출력폴더` 후 `python studio/blender_kit/cinema_smoke.py 출력폴더` (5.2.6 확인). Blender 내장 파이썬엔 yaml 이 없어 cinema.py 는 파일로 직접 로드한다.
- 한계: 빛줄기의 `lit_fn`(태양 그림자맵)은 호출자가 공급. 원본의 EXR 디노이즈·8K 파이프는 이식하지 않음.
