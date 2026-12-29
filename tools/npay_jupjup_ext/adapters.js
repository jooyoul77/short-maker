import { normalizeUrl } from "./registry.js";

export const DEFAULT_ADAPTERS = [
  {
    id: "npay-campaign",
    name: "네이버페이 캠페인",
    match: ["campaign2.naver.com", "ofw.adison.co"],
    clickTexts: ["포인트 받기", "적립받기"],
    doneTexts: ["이미 적립", "이미 참여"],
    waitSec: 6
  },
  {
    id: "npay-point-page",
    name: "네이버페이 포인트",
    match: ["point.pay.naver.com"],
    clickTexts: ["포인트 받기", "적립받기"],
    doneTexts: ["이미 적립", "이미 참여"],
    waitSec: 5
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

  // match 검사: 1개 이상 문자열 배열
  if (!Array.isArray(a.match) || a.match.length === 0 || !a.match.every((m) => typeof m === "string")) {
    errors.push("invalid match");
  }

  // clickTexts 검사: 1개 이상 문자열 배열
  if (!Array.isArray(a.clickTexts) || a.clickTexts.length === 0 || !a.clickTexts.every((c) => typeof c === "string")) {
    errors.push("invalid clickTexts");
  }

  // doneTexts 검사: 배열 (빈 배열 허용)
  if (!Array.isArray(a.doneTexts) || !a.doneTexts.every((d) => typeof d === "string")) {
    errors.push("invalid doneTexts");
  }

  // waitSec 검사: 1~60 정수
  if (typeof a.waitSec !== "number" || !Number.isInteger(a.waitSec) || a.waitSec < 1 || a.waitSec > 60) {
    errors.push("invalid waitSec");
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
