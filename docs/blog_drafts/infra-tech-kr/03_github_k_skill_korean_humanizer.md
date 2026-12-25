---
status: DRAFT_UNPUBLISHED
blog: infra-tech-kr.blogspot.com
slot: blogger_0800
source_task: "#8055627081"
publish: false
---
# GitHub 오픈소스 1선: NomaDamas/k-skill, AI 글의 번역투를 잡는 korean-humanizer

## 메타
- 제목 후보: ① AI가 쓴 한국어, korean-humanizer로 다듬기 ② 한국인용 에이전트 스킬 모음 k-skill ③ 번역투 잡는 스킬 하나 써 본 이야기
- 확인 수치(2026-12-25, GitHub API): 스타 약 8,758, MIT, 최근 푸시 2026-12-23. 정식 릴리스 태그는 없음.
- 공식: https://github.com/NomaDamas/k-skill · https://github.com/NomaDamas/k-skill/blob/main/docs/features/korean-humanizer.md
- 참고 영상: [한국인이면 무조건 깔아야 하는 클로드코드 스킬 모음집 "k-skill"](https://www.youtube.com/watch?v=0MQCVvQeENY) (데이터팝콘)

## 본문

AI에게 글을 시키면 맞는 말인데 어딘가 어색합니다. "~을 통해", "~측면에서", 비슷한 문장을 세 개씩 늘어놓는 습관 같은 것들입니다. 이걸 잡아 주는 스킬이 NomaDamas의 **k-skill** 안에 있는 `korean-humanizer`입니다. k-skill은 KTX 조회부터 정부24, 홈택스까지 한국 생활용 에이전트 스킬을 모은 MIT 저장소입니다.

### 무엇을 하나
공식 가이드 기준으로 번역체, AI 상투어, 과도한 명사화·피동, 3의 법칙, 마무리 상투구, 줄표·이모지 같은 흔적을 심각도(S1·S2·S3)로 나눠 찾고, 의미는 그대로 두고 문체만 고칩니다.

### 쓰는 순서
1. 트리아지: 서식 문제인지, 문장까지 다시 써야 하는지 판단
2. 탐지: A~J 분류로 흔적 표시
3. 윤문: 의미·수치·고유명사는 보존
4. 감사: 자가검증과 변경률 점검
5. 등급: A~D 자가 채점

### 설치
```bash
npx --yes skills add NomaDamas/k-skill --skill korean-humanizer -g
```
설치 방법은 저장소 README에 있고, 스킬 지침은 `npx -y @nomadamas/k-skill@0 instruct korean-humanizer`로 받는다고 안내돼 있습니다.

### 사용 예
- "이 글 AI 티 안 나게 자연스럽게 다듬어줘: (초안)"
- "이 글에서 AI 흔적만 찾아줘. 고치지 말고 심각도까지"
- "1000자로 맞춰서 번역체 고쳐줘"

### 내가 마음에 든 점과 한계
- 마음에 든 점: 변경률 30%면 경고, 50%면 중단하는 가드가 있어 과윤문을 막습니다. 설치에 API 키가 필요 없다는 점도 편합니다.
- 한계: 문체만 고칩니다. 사실 확인과 출처 보강은 하지 않으니, 숫자와 링크는 사람이 따로 봐야 합니다.
- 이 스킬은 `epoko77-ai/im-not-ai`(Humanize KR) 방법론을 바탕으로 재구성됐다고 가이드에 밝혀 두었습니다.

### 마무리
블로그 초안을 AI로 쓰는 분이라면, 발행 전 마지막 단계에 한 번 끼워 보세요. 고친 글과 원문을 나란히 놓고 어디가 바뀌었는지 보는 것만으로도 내 글의 버릇이 보입니다.

## 검수 메모
- 영상 속 스킬 수(25/40/70개 등)는 시점마다 달라 본문에 쓰지 않음.
- 직접 돌려 본 전후 비교 한 쌍을 넣으면 좋음(미실시).
