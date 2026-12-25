# Froggie 마스터 재설계서 (2026-12-25, 설계만 — 렌더·설치·파일삭제 없음)

목표: 원작 Froggie 1:52 완성 샷(깊이 전/중/원 16/27/56%, 채도 133, 명도 109, 색 #36341F·#5C6831·#A8B64D)을 **0원 풀스택**으로 근사 재현한다. 입력: `docs/reports/froggie_rebuild_plan.md`, `Test/blender_froggie_8step/`, `studio/blender_kit/*`, #8064167081.

> 확인 메모: 지시서의 `01b_blockout_overlay.png` 는 `Test/blender_froggie_8step/` 에 **없다**(blend·py·json 만 있음). 오버레이 결과는 `s1b_blockout.blend` 를 다시 열어야 볼 수 있어 이번엔 열지 않았다(렌더 금지). 통나무/팔 어긋남은 지시서 설명을 근거로 삼았다. `painterly_kit.py` 도 아직 없다(계획 단계). `goldfish_review` 라는 이름의 스크립트도 레포에 없어, 같은 취지(문서만 주고 백지 상태 LLM 1회 리뷰)로 `qwen3:14b` 를 직접 호출했다.

## 1. 기존 산출물 판정표 (삭제는 주열님 OK 전 금지 — 판정만)

| 산출물 | 판정 | 한 줄 근거 |
|---|---|---|
| `froggie_object_layout.json` (물체별 실측 좌표, 카메라 35mm eq) | **재사용** | 원작 크롭 실측이라 유일한 정답지. 단 ±0.02 눈대중이라 4단계 `qa_gate --ref` 로 보정 |
| `s1b_blockout.py` (JSON→회색 Workbench 실루엣) | **재사용(수정)** | 구조(JSON 구동)는 맞다. 통나무·팔 어긋남은 y 깊이 고정값(`YL`)·`GL` 스케일 가정 탓으로 보여 좌표 변환만 고친다 |
| `s1b_blockout.blend` / `.blend1` | **보류** | 어긋난 결과물. 새 blockout 이 통과할 때까지 비교 기준으로만 둔다 |
| `s1_blockout.py/.blend/.blend1`, `s1_compare.py`, `s1_send.py` | **폐기 후보** | 1b 가 대체. 삭제는 OK 후 |
| `s1b_compare.py` | **재사용** | 오버레이 비교 루프. `qa_gate --ref` 로 흡수 |
| `Test/blender_froggie_study/froggie_recipe.py` (차광판 조명) | **재사용(조명 7단계만)** | 차광판 방식이 원작 1:16 과 일치 |
| `post_style.py` (13줄) | **보류** | 컴포지터 수치(Soften 0.223/Sharpen 0.35/Glare)로 다시 쓸 때 참고 |
| `froggie_rebuild_plan.md` | **재사용** | 원작 수치·한계(유료 애드온 불가)의 근거 문서 |
| `deep_analysis/` (프레임·키프레임) | **재사용** | 참조 이미지 원본. 이동·삭제 금지 |
| 구체 대용 개구리(과거 시도) | **폐기** | 원작은 자작 스컬프트 메쉬. 구체는 plan 에서 이미 부적합 판정 |
| "Open Painter 로 붓터치" 가정 | **폐기** | 원작은 Stylized Asset Suite Pro(유료). 헤드리스 사용 검증도 없음 |

## 2. 보유 툴 역할 배치표 (8단계 1:1)

공통 안전망: `schema`(JSON 주문서 검증) → `guard`(보호 대상 수정 감지·원복) → `judge`(gemma4:12b/qwen3-vl:8b 결함 판정, 실패 시 ERROR 로 정직 표기) → `qa_gate`(부양·카메라 막힘·블랙/화이트아웃).

| 단계 | 쓸 툴 | 하는 일 | 검증 (합격선) |
|---|---|---|---|
| 1 blockout | Blender 5.2.6 헤드리스 + `nodekit` + 고친 `s1b_blockout.py` | layout JSON → 회색 프록시(통나무 실린더·잎 평면·개구리 구체 3개) | `qa_gate --ref`: 원작 크롭과 오버레이, 물체 중심 오차 ≤0.03(정규화), 3층 깊이 비율 16/27/56% ±5%p |
| 2 model | MPFB2는 사람용이라 **제외**. CC0 low-poly 개구리(~600tri) 임포트 + 수동 보정, 잎은 Plane+Extrude+Wave | 개구리 실루엣(눈 2·모자·나비넥타이)·잎 메쉬 | 실루엣 IoU(마스크 비교) ≥0.8, `qa_gate` 부양 0mm |
| 3 color | `visual_analyzer` 팔레트 3색을 머티리얼에 직접 주입, Layer Weight→Color Ramp(Constant) 림 | 면 단위 단색 + 림 하이라이트 | `visual_analyzer` 재측정: 채도 133·명도 109 각 ±10%, 팔레트 ΔE 허용 안 |
| 4 texture | 내장 Texture Paint(잎맥 손그림), Noise·Wave 노드(나뭇결), `livepbr` 소수 재질(통나무) | 맥·결·나이테 | 눈판정은 `judge` 보조, 합격은 "3m 거리 같은 느낌" 비교 시트 1장 |
| 5 materials | 툰 셰이더(자체) + Solidify 뒤집힌 면 아웃라인(두께는 원작 실측 후 결정) | 아웃라인·툰 램프 | 아웃라인 두께 픽셀 실측(visual_analyzer 에지 측정) ±1px |
| 6 sky | World 그라데이션 + 원경 잎 레이어 + 얕은 DOF | 원경 56% 비중 | 깊이 비율 재측정 |
| 7 sun | `froggie_recipe.py` 차광판 + Sun/Spot 웜 | 상단 좁은 빛 | `judge`: 그림자 방향 오차 ≤5°, 과노출 픽셀 ≤2%(`acceptance.yaml`) |
| 8 air | 컴포지터 Soften 0.223→Diamond Sharpen 0.35→Glare(Streaks 1.42/0.633/1.0), 그레인, 비는 Noise(15.5, Detail 2)+Floor, `on twos` 상수 보간 | 붓터치 대체 후처리·비 | 전 단계 합산 `visual_analyzer` 수치 + `judge` + 사람 최종 1탭 |

보조: `earshot`(소리·SFX)·`Sculta`(스컬프트 보조)·`RTX Video SR`(최종 업스케일)는 렌더 후 단계에서만. 7단계 이후 영상 합성 시 업스케일 순서는 "렌더 → 컴포지터 → SR".

## 3. 추가로 필요한 툴/에셋 갭

| 갭 | 무료 대안 | 설치/비용 | 권고 |
|---|---|---|---|
| 개구리 메쉬 | OpenGameArt "Frog low poly animated" (CC0, ~600tri 리깅) | 다운로드만, 0원 | **1순위.** 라이선스 파일 확인 후 `assets/cc0_models/` |
| 개구리 AI 생성 | 로컬 TripoSR / Hunyuan3D-2mini | GPU·VRAM·설치 시간, 메쉬 품질 불확실 | 보류(CC0 가 맞지 않을 때만) |
| 붓터치 질감 | 자체 `painterly_kit.py`(Noise 스탬프+Kuwahara 대용 컴포지터 노드+그레인) | 개발 시간만 | 신규 개발, 합격선은 "원작과 같다"가 아니라 "근사" |
| Stylized Asset Suite Pro | 없음(유료) | 결제 → **주열님 승인 필수** | 구매 안 함 전제 |
| 잎맥 | 내장 Texture Paint 손그림 | 0원, 수작업 | 잎 3~4종만 그려 재사용 |
| 비 | Noise+Floor 노드 | 0원, 수식 재구성 | 원작 식이 일부만 보여 **직접 튜닝** |
| Rigify | Blender 내장(활성화) | 0원 | 2단계 후 필요 시 |
| 물(Water) | 이 샷엔 없음 | — | 범위 밖 |

## 4. goldfish_review 결과 (백지 리뷰 1회, qwen3:14b)

(아래 5줄은 설계서 본문만 받은 모델의 응답이다.)

1. 0원 풀스택이라는 목표와 실제 구현 가능성 간의 괴리가 가장 큰 실패 요인이다.  
2. 개구리 메쉬의 CC0 자원 확보 여부가 프로젝트 진행에 직접적인 영향을 미친다.  
3. `painterly_kit.py` 와 `goldfish_review` 스크립트의 부재로 품질 검증이 불완전하다.  
4. 원작의 렌더 설정과 라이트링이 구체적으로 명시되지 않아 재현이 어렵다.  
5. 팀원 간 협업 및 역할 분담에 대한 가정이 전혀 없다.

- 감수 메모: 3번은 사실(도구 부재)이나 품질 위험으로는 약하고, 5번(팀 협업)은 1인 프로젝트라 무관해 **버린다**. 실제로 건질 것은 1·2·4번이다. 특히 4번(원작 렌더·라이팅 수치 미확보)은 채도/명도 외에 노출·그림자 수치가 없다는 뜻이라, 1단계 전에 원작 프레임에서 그림자 방향·대비를 추가 실측해야 한다.
- 이 리뷰는 1회성 로컬 모델 의견이며 합격 기준이 아니다.
