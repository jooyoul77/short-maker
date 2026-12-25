# 로컬 0원 3D Builds 설계서

> 작성: 클로드(설계만). 구현: `python -m studio.fallback_coder`(무료 체인) 또는 로컬 `qwen3:14b`. 연계: `#8060534195` Sculta 스모크, `docs/reports/blender_cli_forma_eval_20261223.md`.
> 상태: **설계 초안(코드 없음)**. 신규 폴더 `studio/builds3d/` 만 추가하고 기존 씬·발행 큐·`studio/blender_kit/` 기존 파일은 수정하지 않는다(import 만).

## 0. 목표와 비목표
- 목표: "120cm 캣타워 / 선반에 20kg 올리면 버티나?" 같은 주문을 **무료·로컬**로 모델링 → 물리 시험 → 검수 → 부품표(BOM)까지 자동화.
- 비목표: 실제 구조 안전 인증, 영상 렌더·발행(기존 파이프라인 담당), 유료 API 호출.

## 1. 3단 아키텍처

```
spec.json ─▶ [①모델링] ─▶ model.glb/.step/preview.png ─▶ [②물리] ─▶ physics.json ─▶ [③QA] ─▶ result.json
              qwen3:14b      (Sculta 또는 bpy 폴백)        Blender 5.2.6        qa_gate+gemma4
```

### ① 모델링 (qwen3:14b → Sculta-Pipe)
- `qwen3:14b`(Ollama)가 `spec.json` 을 읽어 **Sculta 파이프 스크립트(`model.sculta`)** 를 작성 → Sculta CLI 가 `.glb`·`.step`·무-GPU 4뷰 프리뷰 PNG 출력.
- 실행 규칙(평가서 보안 주의 반영): `--no-fs` 로 호출, 설치는 **GitHub 릴리스 SHA-256 검증 후 수동 1회**, `curl … agent-setup.md` 류 원격 문서 실행 금지, MCP 서버 미사용(CLI 외부 호출만 → GPL 전염 없음).
- **폴백**: Sculta 미설치/실패 시 `qwen3:14b` 가 `bpy` 박스·실린더 조합 스크립트를 작성(`blender_chanok_recipes` 스킬 참고) → Blender 가 `.glb` 로 내보낸다. 폴백도 같은 `parts.json`(부품 명세) 을 만든다.
- LLM 출력 검증: 파이프 문법 오류 시 오류 메시지를 붙여 **최대 2회 재시도**, 그래도 실패면 `status:"model_failed"` 로 종료(무한 루프 금지). 로컬 LLM 한도(ollama 8192 ctx, 백틱 잘림)는 메모리 `draft-module-llm-limits` 준수.
- 중간 산출물 `parts.json`: 부품별 `id, name, material, dims_mm, pos_mm, mass_kg(재질 밀도×부피), joint`.

### ② 물리 시험 (Blender 5.2.6 헤드리스 Rigid Body)
- 경로: `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe -b -P studio/builds3d/physics_blender.py -- <args>` (기존 `qa_gate.BLENDER` 상수 재사용).
- 절차: glb import → 부품별 `Rigid Body(ACTIVE, mass)`, 바닥 `PASSIVE` → **정적 하중 시험**(상판 중심에 `load_kg` 질량의 박스 낙하·안착) → **전복 시험**(바닥 평면을 0°→최대 각도까지 0.5°씩 기울이거나 측면 수평력 점증) → 240프레임 시뮬 후 기울기·이탈 측정.
- 부품 간 연결은 `FIXED` 제약(Rigid Body Constraint)으로 묶어 "붙어 있는 구조"로 취급.
- 판정 수치(기본값, `config/builds3d.json` 로 조정): 전복 = 질량중심이 지지다각형(바닥 접촉 부품의 convex hull) 밖으로 나가거나 최종 기울기 > 45°. 변형·처짐·재료 파손은 **모델링하지 않는다**(강체 한계 → 경고에 명시).
- 출력 `physics.json`: `{tilt_deg_final, tipover_angle_deg(전복 시작 각도), tipped(bool), max_displacement_mm, com_height_mm, support_polygon_margin_mm, load_kg_applied, frames}`.
- 타임아웃 120초, 실패 시 `status:"physics_failed"`.

