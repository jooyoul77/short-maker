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

## 9. 이토랜드 일일적립 수집기 (v0.3)

출처: 이토랜드 핫딜 게시판에 매일 `YYYY-MM-DD 일일적립, 클릭 N원` 제목으로 글이 쌓인다(작성자들이 그날 적립 링크를 모아 올림).
목록: `https://etoland.co.kr/b/hotdeal/list`(2026-12-29 실측: 옛 `/b/hotdeal?search...` 는 308 로 `/list` 로 넘어가며 검색어가 무시된다 → 1쪽에서 오늘 날짜 글을 찾는다) → 오늘 날짜 글을 찾아 본문만 파싱.
**댓글에 쌓인 지난 날짜 링크는 제외**(본문 끝 표식 `직링 적립 실패 시` 앞까지만).

### 9.1 `etoland.js` (순수 함수, 테스트 대상)
- `findTodayPostUrl(listHtml, today)` → string
  - 목록 HTML 의 `href="/hit/hotdeal/view/<slug>-<id>..."` 중, `decodeURIComponent(slug)` 가 `"<today>-일일적립"` 으로 시작하는 첫 글의 절대 주소(`https://etoland.co.kr` + 경로, **쿼리 제거**). 없으면 `""`. (today 는 `YYYY-MM-DD`)
- `parseEtolandPost(html)` → `{ items: [{ url, label, group }] }`
  - 본문 텍스트에서 구역 제목과 링크를 순서대로 읽는다. HTML 엔티티(`&amp;` 등)는 풀고, `<script>/<style>` 는 무시.
  - 시작: 첫 `클릭적립` 로 시작하는 줄. 끝: `직링 적립 실패 시` 줄(없으면 문서 끝). 끝 이후(댓글 등)는 읽지 않는다.
  - 구역(group): 줄이 `클릭적립`으로 시작 → `"click"`, `라이브 예고`로 시작 → `"live"`, `일일적립`으로 시작 → `"daily"`. 그 구역 제목 이후 나오는 링크는 다음 구역 제목 전까지 그 group.
  - label: 링크 바로 앞의 링크가 아닌 줄(예: `네이버페이 운세 (1원, 자정 초기화)`). `click`·`live` 구역에서 앞에 개별 라벨이 없으면 구역 제목을 label 로.
  - URL 은 `http(s)` 이고 호스트가 `naver.com` 로 끝나거나 `adison.co` 로 끝나는 것만. `registry.normalizeUrl` 로 정규화하고 같은 URL 은 첫 항목만(순서 유지).
  - 쇼핑 상품/브랜드 광고 주소(`brand.naver.com`, `shopping.naver.com`, `search.shopping.naver.com`)는 제외.

### 9.2 `registry.js` 추가 (기존 계약 유지)
- `addLink`/`mergeAuto` 가 링크 항목에 선택 필드 `label`, `group` 을 저장할 수 있다(없으면 필드 생략). 기존 문자열 입력도 그대로 동작.
- `replaceAuto(state, items, today)` → `{ state, added, removed }`
  - `items` 는 URL 문자열 또는 `{url,label,group}` 의 배열. 기존 `source:"auto"` 링크는 **모두 제거**(수동 링크는 유지)하고 `items` 로 다시 채운다(중복·invalid 건너뜀, 수동과 같은 URL 은 건너뜀).
  - `group:"live"` 항목은 `enabled:false` 로 등록(라이브는 별도 구현 전까지 실행하지 않음). 그 외 `enabled:true`.
  - 이미 오늘 처리한 링크의 `done` 기록은 유지.
  - `added` = 새로 채운 개수, `removed` = 제거한 옛 auto 링크 개수.

### 9.3 통합
- `config.js` 에 `etoland: { listUrl, keyword: "일일적립" }`, `manifest.json` host_permissions 에 `https://etoland.co.kr/*` 추가.
- `background.js` `collectLinks`: 이토랜드(목록→오늘 글→파싱) 항목 + 기존 개드립 수집 링크를 합쳐 `replaceAuto` 로 반영. 이토랜드 수집이 실패(빈 결과)하면 **기존 auto 링크를 지우지 않는다**(네트워크 오류로 전부 사라지는 것 방지).
- options 표에 `label` 과 `group` 을 표시.

