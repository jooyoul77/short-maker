# Blender 실사 디테일 4종 (격리 설치, Test/blender_detail_pack/)

테스트 Blender: 5.2.6 LTS (`D:\tools\3d-studio\blender-5.2.6-windows-x64`). 클론 `--depth 1`, Prod·발행 큐 미접촉, 외부 텍스처 일괄 다운로드 없음.

| 애드온 | 버전 | 라이선스 | Blender 최소 | 5.2.6 로드/등록 | 비고 |
|---|---|---|---|---|---|
| nabrahma/RealWorn | 3.5.0 | GPL-3.0+ | 5.2.0 | PASS (register/unregister) | 5.2 이상 필수 |
| transposet/livepbr-blender-extension | 1.1.0 | GPL-3.0+ | 4.2.0 | PASS | 재질은 온라인 카탈로그(CC0)에서 받는 방식, 일괄 다운로드 안 함 |
| sandner-art/grit | 0.9.0 | GPL-3.0+ / 텍스처 CC0 | 4.5.0 | PASS, 자체 smoke 43/43 | 렌더 스틸 생성에 사용 |
| caspianmoon/open_painter | 0.19.0 | GPL-3.0+ | 5.2.0 | PASS (register/unregister) | 저장소 300MB(테스트·예제 포함) |

## 스모크 렌더
- Grit `apply_hard_surface` 를 큐브(SCIFI_HULL)·바닥(ANCIENT_STONE)에 헤드리스 적용, Cycles 24샘플 → `D:\shorts_preview\blender_detail_pack\detail_smoke.png` (패널·리벳·모서리 마모·돌 바닥 확인).
- RealWorn 은 로드만 확인했고 적용 렌더는 하지 않았다. 텍스처 세트·페인트 마스크가 필요하다.
- 다시 실행하려면 `Test/blender_detail_pack/smoke_render.py`, `load_test.py` 를 `blender -b --factory-startup --python` 으로 돌린다 (작업 폴더는 `Test/blender_detail_pack`).

## 결과: 4종 모두 PASS (버전 비호환 없음)
