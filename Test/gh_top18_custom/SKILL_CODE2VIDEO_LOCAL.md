# SKILL: Code2Video 패턴 — 로컬 Blender 경량판

> **출처 확인 결과**: Code2Video 의 공식 저장소는 `showlab/Code2Video`(NUS Show Lab, 논문 arXiv 2510.01174)이며 **NVIDIA 가 아니다**. 방식은 Planner→Coder→Critic 3 에이전트가 **Manim 코드**로 교육 영상을 만든다(Blender 아님). 라이선스 MIT 는 제3자 요약으로만 확인, LICENSE 원문 미열람. 이 문서는 "코드 → 렌더 → 비평 → 수정 루프" 구조만 빌려 Blender 에 적용한 **자체 설계**이며 원 저장소 코드는 쓰지 않는다.

환경: Windows, Blender 5.2.6, RTX 4070 12GB. 기존 자산: `Test/cinematic_city_pilot/scripts/{pilot_still.py,post_haze_qa.py}`, `scripts/blender_critic_loop.py`, `docs/blender_methodology_v2.md`. **새로 만들기 전에 이것부터 재사용**.

## 루프 (최대 3회, 넘으면 중단·보고)
1. **Plan(1회, 텍스트)**: 씬 JSON — 피사체, 카메라(렌즈 mm·위치), 3분할 위치, 가림 허용 물체, 조명 방향.
2. **Code**: 무료 체인(`python -m studio.fallback_coder`)이 bpy 스크립트 생성. 클로드는 스펙·테스트만.
3. **Still**: 저해상도(960×540, Cycles 32샘플 또는 EEVEE)로 1장 + **Object Index 패스(피사체/가림막 마스크)** + depth 저장. GPU 렌더 유휴 확인 후.
4. **무토큰 QA**: `qa_check/qa_check.py::check_still(still, subject_mask, occluder_mask)`
   - 타일 4×3: dead-black / blown / flat / magenta
   - 피사체 가림 ≤ 15%, 3분할 교점 거리 ≤ 0.12
5. **실패 항목만** 코드 수정 지시(예: `occluded:0.40` → 카메라를 +X 로 2m). 통과하면 사람/LLM 이 스틸 1장만 본다.
6. 통과 후에만 풀 해상도 렌더.

## 토큰 절감 포인트
- 비평을 LLM 이미지 입력 대신 숫자 리포트(수십 토큰)로 대체 → 루프당 이미지 토큰 0.
- 풀 렌더는 QA 통과 후 1회.

## 한계 (정직 표기)
- 마스크 생성(Object Index 패스 → bool 배열)은 아직 미구현. 현재 어댑터는 마스크를 입력으로 받는다. 다음 단계: `pilot_still.py` 에 패스 출력 추가.
- "구도가 예쁜가" 같은 미적 판단은 못 한다. 3분할·가림·픽셀 결함만.
- 실제 Blender 5.2.6 로 이 루프를 돈 실행은 이번 작업에서 **하지 않았다**(단위 테스트만).
