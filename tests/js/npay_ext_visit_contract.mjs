// 계약 테스트: docs/specs/npay_jupjup_ext.md §11. 구현자는 이 파일을 수정하지 않는다.
import assert from "node:assert/strict";
import * as A from "../../tools/npay_jupjup_ext/adapters.js";
import * as R from "../../tools/npay_jupjup_ext/registry.js";
import { runAdapter } from "../../tools/npay_jupjup_ext/runner.js";

let n = 0;
const t = async (name, fn) => { await fn(); n++; console.log("ok -", name); };
const TODAY = "2026-12-29";
const noSleep = () => Promise.resolve();

// ---- 가짜 문서 ----
function el({ text = "", children = {}, visible = true, disabled = false } = {}) {
  const e = { innerText: text, offsetParent: visible ? {} : null, disabled, clicks: 0,
    click() { this.clicks++; }, querySelector(sel) { return children[sel] || null; } };
  return e;
}
function doc({ body = "", sel = {}, buttons = [] } = {}) {
  return { body: { innerText: body }, querySelector: (s) => sel[s] || null, querySelectorAll: () => buttons };
}
const visitAd = { id: "v", name: "v", mode: "visit", match: ["x.com"], clickTexts: [], doneTexts: ["이미 적립"], waitSec: 3,
  popupClicks: [{ container: ".pop", target: ".go" }] };

await t("validateAdapter: visit 모드는 clickTexts 비어도 통과, click 모드는 필수", () => {
  assert.deepEqual(A.validateAdapter(visitAd), []);
  assert.ok(A.validateAdapter({ ...visitAd, mode: "click" }).length > 0);
  assert.ok(A.validateAdapter({ ...visitAd, mode: undefined }).length > 0, "mode 생략=click → clickTexts 필수");
  assert.ok(A.validateAdapter({ ...visitAd, mode: "zzz" }).length > 0);
});
await t("validateAdapter: popupClicks 검증", () => {
  assert.ok(A.validateAdapter({ ...visitAd, popupClicks: "x" }).length > 0);
  assert.ok(A.validateAdapter({ ...visitAd, popupClicks: [{ container: "", target: ".a" }] }).length > 0);
  assert.ok(A.validateAdapter({ ...visitAd, popupClicks: [{ container: ".a" }] }).length > 0);
  assert.deepEqual(A.validateAdapter({ ...visitAd, popupClicks: [] }), []);
});
await t("DEFAULT_ADAPTERS: npay-campaign=visit+팝업 선택자, adison-ads=visit", () => {
  const by = Object.fromEntries(A.DEFAULT_ADAPTERS.map((a) => [a.id, a]));
  assert.equal(by["npay-campaign"].mode, "visit");
  assert.deepEqual(by["npay-campaign"].popupClicks, [{ container: ".layer_popup.type_no_points", target: ".popup_link" }]);
  assert.deepEqual(by["npay-campaign"].match, ["campaign2.naver.com"]);
  assert.equal(by["adison-ads"].mode, "visit");
  assert.deepEqual(by["adison-ads"].match, ["ofw.adison.co"]);
  assert.ok(by["npay-point-page"]);
  for (const a of A.DEFAULT_ADAPTERS) assert.deepEqual(A.validateAdapter(a), [], a.id);
  assert.equal(A.matchAdapter("https://campaign2.naver.com/npay/v2/click-point?eventId=a", A.DEFAULT_ADAPTERS).id, "npay-campaign");
  assert.equal(A.matchAdapter("https://ofw.adison.co/u/naverpay/ads/1", A.DEFAULT_ADAPTERS).id, "adison-ads");
});
await t("markDone: visited 허용", () => {
  const s = R.markDone(R.emptyState(), "https://a.com/1", TODAY, "visited");
  assert.equal(s.done[TODAY]["https://a.com/1"], "visited");
  assert.deepEqual(R.pendingForToday(R.addLink(s, "https://a.com/1", "manual", TODAY).state, TODAY), []);
});

await t("runAdapter: 자급자족(직렬화해도 동작)", async () => {
  const fresh = new Function("return " + runAdapter.toString())();
  const r = await fresh(visitAd, doc(), noSleep);
  assert.equal(r.status, "visited");
});
await t("runAdapter visit: 팝업이 있으면 target 클릭", async () => {
  const go = el(); const pop = el({ children: { ".go": go } });
  const r = await runAdapter(visitAd, doc({ sel: { ".pop": pop } }), noSleep);
  assert.deepEqual([r.status, r.note, go.clicks], ["visited", "popup", 1]);
});
await t("runAdapter visit: 팝업 없으면 클릭 없이 visited", async () => {
  const r = await runAdapter(visitAd, doc(), noSleep);
  assert.deepEqual([r.status, r.note], ["visited", ""]);
  const pop = el({ children: {} });                 // container 만 있고 target 없음
  assert.equal((await runAdapter(visitAd, doc({ sel: { ".pop": pop } }), noSleep)).status, "visited");
});
await t("runAdapter: doneTexts 가 있으면 already (visit·click 모두)", async () => {
  const r = await runAdapter(visitAd, doc({ body: "오늘은   이미 적립 되었습니다" }), noSleep);
  assert.equal(r.status, "already");
  const clickAd = { id: "c", name: "c", match: ["x.com"], clickTexts: ["받기"], doneTexts: ["이미 적립"], waitSec: 3 };
  assert.equal((await runAdapter(clickAd, doc({ body: "이미 적립" }), noSleep)).status, "already");
});
await t("runAdapter click: 정확 일치 우선·보이는 버튼만·못 찾으면 no_button", async () => {
  const hidden = el({ text: "받기", visible: false }); const part = el({ text: "포인트 받기 클릭" }); const exact = el({ text: "받기" });
  const clickAd = { id: "c", name: "c", match: ["x.com"], clickTexts: ["받기"], doneTexts: [], waitSec: 3 };
  const r = await runAdapter(clickAd, doc({ buttons: [hidden, part, exact] }), noSleep);
  assert.deepEqual([r.status, exact.clicks, part.clicks, hidden.clicks], ["clicked", 1, 0, 0]);
  assert.equal((await runAdapter(clickAd, doc({ buttons: [el({ text: "다른 버튼" })] }), noSleep)).status, "no_button");
});

console.log(`PASS ${n} tests`);