### ③ 검수 (`studio/blender_kit/qa_gate.py` + gemma4:12b)
- 기존 `qa_gate.check_numeric`(공중부양·다리 누락) 재사용 + `check_still` 의 gemma4 비전 1회(과노출/블랙아웃/구도). **신규 래퍼** `studio/builds3d/qa_builds.py` 가 프리뷰 4뷰를 넘기고 "부품이 떠 있나·상판이 기울었나·치수 비율이 비정상인가"를 추가 프롬프트로 확인(gemma4 1회, GPU 렌더 유휴 확인 후 — CLAUDE.md 로컬 LLM 규칙).
- QA 원칙 유지: **자동 수정 후 재렌더 금지**. 불합격이면 원인 1줄+스틸만 `logs/process_events.jsonl`(domain=blender)에 기록하고 `result.json` 의 `fix_hints` 로 반환, 사람이 재주문.
- `fix_hints` 생성: 규칙 기반(전복→"밑판 폭 +X cm 또는 하단 무게 증가", 처짐 의심→"기둥 단면 확대") — LLM 없이 `hints.py` 의 표 룩업.

## 2. 입출력 스키마

### spec.json (입력)
```json
{
  "id": "cat_tower_120",
  "purpose": "캣타워",
  "dims_cm": {"w": 40, "d": 40, "h": 120},
  "material": "plywood_18mm",
  "load_kg": 6.0,
  "load_point": "top_center",
  "levels": 3,
  "options": {"max_tilt_deg": 45, "side_push_n": 30}
}
```
필수: `id`(영문·숫자·_), `purpose`, `dims_cm`(w,d,h 양수 ≤300), `material`(`data/materials.json` 키), `load_kg`(0<≤200). 그 외 선택. 알 수 없는 키는 거부.

### result.json (출력)
```json
{
  "id": "cat_tower_120",
  "status": "ok | model_failed | physics_failed | qa_failed",
  "pass": false,
  "tipped": true,
  "tipover_angle_deg": 11.5,
  "tilt_deg_final": 62.0,
  "safety_factor_est": 0.7,
  "bom": [{"part":"base","qty":1,"material":"plywood_18mm","dims_mm":[400,400,18],"mass_kg":1.5}],
  "total_mass_kg": 9.8,
  "qa": {"numeric": [], "vision": "PASS"},
  "fix_hints": ["밑판 폭 40→60cm 로 늘리면 전복 각도 약 +9° 추정"],
  "artifacts": {"glb":"...","step":"...","preview":"...","physics":"..."},
  "disclaimer": "시뮬레이션 추정치이므로 실물 테스트 필수"
}
```
- `disclaimer` 는 **항상 포함**(§4). `pass = !tipped && tipover_angle_deg ≥ options.max_tilt_deg 기준 && qa 통과`.
- 산출물 폴더: `studio/builds3d/out/<id>/` (git 제외).

## 3. 무료 모델 코딩 작업 분할표
공통 규칙: 각 태스크 ≤100줄, 단일 파일, **테스트 먼저**(클로드가 `tests/test_builds3d_*.py` 계약 작성) → 무료 체인이 구현. 검증은 `studio\.venv\Scripts\python.exe -m pytest tests\<파일> -q`. Blender·Ollama 필요 항목은 테스트에서 mock/skip, 스모크는 별도 명령.

| # | 파일 | 내용 | 줄 | 검증 |
|---|---|---|---|---|
| T1 | `studio/builds3d/schema.py` | spec/result 검증·기본값·`disclaimer` 상수 | ~90 | `pytest tests/test_builds3d_schema.py` (필수키·범위·미지키 거부) |
| T2 | `studio/builds3d/data/materials.json` + `materials.py` | 재질 밀도·마찰·BOM 단가 없음(0원) 룩업 | ~60 | `pytest tests/test_builds3d_materials.py` (밀도×부피=질량) |
| T3 | `studio/builds3d/prompts.py` | qwen3 시스템/유저 프롬프트 빌더(spec→Sculta 지시, 8192ctx 안 맞추기) | ~80 | `pytest tests/test_builds3d_prompts.py` (토큰 근사 ≤6000) |
| T4 | `studio/builds3d/llm_model.py` | Ollama 호출→스크립트 추출(백틱 제거)·재시도 2회 | ~100 | `pytest` + mock Ollama 응답 |
| T5 | `studio/builds3d/sculta_run.py` | Sculta CLI 호출(`--no-fs`, 타임아웃), glb/step/png 수집, 미설치 감지 | ~90 | `pytest`(subprocess mock) ; 스모크 `python -m studio.builds3d.sculta_run selftest` |
| T6 | `studio/builds3d/bpy_fallback.py` | Sculta 불가 시 bpy 박스 조합 스크립트→glb 내보내기 + `parts.json` | ~100 | `pytest` (parts.json 질량합 검증) |
| T7 | `studio/builds3d/physics_blender.py` | Blender 내부 실행: import·Rigid Body·낙하/기울임·`physics.json` | ~100 | 스모크 `blender.exe -b -P ... -- --selftest` (상자 1개 안착 tipped=false) |
| T8 | `studio/builds3d/physics_run.py` | Blender 서브프로세스 호출·타임아웃·JSON 파싱 | ~70 | `pytest`(mock) |
| T9 | `studio/builds3d/judge_tip.py` | 지지다각형(convex hull)·COM 마진·전복 판정 순수 함수 | ~80 | `pytest tests/test_builds3d_judge.py` (사각 밑판 COM 안/밖 케이스) |
| T10 | `studio/builds3d/hints.py` | 판정→`fix_hints` 룩업 표 | ~60 | `pytest` |
| T11 | `studio/builds3d/bom.py` | parts.json→BOM 집계(동일 부품 qty 병합) | ~60 | `pytest` |
| T12 | `studio/builds3d/qa_builds.py` | `qa_gate` 재사용 래퍼+gemma4 추가 프롬프트 | ~80 | `pytest`(ask_fn 주입 mock) |
| T13 | `studio/builds3d/run.py` | CLI `python -m studio.builds3d.run spec.json` : ①→②→③ 오케스트레이션, `result.json` 작성 | ~100 | 스모크 아래 |
| T14 | `tests/test_builds3d_e2e.py` | 전 단계 mock 통합 + 금지 경로 쓰기 없음 확인 | ~80 | `pytest tests/test_builds3d_e2e.py` |

