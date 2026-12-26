// StoryGen 뉴스판(`StoryGenNews`) 입력 계약 — `storygen_news_props_v1`.
// 계약 원본: storygen-studio/docs/specs/news_props_v1.schema.json
// 좌표(`layout`)는 StoryGen이 이미 확정해 넘긴다. 이 파일은 그 값을 "그대로" 쓰기 위한 타입·계산 도구만 둔다.
import type {CSSProperties} from "react";
import {Easing, interpolate} from "remotion";

export type Rect = [number, number, number, number];

export type NewsTone = "up" | "down" | "flat";

export type NewsStat = {
  label: string;
  value: string;
  delta?: string;
  gaugeTitle?: string;
  suffix?: string;
  ticks?: number[];
  hiSub?: string;
  prevSub?: string;
  allLabels?: boolean;
  startLabel?: string;
  tone?: NewsTone;
};

export type NewsSeriesPoint = {label: string; value: number; sub?: string};

export type NewsChart = {
  kind: "line" | "bar" | "donut" | "stack" | "gauge" | "area" | "weekly" | "curve" | "diverge";
  /** v4 실측 시각화: 핀(area)·강조 막대(weekly)·게이지 범위(gauge) */
  pins?: {i: number; label: string; tone?: "low" | "high" | "now"}[];
  hi?: number;
  prevHi?: number;
  scale?: [number, number];
  delta?: string;
  startLabel?: string;
  title: string;
  unit?: string;
  source?: string;
  series: NewsSeriesPoint[];
};

export type NewsShot = {
  index: number;
  id: string;
  start: number;
  end: number;
  duration: number;
  frames: [number, number];
  headline: string | null;
  chiron: string | null;
  stats: NewsStat[];
  chart: NewsChart | null;
  photo: "real" | "graphic";
  /** background.kind "still" = 정지 그림(kenburns), "video" = 투명/일반 영상 배경(예: 3D 디오라마 WebM). */
  background: {
    kind: "still" | "video" | "board";
    asset?: string | null;
    kenburns?: [number, number];
    /** kind==="video": 반복 재생 여부(기본 false: 컷 길이만큼만 재생). */
    loop?: boolean;
    /** kind==="video": 음소거(기본 true — 나레이션은 props.audio 가 맡는다). */
    muted?: boolean;
  };
  /** data 레이아웃 마지막(출처·면책) 컷의 큰 출처 문구. 없으면 기본값. */
  outroSource?: string;
  /** 작은 PIP 인용창(출처 라벨 필수). */
  /** data 레이아웃 저채도 실사 배경(어두운 오버레이 위) */
  bgPhoto?: string;
  /** 엔딩 체감 체크포인트 한 줄 */
  checkpoint?: string;
  pip?: {asset: string; source: string; top?: number; w?: number};
  line?: string;
  subtitle?: {text: string} | null;
  /** 차트 없는 컷에 띄우는 짧은 키워드 칩(선택). 없으면 chiron을 ' · ' 기준으로 쪼개 쓴다. */
  keywords?: string[];
  /** CNN 스킨 컷 레이아웃: "hero"=실사 풀블리드(기본), "data"=사진 없이 차트·큰 숫자 화면 꽉 채움. */
  layout?: "hero" | "data";
  /** hero 컷에서 차트 패널 대신 stats[0] 큰 카운팅 숫자를 띄운다(CNN 스킨). */
  bigNumber?: boolean;
  /** CNN 스킨 고밀도: 보조 비교 수치 카드 2~3개. */
  cards?: {label: string; value: string; note?: string; tone?: NewsTone}[];
  /** CNN 스킨 고밀도: 원인→결과 파급 흐름. active=현재 컷이 짚는 단계(-1=전체 점등). */
  flow?: {title?: string; steps: {label: string; value?: string}[]; active: number; tone?: "up" | "down"};
  dual?: boolean;
  /** data 컷 방향 화살표(CNN 스킨). */
  arrow?: "up" | "down";
  /** 컷 종류 라벨 재정의(선택, 예: "3D 디오라마 · 미니어처 컷"). 없으면 photo 기준 기본 라벨. */
  tag?: string | null;
  /** 컷별 출처 줄 재정의(선택). "" 면 그 컷에서 출처 줄을 숨긴다(3D 디오라마 위 글자 겹침 방지). */
  source?: string | null;
};