## 10. 스토어 확장(네이버페이 줍줍 시즌 3)과 기능 동등화 — v0.4 (이토랜드 수집기 다음 단계)
동작 개념(코드 복사 아님): 포인트 혜택 페이지(`point.pay.naver.com/pc/mission-detail?...`)의 미션 목록에서
항목별 적립 포인트 숫자를 읽어 필터(`minPoint` 이상, 또는 `onlyOnePoint`)한 뒤 해당 링크를 하나씩 열어 적립 → 처리 기록 → 6초 대기.
- `filterMissions(items, {minPoint, onlyOnePoint})` 순수 함수(`items=[{url, points}]`): onlyOnePoint 이면 points===1 만, 아니면 points>=minPoint.
- 팝업: 진행률(처리/전체)·현재 링크·**중지 버튼**. background 는 중지 요청을 다음 링크 시작 전에 확인.
- 목록 페이지의 항목·포인트 선택자는 로그인된 실제 화면에서 확인해 어댑터 소스(`missionList`)로 둔다(원격 설정 없이 `config.js` 에서만 수정).

## 11. 동작 어댑터 재해석(스토어 확장 동작 분석 반영) — v0.5

분석 결과(개념만 참고, 코드 복사 아님):
- `campaign2.naver.com/npay/v2/click-point/*` : **페이지를 여는 것이 적립**. 약 1초 뒤 "포인트 없음" 팝업(`.layer_popup.type_no_points`)이 있으면 그 안의 `.popup_link` 만 클릭.
- `ofw.adison.co/u/naverpay/ads/*` : 방문만으로 적립(추가 동작 없음).
- 목록 페이지: 끝까지 스크롤 → 항목 수집 → 처리 기록 확인 → 클릭 → 2초 간격 (§10 에서 다룸).
- 쇼핑 라이브(별도 구현 예정): 목록의 '원'이 붙은 배지 항목 클릭 → 상세에서 `div.button-box.pc button.cta-btn` 클릭 → 5초 대기 → 뒤로가기 → 2초 → 반복.

### 11.1 어댑터 스키마 확장 (하위 호환)
```js
Adapter += {
  mode: "click" | "visit",          // 생략하면 "click"(기존 동작)
  popupClicks: [ { container: "css", target: "css" } ]   // 선택. visit 모드에서 로드 직후 container 가 있으면 그 안의 target 클릭
}
```
- `validateAdapter`: `mode` 가 있으면 click|visit 중 하나. **click 모드는 clickTexts 1개 이상 필수(기존 규칙)**, **visit 모드는 clickTexts 비어도 됨**. `popupClicks` 가 있으면 배열이고 각 항목의 container·target 은 비어 있지 않은 문자열.
- `DEFAULT_ADAPTERS`: `npay-campaign` 은 `mode:"visit"`, `match:["campaign2.naver.com"]`, `popupClicks:[{container:".layer_popup.type_no_points", target:".popup_link"}]`, `clickTexts:[]`. 새 `adison-ads`(`mode:"visit"`, match `["ofw.adison.co"]`) 추가. `npay-point-page` 는 그대로(click). 모두 validateAdapter 통과.
- `registry.markDone` 허용 status 에 `"visited"` 추가(clicked|already|visited).

### 11.2 `runner.js` — 페이지 안에서 실행되는 순수 로직
`export async function runAdapter(adapter, doc = document, sleep = (ms) => new Promise((r) => setTimeout(r, ms)))` → `{ status, note }`
- **자급자족 함수여야 한다**: `chrome.scripting.executeScript({func: runAdapter, args:[adapter]})` 로 직렬화되어 주입되므로 모듈 최상위 변수·import 를 참조하면 안 된다(함수 안에 모두 정의).
- 순서: `sleep(1500)` → `doneTexts` 중 하나가 `doc.body.innerText`(공백 정규화)에 있으면 `{status:"already", note:<문구>}` → visit 모드: popupClicks 를 차례로 처리(`c=doc.querySelector(container)`, 있으면 `t=c.querySelector(target)`, 있으면 `t.click()` 후 `sleep(500)`), `{status:"visited", note: 클릭했으면 "popup" 아니면 ""}` → click 모드: 기존 로직(clickTexts 앞쪽 우선, 보이는(offsetParent) 비활성 아닌 button/a/[role=button]; 정확히 일치 우선, 없으면 포함+길이<30; 클릭 후 `sleep(2500)` 뒤 doneTexts 다시 확인 → already|clicked, 못 찾으면 `no_button`).
- 반환 status: `already|visited|clicked|no_button`.

