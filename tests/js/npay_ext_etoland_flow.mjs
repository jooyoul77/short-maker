import { fileURLToPath, pathToFileURL } from "node:url";
import { resolve, dirname } from "node:path";
import { readFileSync } from "node:fs";

// shortcut: 무료 체인이 파일 URL 을 경로로 잘못 써서 1줄만 직접 패치(fileURLToPath 사용)
const __dirname = dirname(fileURLToPath(import.meta.url));
const fixturePath = resolve(__dirname, "../fixtures/etoland_post_20261229.html");
const fixtureHtml = readFileSync(fixturePath, "utf-8");

const store = { storage: { local: {} }, tabs: {}, created: [] };
let tabIdCounter = 1;

globalThis.setTimeout = (fn) => { fn(); return 0; };
globalThis.clearTimeout = () => {};

globalThis.fetch = async (url) => {
  const str = String(url);
  if (str.includes("etoland.co.kr/b/hotdeal")) {
    // 로컬 날짜(todayKey 와 동일 기준): UTC 로 만들면 한국 0~9시에 하루 어긋난다
    const d = new Date(), pad = (n) => String(n).padStart(2, "0");
    const today = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const html = `<a href="/hit/hotdeal/view/${today}-%EC%9D%BC%EC%9D%BC%EC%A0%81%EB%A6%BD-x-1234567?a=1">일일적립</a>`;
    return { ok: true, text: async () => html };
  }
  if (str.includes("/hit/hotdeal/view/")) {
    return { ok: true, text: async () => fixtureHtml };
  }
  return { ok: true, text: async () => "" };
};

const createEvent = () => ({
  listeners: [],
  addListener(cb) { this.listeners.push(cb); },
  removeListener(cb) { this.listeners = this.listeners.filter(l => l !== cb); }
});

globalThis.chrome = {
  storage: {
    local: {
      async get(k) {
        if (!k) return { ...store.storage.local };
        const keys = typeof k === "string" ? [k] : k;
        const res = {};
        for (const key of keys) res[key] = store.storage.local[key];
        return res;
      },
      async set(items) { Object.assign(store.storage.local, items); }
    }
  },
  tabs: {
    async create(props) {
      const id = tabIdCounter++;
      store.created.push(props.url);
      const tab = { id, url: props.url };
      store.tabs[id] = tab;
      for (const cb of globalThis.chrome.tabs.onUpdated.listeners) {
        cb(id, { status: "complete" });
      }
      return tab;
    },
    get(id, cb) {
      const t = store.tabs[id] || null;
      if (typeof cb === "function") cb(t);
      return Promise.resolve(t);
    },
    async remove(id) { delete store.tabs[id]; },
    onUpdated: createEvent()
  },
  scripting: {
    async executeScript() {
      return [{ result: { status: "clicked" } }];
    }
  },
  notifications: { create() {} },
  alarms: { create() {}, onAlarm: createEvent() },
  runtime: { onMessage: createEvent(), onInstalled: createEvent(), onStartup: createEvent() }
};

const bgPath = resolve(__dirname, "../../tools/npay_jupjup_ext/background.js");
const bg = await import(pathToFileURL(bgPath).href);

// 시나리오 (c): 이토랜드·개드립 fetch 가 모두 빈 문자열이면 기존 source:'auto' 링크가 지워지지 않는다.
globalThis.fetch = async () => ({ ok: true, text: async () => "" });
store.storage.local.state = {
  links: [{ url: "https://campaign2.naver.com/auto-old", source: "auto", enabled: true, addedAt: "2020-01-01" }],
  done: {}
};
await bg.runAll(true);
const stC = await globalThis.chrome.storage.local.get("state");
if (!stC.state.links.some(l => l.url.includes("auto-old"))) {
  throw new Error("Scenario (c) failed: source: 'auto' link was deleted when fetch returned empty");
}

// 시나리오 (d): 정상 수집이면 state.links 에 live 그룹 링크가 enabled:false 로 있고 created 에 그 주소가 없다.
globalThis.fetch = async (url) => {
  const str = String(url);
  if (str.includes("etoland.co.kr/b/hotdeal")) {
    const d = new Date(), pad = (n) => String(n).padStart(2, "0");   // 로컬 날짜(위 20행과 동일). UTC 로 만들면 KST 00~09시에 어긋난다
    const today = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    return { ok: true, text: async () => `<a href="/hit/hotdeal/view/${today}-%EC%9D%BC%EC%9D%BC%EC%A0%81%EB%A6%BD-x-1234567?a=1">일일적립</a>` };
  }
  if (str.includes("/hit/hotdeal/view/")) {
    return { ok: true, text: async () => fixtureHtml };
  }
  return { ok: true, text: async () => "" };
};
store.created = [];
store.storage.local.state = { links: [], done: {} };
await bg.runAll(true);
const stD = await globalThis.chrome.storage.local.get("state");
const liveLink = stD.state.links.find(l => l.url.includes("external-token.pay.naver.com"));
const hasDisabledLive = !!liveLink && liveLink.enabled === false && liveLink.group === "live";
const visitedBad = store.created.some(u => u.includes("external-token.pay.naver.com"));
const allowedHosts = ["campaign2.naver.com", "ofw.adison.co", "point.pay.naver.com"];
const visitedAllAllowed = store.created.length > 0 && store.created.every(u => allowedHosts.some(h => u.includes(h)));

if (!hasDisabledLive || visitedBad || !visitedAllAllowed) {
  throw new Error(`Scenario (d) failed: hasDisabledLive=${hasDisabledLive}, visitedBad=${visitedBad}, visitedAllAllowed=${visitedAllAllowed}`);
}

console.log("PASS");
