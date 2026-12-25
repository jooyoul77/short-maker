# Blender 방법론 4종 격리 적용 결과 (2026-12-25)

경로 `Test/blender_lab_v2/` (Prod 스크립트·큐 미접촉). Blender 5.2.6 LTS, 로컬 gemma4:12b 비전. 유료 API·대용량 모델 0.

| # | 방법론 | 결과 | 비고 |
|---|---|---|---|
| 1 | gokayfem/video-to-blender `nodekit` | **PASS** | 요구 Blender 5.2+ = 현 PC 5.2.6 호환. `NK Grass Tuft` 헤드리스 빌드(432 verts, 경고 0) + `validate.py` FAILURES 0 |
| 2 | danielsobrado/Codex-and-Blender | **PASS (개념 이식)** | 원본 전체 도입 대신 `acceptance.yaml`+해시 가드 이식. 변조 감지·원복·삭제감지·미측정=실패 pytest 3건 통과 |
| 3 | Jiacheng8/CEVR judge | **부분 PASS** | gemma4:12b 비전 동작(7~22초). 실제 스틸 2장 모두 PASS(결함 없음). 양성 대조(밝기 3.2배)는 `overexposed` FAIL 정상 검출 |
| 4 | blender-mcp-synthgen 스키마 | **PASS** | 실제 5.2.6에서 Geometry 264·Shader 99 노드 소켓 추출 → `blender_node_schema.json`, lookup pytest 3건 통과 |

## 호환성 차이·한계
- nodekit: 5.2 미만 Blender 에서는 불가. 우리 PC 는 5.2.6 이라 무수정 동작. 스모크 로그에 린트 경고 2건은 테스트 래퍼의 미사용 노드뿐.
- acceptance: 우리 4대 결함 기준(공중부양 0mm·그림자 5°·노출 2%·카메라 0.25m)은 **임계값 판정과 변조 가드만** 구현. 측정값(공중부양 mm 등)을 씬에서 뽑는 bpy 측정기는 미구현 → 아직 실제 렌더 자동판정은 안 됨.
- judge: 1턴 판정만 검증. 2턴(수정 후 재판정) 루프는 수정 대상 코드가 없어 미실행. 판정의 `code_hint`는 "몇 번째 줄" 수준이 아니라 대상·방향 수준(코드를 안 보여주므로). 12b 비전은 관대한 편이라 양성 대조 1건만 확인 — 미묘한 결함(그림자·공중부양) 검출력은 미검증.
- 스키마: `dir(bpy.types)` 접두로 수집, 생성 불가 노드는 제외. 5.2.6 한정이며 Blender 업데이트 시 재추출 필요.

## Prod 승격 권장 순서
1. **스키마 그라운딩(4)** — 위험 0, 소켓 환각 즉시 방지. `mbuild_*` 생성 시 lookup 선검증.
2. **acceptance 가드(2)** — `blender_critic_loop.py` 에 보호 파일 해시 가드 연결, 이후 측정기 추가.
3. **독립 심판(3)** — 양성 대조를 늘려(공중부양·그림자 합성 샘플) 검출력 확인 후 critic loop 에 투입.
4. **nodekit(1)** — 풀·안개 등 필요한 노드 그룹만 선별 사용(39개 전체 도입 불필요).

산출물: `Test/blender_lab_v2/{nodekit_smoke,acceptance,judge,schema,out,vendor}`. vendor 는 MIT 원본 사본(라이선스 동봉).
