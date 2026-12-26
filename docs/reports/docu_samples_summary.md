# 다큐 오픈소스 5종 샘플 요약 (2026-12-27)
Prod 무변경. 기존 설치·렌더 산출물에서 대표 프레임만 추출(재렌더·유료 API 없음). 원본 `Test/docu_tools/`, 모음 `Test/docu_samples/`, 시트 `D:\shorts_preview\docu_tools_5_samples.jpg`.

| 도구 | 결과 | 비고 |
|---|---|---|
| OpenMontage | 성공 | world-in-numbers.mp4 4.1MB, 렌더 62초 |
| kaestral | 성공 | spec.json → kaestral.mp4 1.2MB |
| reelkit | 성공(정지컷) | charts.png 템플릿 차트 |
| revideo | 성공 | github-stars 예제 렌더 8.7초 (앞선 2회는 Node 에러 후 3회차 성공) |
| Depth-Anything-V2-Small | 성공 | kitchen 파일럿 원본→뎁스→노멀 시트 |

스킵·미확인 / 리스크: 이번 턴에 새로 렌더하지 않고 기존 산출물 재사용. reelkit 은 영상이 아닌 정지컷 대표.
