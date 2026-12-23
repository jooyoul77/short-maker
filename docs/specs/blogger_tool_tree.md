# 구글 블로거 에버그린 도구 트리 (3 Branch × 5 = 15개)

승인 #95754. 매일 1개씩, 대기열 후순위. **발행은 1탭 컨펌 후에만**(자동 발행 금지).
규격: 단일 HTML(외부 의존 0), Astryx 5색(`#1F3450` `#3F7C7E` `#2D6BB4` `#F6F3EE` `#E9F0EF`), 블로거 HTML 보기에 복붙, 콘솔 오류 0건, 1탭 결과 복사.
산출 위치: `D:\shorts_preview\blogger_tools\NN_이름.html`

| Branch | # | 도구 | 상태 |
|---|---|---|---|
| /infra | 1 | 백업 용량·보관일수(Full/Diff) 계산기 | **완료** `01_backup_capacity.html` |
| /infra | 2 | Cron 1줄 생성기 | **완료** `02_cron_generator.html` |
| /infra | 3 | RAID 실용량 계산기 | **완료** `03_raid_calculator.html` |
| /infra | 4 | CIDR 서브넷 계산기 | **완료** `04_cidr_subnet.html` |
| /infra | 5 | Bareos/ReaR/UrBackup 포트·명령어 사전 | 대기 |
| /cloud-ai | 1 | AWS SAA-C03 비교표 | 대기 |
| /cloud-ai | 2 | EC2/S3 월 요금 원화 계산기 | 대기 |
| /cloud-ai | 3 | LLM 토큰/API 월 비용 계산기 | **완료** `05_llm_cost_calculator.html` |
| /cloud-ai | 4 | 로컬 GPU VRAM 체크표 | 대기 |
| /cloud-ai | 5 | Docker/Systemd 명령어 사전 | 대기 |
| /money | 1 | 실시간 환율·환전 수수료 | 대기 |
| /money | 2 | 전월세+보증보험+복비 실부담 | 대기 |
| /money | 3 | 적금/복리 계산기 | 대기 |
| /money | 4 | ISA/연금저축 한도·절세 체크리스트 | 대기 |
| /money | 5 | 알뜰폰/고정비 절감 시뮬레이터 | 대기 |

주의: 환율·한도·요금 같은 수치는 기준일과 출처를 도구 안에 적는다(실측 없는 수치 금지).

## 1호 계산식
- 기준 = 서버수 × 평균GB × (1−압축률)
- 겹침 Full 세트 = 올림(Full보관÷Full주기) + 1
- Diff = 보관기간 내 각 Diff마다 기준 × min(1, 일일변동률 × Full 이후 경과일) 합
- Catalog = 일일GB × 보관일수
- 필요 NAS = (Full세트×기준 + Diff + Catalog) × 1.2, 1TB=1,000GB
- 별도 풀 절감 = Catalog 일일GB × max(0, (Full보관+Full주기) − Catalog보관일수)
