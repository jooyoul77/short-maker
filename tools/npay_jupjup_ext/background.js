import { CONFIG } from "./config.js";
import { emptyState, mergeAuto, replaceAuto, pendingForToday, markDone, addLink, normalizeUrl } from "./registry.js";
import { postUrlsFromSearch, rewardLinksFromPost, todayKey } from "./links.js";
import { findTodayPostUrl, parseEtolandPost } from "./etoland.js";
import { DEFAULT_ADAPTERS, matchAdapter } from "./adapters.js";
import { runAdapter } from "./runner.js";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let running = false;

async function fetchText(url) {
  try {
    const r = await fetch(url, { credentials: "include" });
    if (!r.ok) {
      console.warn(`fetchText failed: ${url} (status: ${r.status})`);
      return "";
    }
    return await r.text();
  } catch (err) {
    console.warn(`fetchText error: ${url}`, err);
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
            func: runAdapter,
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

  let collectedCount = 0;
  let autoAddedCount = 0;

  // 자동 수집 링크 병합
  try {
    const collected = await collectLinks();
    if (collected && collected.length > 0) {
      const replaced = replaceAuto(st, collected, today);
      st = replaced.state;
      collectedCount = replaced.added;
      autoAddedCount = replaced.added;
      await saveState(st);
    }
  } catch (e) {
    console.error("Auto collect error:", e);
  }

  let urls = force 
    ? st.links.filter(l => l.enabled).map(l => l.url)
    : pendingForToday(st, today);
    
  const summary = { clicked: 0, visited: 0, already: 0, no_adapter: 0, fail: 0, total: urls.length, collected: collectedCount, auto_added: autoAddedCount, needs_login: false };
  const details = [];

  try {
    let i = 0;
    while (i < urls.length) {
      const url = urls[i];
      i++;

      const linkObj = st.links.find((l) => l.url === url);
      const label = linkObj && typeof linkObj.label === "string" ? linkObj.label : "";

      const adapter = matchAdapter(url, adapters);
      if (!adapter) {
        summary.no_adapter++;
        details.push({ url, label, status: "no_adapter", note: "" });
        continue;
      }

      const r = await visit(url, adapter);
      const status = r && r.status ? r.status : "inject_fail";
      const note = r && typeof r.note === "string" ? r.note : "";

      details.push({ url, label, status, note });

      if (status === "needs_login") {
        summary.needs_login = true;
        break;
      }

      if (status === "clicked") summary.clicked++;
      else if (status === "visited") summary.visited++;
      else if (status === "already") summary.already++;
      else if (status === "collected") {
        // 허브 URL은 collected 상태일 때 fail로 집계하지 않음
      } else {
        summary.fail++;
      }

      if (status === "clicked" || status === "visited" || status === "already" || status === "collected") {
        const markStatus = status === "collected" ? "visited" : status;
        st = markDone(st, url, today, markStatus);
        await saveState(st);
      }

      // 허브 페이지 등에서 추가로 수집된 링크가 반환된 경우 처리 (§13.2 / §13.3)
      if (r && Array.isArray(r.links) && r.links.length > 0) {
        for (const cItem of r.links) {
          const addRes = addLink(st, { url: cItem.url, label: cItem.label, group: "collected" }, "auto", today); // shortcut: 무료 체인 2회 실패 후 직접 최소 패치
          if (addRes.added) {
            st = addRes.state;
            await saveState(st);
            summary.collected++;
            
            const addedItemInput = typeof cItem === "string" ? cItem : (cItem && cItem.url);
            const normUrl = normalizeUrl(addedItemInput);
            
            // 오늘 아직 처리되지 않았고 아직 큐에 없는 경우 큐에 추가
            const currentPending = pendingForToday(st, today);
            if ((force || currentPending.includes(normUrl)) && !urls.includes(normUrl)) {
              urls.push(normUrl);
              summary.total = urls.length;
            }
          }
        }
      }

      await sleep(adapter.waitSec * 1000);
    }
  } finally {
    running = false;
  }

  const out = { at: new Date().toLocaleString("ko-KR"), date: today, force, clicked: summary.clicked, visited: summary.visited, already: summary.already, no_adapter: summary.no_adapter, fail: summary.fail, collected: summary.collected, needs_login: summary.needs_login, total: summary.total, details };
  
  const storageData = await chrome.storage.local.get("history");
  const history = Array.isArray(storageData.history) ? storageData.history : [];
  history.unshift(out);
  if (history.length > 30) history.pop();

  await chrome.storage.local.set({ last: out, history });
  
  let msg = `적립 ${out.clicked} · 방문 ${out.visited} · 이미 ${out.already} · 실패 ${out.fail}`;
  if (out.collected > 0) msg += ` · 수집 ${out.collected}`;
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
