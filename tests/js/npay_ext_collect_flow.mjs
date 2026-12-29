import { fileURLToPath, pathToFileURL } from "node:url";
import { resolve, dirname } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));

const store = { storage: { local: {} }, tabs: {}, created: [] };
let tabIdCounter = 1;

// shortcut: 15초 이상은 visit 타임아웃 타이머라 무시, 짧은 sleep 은 즉시 실행(직접 최소 패치)
globalThis.setTimeout = (fn, ms) => { if ((ms || 0) < 10000) fn(); return 0; };
globalThis.clearTimeout = () => {};

globalThis.fetch = async () => ({ ok: true, text: async () => "" });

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
      // shortcut: 리스너 등록 뒤에 발화해야 하므로 비동기로(무료 체인 2회 실패 후 직접 최소 패치)
      setImmediate(() => {
        for (const cb of [...globalThis.chrome.tabs.onUpdated.listeners]) cb(id, { status: "complete" });
      });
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
    async executeScript(injection) {
      const url = store.tabs[injection.target.tabId]?.url || "";
      if (url.includes("quickreward")) {
        return [{
          result: {
            status: "collected",
            note: "2",
            links: [
              { url: "https://campaign2.naver.com/npay/v2/click-point?eventId=zz", label: "A 15원 받기" },
              { url: "https://ofw.adison.co/u/naverpay/ads/999", label: "B 3원 받기" }
            ]
          }
        }];
      }
      return [{ result: { status: "visited", note: "" } }];
    }
  },
  notifications: { create() {} },
  alarms: { create() {}, onAlarm: createEvent() },
  runtime: { onMessage: createEvent(), onInstalled: createEvent(), onStartup: createEvent() }
};

const bgPath = resolve(__dirname, "../../tools/npay_jupjup_ext/background.js");
const bg = await import(pathToFileURL(bgPath).href);

// 초기 상태 설정: 등록된 링크 1개 (기본 어댑터 사용)
store.storage.local.state = {
  links: [
    { url: "https://point.pay.naver.com/pc/main?category=quickreward", source: "manual", enabled: true, addedAt: "2026-12-29" }
  ],
  done: {}
};

// 첫 번째 runAll 실행
const res1 = await bg.runAll(false);

// (a) 방문된 URL 에 두 수집 링크가 포함됨
const visitedUrls = store.created;
const hasA = visitedUrls.some(u => u.includes("campaign2.naver.com/npay/v2/click-point?eventId=zz"));
const hasB = visitedUrls.some(u => u.includes("ofw.adison.co/u/naverpay/ads/999"));
if (!hasA || !hasB) {
  throw new Error(`Test (a) failed: collected links not visited. Visited: ${JSON.stringify(visitedUrls)}`);
}

// (b) storage.last.details 에 허브(collected)와 두 링크(visited) 총 3개
const lastRun = store.storage.local.last;
if (!lastRun || !Array.isArray(lastRun.details) || lastRun.details.length !== 3) {
  throw new Error(`Test (b) failed: details length should be 3, got ${lastRun?.details?.length}`);
}

// (c) storage.last.collected === 2
if (lastRun.collected !== 2) {
  throw new Error(`Test (c) failed: last.collected should be 2, got ${lastRun.collected}`);
}

// (d) state 에 두 링크가 source:"auto", group:"collected" 로 들어가고 오늘 done 처리됨
const finalState = store.storage.local.state;
const linkA = finalState.links.find(l => l.url.includes("eventId=zz"));
const linkB = finalState.links.find(l => l.url.includes("ads/999"));

if (!linkA || linkA.source !== "auto" || linkA.group !== "collected" ||
    !linkB || linkB.source !== "auto" || linkB.group !== "collected") {
  throw new Error(`Test (d) failed: links not correctly added with source 'auto' and group 'collected'. links: ${JSON.stringify(finalState.links)}`);
}

const today = Object.keys(finalState.done)[0];
const doneToday = finalState.done[today] || {};
if (!doneToday[linkA.url] || !doneToday[linkB.url]) {
  throw new Error(`Test (d) failed: collected links not marked done today.`);
}

// (e) 두 번째 runAll 에서는 허브·수집 링크 모두 다시 방문하지 않음(force 아님)
store.created = [];
const res2 = await bg.runAll(false);
if (store.created.length > 0) {
  throw new Error(`Test (e) failed: visited links on second run without force. Visited: ${JSON.stringify(store.created)}`);
}

// (f) 이미 모든 링크가 오늘 done 인 상태에서 runAll(false) 하면 길이 불변 -> runAll(true) 하면 길이 증가
store.created = [];
await bg.runAll(false);
const lenFalse = store.created.length;
if (lenFalse !== 0) {
  throw new Error(`Test (f) failed: runAll(false) should visit nothing when all done, got length ${lenFalse}`);
}
await bg.runAll(true);
const lenTrue = store.created.length;
if (lenTrue <= 0) {
  throw new Error(`Test (f) failed: runAll(true) should visit links even if done, got length ${lenTrue}`);
}

// (g) 두 번째·세 번째 runAll 뒤 storage.history 길이가 실행 횟수와 같고 최신이 맨 앞(history[0].at 가 마지막 실행), 31번 실행해도 30건을 넘지 않는다.
// 이미 위에서 res1, res2 등으로 실행되었으므로 추가 실행 및 검증 수행
const historyBefore = (await chrome.storage.local.get("history")).history || [];
const lenBefore = historyBefore.length;

await bg.runAll(true);
const historyAfter2 = (await chrome.storage.local.get("history")).history || [];
if (historyAfter2.length !== lenBefore + 1) {
  throw new Error(`Test (g) failed: history length should increase by 1, got ${historyAfter2.length} (was ${lenBefore})`);
}
if (historyAfter2[0].at !== store.storage.local.last.at) {
  throw new Error(`Test (g) failed: latest history item (history[0].at) should match last run at.`);
}

// 31번 실행 테스트 (총 31번 이상 채우기)
for (let i = 0; i < 35; i++) {
  await bg.runAll(true);
}
const historyMax = (await chrome.storage.local.get("history")).history || [];
if (historyMax.length !== 30) {
  throw new Error(`Test (g) failed: history length should be capped at 30, got ${historyMax.length}`);
}

console.log("PASS collect flow");