**실행 순서**: T1·T2·T9·T10·T11(순수 로직, 의존 없음) → T3·T4·T5·T6 → T7·T8 → T12 → T13·T14. 순수 로직은 `qwen3:14b`/무료 체인 모두 쉬워 1회 성공 가능; T7(bpy API)은 난도 높아 2회 실패 시 클로드 **최소 패치만**(CLAUDE.md 예외).

### 스모크 시나리오 (예: 120cm 캣타워 / 선반 하중)
1. `data/examples/cat_tower_120.json` (w40·d40·h120·합판 18mm·6kg) → 기대: 폭이 좁아 `tipover_angle_deg` 산출, BOM ≥ 5부품, `result.json` 생성.
2. `data/examples/shelf_20kg.json` (벽걸이 아닌 자립 선반 80×30×120cm, 상단 20kg) → 기대: 전복 여부 판정+`fix_hints`.
3. `data/examples/box_stable.json` (넓은 낮은 상자) → 기대: `tipped=false` (회귀용 양성 대조).
명령: `studio\.venv\Scripts\python.exe -m studio.builds3d.run studio/builds3d/data/examples/cat_tower_120.json` → `out/cat_tower_120/result.json` 존재·`disclaimer` 포함 확인.

## 4. 안전선
- **경고 필수**: 모든 `result.json`·프리뷰 이미지 캡션·BOM 출력 상단에 `"시뮬레이션 추정치이므로 실물 테스트 필수"`. 사람·반려동물이 올라가거나 매다는 구조(캣타워·선반·벽걸이·의자)는 `safety_factor_est` 를 **참고용**으로만 표기하고 "안전하다" 단정 문구 금지. 영상·블로그에 쓸 때도 이 문구 유지.
- 강체 시뮬은 처짐·파손·접합부 강도·동적 충격을 모르므로 `pass=true` 는 "전복 시험 한정 통과"의 뜻.
- **수정 금지**: 기존 씬(`.blend`)·`shorts-queue/`·발행 큐·`queue/`·`studio/.env`·`studio/blender_kit/*` 기존 파일. 신규 코드는 `studio/builds3d/`·`tests/test_builds3d_*.py`·`docs/` 에만 쓴다. `run.py` 는 쓰기 경로를 `studio/builds3d/out/` 로 제한(경로 탈출 검사 테스트 포함).
- 업로드·발행·결제·로그인 없음. 네트워크 호출 없음(Sculta 설치 1회 제외, 해시 검증).
- 비밀 값 출력 금지, UTF-8(BOM 없음).

## 5. 위험·미결정
| 항목 | 내용 | 대응 |
|---|---|---|
| Sculta 신뢰성 | 평가서: 사칭 사이트·바이럴 별 | 공식 릴리스 해시 검증, 미설치여도 bpy 폴백으로 동작 |
| qwen3:14b 품질 | 파이프 문법 오류 가능 | 재시도 2회 후 실패 종료, 폴백 경로 |
| 강체 한계 | 파손·처짐 불가 | 경고문+`pass` 의미 한정 |
| GPU 경합 | 렌더 중 gemma4 | 유휴 확인 후 실행, 아니면 vision `skipped` 로 기록 |
| 주열님 확인 필요 | Sculta 설치 허용 여부(외부 바이너리) | 미승인 시 폴백만 구현(T5 보류) |

## 6. 인수 기준
- T1~T14 pytest 통과, 스모크 3종 `result.json` 생성, 금지 경로 변경 0건(`git status` 로 확인), disclaimer 누락 시 테스트 실패.
