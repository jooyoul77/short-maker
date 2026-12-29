import { normalizeUrl } from "./registry.js";

export function findTodayPostUrl(listHtml, today) {
  if (!listHtml || !today) return "";
  
  // href="/hit/hotdeal/view/<slug>-<id>..." 패턴 추출
  const hrefRegex = /href="(\/hit\/hotdeal\/view\/[^"]+)"/g;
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
      // 마지막 세그먼트는 보통 <slug>-<id> 형태임. slug 부분은 decodeURIComponent 필요.
      // 예: 2026-12-29-%EC%9D%BC%EC%9D%BC%EC%A0%81%EB%A6%BD...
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

  // 1. script, style 태그 제거
  let cleanHtml = html.replace(/<script\b[^<]*(?:(?!<\/script>)<[^<]*)*<\/script>/gi, "");
  cleanHtml = cleanHtml.replace(/<style\b[^<]*(?:(?!<\/style>)<[^<]*)*<\/style>/gi, "");

  // 2. 태그를 줄바꿈(\n)으로 치환
  // 하이퍼링크의 경우 href 추출을 위해 a 태그 속성 등을 고려해야 할 수 있으나,
  // 힌트 지침: "태그를 줄바꿈으로 치환, HTML 엔티티(&amp; &lt; &gt; &quot; &#39;) 해제, 줄 trim·빈 줄 제거."
  // href가 들어있는 <a> 태그를 단순히 태그 단위로 쪼개면 href URL이 텍스트 줄로 나타남.
  // 또는 HTML 파싱 없이 힌트 알고리즘대로 태그를 \n으로 바꾸면 href="URL" 형태가 텍스트로 남거나
  // 웹크롤링 시 흔히 쓰듯 a 태그 처리. 계약 테스트의 픽스처 HTML 구조를 보면
  // <a target="_blank" href="URL" ...>URL</a> 또는 텍스트 형태로 존재함.
  // 태그 전체를 \n으로 바꾸면 `<a ... href="URL">` 이 깨지므로,
  // href 속성 값을 추출할 수 있도록 하거나, 힌트 지침("태그를 줄바꿈으로 치환")을 정확히 따른다.
  // 힌트 텍스트: "태그를 줄바꿈으로 치환, HTML 엔티티(&amp; &lt; &gt; &quot; &#39;) 해제, 줄 trim·빈 줄 제거."
  
  // 만약 <a href="URL">텍스트</a> 인 경우 태그를 전부 \n으로 바꾸면
  // URL이 포함된 줄이나 텍스트 줄이 분리되어 나온다. 
  // 픽스처를 보면 <a ... href="URL" ...>URL</a> 형식으로 태그 사이에 URL 텍스트가 그대로 들어있거나
  // 속성 안에만 있을 수 있으므로 href 속성도 텍스트로 보존되도록 처리하거나 
  // 일반적인 태그 제거/줄바꿈 치환을 수행한다.
  // 안전하게 href 속성을 URL 줄로 추출하기 위해 regex로 변환하거나 힌트 그대로 수행:
  // "태그를 줄바꿈으로 치환" -> 모든 <...
  
  // HTML 엔티티 먼저 해제
  const decodeEntities = (str) => {
    return str
      .replace(/&amp;/g, "&")
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/&quot;/g, '"')
      .replace(/&#39;/g, "'");
  };

  cleanHtml = decodeEntities(cleanHtml);

  // href 속성도 줄로 추출될 수 있도록 href="...=" 를 치환하거나 태그를 줄바꿈으로 바꿀 때 유의.
  // 픽스처 HTML에서는 <a target="_blank" href="URL" ...>URL</a> 형태이므로 태그를 \n으로 바꾸면 URL이 독립된 줄로 나온다.
  // 태그를 모두 \n으로 치환
  const textWithoutTags = cleanHtml.replace(/<[^>]*>/g, "\n");
  
  const lines = textWithoutTags
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l.length > 0);

  let currentGroup = "daily"; // 기본 그룹 또는 시작 전
  let currentLabel = "";
  const itemsMap = new Map(); // 중복 제거용 (url -> item)

  let recording = false;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];

    // 끝 표식 검사: '직링 적립 실패 시' 포함된 줄
    if (line.includes("직링 적립 실패 시")) {
      break;
    }

    // 시작 표식 검사: '클릭적립'으로 시작하는 첫 줄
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

    // 구역(group) 변경 감지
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

    // URL 판별 (http(s) 이고 호스트가 naver.com로 끝나거나 adison.co로 끝나는 것)
    if (line.startsWith("http://") || line.startsWith("https://")) {
      let normUrl = "";
      try {
        normUrl = normalizeUrl(line);
      } catch {
        normUrl = "";
      }

      if (normUrl) {
        // 쇼핑 상품/브랜드 광고 주소 제외
        // brand.naver.com, shopping.naver.com, search.shopping.naver.com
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

        // 호스트가 naver.com 또는 adison.co로 끝나는지 확인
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
          // 라벨 결정
          // click·live 구역에서 앞에 개별 라벨이 없으면 구역 제목을 label 로.
          // 직전 줄이 링크가 아니면 그 줄을 label로 사용.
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
      // URL을 처리한 후에는 currentLabel을 초기화하지 않거나 다음 라벨을 위해 대기
      // 단, 힌트: "label: 링크 바로 앞의 링크가 아닌 줄... click·live 구역에서 앞에 개별 라벨이 없으면 구역 제목을 label 로."
    } else {
      // 링크가 아닌 줄은 다음 링크의 라벨 후보로 저장
      // 단, 구역 제목 자체가 아닌 경우에만
      if (!line.startsWith("클릭적립") && !line.startsWith("라이브 예고") && !line.startsWith("일일적립")) {
        currentLabel = line;
      }
    }
  }

  return { items: Array.from(itemsMap.values()) };
}
