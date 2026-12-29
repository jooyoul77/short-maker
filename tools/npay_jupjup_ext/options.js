import { emptyState, addLink, removeLink, setEnabled } from "./registry.js";
import { todayKey } from "./links.js";
import { DEFAULT_ADAPTERS, validateAdapter } from "./adapters.js";

async function loadData() {
  const storage = await chrome.storage.local.get(["state", "adapters", "last"]);
  const state = storage.state || emptyState();
  const adapters = Array.isArray(storage.adapters) && storage.adapters.length > 0 ? storage.adapters : DEFAULT_ADAPTERS;
  const last = storage.last || null;
  return { state, adapters, last };
}

async function saveState(state) {
  await chrome.storage.local.set({ state });
}

async function saveAdapters(adapters) {
  await chrome.storage.local.set({ adapters });
}

async function render() {
  const { state, adapters, last } = await loadData();
  const today = todayKey();

  // Render links table
  const tbody = document.querySelector("#links-table tbody");
  tbody.innerHTML = "";
  state.links.forEach((l) => {
    const tr = document.createElement("tr");

    if (l.group === "live") {
      tr.className = "row-live";
    }

    const tdUrl = document.createElement("td");
    tdUrl.textContent = l.url;
    tr.appendChild(tdUrl);

    const tdGroup = document.createElement("td");
    if (l.group === "click") {
      tdGroup.textContent = "클릭적립";
    } else if (l.group === "live") {
      tdGroup.textContent = "라이브(꺼짐·별도 구현 예정)";
    } else if (l.group === "daily") {
      tdGroup.textContent = "일일적립";
    } else {
      tdGroup.textContent = "";
    }
    tr.appendChild(tdGroup);

    const tdLabel = document.createElement("td");
    tdLabel.textContent = l.label || "";
    tr.appendChild(tdLabel);

    const tdSource = document.createElement("td");
    tdSource.textContent = l.source;
    tr.appendChild(tdSource);

    const tdAdapter = document.createElement("td");
    // Find matching adapter
    let matchedName = "";
    for (const ad of adapters) {
      if (validateAdapter(ad).length === 0 && ad.match.some((m) => l.url.includes(m))) {
        matchedName = ad.name;
        break;
      }
    }
    if (matchedName) {
      tdAdapter.textContent = matchedName;
    } else {
      tdAdapter.textContent = "어댑터 없음";
      tdAdapter.className = "no-adapter";
    }
    tr.appendChild(tdAdapter);

    const tdEnabled = document.createElement("td");
    const chk = document.createElement("input");
    chk.type = "checkbox";
    chk.checked = l.enabled;
    chk.addEventListener("change", async () => {
      const newState = setEnabled(state, l.url, chk.checked);
      await saveState(newState);
      render();
    });
    tdEnabled.appendChild(chk);
    tr.appendChild(tdEnabled);

    const tdAction = document.createElement("td");
    const delBtn = document.createElement("button");
    delBtn.textContent = "삭제";
    delBtn.className = "danger";
    delBtn.addEventListener("click", async () => {
      const newState = removeLink(state, l.url);
      await saveState(newState);
      render();
    });
    tdAction.appendChild(delBtn);
    tr.appendChild(tdAction);

    tbody.appendChild(tr);
  });

  // Render adapters JSON
  const adaptersJson = document.getElementById("adapters-json");
  if (document.activeElement !== adaptersJson) {
    adaptersJson.value = JSON.stringify(adapters, null, 2);
  }

  // Render last result
  const lastResultPre = document.getElementById("last-result");
  lastResultPre.textContent = last ? JSON.stringify(last, null, 2) : "실행 기록 없음";
}

document.getElementById("add-links-btn").addEventListener("click", async () => {
  const textarea = document.getElementById("new-links");
  const rawText = textarea.value;
  const lines = rawText.split("\n").map((s) => s.trim()).filter(Boolean);

  const { state } = await loadData();
  const today = todayKey();
  let currentState = state;
  let addedCount = 0;
  let duplicateCount = 0;
  let invalidCount = 0;

  for (const line of lines) {
    const res = addLink(currentState, line, "manual", today);
    if (res.added) {
      currentState = res.state;
      addedCount++;
    } else {
      if (res.reason === "duplicate") duplicateCount++;
      else if (res.reason === "invalid") invalidCount++;
    }
  }

  await saveState(currentState);
  textarea.value = "";

  const addResultSpan = document.getElementById("add-result");
  addResultSpan.textContent = `추가 ${addedCount} · 중복 ${duplicateCount} · 잘못됨 ${invalidCount}`;
  render();
});

document.getElementById("save-adapters-btn").addEventListener("click", async () => {
  const msgEl = document.getElementById("adapter-msg");
  const errEl = document.getElementById("adapter-err");
  msgEl.textContent = "";
  errEl.textContent = "";

  const text = document.getElementById("adapters-json").value;
  let parsed;
  try {
    parsed = JSON.parse(text);
  } catch (e) {
    errEl.textContent = "JSON 구문 오류: " + e.message;
    return;
  }

  if (!Array.isArray(parsed)) {
    errEl.textContent = "어댑터 목록은 JSON 배열이어야 합니다.";
    return;
  }

  const allErrors = [];
  parsed.forEach((ad, idx) => {
    const errs = validateAdapter(ad);
    if (errs.length > 0) {
      allErrors.push(`어댑터 #${idx + 1} (${ad?.id || 'unknown'}): ${errs.join(", ")}`);
    }
  });

  if (allErrors.length > 0) {
    errEl.textContent = allErrors.join("\n");
    return;
  }

  await saveAdapters(parsed);
  msgEl.textContent = "어댑터가 성공적으로 저장되었습니다.";
  render();
});

document.getElementById("reset-adapters-btn").addEventListener("click", async () => {
  if (confirm("어댑터 설정을 기본값으로 복원하시겠습니까?")) {
    await saveAdapters(DEFAULT_ADAPTERS);
    document.getElementById("adapter-msg").textContent = "기본값으로 복원되었습니다.";
    document.getElementById("adapter-err").textContent = "";
    render();
  }
});

document.addEventListener("DOMContentLoaded", render);
