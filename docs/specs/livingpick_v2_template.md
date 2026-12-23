# 리빙픽 v2 `대수술` 템플릿 (설계·틀 — 렌더·발행 금지)

> 근거: `docs/skills/livingpick-hook-structure/SKILL.md`(레퍼런스 3편 실측), `STANDARDS.md`(컷·1포인트 차트), `BRAND_DESIGN_SYSTEM.md`.
> 충돌 시 `STANDARDS.md`·`BRAND_DESIGN_SYSTEM.md` 우선. 구현은 `python -m studio.fallback_coder`가 하고, 이 문서는 계약만 정한다.
> 선행: `#7979189641` 매뉴얼 완료 후 적용.

## 0. 한 줄 정의
"반복 도입부 없이, 문제 한 컷 → 가상 무대 비포/애프터 → 가격·실익 비교표 → 행동 유도 1줄" 로 끝나는 25~32초 쇼츠. 1편 = 1개념.

## 1. 하지 않는 것 (대수술 대상)
- 채널 인사·"안녕하세요 리빙픽입니다" 류 **반복 도입부 삭제**. 0초부터 문제 장면.
- 같은 문장 구조의 훅 반복 금지(최근 5편 훅 첫 어절이 겹치면 `hook_type` 교체).
- AI 손 클로즈업, 차트 2포인트 이상, 영어 혼입, "링크" 단어 금지(→ 설명란·고정댓글).

## 2. 4막 구조와 시간 배분

| 막 | 시간 | 화면 | 대사 규칙 |
|---|---|---|---|
| ① 문제 | 0~5s | 불편 장면 즉시(첫 컷 0.6~1.2s). 자막 첫 프레임부터 | 공감 질문 1 + 손실 1("~시죠?" + 구체 손실). 40자 이내 |
| ② 비포/애프터 | 5~16s | **가상 무대**(`assets/studio_kit/` 세트장·소품 바이블 고정 자산). 좌=비포, 우=애프터 또는 컷 전환 | 제품 한 줄 + 변화 한 줄. 효과는 말이 아니라 컷으로 증명 |
| ③ 가격/실익 비교표 | 16~25s | 1포인트 표(아래 §4). ECharts 아님, 코드 렌더 표 | 숫자는 TTS 한글 읽기(`normalize_tts_text`) |
| ④ 행동 유도 | 25~30s | 제품 사진 + 상품번호 | **정확히 1줄**: "설명란·고정댓글에서 `번호` 확인" (`subId` 포함 링크는 설명란·고정댓글 쪽에만) |

컷 길이: 문제 구간 0.5~0.8s, 증명 구간 0.8~1.2s, 평균은 `STANDARDS §1` 범위 안.

## 3. 주문서 JSON 슬롯 (`shorts-queue/orders/`)

```json
{
  "template": "livingpick_v2_daesusul",
  "hook_type": "pain | count | question",
  "problem": {"question": "≤20자", "loss": "≤20자"},
  "stage": {"before": "가상 무대 비포 묘사", "after": "애프터 묘사", "kit_ref": "assets/studio_kit/<세트>"},
  "compare": {"rows": [{"label": "", "old": "", "new": ""}], "headline": "1포인트 문장 ≤16자"},
  "price": {"old_cost": 0, "new_cost": 0, "unit": "원", "basis": "월|회|년"},
  "cta": {"line": "≤24자 1줄", "product_no": "", "sub_id": "lp-<YYMMDD>-<slot>"},
  "tts_engine": "edge_sunhi"
}
```

- 슬롯 검증: `cta.line` 1줄·마침표 없음, `sub_id` 필수(없으면 `inventory.stamp_*` 가 붙인 값 사용, 블로그 M-002 규칙과 동일하게 원본 링크는 변형 금지·subId만 허용).
- `price.old_cost`/`new_cost` 는 실제 상품 데이터 기반만. 근거 없는 "N% 절약" 금지.

## 4. 가격/실익 비교표 규격
- 행 3개 이하, 열 3개(항목·기존·이 제품). 강조 셀 1개(1포인트 원칙, 골드).
- 실익 = `기존 총비용 − 새 총비용` 을 한 숫자로 제시(예: "한 달 이만 삼천 원 절약"). 계산식은 리포트(`tts_text`·`voice_info.json`)에 남긴다.
- 표 글자 높이 화면 2.5% 이상(모바일 가독), 자막과 겹치지 않게 하단 22% 비움.

## 5. 성우·TTS
- **기존 검증 성우 = Edge SunHi(소희) 그대로.** 경제 채널 앵커 마스터(+15%·+3Hz) 적용 금지(`BRAND_DESIGN_SYSTEM.md` 171행).
- 가격·수량은 한글 읽기 + 단위 띄어쓰기. 대본 수정 후에는 voice 폴더를 비우고 재생성(wav 재사용 함정).

## 6. 대본 골격 (예시 틀, 값만 교체)
1. (문제) "{불편}, 저만 그런 거 아니죠? {손실}까지 생기잖아요"
2. (비포) "지금은 {비포 상태}"
3. (애프터) "이거 하나로 {애프터 상태}"
4. (실익) "{기존 비용} 쓰던 걸 {새 비용}에, 한 달 {절약액} 아껴요"
5. (행동) "상품 번호 {번호}, 설명란·고정댓글에 있어요"

## 7. 검수 게이트
- [ ] 첫 컷 ≤1.2s, 첫 3초 안에 "내 얘기/이득"
- [ ] 반복 도입부 0, 인사말 0
- [ ] 차트·표 1포인트, 숫자 TTS 한글화
- [ ] `python -m ai_gateway.anti_ai_check "대본"` 통과, 번역투·영어 없음
- [ ] CTA 1줄 + `sub_id` 존재, "링크" 단어 없음
- [ ] 성우 SunHi 유지, `quality_gate` PASS 후에만 `D:\shorts_preview\` 복사
- [ ] 렌더 전 컨펌: 대본 전문 + 스틸 시트 먼저 보고(리빙픽 규칙)

## 8. 구현 지시(후속, fallback_coder 대상)
- `tests/test_livingpick_v2_template.py`: 슬롯 스키마 검증(필수 키·길이·sub_id), 4막 시간 합 25~32s, CTA 1줄.
- 신규 모듈은 `studio/pipeline/` 아래 주문서 검증기 + 막별 컷 플래너. 기존 `living_slots.py`(why_need·use_scene)는 `problem`·`stage` 로 매핑.
