import { pathToFileURL } from "node:url";
import { resolve } from "node:path";

const store = {
  storage: { local: {} },
  alarms: {},
  tabs: {},
  notifications: []
};

let tabIdCounter = 1;

function createEventObject() {
  return {
    listeners: [],
    addListener(cb) {
      this.listeners.push(cb);
    },
    removeListener(cb) {
      this.listeners = this.listeners.filter(l => l !== cb);
    }
  };
}

// shortcut: 실제 네트워크 접속 차단(무료 체인 보강이 출력 끊김으로 실패해 1줄만 직접 추가) — 수집 흐름은 etoland_flow 테스트가 검증
globalThis.fetch = async () => ({ ok: true, text: async () => "" });

globalThis.chrome = {
  storage: {
    local: {
      async get(keys) {
        if (typeof keys === "string") {
          return { [keys]: store.storage.local[keys] };
        }
        if (Array.isArray(keys)) {
          const res = {};
          for (const k of keys) res[k] = store.storage.local[k];
          return res;
        }
        if (!keys) return { ...store.storage.local };
        const res = {};
        for (const k of Object.keys(keys)) {
          res[k] = store.storage.local[k] !== undefined ? store.storage.local[k] : keys[k];
        }
        return res;
      },
      async set(items) {
        Object.assign(store.storage.local, items);
      }
    }
  },
  tabs: {
    async create(createProperties) {
      const id = tabIdCounter++;
      const tab = {
        id,
        url: createProperties.url,
        active: createProperties.active ?? true
      };
      store.tabs[id] = tab;
      setTimeout(() => {
        if (globalThis.__triggerTabUpdated) {
          globalThis.__triggerTabUpdated(id, { status: "complete" });
        }
      }, 0);
      return tab;
    },
    // shortcut: 진짜 크롬처럼 콜백·프로미스 둘 다 지원(무료 체인 2회 실패 후 직접 최소 패치)
    get(tabId, cb) {
      const t = store.tabs[tabId] || null;
      if (typeof cb === "function") { cb(t); return undefined; }
      return Promise.resolve(t);
    },
    async remove(tabId) {
      delete store.tabs[tabId];
    },
    onUpdated: createEventObject()
  },
  scripting: {
    async executeScript(injection) {
      const adapter = injection.args && injection.args[0];
      if (adapter && adapter.match && adapter.match.some(m => m.includes("campaign2.naver.com"))) {
        return [{ result: { status: "clicked" } }];
      }
      return [{ result: { status: "no_button" } }];
    }
  },
  notifications: {
    create(options) {
      store.notifications.push(options);
    }
  },
  alarms: {
    create(name, alarmInfo) {
      store.alarms[name] = alarmInfo;
    },
    onAlarm: createEventObject()
  },
  runtime: {
    onMessage: createEventObject(),
    onInstalled: createEventObject(),
    onStartup: createEventObject(),
    openOptionsPage() {}
  }
};

globalThis.__triggerTabUpdated = (tabId, info) => {
  for (const cb of globalThis.chrome.tabs.onUpdated.listeners) {
    cb(tabId, info);
  }
};

try {
  store.storage.local.state = {
    links: [
      { url: "https://campaign2.naver.com/test1", label: "테스트1", source: "manual", enabled: true, addedAt: "2025-01-01" },
      { url: "https://other.example/test2", label: "테스트2", source: "manual", enabled: true, addedAt: "2025-01-01" }
    ],
    done: {}
  };

  const bg = await import(new URL("../../tools/npay_jupjup_ext/background.js", import.meta.url).href);

  const resA = await bg.runAll(true);
  if (resA.clicked !== 1 || resA.no_adapter !== 1) {
    throw new Error(`Scenario (a) failed: expected clicked=1, no_adapter=1, got clicked=${resA.clicked}, no_adapter=${resA.no_adapter}`);
  }

  const lastStorage = store.storage.local.last;
  if (!lastStorage || !Array.isArray(lastStorage.details) || lastStorage.details.length !== 2) {
    throw new Error("Scenario (a) failed: storage.last.details must be an array with length equal to the target count");
  }
  for (const item of lastStorage.details) {
    if (typeof item.url !== "string" || typeof item.status !== "string") {
      throw new Error("Scenario (a) failed: each detail item must have url and status");
    }
  }

  const originalCreate = globalThis.chrome.tabs.create;
  globalThis.chrome.tabs.create = async (props) => {
    const id = tabIdCounter++;
    const tab = { id, url: "https://nid.naver.com/login", active: false };
    store.tabs[id] = tab;
    setTimeout(() => {
      globalThis.__triggerTabUpdated(id, { status: "complete" });
    }, 0);
    return tab;
  };

  store.storage.local.state = {
    links: [
      { url: "https://campaign2.naver.com/login-test", label: "로그인테스트", source: "manual", enabled: true, addedAt: "2025-01-01" }
    ],
    done: {}
  };

  const resB = await bg.runAll(true);
  globalThis.chrome.tabs.create = originalCreate;

  if (!resB.needs_login) {
    throw new Error("Scenario (b) failed: expected needs_login=true");
  }

  const savedState = store.storage.local.state;
  const todayKeyObj = Object.keys(savedState.done)[0];
  if (todayKeyObj && Object.keys(savedState.done[todayKeyObj]).length > 0) {
    throw new Error("Scenario (b) failed: done state should not record anything when needs_login occurs");
  }

  console.log("PASS");
  process.exit(0);
} catch (err) {
  console.error("BUG:", err);
  process.exit(1);
}
