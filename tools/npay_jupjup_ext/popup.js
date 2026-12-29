import { runModeFromSearch } from "./runmode.js";

const mode = runModeFromSearch(location.search);
if (mode === "reload") {
  chrome.runtime.reload();
} else {
  const st = document.getElementById("st");
  async function show() {
    const { last } = await chrome.storage.local.get("last");
    if (!last) {
      st.textContent = "아직 실행 기록 없음";
      return;
    }
    const visited = last.visited !== undefined ? last.visited : 0;
    let msg = `마지막 실행: ${last.at}\n적립 ${last.clicked} · 방문 ${visited} · 이미 ${last.already} · 실패 ${last.fail}`;
    if (last.no_adapter > 0) msg += ` · 어댑터없음 ${last.no_adapter}`;
    if (last.needs_login) msg += `\n로그인 필요 감지됨 - 중단됨`;
    msg += ` (총 ${last.total})`;
    st.textContent = msg;
  }
  async function go(force) {
    st.textContent = "실행 중… (탭이 잠깐씩 열렸다 닫힙니다)";
    const r = await chrome.runtime.sendMessage({ type: "run", force });
    if (r?.status === "busy") st.textContent = "이미 실행 중입니다";
    else show();
  }
  document.getElementById("run").onclick = () => go(false);
  document.getElementById("force").onclick = () => go(true);
  document.getElementById("options").onclick = () => chrome.runtime.openOptionsPage();

  if (mode === "force") {
    go(true);
  } else if (mode === "run") {
    go(false);
  } else {
    show();
  }
}
