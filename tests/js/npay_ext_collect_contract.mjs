// 계약 테스트: docs/specs/npay_jupjup_ext.md §13. 구현자는 이 파일을 수정하지 않는다.
import assert from "node:assert/strict";
import * as A from "../../tools/npay_jupjup_ext/adapters.js";
import { runAdapter } from "../../tools/npay_jupjup_ext/runner.js";
let n = 0;
const t = async (name, fn) => { await fn(); n++; console.log("ok -", name); };
const noSleep = () => Promise.resolve();
const a = (text, href) => ({ innerText: text, href });
const mk = (anchors, body = "", href = "https://point.pay.naver.com/pc/main?category=quickreward") =>
  ({ body: { innerText: body }, location: { href }, querySelector: () => null, querySelectorAll: (s) => (s === "a[href]" ? anchors : []) });
const hub = { id: "h", name: "h", mode: "collect", match: ["point.pay.naver.com"], clickTexts: [], doneTexts: ["모두 받았"], waitSec: 3,
  collect: { textPattern: "(\\d+)\\s*원\\s*(받기|적립)", minPoint: 1 } };

await t("validateAdapter: collect 모드 검증", () => {
  assert.deepEqual(A.validateAdapter(hub), []);
  assert.ok(A.validateAdapter({ ...hub, collect: undefined }).length > 0);
  assert.ok(A.validateAdapter({ ...hub, collect: { textPattern: "" } }).length > 0);
  assert.ok(A.validateAdapter({ ...hub, collect: { textPattern: "(" } }).length > 0, "깨진 정규식");
  assert.ok(A.validateAdapter({ ...hub, collect: { textPattern: "a", minPoint: -1 } }).length > 0);
});
await t("DEFAULT_ADAPTERS: point.pay.naver.com 은 collect 모드", () => {
  const ad = A.matchAdapter("https://point.pay.naver.com/pc/main?category=quickreward", A.DEFAULT_ADAPTERS);
  assert.equal(ad.mode, "collect");
  assert.ok(ad.collect.textPattern.length > 0);
  for (const x of A.DEFAULT_ADAPTERS) assert.deepEqual(A.validateAdapter(x), [], x.id);
});
await t("runAdapter collect: 패턴·minPoint 필터, 중복·허브 자신·비http 제외", async () => {
  const doc = mk([
    a("클릭하고\n 15원  받기", "https://campaign2.naver.com/npay/v2/click-point?eventId=a"),
    a("증권소식 확인하고 2원 받기", "https://stock.naver.com/x"),
    a("보험 포인트 받기", "https://insurance.pay.naver.com/"),
    a("0원 받기", "https://zero.example.com/"),
    a("클릭하고 15원 받기", "https://campaign2.naver.com/npay/v2/click-point?eventId=a"),
    a("허브 10원 받기", "https://point.pay.naver.com/pc/main?category=quickreward"),
    a("자바스크립트 3원 받기", "javascript:void(0)"),
  ]);
  const r = await runAdapter(hub, doc, noSleep);
  assert.equal(r.status, "collected");
  assert.equal(r.note, "2");
  assert.deepEqual(r.links.map((l) => l.url), ["https://campaign2.naver.com/npay/v2/click-point?eventId=a", "https://stock.naver.com/x"]);
  assert.equal(r.links[0].label, "클릭하고 15원 받기");
});
await t("runAdapter collect: minPoint 올리면 줄어들고, 없으면 collected 0", async () => {
  const doc = mk([a("A 15원 받기", "https://a.com/1"), a("B 2원 받기", "https://b.com/2")]);
  const r = await runAdapter({ ...hub, collect: { ...hub.collect, minPoint: 10 } }, doc, noSleep);
  assert.deepEqual(r.links.map((l) => l.url), ["https://a.com/1"]);
  const r0 = await runAdapter(hub, mk([]), noSleep);
  assert.deepEqual([r0.status, r0.note, r0.links], ["collected", "0", []]);
});
await t("runAdapter collect: doneTexts 가 있으면 already 우선", async () => {
  const r = await runAdapter(hub, mk([a("A 15원 받기", "https://a.com/1")], "오늘 모두 받았어요"), noSleep);
  assert.equal(r.status, "already");
});
await t("runAdapter collect: 직렬화해도 동작(자급자족)", async () => {
  const fresh = new Function("return " + runAdapter.toString())();
  const r = await fresh(hub, mk([a("A 5원 받기", "https://a.com/1")]), noSleep);
  assert.equal(r.links.length, 1);
});
console.log(`PASS ${n} tests`);
