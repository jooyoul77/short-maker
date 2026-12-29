export async function runAdapter(adapter, doc = document, sleep = (ms) => new Promise((r) => setTimeout(r, ms))) {
  await sleep(1500);

  const bodyText = (doc && doc.body && doc.body.innerText) ? doc.body.innerText.replace(/\s+/g, " ").trim() : "";

  const doneTexts = adapter.doneTexts || [];
  for (const dt of doneTexts) {
    if (dt && bodyText.includes(dt)) {
      return { status: "already", note: dt };
    }
  }

  const mode = adapter.mode || "click";

  if (mode === "visit") {
    let clickedPopup = false;
    const popupClicks = adapter.popupClicks || [];
    for (const pc of popupClicks) {
      if (pc && pc.container && pc.target) {
        try {
          const containerEl = doc.querySelector(pc.container);
          if (containerEl) {
            const targetEl = containerEl.querySelector(pc.target);
            if (targetEl && typeof targetEl.click === "function") {
              targetEl.click();
              clickedPopup = true;
              await sleep(500);
            }
          }
        } catch {
          // 무시
        }
      }
    }
    return { status: "visited", note: clickedPopup ? "popup" : "" };
  }

  // click 모드
  const clickTexts = adapter.clickTexts || [];
  if (clickTexts.length === 0) {
    return { status: "no_button", note: "no clickTexts" };
  }

  let allButtons = [];
  try {
    if (doc && typeof doc.querySelectorAll === "function") {
      allButtons = Array.from(doc.querySelectorAll("button, a, [role=button]"));
    }
  } catch {
    allButtons = [];
  }

  const visibleButtons = allButtons.filter((el) => {
    if (!el || el.disabled) return false;
    if (el.offsetParent === null) return false;
    return true;
  });

  let foundButton = null;

  // 1단계: 정확히 일치하는 버튼 우선
  for (const text of clickTexts) {
    foundButton = visibleButtons.find((el) => {
      const t = (el.innerText || "").trim();
      return t === text;
    });
    if (foundButton) break;
  }

  // 2단계: 포함되면서 길이가 30 미만인 버튼
  if (!foundButton) {
    for (const text of clickTexts) {
      foundButton = visibleButtons.find((el) => {
        const t = (el.innerText || "").trim();
        return t.includes(text) && t.length < 30;
      });
      if (foundButton) break;
    }
  }

  if (!foundButton) {
    return { status: "no_button", note: "" };
  }

  try {
    foundButton.click();
  } catch {
    return { status: "no_button", note: "click failed" };
  }

  await sleep(2500);

  const updatedBodyText = (doc && doc.body && doc.body.innerText) ? doc.body.innerText.replace(/\s+/g, " ").trim() : "";
  for (const dt of doneTexts) {
    if (dt && updatedBodyText.includes(dt)) {
      return { status: "already", note: dt };
    }
  }

  return { status: "clicked", note: "" };
}
