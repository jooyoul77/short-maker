# cinematic-city-blender 이식 설계 (2026-12-27, 격리 파일럿)

원본: Prithvi-Web/cinematic-city-blender (MIT) → `repo/` (shallow clone, 커밋 e507bb4, 175MB는 대부분 media/). 기존 Prod·`blender_kit` 무변경.
> `repo/` 는 외부 코드. 커밋 대상 아님(.gitignore 처리). 스크립트는 `scripts/`, 산출물은 `out/`.

## 1. 호환성
- 원본 기준: macOS + Blender 5.3(.sh 스크립트, python3, OIIO). 로컬: **Blender 5.2.6 LTS** (`D:\tools\3d-studio\blender-5.2.6-windows-x64`), Windows.
- 1.2GB 씬은 저장소에 없음. 씬은 `source/*.py`가 코드로 생성(외부 에셋 0) → 통째 사용 시 `.sh`·OIIO·8K 16bit 가정 때문에 Windows 직행 불가. **기법만 선별 이식**(백로그 메모와 동일 결론).
- 5.2.6 에서 `Mix` 노드(RGBA)·Object Info Random·Camera Data·EEVEE 모두 동작 확인. `use_nodes` 는 6.0 제거 예고 경고만 있음.

## 2. 핵심 3기법 코드 구조
| 기법 | 원본 위치 | 이식 구조 (이 폴더) |
|---|---|---|
| Ch5 부품별 미세 색 랜덤화 | `source/lib/mats/base.py` `rnd` = 부품 Random + Object Random×7.317 (인스턴스도 달라짐) | `scripts/pilot_still.py` `mat()`: Object Info.Random → ColorRamp(1±spread) → 기준색 Multiply. 오브젝트마다 톤·색조 흔들림 |
| Ch9 안개·빛줄기 후처리 | `source/pipeline/atmos.py`(froxel 48줄) + `look.json` 다이얼 | `scripts/post_haze_qa.py`: 깊이 PNG(카메라 거리 emission 오버라이드)로 Beer-Lambert 안개 + 해 방향 방사 블러 32탭. 노이즈 0. **원본은 태양 그림자맵 froxel 적분 — 이식판은 약식**(그림자 있는 빛줄기 아님) |
| Ch10 타일 QA | `source/check.py tiles` + `verify.py` | 같은 파일 하단: 4x3 타일 100% 크롭 → 죽은 검정·과노출·평탄·마젠타 수치 판정(PASS/FAIL) |

실행: `blender -b -P scripts/pilot_still.py -- <out>` → `studio\.venv python -I scripts/post_haze_qa.py <out>`

## 3. 역할 분담
- **클로드**: 기법 선별·설계·원본 의미 해석(froxel/그림자맵 같은 난해부), 최종 룩 판정, 판정 기준(임계값) 확정.
- **무료 로컬 모델 (qwen3:14b / qwen2.5-coder:14b, GPU 렌더 유휴 시)**: ① 원본 `mats/*.py` 49재질 중 단순 재질을 `mat()` 헬퍼 호출로 기계 변환하는 반복 작업 ② 타일 QA 로그(JSON) 요약·불합격 타일 원인 후보 나열 ③ look.json 다이얼 값 스윕 스크립트 초안. 구현은 CLAUDE.md 원칙대로 `fallback_coder`(무료 체인) 우선.
- **qwen3-vl:8b**: 타일 PNG 를 보고 "번짐·띠·이상 색" 1차 육안 보조(최종은 클로드/주열님).
- 이번 야간 작업에서는 로컬 모델을 **실제로 돌리지 않음**(설계만).

## 4. 재현 결과
- `out/final.jpg` 1280x720, 1장. EEVEE 렌더 약 14초(beauty+depth). `D:\shorts_preview\cinematic_city_pilot.jpg` 복사.
- 타일 QA: 12타일 중 2타일(t20·t23, 도로 하단) `flat` → **QA_FAIL**. 도로가 단색 평면이라 맞는 판정. 원본의 요지(눈으로 보기 전에 숫자로 잡기)가 작동함을 확인.
- 한계(정직): 건물은 큐브+띠창뿐이라 "시네마틱" 룩은 아님. 창 emission 은 안개·노출에 묻힘. 안개 거리·빛줄기 강도는 임의값. 원본 룩 재현이 아니라 **3기법 파이프의 동작 확인**.

## 5. 다음 단계 제안 (미실행, 주열님 결정)
1. 도로·건물에 원본 `lib/textures.py` 절차 텍스처 이식(평탄 FAIL 해소).
2. Ch9 를 원본 그림자맵 froxel 로 교체(진짜 빛줄기).
3. 기존 `blender_kit` 에 넣으려면 별도 지시(이번엔 미접촉).
