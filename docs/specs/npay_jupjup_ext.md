# 내 줍줍 확장 v0.2 — 링크 등록 + 사이트별 어댑터 구조

목표: 새 사이트·새 링크가 생겨도 **링크를 등록하거나 사이트별 규칙(어댑터) 1개만 추가**하면 되는 개인용 크롬 확장(MV3).
위치 `tools/npay_jupjup_ext/`. 로그인된 내 브라우저에서 도는 것이 핵심(별도 자동화 프로필·캡차 없음).
설치된 스토어 확장의 코드는 복사하지 않는다(동작 개념만 참고: 목록 링크 수집 → 탭 열기 → 적립 버튼 → 완료 기록 → 중복 방지).
원격 서버 통신·광고·제휴 링크 삽입 **금지**. 설정은 전부 로컬(`chrome.storage.local`).

## 1. 구성 (역할 분리)

| 파일 | 역할 | 순수 함수? |
|---|---|---|
| `registry.js` | 링크 정규화·등록·삭제·오늘 할 일 계산·완료 기록 | **예(테스트 대상)** |
| `adapters.js` | 기본 어댑터 데이터 + `validateAdapter` + `matchAdapter` | **예(테스트 대상)** |
| `links.js` | (기존) 개드립 글에서 적립 링크 추출 — 자동 수집기 | 예 |
| `content.js` | 어댑터 규칙대로 페이지에서 클릭 실행 후 결과 보고 | 아니오(DOM) |
| `background.js` | 오늘 할 링크 순회: 탭 열기 → 어댑터 선택 → content 실행 → 기록 → 알림, 알람 | 아니오 |
| `options.html/js` | 링크 등록·삭제·켜기/끄기, 어댑터 JSON 편집, 마지막 결과 | 아니오 |
| `popup.html/js` | 지금 실행 / 마지막 결과 | 아니오 |

## 2. 데이터 모델 (`chrome.storage.local`)

```js
state = {
  links: [ { url, source: "manual"|"auto", enabled: true, addedAt: "YYYY-MM-DD" } ],
  done:  { "YYYY-MM-DD": { "<정규화 url>": "clicked"|"already" } },   // 오늘 것만 유지
}
adapters = [ Adapter ]            // 사용자가 options 에서 수정 가능, 없으면 DEFAULT_ADAPTERS
Adapter = {
  id: "npay-campaign",            // 영문 소문자·숫자·하이픈
  name: "네이버페이 캠페인",
  match: ["campaign2.naver.com", "ofw.adison.co"],   // URL(호스트+경로)에 포함되면 해당 어댑터. 비어 있으면 안 됨
  clickTexts: ["포인트 받기", "적립받기"],           // 앞쪽일수록 우선. 1개 이상
  doneTexts: ["이미 적립", "이미 참여"],             // 있으면 이미 처리된 것으로 본다
  waitSec: 6                                          // 클릭 뒤 대기. 1~60 정수
}
```

## 3. `registry.js` 계약 (export 함수, 모두 순수·부작용 없음, 입력 객체를 변경하지 않고 새 객체 반환)

- `normalizeUrl(u)` → string
  - 빈 값·비문자열·http/https 아님 → `""`.
  - 개드립 리다이렉트 `.../links.php?url=<인코딩된 원본>` 은 원본 주소로 푼다.
  - 호스트는 소문자, `#fragment` 제거, 끝의 `/` 제거(쿼리 있을 때는 경로 끝 `/` 유지하지 않음 → `a.com/x/?e=1` 과 `a.com/x?e=1` 은 같다). 쿼리 파라미터 순서는 그대로 둔다.
- `emptyState()` → `{ links: [], done: {} }`
- `addLink(state, url, source="manual", today)` → `{ state, added: boolean, reason: ""|"invalid"|"duplicate" }`
  - 정규화 결과가 `""` 이면 `invalid`. 이미 같은 정규화 URL 이 있으면 `duplicate`(상태 변경 없음).
  - 추가된 항목은 `{url: 정규화 URL, source, enabled: true, addedAt: today}`.
