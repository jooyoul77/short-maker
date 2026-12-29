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

export function addLink(state, url, source = "manual", today) {
  const norm = normalizeUrl(url);
  if (!norm) {
    return { state, added: false, reason: "invalid" };
  }
  const exists = state.links.some((l) => l.url === norm);
  if (exists) {
    return { state, added: false, reason: "duplicate" };
  }
  const newLink = { url: norm, source, enabled: true, addedAt: today };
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
  if (status !== "clicked" && status !== "already") {
    return state;
  }
  const norm = normalizeUrl(url);
  const newDone = {
    [today]: {
      ...(state.done[today] || {}),
      [norm]: status,
    },
  };
  return {
    ...state,
    done: newDone,
  };
}

export function mergeAuto(state, urls, today) {
  let currentState = state;
  let addedCount = 0;

  for (const u of urls) {
    const res = addLink(currentState, u, "auto", today);
    if (res.added) {
      currentState = res.state;
      addedCount++;
    }
  }

  return { state: currentState, added: addedCount };
}