export type NewsPalette = {
  bg: string;
  panel: string;
  panel_rgb?: string;
  ink: string;
  paper?: string;
  sub: string;
  accent: string;
  alert: string;
  up?: string;
  down?: string;
  flat?: string;
};

export type NewsTypeScale = {
  headline: number;
  kicker: number;
  stat_label: number;
  stat_value: number;
  chart_title?: number;
  chiron: number;
  ticker: number;
  source: number;
  line?: number;
};

export type NewsLayout = {
  safe: Rect;
  kicker: Rect;
  headline: Rect;
  chart: Rect;
  stats: Rect;
  statGap: number;
  source: Rect;
  chiron: Rect;
  ticker: Rect;
};

export type NewsFormat = {
  width: number;
  height: number;
  fps: number;
  frames: number;
  duration_s: number;
  aspect: "9:16" | "16:9";
  transition_frames: number;
};

export type NewsProps = {
  schema: "storygen_news_props_v1";
  static_numbers?: boolean;
  generatedAt: string;
  template: "news";
  slug?: string;
  title?: string;
  brand?: string;
  kicker?: string;
  headline?: string;
  ticker?: string[];
  source?: string;
  renderer?: Record<string, unknown>;
  format: NewsFormat;
  palette: NewsPalette;
  type_scale: NewsTypeScale;
  layout: NewsLayout;
  /** 하단 티커 좌측 라벨(기본 "속보"). */
  tickerLabel?: string;
  /** 옵트인: 티커 하단을 이 y(px) 이하로 올린다(예: 1500). 미지정이면 기존 위치. */
  safeBottom?: number;
  shots: NewsShot[];
  assets: Record<string, string>;
  audio?: {file: string | null; muted: boolean; url?: string; duration_s?: number};
  warnings?: string[];
  outDir?: string | null;
};

export const FALLBACK_PALETTE: NewsPalette = {
  bg: "#070b16",
  panel: "#0f1723",
  panel_rgb: "15,23,35",
  ink: "#f2f6fb",
  paper: "#f3ead6",
  sub: "#9fb0c3",
  accent: "#f6cf55",
  alert: "#e0261c",
  up: "#3dd68c",
  down: "#ff6b6b",
  flat: "#9fb0c3",
};

export const TONE_UP = "#3dd68c";
export const TONE_DOWN = "#ff6b6b";
export const TONE_INK_ON_CHIP = "#0f2418";

/** 좌표 사각형 -> absolute 스타일. 계약: 렌더러는 좌표를 계산하지 않고 그대로 쓴다. */
export const rectStyle = (r: Rect): CSSProperties => ({
  position: "absolute",
  left: r[0],
  top: r[1],
  width: r[2],
  height: r[3],
});

export const clamp01 = (n: number) => Math.max(0, Math.min(1, n));

const CL = {extrapolateLeft: "clamp", extrapolateRight: "clamp"} as const;

/** 0..1 진행률(구간 밖은 고정). 뉴스판 모션은 전부 이 함수만 쓴다(떨림 금지). */
export const ramp = (frame: number, from: number, to: number, ease = true) =>
  interpolate(frame, [from, to], [0, 1], {
    ...CL,
    easing: ease ? Easing.out(Easing.cubic) : Easing.linear,
  });

/** `#rrggbb` -> `rgba(r,g,b,a)`. 이미 rgba/rgb 문자열이면 그대로 감싼다. */
export const rgba = (color: string, alpha: number) => {
  const c = (color || "").trim();
  const hex = /^#([0-9a-f]{6})$/i.exec(c);
  if (hex) {
    const n = parseInt(hex[1], 16);
    const r = (n >> 16) & 255;
    const g = (n >> 8) & 255;
    const b = n & 255;
    return `rgba(${r},${g},${b},${alpha})`;
  }
  const short = /^#([0-9a-f]{3})$/i.exec(c);
  if (short) {
    const [r, g, b] = short[1].split("").map((h) => parseInt(h + h, 16));
    return `rgba(${r},${g},${b},${alpha})`;
  }
  const fn = /^rgba?\(([^)]+)\)$/i.exec(c);
  if (fn) {
    const parts = fn[1].split(",").map((s) => s.trim());
    return `rgba(${parts[0]},${parts[1]},${parts[2]},${alpha})`;
  }
  return c;
};