- `removeLink(state, url)` → state (정규화 URL 기준 삭제. 없으면 그대로)
- `setEnabled(state, url, enabled)` → state
- `pendingForToday(state, today)` → `[url...]` : `enabled` 이고 `state.done[today][url]` 가 없는 링크(등록 순서 유지)
- `markDone(state, url, today, status)` → state : `done[today][url]=status`, **today 가 아닌 날짜 키는 삭제**(오래된 기록 정리). status 는 `clicked|already` 만 허용, 그 외는 기록하지 않고 state 그대로.
- `mergeAuto(state, urls, today)` → `{ state, added: number }` : 자동 수집 URL 들을 `source:"auto"` 로 추가(중복·invalid 는 건너뜀).

## 4. `adapters.js` 계약

- `DEFAULT_ADAPTERS` : 최소 2개 — `npay-campaign`(match `campaign2.naver.com`,`ofw.adison.co`), `npay-point-page`(match `point.pay.naver.com`). 모두 `validateAdapter` 통과.
- `validateAdapter(a)` → `string[]` 문제 목록(빈 배열이면 통과). 검사: id 정규식 `^[a-z0-9-]+$`, name 비어 있지 않음, match 1개 이상 문자열, clickTexts 1개 이상, doneTexts 배열(빈 배열 허용), waitSec 1~60 정수.
- `matchAdapter(url, adapters)` → Adapter | null : 정규화 URL 에 `match` 항목 중 하나가 포함되는 **첫 번째** 어댑터. 유효하지 않은 어댑터는 건너뛴다.

## 5. 동작 흐름 (background.js)

1. 알람(매일 `alarmHour` 시) 또는 브라우저 시작 시 오늘 미실행이면 실행. 팝업 "지금 실행"도 가능.
2. 자동 수집기(`links.js`)로 개드립 글에서 링크를 모아 `mergeAuto` 로 등록 목록에 합친다.
3. `pendingForToday` 의 링크를 **한 번에 하나씩** 순회: 어댑터 `matchAdapter` → 없으면 `no_adapter` 로 건너뜀(기록 안 함) → 탭 열기 → `content.js` 에 어댑터 전달 → 결과(`clicked|already|no_button|timeout`) 수신 → `clicked|already` 만 `markDone` → 탭 닫기 → `waitSec` 대기.
4. 끝나면 요약(적립/이미/실패/어댑터 없음)을 저장하고 알림.
5. 이미 실행 중이면 `busy`. 캡차·로그인 화면(URL 에 `nid.naver.com`, `login`)이 감지되면 그 링크는 `needs_login` 으로 기록 없이 중단하고 알림에 표시(재시도 없음).

## 6. options 페이지

- 링크 입력창(한 줄에 1개, 여러 줄 붙여넣기 가능) → "추가" → 결과(추가 N·중복 M·잘못됨 K) 표시.
- 등록된 링크 표: URL, 출처(수동/자동), 매칭 어댑터 이름(없으면 "어댑터 없음" 빨간 글씨), 켜기/끄기, 삭제.
- 어댑터 편집: JSON textarea + "저장" (저장 전 `validateAdapter` 로 검증, 문제 있으면 목록 표시하고 저장 안 함) + "기본값 복원".

## 7. 금지·보안

- 외부 서버로 어떤 데이터도 보내지 않는다. `fetch` 는 자동 수집기가 개드립 글을 읽는 데만(호스트 권한 `www.dogdrip.net`).
- `eval`/`new Function`/원격 코드 로드 금지. 쿠키·북마크 권한 요청 금지.
- 호스트 권한은 어댑터에 쓰는 사이트만. 새 사이트 어댑터를 추가하면 `manifest.json` 의 `host_permissions` 에도 추가해야 한다(옵션 화면에 안내 문구).

## 8. 테스트 계약

`tests/js/npay_ext_contract.mjs` (node 로 실행, 실패 시 종료코드 1) + `tests/test_npay_ext_logic.py`(pytest 가 node 호출).
구현은 이 계약을 통과해야 하며, 계약 파일은 구현자가 수정하지 않는다.
