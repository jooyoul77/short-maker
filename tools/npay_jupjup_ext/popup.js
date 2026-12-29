const st = document.getElementById("st");
async function show() {
  const { last } = await chrome.storage.local.get("last");
  st.textContent = last ? `마지막 실행: ${last.at}\n적립 ${last.clicked} · 이미 ${last.already} · 실패 ${last.fail} (총 ${last.total})` : "아직 실행 기록 없음";
}
async function go(force) {
  st.textContent = "실행 중… (탭이 잠깐씩 열렸다 닫힙니다)";
  const r = await chrome.runtime.sendMessage({ type: "run", force });
  if (r?.status === "busy") st.textContent = "이미 실행 중입니다";
  else show();
}
document.getElementById("run").onclick = () => go(false);
document.getElementById("force").onclick = () => go(true);
show();
