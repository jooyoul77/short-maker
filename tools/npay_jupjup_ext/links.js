// 순수 함수 모음(브라우저·노드 양쪽에서 테스트 가능). 네트워크·탭 조작은 background.js 에서만 한다.

/** 개드립 검색 결과 HTML → 제목 키워드가 든 글 주소(최신순, 중복 제거). */
export function postUrlsFromSearch(html, keywords, limit) {
  const out = [];
  const re = /<a[^>]+href="([^"]+)"[^>]*>([^<]{2,120})<\/a>/g;
  let m;
  while ((m = re.exec(html)) && out.length < limit) {
    const [, href, title] = m;
    if (!keywords.some((k) => title.includes(k))) continue;
    if (!/dogdrip\.net\/\d+|document_srl=\d+|\/\d{6,}/.test(href)) continue;
    const url = new URL(href.replace(/&amp;/g, "&"), "https://www.dogdrip.net/").href;
    if (!out.includes(url)) out.push(url);
  }
  return out;
}

/** 글 HTML → 적립 링크(개드립 리다이렉트 links.php?url= 도 원본 주소로 풀어준다). */
export function rewardLinksFromPost(html, patterns) {
  const found = [];
  const re = /href="([^"]+)"/g;
  let m;
  while ((m = re.exec(html))) {
    let u = m[1].replace(/&amp;/g, "&");
    const redir = u.match(/links\.php\?url=([^&"]+)/);
    if (redir) u = decodeURIComponent(redir[1]);
    if (!/^https?:\/\//.test(u)) continue;
    if (patterns.some((p) => u.includes(p)) && !found.includes(u)) found.push(u);
  }
  return found;
}

/** 오늘 날짜(로컬) YYYY-MM-DD */
export function todayKey(d = new Date()) {
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
