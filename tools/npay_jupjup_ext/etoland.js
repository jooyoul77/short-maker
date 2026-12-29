import { normalizeUrl } from "./registry.js";

export function findTodayPostUrl(listHtml, today) {
  if (!listHtml || !today) return "";
  
  // href 속성에서 /hit/ 혹은 /b/ 접두사를 모두 인식
  const hrefRegex = /href="(\/(?:hit|b)\/hotdeal\/view\/[^"]+)"/g;
  let match;
  
  const targetPrefix = `${today}-`;
  
  while ((match = hrefRegex.exec(listHtml)) !== null) {
    const fullHref = match[1];
    // 쿼리 제거
    const pathOnly = fullHref.split("?")[0];
    
    // 경로의 마지막 부분(슬러그+아이디) 추출
    const segments = pathOnly.split("/");
    const lastSegment = segments[segments.length - 1];
    
    if (lastSegment) {
      try {
        const decoded = decodeURIComponent(lastSegment);
        if (decoded.startsWith(targetPrefix) && decoded.includes("일일적립")) {
          return `https://etoland.co.kr${pathOnly}`;
        }
      } catch {
        // decode 실패 시 무시
      }
    }
  }
  
  return "";
}

export function parseEtolandPost(html) {
  if (!html || typeof html !== "string") {
    return { items: [] };
  }

  let cleanHtml = html.replace(/<script\b[^<]*(?:(?!<\/script>)<[^<]*)*<\/script>/gi, "");
  cleanHtml = cleanHtml.replace(/<style\b[^<]*(?:(?!<\/style>)<[^<]*)*<\/style>/gi, "");

  const decodeEntities = (str) => {
    return str
      .replace(/&amp;/g, "&")
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/&quot;/g, '"')
      .replace(/&#39;/g, "'");
  };

  cleanHtml = decodeEntities(cleanHtml);

  const textWithoutTags = cleanHtml.replace(/<[^>]*>/g, "\n");
  
  const lines = textWithoutTags
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l.length > 0);

  let currentGroup = "daily";
  let currentLabel = "";
  const itemsMap = new Map();

  let recording = false;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];

    if (line.includes("직링 적립 실패 시")) {
      break;
    }

    if (!recording) {
      if (line.startsWith("클릭적립")) {
        recording = true;
        currentGroup = "click";
        currentLabel = line;
        continue;
      } else {
        continue;
      }
    }

    if (line.startsWith("클릭적립")) {
      currentGroup = "click";
      currentLabel = line;
      continue;
    } else if (line.startsWith("라이브 예고")) {
      currentGroup = "live";
      currentLabel = line;
      continue;
    } else if (line.startsWith("일일적립")) {
      currentGroup = "daily";
      currentLabel = line;
      continue;
    }

    if (line.startsWith("http://") || line.startsWith("https://")) {
      let normUrl = "";
      try {
        normUrl = normalizeUrl(line);
      } catch {
        normUrl = "";
      }

      if (normUrl) {
        let exclude = false;
        try {
          const parsed = new URL(normUrl);
          const host = parsed.hostname.toLowerCase();
          if (
            host.includes("brand.naver.com") ||
            host.includes("shopping.naver.com") ||
            host.includes("search.shopping.naver.com")
          ) {
            exclude = true;
          }
        } catch {
          exclude = false;
        }

        let validHost = false;
        try {
          const parsed = new URL(normUrl);
          const host = parsed.hostname.toLowerCase();
          if (host.endsWith("naver.com") || host.endsWith("adison.co")) {
            validHost = true;
          }
        } catch {
          validHost = false;
        }

        if (!exclude && validHost) {
          let labelToUse = currentLabel;
          if (currentLabel) {
            labelToUse = currentLabel;
          } else {
            if ((currentGroup === "click" || currentGroup === "live") && !currentLabel) {
              labelToUse = currentGroup === "click" ? "클릭적립" : "라이브 예고";
            }
          }

          if (!itemsMap.has(normUrl)) {
            itemsMap.set(normUrl, {
              url: normUrl,
              label: labelToUse || "일일적립",
              group: currentGroup,
            });
          }
        }
      }
    } else {
      if (!line.startsWith("클릭적립") && !line.startsWith("라이브 예고") && !line.startsWith("일일적립")) {
        currentLabel = line;
      }
    }
  }

  return { items: Array.from(itemsMap.values()) };
}
