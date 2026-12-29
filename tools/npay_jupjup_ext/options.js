import { emptyState, addLink, removeLink, setEnabled } from "./registry.js";
import { todayKey } from "./links.js";
import { DEFAULT_ADAPTERS, validateAdapter } from "./adapters.js";

async function loadData() {
  const storage = await chrome.storage.local.get(["state", "adapters", "last", "history"]);
  const state = storage.state || emptyState();
  const adapters = Array.isArray(storage.adapters) && storage.adapters.length > 0 ? storage.adapters : DEFAULT_ADAPTERS;
  const last = storage.last || null;
  const history = Array.isArray(storage.history) ? storage.history : [];
  return { state, adapters, last, history };
}

async function saveState(state) {
  await chrome.storage.local.set({ state });
}

async function saveAdapters(adapters) {
  await chrome.storage.local.set({ adapters });
}

async function render() {
  const { state, adapters, last, history } = await loadData();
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

  // Render History Section
  let historySection = document.getElementById("execution-history-section");
  if (!historySection) {
    historySection = document.createElement("div");
    historySection.id = "execution-history-section";
    const h2 = document.createElement("h2");
    h2.textContent = "실행 이력";
    historySection.appendChild(h2);

    const histTable = document.createElement("table");
    histTable.id = "history-table";
    const thead = document.createElement("thead");
    const headTr = document.createElement("tr");
    ["일시", "적립", "방문", "이미", "실패", "어댑터없음", "수집", "로그인필요"].forEach(text => {
      const th = document.createElement("th");
      th.textContent = text;
      headTr.appendChild(th);
    });
    thead.appendChild(headTr);
    histTable.appendChild(thead);

    const histTbody = document.createElement("tbody");
    histTable.appendChild(histTbody);
    historySection.appendChild(histTable);

    const histDetailDiv = document.createElement("div");
    histDetailDiv.id = "history-detail-view";
    historySection.appendChild(histDetailDiv);

    document.body.appendChild(historySection);
  }

  const histTbody = historySection.querySelector("#history-table tbody");
  histTbody.innerHTML = "";
  const histDetailDiv = historySection.querySelector("#history-detail-view");
  histDetailDiv.textContent = "";

  if (history.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 8;
    td.textContent = "이력 없음";
    tr.appendChild(td);
    histTbody.appendChild(tr);
  } else {
    history.forEach((item) => {
      const tr = document.createElement("tr");
      
      const tdAt = document.createElement("td");
      tdAt.textContent = item.at || "";
      tr.appendChild(tdAt);

      const tdClicked = document.createElement("td");
      tdClicked.textContent = item.clicked ?? "";
      tr.appendChild(tdClicked);

      const tdVisited = document.createElement("td");
      tdVisited.textContent = item.visited ?? "";
      tr.appendChild(tdVisited);

      const tdAlready = document.createElement("td");
      tdAlready.textContent = item.already ?? "";
      tr.appendChild(tdAlready);

      const tdFail = document.createElement("td");
      tdFail.textContent = item.fail ?? "";
      tr.appendChild(tdFail);

      const tdNoAdapter = document.createElement("td");
      tdNoAdapter.textContent = item.no_adapter ?? "";
      tr.appendChild(tdNoAdapter);

      const tdCollected = document.createElement("td");
      tdCollected.textContent = item.collected ?? "";
      tr.appendChild(tdCollected);

      const tdNeedsLogin = document.createElement("td");
      tdNeedsLogin.textContent = item.needs_login ? "예" : "아니오";
      tr.appendChild(tdNeedsLogin);

      tr.addEventListener("click", () => {
        histDetailDiv.textContent = "";
        const h4 = document.createElement("h4");
        h4.textContent = `실행 상세 (${item.at})`;
        histDetailDiv.appendChild(h4);

        const table = document.createElement("table");
        const thead = document.createElement("thead");
        const headTr = document.createElement("tr");
        ["URL", "설명", "결과", "비고"].forEach(text => {
          const th = document.createElement("th");
          th.textContent = text;
          headTr.appendChild(th);
        });
        thead.appendChild(headTr);
        table.appendChild(thead);

        const tbody = document.createElement("tbody");
        if (Array.isArray(item.details)) {
          item.details.forEach(d => {
            const dTr = document.createElement("tr");
            
            const tdUrl = document.createElement("td");
            tdUrl.textContent = d.url || "";
            dTr.appendChild(tdUrl);

            const tdLabel = document.createElement("td");
            tdLabel.textContent = d.label || "";
            dTr.appendChild(tdLabel);

            const tdStatus = document.createElement("td");
            tdStatus.textContent = d.status || "";
            if (d.status !== "clicked" && d.status !== "visited" && d.status !== "already") {
              tdStatus.style.color = "red";
            }
            dTr.appendChild(tdStatus);

            const tdNote = document.createElement("td");
            tdNote.textContent = d.note || "";
            dTr.appendChild(tdNote);

            tbody.appendChild(dTr);
          });
        }
        table.appendChild(tbody);
        histDetailDiv.appendChild(table);
      });

      histTbody.appendChild(tr);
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
