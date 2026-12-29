// 계약 테스트: docs/specs/npay_jupjup_ext.md §9. 구현자는 이 파일을 수정하지 않는다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as E from "../../tools/npay_jupjup_ext/etoland.js";
import * as R from "../../tools/npay_jupjup_ext/registry.js";

let n = 0;
const t = (name, fn) => { fn(); n++; console.log("ok -", name); };
const TODAY = "2026-12-29";
const post = readFileSync(new URL("../fixtures/etoland_post_20261229.html", import.meta.url), "utf8");

t("findTodayPostUrl: 오늘 날짜 슬러그 글만, 쿼리 제거", () => {
  const slug = (d) => `${d}-` + encodeURIComponent("일일적립-클릭-3원") + "-9696767";
  const list = `<a href="/hit/hotdeal/view/${slug("2026-12-28")}?filter=latest&page=1">2026-12-28 일일적립, 클릭 18원</a>`
    + `<a href="/hit/hotdeal/view/${encodeURIComponent("슈퍼적립-최대-8375원")}-9695000?x=1">슈퍼적립</a>`
    + `<a href="/hit/hotdeal/view/${slug("2026-12-29")}?filter=latest&amp;page=1&amp;search_type=subject_content">2026-12-29 일일적립, 클릭 3원</a>`;
  assert.equal(E.findTodayPostUrl(list, TODAY), `https://etoland.co.kr/hit/hotdeal/view/${slug("2026-12-29")}`);
  assert.equal(E.findTodayPostUrl(list, "2026-12-30"), "");
  assert.equal(E.findTodayPostUrl("", TODAY), "");
});

const res = E.parseEtolandPost(post);
const byGroup = (g) => res.items.filter((i) => i.group === g);

t("parseEtolandPost: 클릭적립 구역(campaign2·adison 링크)", () => {
  const urls = byGroup("click").map((i) => i.url);
  assert.ok(urls.includes("https://campaign2.naver.com/npay/v2/click-point?eventId=pointdraw_benefit_261229"));
  assert.ok(urls.includes("https://ofw.adison.co/u/naverpay/ads/1044636"));
  assert.ok(urls.includes("https://ofw.adison.co/u/naverpay/ads/1313814"));
  assert.equal(byGroup("click").length, 3);
  assert.ok(byGroup("click")[0].label.startsWith("클릭적립"));
});

t("parseEtolandPost: 라이브 예고는 live 그룹", () => {
  const live = byGroup("live");
  assert.equal(live.length, 1);
  assert.ok(live[0].url.startsWith("https://external-token.pay.naver.com/entry/pincrux"));
  assert.ok(live[0].label.startsWith("라이브 예고"));
});

t("parseEtolandPost: 일일적립 구역은 daily + 개별 라벨", () => {
  const daily = byGroup("daily");
  const find = (u) => daily.find((i) => i.url.includes(u));
  assert.ok(daily.length >= 8, "일일적립 항목 수 " + daily.length);
  assert.ok(find("ofw.adison.co/u/naverpay/ads/730013").label.includes("운세"));
  assert.ok(find("insurance.pay.naver.com").label.includes("보험"));
  assert.ok(find("campaign2.naver.com/npay/branddraw").label.includes("브랜드뽑기"));
});

t("parseEtolandPost: 엔티티 해제·중복 제거·광고/댓글 제외", () => {
  const urls = res.items.map((i) => i.url);
  assert.equal(new Set(urls).size, urls.length, "중복 없음");
  assert.ok(urls.every((u) => !u.includes("&amp;")));
  assert.ok(urls.every((u) => !u.includes("mission-detail")), "끝 표식(직링 적립 실패 시) 뒤의 안내 링크는 읽지 않는다");
  assert.ok(urls.every((u) => !/brand\.naver\.com|shopping\.naver\.com/.test(u)));
  assert.ok(urls.every((u) => !u.includes("261228")), "지난 날짜 링크(댓글) 제외");
});

t("parseEtolandPost: 끝 표식 뒤 내용은 읽지 않는다", () => {
  const extra = post.replace("</body>", "<p>https://campaign2.naver.com/npay/v2/click-point/?eventId=cr_old_261201</p></body>");
  const urls = E.parseEtolandPost(extra).items.map((i) => i.url);
  assert.ok(!urls.some((u) => u.includes("cr_old_261201")));
  assert.deepEqual(E.parseEtolandPost("").items, []);
});

t("replaceAuto: auto 만 교체·수동 유지·live 는 비활성", () => {
  let s = R.addLink(R.emptyState(), "https://m.example.com/keep", "manual", TODAY).state;
  s = R.mergeAuto(s, ["https://campaign2.naver.com/old1", "https://campaign2.naver.com/old2"], "2026-12-28").state;
  const items = [
    { url: "https://campaign2.naver.com/new1", label: "클릭적립", group: "click" },
    { url: "https://external-token.pay.naver.com/x", label: "라이브", group: "live" },
    { url: "https://m.example.com/keep/", label: "중복", group: "daily" },
    "https://ofw.adison.co/u/naverpay/ads/1",
    "bad",
  ];
  const r = R.replaceAuto(s, items, TODAY);
  assert.equal(r.removed, 2);
  assert.equal(r.added, 3);
  const by = Object.fromEntries(r.state.links.map((l) => [l.url, l]));
  assert.equal(by["https://m.example.com/keep"].source, "manual");
  assert.equal(by["https://campaign2.naver.com/new1"].group, "click");
  assert.equal(by["https://campaign2.naver.com/new1"].label, "클릭적립");
  assert.equal(by["https://external-token.pay.naver.com/x"].enabled, false);
  assert.equal(by["https://ofw.adison.co/u/naverpay/ads/1"].enabled, true);
  assert.ok(!by["https://campaign2.naver.com/old1"]);
  assert.equal(s.links.length, 3, "입력 state 불변");
});

t("replaceAuto: 오늘 처리 기록 유지", () => {
  let s = R.mergeAuto(R.emptyState(), ["https://campaign2.naver.com/a"], TODAY).state;
  s = R.markDone(s, "https://campaign2.naver.com/a", TODAY, "clicked");
  const r = R.replaceAuto(s, ["https://campaign2.naver.com/a"], TODAY);
  assert.deepEqual(R.pendingForToday(r.state, TODAY), []);
});

t("findTodayPostUrl: 신 경로 /b/hotdeal/view/ 도 인식, 경로 그대로 반환", () => {
  const slug = (d) => encodeURIComponent(`${d}-일일적립-클릭-3원`) + "-9696767";
  const list = `<a class="x" title="t" href="/b/hotdeal/view/${encodeURIComponent("선착순특가-허브티")}-9696800">a</a>`
    + `<a href="/b/hotdeal/view/${slug("2026-12-28")}">b</a><a href="/b/hotdeal/view/${slug("2026-12-29")}">c</a>`;
  assert.equal(E.findTodayPostUrl(list, TODAY), `https://etoland.co.kr/b/hotdeal/view/${slug("2026-12-29")}`);
  assert.equal(E.findTodayPostUrl(list, "2026-12-30"), "");
});

console.log(`PASS ${n} tests`);
