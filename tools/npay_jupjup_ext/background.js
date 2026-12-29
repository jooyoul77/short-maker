import { CONFIG } from "./config.js";
import { postUrlsFromSearch, rewardLinksFromPost, todayKey } from "./links.js";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let running = false;

async function fetchText(url) {
  const r = await fetch(url, { credentials: "include" });
  return r.ok ? r.text() : "";
}

async function collectLinks() {
  const links = [...CONFIG.fixedMissionUrls];
  for (const s of CONFIG.dogdripSearchUrls) {
    const posts = postUrlsFromSearch(await fetchText(s), CONFIG.titleKeywords, CONFIG.postsToScan);
    for (const p of posts) {
      for (const u of rewardLinksFromPost(await fetchText(p), CONFIG.rewardLinkPatterns)) {
        if (!links.includes(u)) links.push(u);
      }
    }
  }
  return links.slice(0, CONFIG.maxLinks);
}

// content.js 의 결과 메시지를 탭별로 받는다.
const waiters = new Map();
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg.type === "cfg") { reply(CONFIG); return; }
  if (msg.type === "result" && sender.tab) { waiters.get(sender.tab.id)?.(msg); }
});

async function visit(url) {
  const tab = await chrome.tabs.create({ url, active: false });
  const result = await new Promise((resolve) => {
    waiters.set(tab.id, resolve);
    setTimeout(() => resolve({ status: "timeout" }), (CONFIG.perLinkWaitSec + 12) * 1000);
    chrome.tabs.onUpdated.addListener(function on(id, info) {
      if (id === tab.id && info.status === "complete") {
        chrome.tabs.onUpdated.removeListener(on);
        chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] }).catch(() => resolve({ status: "inject_fail" }));
      }
    });
  });
  waiters.delete(tab.id);
  await chrome.tabs.remove(tab.id).catch(() => {});
  return result;
}

export async function runAll(force = false) {
  if (running) return { status: "busy" };
  const today = todayKey();
  const st = (await chrome.storage.local.get("state")).state || { day: "", clicked: {} };
  if (st.day !== today) { st.day = today; st.clicked = {}; }
  running = true;
  const summary = { clicked: 0, already: 0, fail: 0, total: 0 };
  try {
    const links = await collectLinks();
    summary.total = links.length;
    for (const url of links) {
      if (st.clicked[url] && !force) { summary.already++; continue; }   // 오늘 이미 처리한 링크는 건너뜀
      const r = await visit(url);
      if (r.status === "clicked") summary.clicked++;
      else if (r.status === "already") summary.already++;
      else summary.fail++;
      if (r.status === "clicked" || r.status === "already") st.clicked[url] = r.status;
      await chrome.storage.local.set({ state: st });
      await sleep(CONFIG.perLinkWaitSec * 1000);
    }
  } finally {
    running = false;
  }
  const out = { ...summary, at: new Date().toLocaleString("ko-KR") };
  await chrome.storage.local.set({ last: out });
  chrome.notifications.create({ type: "basic", iconUrl: "icon.png", title: "네이버페이 줍줍",
    message: `적립 ${out.clicked} · 이미 ${out.already} · 실패 ${out.fail} (총 ${out.total})` });
  return out;
}

// 매일 정해진 시각 알람 + 브라우저 시작 시 오늘 한 번도 안 돌았으면 실행
function scheduleAlarm() {
  const now = new Date();
  const next = new Date(now.getFullYear(), now.getMonth(), now.getDate(), CONFIG.alarmHour, 0, 0);
  if (next <= now) next.setDate(next.getDate() + 1);
  chrome.alarms.create("daily", { when: next.getTime(), periodInMinutes: 24 * 60 });
}
chrome.runtime.onInstalled.addListener(scheduleAlarm);
chrome.runtime.onStartup.addListener(async () => {
  scheduleAlarm();
  const { last } = await chrome.storage.local.get("last");
  if (!last || !last.at.startsWith(new Date().toLocaleDateString("ko-KR"))) runAll();
});
chrome.alarms.onAlarm.addListener((a) => { if (a.name === "daily") runAll(); });
chrome.runtime.onMessage.addListener((msg, _s, reply) => {
  if (msg.type === "run") { runAll(msg.force).then(reply); return true; }
});
