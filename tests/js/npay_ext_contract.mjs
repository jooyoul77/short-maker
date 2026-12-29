// 계약 테스트: docs/specs/npay_jupjup_ext.md §3·§4. 구현자는 이 파일을 수정하지 않는다.
import assert from "node:assert/strict";
import * as R from "../../tools/npay_jupjup_ext/registry.js";
import * as A from "../../tools/npay_jupjup_ext/adapters.js";

let n = 0;
const t = (name, fn) => { fn(); n++; console.log("ok -", name); };
const TODAY = "2026-12-29";

t("normalizeUrl: 잘못된 값은 빈 문자열", () => {
  for (const v of ["", null, undefined, 5, "ftp://a.com/x", "javascript:alert(1)", "그냥 글자"]) {
    assert.equal(R.normalizeUrl(v), "");
  }
});
t("normalizeUrl: 호스트 소문자·해시 제거·끝 슬래시 제거", () => {
  assert.equal(R.normalizeUrl("https://CAMPAIGN2.naver.com/npay/x/#top"), "https://campaign2.naver.com/npay/x");
  assert.equal(R.normalizeUrl("https://a.com/x/?e=1"), R.normalizeUrl("https://a.com/x?e=1"));
  assert.equal(R.normalizeUrl("https://a.com/x?b=2&a=1"), "https://a.com/x?b=2&a=1");
});
t("normalizeUrl: 개드립 리다이렉트를 원본으로 푼다", () => {
  const w = "https://www.dogdrip.net/links.php?url=" + encodeURIComponent("https://campaign2.naver.com/npay/v2/click-point/?eventId=abc_1");
  assert.equal(R.normalizeUrl(w), "https://campaign2.naver.com/npay/v2/click-point?eventId=abc_1");
});

t("addLink: 추가·중복·잘못됨", () => {
  let s = R.emptyState();
  let r = R.addLink(s, "https://a.com/x#h", "manual", TODAY);
  assert.deepEqual([r.added, r.reason], [true, ""]);
  assert.deepEqual(r.state.links, [{ url: "https://a.com/x", source: "manual", enabled: true, addedAt: TODAY }]);
  assert.equal(s.links.length, 0, "입력 state 를 바꾸면 안 된다");
  const r2 = R.addLink(r.state, "https://A.com/x/", "manual", TODAY);
  assert.deepEqual([r2.added, r2.reason], [false, "duplicate"]);
  assert.equal(r2.state.links.length, 1);
  const r3 = R.addLink(r.state, "nope", "manual", TODAY);
  assert.deepEqual([r3.added, r3.reason], [false, "invalid"]);
});

t("removeLink / setEnabled", () => {
  let s = R.addLink(R.emptyState(), "https://a.com/x", "manual", TODAY).state;
  s = R.addLink(s, "https://b.com/y", "manual", TODAY).state;
  s = R.setEnabled(s, "https://b.com/y/", false);
  assert.equal(s.links.find((l) => l.url === "https://b.com/y").enabled, false);
  s = R.removeLink(s, "https://a.com/x#z");
  assert.deepEqual(s.links.map((l) => l.url), ["https://b.com/y"]);
  assert.deepEqual(R.removeLink(s, "https://none.com/").links.length, 1);
});

t("pendingForToday: 켜진 것 중 오늘 안 한 것만, 등록 순서 유지", () => {
  let s = R.emptyState();
  for (const u of ["https://a.com/1", "https://a.com/2", "https://a.com/3"]) s = R.addLink(s, u, "manual", TODAY).state;
  s = R.setEnabled(s, "https://a.com/2", false);
  assert.deepEqual(R.pendingForToday(s, TODAY), ["https://a.com/1", "https://a.com/3"]);
  s = R.markDone(s, "https://a.com/1", TODAY, "clicked");
  assert.deepEqual(R.pendingForToday(s, TODAY), ["https://a.com/3"]);
  assert.deepEqual(R.pendingForToday(s, "2026-12-30"), ["https://a.com/1", "https://a.com/3"], "다음 날은 다시 대상");
});

t("markDone: 오래된 날짜 정리·허용 상태만", () => {
  let s = R.emptyState();
  s = { ...s, done: { "2026-12-01": { "https://a.com/1": "clicked" } } };
  s = R.markDone(s, "https://a.com/1", TODAY, "already");
  assert.deepEqual(Object.keys(s.done), [TODAY]);
  assert.equal(s.done[TODAY]["https://a.com/1"], "already");
  const same = R.markDone(s, "https://a.com/2", TODAY, "no_button");
  assert.deepEqual(same, s, "허용되지 않은 status 는 기록하지 않는다");
});

t("mergeAuto: 중복·잘못된 URL 건너뜀, source=auto", () => {
  let s = R.addLink(R.emptyState(), "https://a.com/1", "manual", TODAY).state;
  const r = R.mergeAuto(s, ["https://a.com/1", "https://a.com/2", "bad", "https://a.com/2#x"], TODAY);
  assert.equal(r.added, 1);
  assert.deepEqual(r.state.links.map((l) => [l.url, l.source]), [["https://a.com/1", "manual"], ["https://a.com/2", "auto"]]);
});

t("DEFAULT_ADAPTERS: 2개 이상·모두 유효·필수 match", () => {
  assert.ok(A.DEFAULT_ADAPTERS.length >= 2);
  for (const a of A.DEFAULT_ADAPTERS) assert.deepEqual(A.validateAdapter(a), [], a.id);
  const ids = A.DEFAULT_ADAPTERS.map((a) => a.id);
  assert.ok(ids.includes("npay-campaign") && ids.includes("npay-point-page"));
});

t("validateAdapter: 문제 항목 각각 잡는다", () => {
  const ok = { id: "x-1", name: "x", match: ["x.com"], clickTexts: ["받기"], doneTexts: [], waitSec: 5 };
  assert.deepEqual(A.validateAdapter(ok), []);
  const bad = (patch) => A.validateAdapter({ ...ok, ...patch }).length > 0;
  assert.ok(bad({ id: "Bad_ID" }));
  assert.ok(bad({ name: "" }));
  assert.ok(bad({ match: [] }));
  assert.ok(bad({ match: [1] }));
  assert.ok(bad({ clickTexts: [] }));
  assert.ok(bad({ doneTexts: "x" }));
  assert.ok(bad({ waitSec: 0 }));
  assert.ok(bad({ waitSec: 61 }));
  assert.ok(bad({ waitSec: 2.5 }));
  assert.ok(A.validateAdapter(null).length > 0);
});

t("matchAdapter: 첫 번째 일치·유효하지 않은 어댑터 건너뜀·없으면 null", () => {
  const a1 = { id: "a1", name: "a1", match: ["x.com/special"], clickTexts: ["a"], doneTexts: [], waitSec: 3 };
  const a2 = { id: "a2", name: "a2", match: ["x.com"], clickTexts: ["b"], doneTexts: [], waitSec: 3 };
  const broken = { id: "BAD", match: ["y.com"] };
  assert.equal(A.matchAdapter("https://x.com/special/1", [a1, a2]).id, "a1");
  assert.equal(A.matchAdapter("https://x.com/other", [a1, a2]).id, "a2");
  assert.equal(A.matchAdapter("https://y.com/1", [broken, a2]), null);
  assert.equal(A.matchAdapter("https://z.com/1", [a1, a2]), null);
  assert.equal(A.matchAdapter("nope", [a1, a2]), null);
});

console.log(`PASS ${n} tests`);