### 11.3 통합
- `background.js`: 방문 결과 `visited` 도 성공(기록)으로 취급, 요약에 `visited` 개수 추가("방문 N"). 인라인 주입 함수 대신 `func: runAdapter` 사용.
- 팝업/알림 문구: `적립 N · 방문 N · 이미 N · 실패 N`.

### 9.4 글 경로 변경 대응 (2026-12-29 실측, 라이브 실패 원인)
- 목록의 글 링크는 `/b/hotdeal/view/<slug>-<id>`(옛 `/hit/hotdeal/view/...` 도 계속 허용). `findTodayPostUrl` 은 **두 접두 모두** 인식하고 **입력에 나온 경로 그대로** `https://etoland.co.kr<경로>` 를 돌려준다.
- 실패를 조용히 삼키면 원인을 알 수 없으므로 `background.js` 의 `fetchText` 는 실패/빈 응답을 `console.warn("fetchText", url, 사유)` 로 남긴다(반환값은 그대로 "").

## 12. 링크별 실행 결과 (v0.6)
- `runAll` 의 `last`(storage) 에 `details: [{url, label, status, note}]` 를 추가한다. 처리 대상 URL 마다 1개, 처리 순서대로.
- status 는 `clicked|visited|already|no_button|inject_fail|timeout|needs_login|no_adapter` 등 **실제 값 그대로**(어댑터 없으면 `no_adapter`, 어댑터 결과 외 값도 그대로), `note` 는 runAdapter 의 note(없으면 ""), `label` 은 registry 링크의 label(없으면 "").
- needs_login 으로 중단되면 그 URL 까지 details 에 포함한다.
- `options.js`: "마지막 실행 결과" 아래에 details 표(URL, 설명, 결과, 비고)를 그린다. 실패성 status(성공 3종 제외)는 빨간 글씨. 텍스트는 textContent 로만 넣는다(innerHTML 금지).
- `popup.js` 는 변경 없음. 기존 요약 필드(clicked, visited, …)는 그대로.
- 테스트: `tests/js/npay_ext_bg_smoke.mjs` 에 "실행 후 storage.last.details 가 배열이고 항목에 url/status 가 있으며 길이가 처리 대상 수와 같다" 단언을 추가한다.

## 13. collect 모드 — 목록 허브에서 항목 링크 수집 (v0.7)
실측(2026-12-29): `point.pay.naver.com/pc/main?category=quickreward` 는 적립 버튼이 있는 페이지가 아니라 "클릭하고 15원 받기" 같은 **항목 목록 허브**다. 허브를 여는 것만으로는 적립되지 않는다 → 항목 링크를 모아 각각 방문해야 한다(스토어 확장의 목록 수집과 같은 개념).

### 13.1 어댑터 스키마
```js
Adapter += { mode: "collect", collect: { textPattern: "(\\d+)\\s*원\\s*(받기|적립)", minPoint: 1 } }
```
- `validateAdapter`: mode 가 collect 이면 `collect` 객체 필수, `collect.textPattern` 은 비어 있지 않은 문자열이며 `new RegExp` 로 컴파일 가능, `minPoint` 는 있으면 0 이상 숫자. collect 모드는 clickTexts 비어도 통과.
- `DEFAULT_ADAPTERS` 의 `npay-point-page`(match `point.pay.naver.com`) 를 `mode:"collect"`, `collect:{textPattern:"(\\d+)\\s*원\\s*(받기|적립)", minPoint:1}` 로 바꾼다(clickTexts 는 비워도 된다). 모두 validateAdapter 통과.

### 13.2 `runAdapter` collect 동작 (자급자족 유지)
- `sleep(1500)` → (doc.defaultView?.scrollBy 가 있으면 6회 화면 높이만큼 스크롤, 회마다 sleep(500)) → `doc.querySelectorAll("a[href]")` 의 각 앵커에서 `text = 공백 정규화한 innerText`, `m = new RegExp(textPattern).exec(text)` 가 있고 `Number(m[1]) >= minPoint`(minPoint 기본 1) 이면 후보. url 은 `a.href`(http/https 만), 허브 자신의 URL(`doc.location?.href` 와 같은 것)은 제외, 중복 url 제거.
- 반환 `{ status: "collected", note: "<개수>", links: [{ url, label: text }] }`. 후보가 0개여도 `status:"collected"`, `note:"0"`, `links:[]`.
- doneTexts 가 있고 본문에 포함되면 기존대로 `already` 를 먼저 반환.

