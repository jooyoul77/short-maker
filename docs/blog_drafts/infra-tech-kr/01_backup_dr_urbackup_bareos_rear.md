---
status: DRAFT_UNPUBLISHED
blog: infra-tech-kr.blogspot.com
slot: blogger_0800
source_task: "#8055627081"
publish: false   # 자동 발행 금지. 주열님 1탭 컨펌 후에만
---
# 백업은 복구해 봐야 백업이다: UrBackup·Bareos·ReaR 장애 복구 체크리스트

## 메타
- 제목 후보: ① 백업 3종 비교, 복구 체크리스트 7가지 ② UrBackup vs Bareos vs ReaR, 뭘 쓸까 ③ 백업은 복구해 봐야 끝난다
- 검색어: UrBackup, Bareos, ReaR 복구, 리눅스 백업
- 확인 버전(2026-12-25, GitHub API): UrBackup 서버 2.5.39(2026-12-15, AGPL-3.0) · Bareos Release/26.0.0(2026-12-16) · ReaR 2.9(2025-02-13, GPL-3.0)
- 공식: https://github.com/uroni/urbackup_backend · https://www.urbackup.org/administration_manual.html · https://github.com/bareos/bareos · https://docs.bareos.org/ · https://github.com/rear/rear · https://relax-and-recover.org/documentation/
- 참고 영상: [The Best Free Backup Server? Install UrBackup on Ubuntu!](https://www.youtube.com/watch?v=dNQBx7hbBPs) (Zacs-World)
- 주의: 회사 서버명·IP 미포함. 예시 호스트는 모두 `backup-srv`, `192.0.2.10` 같은 가상값.

## 본문

백업 얘기를 할 때 제일 많이 듣는 말이 "백업은 돌고 있어요"입니다. 저는 이 말을 믿지 않는 편입니다. 복구해 본 적이 없으면 아직 백업이 아니라 파일 모음이기 때문입니다. 오늘은 오픈소스 백업 도구 세 가지를 역할별로 나누고, 장애 났을 때 순서대로 확인할 체크리스트를 정리했습니다.

### 세 도구, 역할이 다릅니다
- **UrBackup**: 파일·이미지 백업을 웹 UI로 관리합니다. 서버 한 대에 클라이언트를 붙이는 구조라 소규모 환경에서 시작하기 쉽습니다. 최신 서버는 2.5.39입니다.
- **Bareos**: 디렉터(Director)·스토리지(SD)·파일 데몬(FD)으로 나뉜 엔터프라이즈형입니다. 정책, 보관 주기, 테이프까지 다루려면 이쪽입니다. 현재 릴리스는 26.0.0입니다.
- **ReaR(Relax-and-Recover)**: 파일이 아니라 "서버 통째로 베어메탈 복구"에 맞춘 도구입니다. 복구용 부팅 ISO를 만들어 두는 게 핵심입니다.

정리하면 파일 단위 일상 백업은 UrBackup, 정책이 복잡한 대규모는 Bareos, 서버가 죽었을 때 맨땅에서 되살리는 건 ReaR입니다. 하나만 고르기보다 Bareos(또는 UrBackup)와 ReaR를 같이 쓰는 조합이 흔합니다.

### 장애 복구 체크리스트 7가지
1. **3-2-1 규칙**: 사본 3개, 매체 2종, 1개는 외부 보관.
2. **복구 목표 적기**: 얼마나 잃어도 되는지(RPO), 몇 시간 안에 살려야 하는지(RTO)를 숫자로 적습니다.
3. **백업 성공 로그가 아니라 복구 테스트**: 분기에 한 번은 빈 VM에 실제로 복원합니다.
4. **설정 파일도 백업**: `/etc`, 크론, 인증서, 백업 서버 카탈로그(DB)를 빼먹기 쉽습니다. Bareos는 카탈로그가 없으면 복구가 훨씬 어려워집니다.
5. **ReaR 기본 흐름**: `/etc/rear/local.conf`에 출력과 백업 방식을 지정한 뒤 `rear -v mkbackup`으로 복구 매체와 백업을 만들고, 장애 시 복구 매체로 부팅해 `rear recover`를 실행합니다. 정확한 변수는 공식 문서에서 버전에 맞게 확인하세요.
6. **네트워크 포트 확인**: 방화벽 때문에 클라이언트가 안 붙는 경우가 제일 많습니다. UrBackup과 Bareos의 기본 포트는 각 공식 문서의 포트 항목을 기준으로 엽니다.
7. **복구 절차를 사람 말로 문서화**: 새벽 3시에 처음 보는 사람이 따라 할 수 있어야 합니다.

### 제가 정한 선택 기준
서버 5대 이하, 윈도우·리눅스 혼합이면 UrBackup부터 시작합니다. 서버가 늘고 보관 정책이 까다로워지면 Bareos를 검토합니다. 어느 쪽이든 핵심 서버 한두 대는 ReaR 복구 ISO를 따로 만들어 둡니다.

### 마무리
오늘 당장 할 일은 하나입니다. 가장 중요한 서버의 백업을 테스트 VM에 복원해 보고, 걸린 시간을 적어 두세요. 그 숫자가 곧 여러분의 RTO입니다.

## 검수 메모
- 포트 번호·ReaR 변수는 본문에 의도적으로 넣지 않음(버전별 차이). 발행 전 공식 문서로 확인 후 보강 권장.
- 직접 실행 후기는 없음. 발행 전 실측 한 줄 추가하면 좋음.
