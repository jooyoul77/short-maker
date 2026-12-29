// 적립 페이지에서 실행: 이미 적립됐으면 그대로 보고, 아니면 적립 버튼 1개를 눌러 결과를 background 로 돌려준다.
(async () => {
  const { clickTexts, alreadyTexts } = await chrome.runtime.sendMessage({ type: "cfg" });
  const text = () => (document.body?.innerText || "").replace(/\s+/g, " ");
  const done = () => alreadyTexts.find((t) => text().includes(t));
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  await sleep(1500);                                   // 화면이 그려질 시간
  let hit = done();
  if (hit) return chrome.runtime.sendMessage({ type: "result", status: "already", note: hit });

  const cands = [...document.querySelectorAll("button, a, [role=button], div[class*=btn], div[class*=button]")]
    .filter((e) => e.offsetParent !== null && !e.disabled);
  for (const want of clickTexts) {                     // 앞쪽 문구일수록 우선
    const el = cands.find((e) => (e.innerText || "").trim() === want) ||
               cands.find((e) => (e.innerText || "").trim().includes(want) && (e.innerText || "").length < 30);
    if (el) {
      el.click();
      await sleep(2500);
      hit = done();
      return chrome.runtime.sendMessage({ type: "result", status: hit ? "already" : "clicked", note: want });
    }
  }
  chrome.runtime.sendMessage({ type: "result", status: "no_button", note: location.href.slice(0, 80) });
})();
