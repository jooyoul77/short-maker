import { normalizeUrl } from "./registry.js";

export const DEFAULT_ADAPTERS = [
  {
    id: "npay-campaign",
    name: "네이버페이 캠페인",
    mode: "visit",
    match: ["campaign2.naver.com"],
    clickTexts: [],
    doneTexts: ["이미 적립", "이미 참여"],
    waitSec: 6,
    popupClicks: [{ container: ".layer_popup.type_no_points", target: ".popup_link" }]
  },
  {
    id: "adison-ads",
    name: "애디슨 광고",
    mode: "visit",
    match: ["ofw.adison.co"],
    clickTexts: [],
    doneTexts: ["이미 적립", "이미 참여"],
    waitSec: 6
  },
  {
    id: "npay-point-page",
    name: "네이버페이 포인트",
    mode: "collect",
    match: ["point.pay.naver.com"],
    clickTexts: [],
    doneTexts: ["이미 적립", "이미 참여", "모두 받았"],
    waitSec: 5,
    collect: {
      textPattern: "(\\d+)\\s*원\\s*(받기|적립)",
      minPoint: 1
    }
  }
];

export function validateAdapter(a) {
  const errors = [];
  if (!a || typeof a !== "object") {
    return ["invalid adapter object"];
  }

  // id 검사: 영문 소문자, 숫자, 하이픈만 허용
  if (typeof a.id !== "string" || !/^[a-z0-9-]+$/.test(a.id)) {
    errors.push("invalid id");
  }

  // name 검사: 비어있지 않은 문자열
  if (typeof a.name !== "string" || a.name.trim() === "") {
    errors.push("invalid name");
  }

  // mode 검사: click, visit 또는 collect (생략 시 기본 click)
  const mode = a.mode !== undefined ? a.mode : "click";
  if (mode !== "click" && mode !== "visit" && mode !== "collect") {
    errors.push("invalid mode");
  }

  // match 검사: 1개 이상 문자열 배열
  if (!Array.isArray(a.match) || a.match.length === 0 || !a.match.every((m) => typeof m === "string")) {
    errors.push("invalid match");
  }

  // clickTexts 검사: click 모드는 1개 이상 필수, visit/collect 모드는 비어도 됨
  if (mode === "click") {
    if (!Array.isArray(a.clickTexts) || a.clickTexts.length === 0 || !a.clickTexts.every((c) => typeof c === "string")) {
      errors.push("invalid clickTexts");
    }
  } else {
    if (!Array.isArray(a.clickTexts) || !a.clickTexts.every((c) => typeof c === "string")) {
      errors.push("invalid clickTexts");
    }
  }

  // collect 검사: mode가 collect인 경우 필수 객체 검증
  if (mode === "collect") {
    if (!a.collect || typeof a.collect !== "object") {
      errors.push("invalid collect");
    } else {
      if (typeof a.collect.textPattern !== "string" || a.collect.textPattern.trim() === "") {
        errors.push("invalid collect textPattern");
      } else {
        try {
          new RegExp(a.collect.textPattern);
        } catch {
          errors.push("invalid collect textPattern regex");
        }
      }
      if (typeof a.collect.minPoint !== "number" || !Number.isInteger(a.collect.minPoint) || a.collect.minPoint < 0) {
        errors.push("invalid collect minPoint");
      }
    }
  } else {
    if (a.collect !== undefined) {
      if (typeof a.collect !== "object" || typeof a.collect.textPattern !== "string" || a.collect.textPattern.trim() === "") {
        errors.push("invalid collect");
      } else {
        try {
          new RegExp(a.collect.textPattern);
        } catch {
          errors.push("invalid collect textPattern regex");
        }
      }
    }
  }

  // doneTexts 검사: 배열 (빈 배열 허용)
  if (!Array.isArray(a.doneTexts) || !a.doneTexts.every((d) => typeof d === "string")) {
    errors.push("invalid doneTexts");
  }

  // waitSec 검사: 1~60 정수
  if (typeof a.waitSec !== "number" || !Number.isInteger(a.waitSec) || a.waitSec < 1 || a.waitSec > 60) {
    errors.push("invalid waitSec");
  }

  // popupClicks 검사: 선택적 배열, 각 항목은 container, target 비어 있지 않은 문자열
  if (a.popupClicks !== undefined) {
    if (!Array.isArray(a.popupClicks)) {
      errors.push("invalid popupClicks");
    } else {
      for (const pc of a.popupClicks) {
        if (!pc || typeof pc !== "object" || typeof pc.container !== "string" || pc.container.trim() === "" || typeof pc.target !== "string" || pc.target.trim() === "") {
          errors.push("invalid popupClicks item");
          break;
        }
      }
    }
  }

  return errors;
}

export function matchAdapter(url, adapters) {
  const norm = normalizeUrl(url);
  if (!norm) return null;

  for (const adapter of adapters) {
    // 유효하지 않은 어댑터는 건너뜀
    if (validateAdapter(adapter).length > 0) continue;

    // match 항목 중 하나라도 URL에 포함되는지 확인
    const matched = adapter.match.some((keyword) => norm.includes(keyword));
    if (matched) {
      return adapter;
    }
  }

  return null;
}
