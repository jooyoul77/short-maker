import { CONFIG } from "./config.js";
import { emptyState, mergeAuto, replaceAuto, pendingForToday, markDone } from "./registry.js";
import { postUrlsFromSearch, rewardLinksFromPost, todayKey } from "./links.js";
import { findTodayPostUrl, parseEtolandPost } from "./etoland.js";
import { DEFAULT_ADAPTERS, matchAdapter } from "./adapters.js";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let running = false;

async function fetchText(url) {
  try {
    const r = await fetch(url, { credentials: "include" });
    return r.ok ? r.text() : "";
  } catch {
    return "";
  }
}

async function collectLinks() {
  const items = [];
  const today = todayKey();

  // 1. 이토랜드 수집
  try {
    const listHtml = await fetchText(CONFIG.etoland.listUrl);
    const postUrl = findTodayPostUrl(listHtml, today);
    if (postUrl) {
      const postHtml = await fetchText(postUrl);
      const parsed = parseEtolandPost(postHtml);
      if (parsed && Array.isArray(parsed.items)) {
        for (const item of parsed.items) {
          items.push(item);
        }
      }
    }
  } catch (e) {
    console.error("Etoland collect error:", e);
  }

  // 2. 기존 개드립 수집 링크(문자열)도 합침
  try {
    const dogdripLinks = [...CONFIG.fixedMissionUrls];
    for (const s of CONFIG.dogdripSearchUrls) {
      const posts = postUrlsFromSearch(await fetchText(s), CONFIG.titleKeywords, CONFIG.postsToScan);
      for (const p of posts) {
        for (const u of rewardLinksFromPost(await fetchText(p), CONFIG.rewardLinkPatterns)) {
          if (!dogdripLinks.includes(u)) dogdripLinks.push(u);
        }
      }
    }
    for (const u of dogdripLinks) {
      items.push(u);
    }
  } catch (e) {
    console.error("Dogdrip collect error:", e);
  }

  return items.slice(0, CONFIG.maxLinks);
}

async function getAdapters() {
  const data = await chrome.storage.local.get("adapters");
  return Array.isArray(data.adapters) && data.adapters.length > 0 ? data.adapters : DEFAULT_ADAPTERS;
}

async function getState() {
  const data = await chrome.storage.local.get("state");
  return data.state && typeof data.state === "object" ? data.state : emptyState();
}

async function saveState(st) {
  await chrome.storage.local.set({ state: st });
}

async function visit(url, adapter) {
  const tab = await chrome.tabs.create({ url, active: false });
  const result = await new Promise((resolve) => {
    let settled = false;
    const timer = setTimeout(() => {
      if (!settled) {
        settled = true;
        resolve({ status: "timeout" });
      }
    }, (adapter.waitSec + 15) * 1000);

    chrome.tabs.onUpdated.addListener(function on(tabId, info) {
      if (tabId === tab.id && info.status === "complete") {
        chrome.tabs.onUpdated.removeListener(on);
        
        // 로그인 페이지 감지
        chrome.tabs.get(tab.id, (t) => {
          if (t && t.url && (t.url.includes("nid.naver.com") || t.url.includes("login"))) {
            if (!settled) {
              settled = true;
              clearTimeout(timer);
              resolve({ status: "needs_login" });
            }
            return;
          }

          chrome.scripting.executeScript({
            target: { tabId: tab.id },
            func: (adapterData) => {
              return new Promise((resolve) => {
                const sleepMs = (ms) => new Promise((r) => setTimeout(r, ms));
                (async () => {
                  await sleepMs(1500);
                  const text = () => (document.body?.innerText || "").replace(/\s+/g, " ");
                  const doneTextMatch = () => (adapterData.doneTexts || []).find((t) => text().includes(t));

                  let hit = doneTextMatch();
                  if (hit) {
                    return resolve({ status: "already", note: hit });
                  }

                  const cands = [...document.querySelectorAll("button, a, [role=button], div[class*=btn], div[class*=button]")]
                    .filter((e) => e.offsetParent !== null && !e.disabled);

                  for (const want of adapterData.clickTexts) {
                    const el = cands.find((e) => (e.innerText || "").trim() === want) ||
                               cands.find((e) => (e.innerText || "").trim().includes(want) && (e.innerText || "").length < 30);
                    if (el) {
                      el.click();
                      await sleepMs(2500);
                      hit = doneTextMatch();
                      return resolve({ status: hit ? "already" : "clicked", note: want });
                    }
                  }
                  resolve({ status: "no_button", note: location.href.slice(0, 80) });
                })();
              });
            },
            args: [adapter]
          }).then((res) => {
            if (!settled) {
              settled = true;
              clearTimeout(timer);
              resolve(res && res[0] && res[0].result ? res[0].result : { status: "inject_fail" });
            }
          }).catch(() => {
            if (!settled) {
              settled = true;
              clearTimeout(timer);
              resolve({ status: "inject_fail" });
            }
          });
        });
      }
    });
  });

  await chrome.tabs.remove(tab.id).catch(() => {});
  return result;
}

export async function runAll(force = false) {
  if (running) return { status: "busy" };
  running = true;
  const today = todayKey();
  let st = await getState();
  const adapters = await getAdapters();

  // 자동 수집 링크 병합
  try {
    const collected = await collectLinks();
    if (collected && collected.length > 0) {
      const replaced = replaceAuto(st, collected, today);
      st = replaced.state;
      await saveState(st);
    }
  } catch (e) {
    console.error("Auto collect error:", e);
  }

  const urls = pendingForToday(st, today);
  const summary = { clicked: 0, already: 0, no_adapter: 0, fail: 0, total: urls.length, needs_login: false };

  try {
    for (const url of urls) {
      const adapter = matchAdapter(url, adapters);
      if (!adapter) {
        summary.no_adapter++;
        continue;
      }

      const r = await visit(url, adapter);
      if (r.status === "needs_login") {
        summary.needs_login = true;
        break;
      }

      if (r.status === "clicked") summary.clicked++;
      else if (r.status === "already") summary.already++;
      else summary.fail++;

      if (r.status === "clicked" || r.status === "already") {
        st = markDone(st, url, today, r.status);
        await saveState(st);
      }

      await sleep(adapter.waitSec * 1000);
    }
  } finally {
    running = false;
  }

  const out = { ...summary, at: new Date().toLocaleString("ko-KR") };
  await chrome.storage.local.set({ last: out });
  
  let msg = `적립 ${out.clicked} · 이미 ${out.already} · 실패 ${out.fail}`;
  if (out.no_adapter > 0) msg += ` · 어댑터없음 ${out.no_adapter}`;
  if (summary.needs_login) msg = "로그인 필요 감지됨 - 중단됨";

  chrome.notifications.create({
    type: "basic",
    iconUrl: "icon.png",
    title: "네이버페이 줍줍",
    message: msg
  });

  return out;
}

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
  if (!last || !last.at.startsWith(new Date().toLocaleDateString("ko-KR"))) {
    runAll();
  }
});

chrome.alarms.onAlarm.addListener((a) => {
  if (a.name === "daily") runAll();
});

chrome.runtime.onMessage.addListener((msg, _s, reply) => {
  if (msg.type === "run") {
    runAll(msg.force).then(reply);
    return true;
  }
});
