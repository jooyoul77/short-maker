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

  // Render details table if container exists or create/update it under last-result
  let detailsContainer = document.getElementById("last-details-container");
  if (!detailsContainer) {
    detailsContainer = document.createElement("div");
    detailsContainer.id = "last-details-container";
    const h3 = document.createElement("h3");
    h3.textContent = "실행 상세 결과";
    detailsContainer.appendChild(h3);
    const table = document.createElement("table");
    table.id = "last-details-table";
    const thead = document.createElement("thead");
    const headTr = document.createElement("tr");
    ["URL", "설명", "결과", "비고"].forEach(text => {
      const th = document.createElement("th");
      th.textContent = text;
      headTr.appendChild(th);
    });
    thead.appendChild(headTr);
    table.appendChild(thead);
    const detailsTbody = document.createElement("tbody");
    table.appendChild(detailsTbody);
    detailsContainer.appendChild(table);
    
    if (lastResultPre.nextSibling) {
      lastResultPre.parentNode.insertBefore(detailsContainer, lastResultPre.nextSibling);
    } else {
      lastResultPre.parentNode.appendChild(detailsContainer);
    }
  }

  const detailsTbody = detailsContainer.querySelector("tbody");
  detailsTbody.innerHTML = "";
  if (last && Array.isArray(last.details)) {
    last.details.forEach(d => {
      const tr = document.createElement("tr");
      
      const tdUrl = document.createElement("td");
      tdUrl.textContent = d.url || "";
      tr.appendChild(tdUrl);

      const tdLabel = document.createElement("td");
      tdLabel.textContent = d.label || "";
      tr.appendChild(tdLabel);

      const tdStatus = document.createElement("td");
      tdStatus.textContent = d.status || "";
      if (d.status !== "clicked" && d.status !== "visited" && d.status !== "already") {
        tdStatus.style.color = "red";
      }
      tr.appendChild(tdStatus);

      const tdNote = document.createElement("td");
      tdNote.textContent = d.note || "";
      tr.appendChild(tdNote);

      detailsTbody.appendChild(tr);
    });
  }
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

document.getElementById("save-adapters-btn").addEventListener("click", async