/** 색을 흰색 쪽으로 섞는다(어두운 팔레트 위 글자 대비 확보용). */
export const lighten = (color: string, amount = 0.3) => {
  const c = (color || "").trim();
  const hex = /^#([0-9a-f]{6})$/i.exec(c);
  if (!hex) return c;
  const n = parseInt(hex[1], 16);
  const mix = (v: number) => Math.round(v + (255 - v) * Math.max(0, Math.min(1, amount)));
  return `rgb(${mix((n >> 16) & 255)},${mix((n >> 8) & 255)},${mix(n & 255)})`;
};

/** 한글·영문·숫자 혼용 폭 추정치(폰트 측정 없이 자동 축소·줄바꿈에만 쓴다). */
export const charWidth = (ch: string) => {
  const code = ch.codePointAt(0) ?? 0;
  if (code >= 0x3131 && code <= 0xd79d) return 1.0; // 한글·자모
  if (ch === " ") return 0.32;
  if (/[.,:'’·]/.test(ch)) return 0.3;
  if (ch === "%") return 0.66;
  if (ch === "-" || ch === "−" || ch === "+") return 0.5;
  if (/[0-9]/.test(ch)) return 0.58;
  if (/[A-Z]/.test(ch)) return 0.66;
  if (/[a-z]/.test(ch)) return 0.55;
  return 0.6;
};

export const textWidth = (text: string, size: number) =>
  Array.from(text).reduce((acc, ch) => acc + charWidth(ch), 0) * size;

/** maxWidth 안에 들어오도록 폰트 크기를 줄인다(최소 minSize). */
export const fitSize = (text: string, maxWidth: number, maxSize: number, minSize = 20) => {
  if (!text) return maxSize;
  const w = textWidth(text, maxSize);
  if (w <= maxWidth) return maxSize;
  return Math.max(minSize, Math.floor((maxSize * maxWidth) / w));
};

/** 띄어쓰기 기준 탐욕 줄바꿈. 한 단어가 넘치면 글자 단위로 자른다. */
export const wrapText = (text: string, maxWidth: number, size: number): string[] => {
  const words = String(text || "").trim().split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let line = "";
  const pushHard = (word: string) => {
    let buf = "";
    for (const ch of Array.from(word)) {
      if (textWidth(buf + ch, size) > maxWidth && buf) {
        lines.push(buf);
        buf = ch;
      } else {
        buf += ch;
      }
    }
    return buf;
  };
  for (const word of words) {
    const next = line ? `${line} ${word}` : word;
    if (textWidth(next, size) <= maxWidth) {
      line = next;
      continue;
    }
    if (line) lines.push(line);
    line = textWidth(word, size) > maxWidth ? pushHard(word) : word;
  }
  if (line) lines.push(line);
  return lines.length ? lines : [""];
};

/** 사각형에 맞는 헤드라인 크기·줄을 구한다(넘치면 축소, 그래도 넘치면 잘라 낸다). */
export const fitHeadline = (
  text: string,
  rect: Rect,
  maxSize: number,
  maxLines = 3,
  minSize = 40,
) => {
  const boxW = rect[2];
  const boxH = rect[3];
  for (let size = Math.floor(maxSize); size >= minSize; size -= 2) {
    const lines = wrapText(text, boxW, size);
    const lineH = size * 1.16;
    if (lines.length <= maxLines && lines.length * lineH <= boxH) return {size, lines, lineH};
  }
  const size = Math.max(minSize, Math.floor(boxH / (maxLines * 1.16)));
  const lines = wrapText(text, boxW, size).slice(0, maxLines);
  if (lines.length === maxLines) {
    const last = lines[maxLines - 1];
    lines[maxLines - 1] = textWidth(last + "…", size) <= boxW ? `${last}…` : `${last.slice(0, -1)}…`;
  }
  return {size, lines, lineH: size * 1.16};
};

/** 지표 값 표기: 소수는 최대 2자리, 1,000 이상은 천 단위 쉼표. */
export const fmtValue = (value: number, unit = "") => {
  const abs = Math.abs(value);
  const digits = abs >= 100 ? 0 : abs >= 10 ? 1 : 2;
  const body = value.toLocaleString("en-US", {maximumFractionDigits: digits});
  return `${body}${unit}`;
};

export const toneColor = (tone: NewsTone | undefined, p: NewsPalette) => {
  if (tone === "up") return p.up || TONE_UP;
  if (tone === "down") return p.down || TONE_DOWN;
  return p.flat || p.sub;
};

/** 두 문장이 사실상 같은 말인지(2글자 묶음 겹침 비율). 배너와 패널의 문장 중복을 막는 데만 쓴다. */
export const similarText = (a: string, b: string, threshold = 0.5) => {
  const norm = (s: string) => (s || "").replace(/[\s.,·!?"'…:;()\[\]%~+\-−]/g, "");
  const grams = (s: string) => {
    const chars = Array.from(norm(s));
    const set = new Set<string>();
    for (let i = 0; i < chars.length - 1; i++) set.add(chars[i] + chars[i + 1]);
    return set;
  };
  const A = grams(a);
  const B = grams(b);
  if (!A.size || !B.size) return false;
  let hit = 0;
  A.forEach((g) => {
    if (B.has(g)) hit += 1;
  });
  return hit / A.size >= threshold;
};

/**
 * 차트 없는 컷에 띄우는 짧은 키워드 칩(2~3단어).
 * - `shot.keywords`가 있으면 그대로 쓴다(StoryGen이 컷별로 넘겨줄 수 있는 선택 필드).
 * - 없으면 `chiron`을 띄어쓰기 있는 구분자(' · ', ' | ', ' / ')로 쪼개 쓴다.
 *   예: "왜 올랐나 · AI·반도체" → ["왜 올랐나", "AI·반도체"]. chiron이 없으면 헤드라인 1개.
 * 화면에 긴 나레이션 문장을 다시 쓰지 않기 위한 용도다.
 */
export const keywordChips = (shot: NewsShot | null, max = 3): string[] => {
  if (!shot) return [];
  const explicit = Array.isArray(shot.keywords)
    ? shot.keywords.map((k) => String(k || "").trim()).filter(Boolean)
    : [];
  if (explicit.length) return explicit.slice(0, max);
  const chiron = String(shot.chiron || "").trim();
  if (!chiron) {
    const head = String(shot.headline || "").trim();
    return head ? [head] : [];
  }
  const parts = chiron
    .split(/\s+[·•|/]\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
  return (parts.length ? parts : [chiron]).slice(0, max);
};

/** 배너(헤드라인)와 같은 말을 반복하는 문장은 덜어 낸다. 숫자가 든 문장은 정보가 있으므로 남긴다. */
export const pruneLine = (line: string, headline: string) => {
  const text = (line || "").trim();
  if (!text || !headline) return text;
  const sentences = text.match(/[^.!?]+[.!?]*/g) || [text];
  const kept = sentences.filter((s) => {
    const t = s.trim();
    if (!t) return false;
    if (/\d/.test(t)) return true;
    return !similarText(headline, t, 0.72);
  });
  return kept.join(" ").replace(/\s+/g, " ").trim();
};

/** 활성 컷: frames[start) <= frame < frames[end]. 마지막 컷은 끝 프레임까지 물고 있는다. */
export const shotAt = (shots: NewsShot[], frame: number) => {
  if (!shots.length) return {shot: null as NewsShot | null, local: 0, index: -1};
  for (let i = 0; i < shots.length; i++) {
    const s = shots[i];
    const [f0, f1] = s.frames;
    const last = i === shots.length - 1;
    if (frame >= f0 && (frame < f1 || (last && frame >= f1))) {
      return {shot: s, local: frame - f0, index: i};
    }
  }
  const first = shots[0];
  return {shot: first, local: Math.max(0, frame - first.frames[0]), index: 0};
};

export const transitionFrames = (props: NewsProps) => Math.max(1, props.format?.transition_frames ?? 8);

export const safeMargins = (props: NewsProps) => {
  const layout = props.layout;
  const left = layout.kicker[0];
  const right = Math.max(0, props.format.width - (layout.headline[0] + layout.headline[2]));
  return {left, right: right || left};
};
