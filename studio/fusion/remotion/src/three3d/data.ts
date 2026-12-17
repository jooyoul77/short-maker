// #394 3D 경제 차트 실험의 단일 진실 — 팔레트·시리즈·길이. 모든 값은 상수(랜덤 금지).
export const FPS = 30;
export const DURATION = 240;
export const WIDTH = 1920;
export const HEIGHT = 1080;

export const PALETTE: Record<string, string> = {
  bg: "#0B1220",
  floor: "#141C2B",
  grid: "#223049",
  accent: "#F5C451",
  alert: "#FF4D4F",
  ink: "#F2F4F8",
  dim: "#8A96A8",
};

export type Day = {date: string; value: number};

export const SERIES: Day[] = [
  {date: "12/08", value: 1350},
  {date: "12/09", value: 1347},
  {date: "12/10", value: 1352},
  {date: "12/11", value: 1349},
  {date: "12/12", value: 1353},
  {date: "12/15", value: 1351},
  {date: "12/16", value: 1354},
  {date: "12/17", value: 1356},
];

export const TAG = "숫자로 읽는 세상";
export const TITLE = "원/달러, 8거래일";
export const NOTE = "샘플 데이터 · 실측 아님 · 3D 실험 #394";
export const LAST_VALUE = 1356;
export const DELTA = 6;

// 1,356 처럼 세 자리마다 쉼표. 4~6자리만 다루면 충분하다.
export function fmt(n: number): string {
  const s = String(Math.round(n));
  if (s.length < 4) return s;
  return s.slice(0, -3) + "," + s.slice(-3);
}