### 13.3 background 통합
- 결과 status 가 `collected` 이면: ① 허브 URL 은 `markDone(..., "visited")`, ② `links` 각각을 `source:"auto"`, `group:"collected"`, `label` 로 registry 에 추가(이미 있으면 무시, `addLink` 사용), ③ 이번 실행의 처리 큐 뒤에 이어 붙여(오늘 이미 done 인 것은 제외) 같은 실행에서 방문한다. 집계: `collected` 개수는 `summary.collected += links.length`, details 에는 허브 항목을 status `collected`, note 개수로 기록. 성공으로 취급(fail 아님).
- 다음 실행에서 replaceAuto 가 auto 링크를 갈아끼우므로 collected 링크는 허브가 매번 다시 모은다.
- 테스트: `tests/js/npay_ext_collect_contract.mjs`(runAdapter·validateAdapter·DEFAULT_ADAPTERS).

## 14. 팝업 자동 실행 `?run=` (v0.8, 자동화 테스트용)
- 신규 `runmode.js`: `export function runModeFromSearch(search)` → `"run" | "force" | null`. `search` 는 `location.search` 문자열(예 `?run=force`). `run=force` → "force", `run=1` 또는 `run=now` → "run", 그 외·빈 값·undefined·`run` 이 없으면 null. 대소문자 구분 없음. 다른 파라미터가 섞여도 동작.
- `popup.js`: 맨 위에서 import 하고, 로드 시 `runModeFromSearch(location.search)` 가 null 이 아니면 해당 모드로 `go(force)` 를 1회 자동 호출한다(버튼 클릭 없이). null 이면 기존 동작.
- 테스트: `tests/js/npay_ext_runmode_contract.mjs`.

## 15. force 실제 동작 + `?run=reload` (v0.9)
- 결함: `runAll(force)` 가 force 를 쓰지 않는다. **force=true 이면 오늘의 done 기록을 무시**하고 사용 설정(enabled)된 모든 링크를 큐에 올린다(비활성은 제외). 기록 자체는 삭제하지 않고, 방문 성공 시 다시 markDone 한다.
- `runModeFromSearch` 에 `run=reload` → `"reload"` 추가(기존 규칙 불변).
- `popup.js`: 모드가 `"reload"` 이면 `chrome.runtime.reload()` 만 호출(실행 안 함). 확장이 재시작되면 열려 있던 확장 페이지는 닫힌다.
- 테스트: `tests/js/npay_ext_collect_flow.mjs` 에 (f) 추가 — 이미 모두 done 인 상태에서 `runAll(true)` 하면 허브와 링크들이 다시 방문된다(`store.created` 증가), `runAll(false)` 는 방문하지 않는다. `tests/js/npay_ext_runmode_contract.mjs` 에 reload 케이스 추가(내가 작성).

## 16. 실행 이력 (v1.0, 며칠 돌려보며 로그 확인용)
- `runAll` 이 끝날 때 `chrome.storage.local` 의 `history`(배열)에 이번 실행 요약을 **맨 앞에** 추가한다: `{ at, date(todayKey), force, clicked, visited, already, no_adapter, fail, collected, needs_login, total, details }`. 최대 30건만 유지(넘으면 오래된 것부터 버림). 기존 `last` 저장은 그대로.
- `options.html/js`: "실행 이력" 섹션에 표(일시, 적립/방문/이미/실패/어댑터없음/수집, 로그인필요 여부)를 최신순으로 그린다. 행을 클릭하면 그 실행의 details 를 아래에 펼친다(텍스트는 textContent 로만). 이력이 없으면 "이력 없음".
- 테스트: `tests/js/npay_ext_collect_flow.mjs` 에 (g) 추가 — 두 번째·세 번째 runAll 뒤 `storage.history` 길이가 실행 횟수와 같고 최신이 맨 앞(`history[0].at` 가 마지막 실행), 31번 실행해도 30건을 넘지 않는다.
