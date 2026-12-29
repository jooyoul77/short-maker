// URL 정규화 및 상태 관리 순수 함수들
export function normalizeUrl(u) {
  if (typeof u !== "string" || !u) return "";
  let raw = u.trim();
  
  // 개드립 리다이렉트 처리: links.php?url=... 형태인 경우 원본 추출
  if (raw.includes("links.php") && raw.includes("url=")) {
    try {
      const parsedUrl = new URL(raw, "https://www.dogdrip.net");
      const target = parsedUrl.searchParams.get("url");
      if (target) raw = decodeURIComponent(target);
    } catch {
      // 파싱 실패 시 원본 유지 시도
    }
  }

  let parsed;
  try {
    parsed = new URL(raw);
  } catch {
    return "";
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return "";

  // 호스트 소문자 변환
  const host = parsed.hostname.toLowerCase();
  let pathname = parsed.pathname;

  // 쿼리가 없고 끝에 슬래시가 있으면 제거 (단, 루트 "/"는 유지)
  if (!parsed.search && pathname.endsWith("/") && pathname.length > 1) {
    pathname = pathname.slice(0, -1);
  }

  // 쿼리가 있으면 경로 끝의 슬래시 제거 (a.com/x/?e=1 -> a.com/x?e=1)
  if (parsed.search && pathname.endsWith("/") && pathname.length > 1) {
    pathname = pathname.slice(0, -1);
  }

  // 새 URL 조합 (#fragment 제외)
  const result = `${parsed.protocol}//${host}${parsed.port ? ":" + parsed.port : ""}${pathname}${parsed.search}`;
  return result;
}

export function emptyState() {
  return { links: [], done: {} };
}

export function addLink(state, input, source = "manual", today) {
  let urlStr = "";
  let label = undefined;
  let group = undefined;

  if (typeof input === "string") {
    urlStr = input;
  } else if (input && typeof input === "object") {
    urlStr = input.url;
    label = input.label;
    group = input.group;
  }

  const norm = normalizeUrl(urlStr);
  if (!norm) {
    return { state, added: false, reason: "invalid" };
  }
  const exists = state.links.some((l) => l.url === norm);
  if (exists) {
    return { state, added: false, reason: "duplicate" };
  }

  const newLink = {
    url: norm,
    source,
    enabled: true,
    addedAt: today,
  };
  if (label !== undefined) newLink.label = label;
  if (group !== undefined) newLink.group = group;

  const newState = {
    ...state,
    links: [...state.links, newLink],
  };
  return { state: newState, added: true, reason: "" };
}

export function removeLink(state, url) {
  const norm = normalizeUrl(url);
  const newLinks = state.links.filter((l) => l.url !== norm);
  if (newLinks.length === state.links.length) {
    return state;
  }
  return {
    ...state,
    links: newLinks,
  };
}

export function setEnabled(state, url, enabled) {
  const norm = normalizeUrl(url);
  const newLinks = state.links.map((l) => {
    if (l.url === norm) {
      return { ...l, enabled };
    }
    return l;
  });
  return {
    ...state,
    links: newLinks,
  };
}

export function pendingForToday(state, today) {
  const doneToday = state.done[today] || {};
  return state.links
    .filter((l) => l.enabled && !doneToday[l.url])
    .map((l) => l.url);
}

export function markDone(state, url, today, status) {
  if (status !== "clicked" && status !== "already" && status !== "visited") {
    return state;
  }
  const norm = normalizeUrl(url);
  
  // today 가 아닌 날짜 키는 삭제 (오래된 기록 정리)
  const cleanedDone = {};
  if (state.done && state.done[today]) {
    cleanedDone[today] = { ...state.done[today] };
  }
  cleanedDone[today] = {
    ...(cleanedDone[today] || {}),
    [norm]: status,
  };

  return {
    ...state,
    done: cleanedDone,
  };
}

export function mergeAuto(state, items, today) {
  let currentState = state;
  let addedCount = 0;

  const inputItems = Array.isArray(items) ? items : [items];

  for (const item of inputItems) {
    const res = addLink(currentState, item, "auto", today);
    if (res.added) {
      currentState = res.state;
      addedCount++;
    }
  }

  return { state: currentState, added: addedCount };
}

export function replaceAuto(state, items, today) {
  const manualLinks = state.links.filter((l) => l.source !== "auto");
  
  let currentState = {
    ...state,
    links: manualLinks,
  };

  let addedCount = 0;
  let removedCount = state.links.length - manualLinks.length;

  const inputItems = Array.isArray(items) ? items : [items];

  for (const item of inputItems) {
    let processedItem = item;
    const res = addLink(currentState, processedItem, "auto", today);
    if (res.added) {
      let newLinks = [...res.state.links];
      if (typeof processedItem === "object" && processedItem !== null && processedItem.group === "live") {
        const lastLink = newLinks[newLinks.length - 1];
        if (lastLink) {
          lastLink.enabled = false;
        }
      }
      currentState = {
        ...res.state,
        links: newLinks,
      };
      addedCount++;
    }
  }

  return {
    state: currentState,
    added: addedCount,
    removed: removedCount,
  };
}
