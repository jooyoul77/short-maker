import React from "react";
import {FONT} from "../util";
import {EchartsSvg} from "./echartsSsr";
import {
  NewsChart,
  NewsPalette,
  NewsTypeScale,
  Rect,
  fmtValue,
  fitSize,
  lighten,
  ramp,
  rectStyle,
  rgba,
  textWidth,
} from "../storygenNews";

const PAD_X = 34;
const HEAD_H = 132;
const FOOT_H = 58;

const clipText = (text: string, maxWidth: number, size: number) => {
  if (textWidth(text, size) <= maxWidth) return text;
  let out = "";
  for (const ch of Array.from(text)) {
    if (textWidth(out + ch + "…", size) > maxWidth) break;
    out += ch;
  }
  return out ? `${out}…` : "…";
};

/**
 * 뉴스판 차트 카드 — `shots[i].chart` 하나를 `layout.chart` 사각형 안에만 그린다.
 * 규칙: 축 눈금·축 숫자를 그리지 않는다. 값 라벨과 항목 이름, 출처만 표기한다.
 */
export const StoryGenNewsChart: React.FC<{
  rect: Rect;
  chart: NewsChart;
  palette: NewsPalette;
  typeScale: NewsTypeScale;
  local: number;
}> = ({rect, chart, palette: p, typeScale, local}) => {
  const [W, H] = [rect[2], rect[3]];
  const series = (chart.series || []).slice(0, 24);
  const n = series.length;
  const titleSize = typeScale.chart_title ?? 34;
  const srcSize = Math.max(18, Math.round((typeScale.source ?? 24) * 0.92));
  const titleMax = W - PAD_X * 2 - (chart.source ? Math.min(W * 0.46, textWidth(chart.source, srcSize)) : 0) - 24;
  const title = clipText(chart.title || "", Math.max(120, titleMax), titleSize);
  const unit = chart.unit || "";
  const x0 = PAD_X;
  const x1 = W - PAD_X;
  const y0 = HEAD_H;
  const y1 = H - FOOT_H;
  const gid = `sgc-${chart.kind}-${n}`;

  const vals = series.map((s) => Number(s.value) || 0);
  const hi = Math.max(0, ...vals);
  const lo = Math.min(0, ...vals);
  // 막대가 끝까지 닿지 않게 여유를 둔다: 값 라벨이 카드 밖으로 잘리지 않는다.
  const span = hi - lo || 1;
  const top = hi + (hi > 0 ? span * 0.18 : span * 0.42);
  const bot = lo - (lo < 0 ? span * 0.24 : 0);
  const yOf = (v: number) => y1 - ((v - bot) / (top - bot || 1)) * (y1 - y0);
  const zeroY = yOf(0);

  const bars = () => {
    const slot = (x1 - x0) / Math.max(1, n);
    const barW = Math.min(slot * 0.54, n <= 4 ? 170 : 112);
    const marks = series.map((s, i) => {
      const v = Number(s.value) || 0;
      const grow = ramp(local, 6 + i * 3, 28 + i * 3);
      const full = Math.abs(yOf(v) - zeroY);
      const h = Math.max(2, full * grow);
      const y = v >= 0 ? zeroY - h : zeroY;
      const cx = x0 + slot * (i + 0.5);
      const positive = v >= 0;
      const tone = positive ? p.up || "#3dd68c" : p.down || "#ff6b6b";
      const textTone = lighten(tone, 0.32);
      const valueTxt = fmtValue(v, unit);
      const vSize = Math.min(30, fitSize(valueTxt, slot * 0.94, 30, 18));
      const labelTxt = clipText(s.label || "", slot * 0.92, 24);
      return (
        <g key={`${s.label}-${i}`}>
          <rect
            x={cx - barW / 2}
            y={y}
            width={barW}
            height={h}
            rx={10}
            fill={`url(#${gid}-${positive ? "up" : "down"})`}
            opacity={1}
          />
          <text
            x={cx}
            y={Math.max(y0 + 16, Math.min(y1 - 6, v >= 0 ? y - 14 : y + h + 28))}
            textAnchor="middle"
            fontFamily={FONT}
            fontSize={vSize}
            fontWeight={700}
            fill={textTone}
            stroke={rgba(p.bg, 0.85)}
            strokeWidth={4}
            paintOrder="stroke fill"
            strokeLinejoin="round"
          >
            {valueTxt}
          </text>
          <text
            x={cx}
            y={H - 26}
            textAnchor="middle"
            fontFamily={FONT}
            fontSize={24}
            fontWeight={700}
            fill={rgba(p.sub || "#9fb0c3", 0.92)}
          >
            {labelTxt}
          </text>
        </g>
      );
    });
    return (
      <g>
        {lo < 0 ? <line x1={x0} y1={zeroY} x2={x1} y2={zeroY} stroke={rgba(p.ink || "#fff", 0.24)} strokeWidth={2} /> : null}
        {marks}
      </g>
    );
  };

  const line = () => {
    const padRatio = 0.16;
    const rawHi = Math.max(...vals);
    const rawLo = Math.min(...vals);
    const pad = (rawHi - rawLo) * padRatio || Math.abs(rawHi) * 0.08 || 1;
    const top = rawHi + pad;
    const bot = rawLo - pad;
    const ly = (v: number) => y1 - ((v - bot) / (top - bot || 1)) * (y1 - y0 - 30);
    const step = n > 1 ? (x1 - x0 - 12) / (n - 1) : 0;
    const pts = series.map((s, i) => [x0 + 6 + step * i, ly(Number(s.value) || 0)] as [number, number]);
    const d = pts.map((q, i) => `${i === 0 ? "M" : "L"}${q[0].toFixed(1)} ${q[1].toFixed(1)}`).join(" ");
    const area = `${d} L${pts[pts.length - 1][0].toFixed(1)} ${y1} L${pts[0][0].toFixed(1)} ${y1} Z`;
    const p1 = ramp(local, 8, 42, true);
    let total = 0;
    const segs: number[] = [];
    for (let i = 1; i < pts.length; i++) {
      const len = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
      segs.push(len);
      total += len;
    }
    let want = total * p1;
    let acc = 0;
    let head: [number, number] = pts[0];
    for (let i = 0; i < segs.length; i++) {
      if (acc + segs[i] <= want) {
        acc += segs[i];
        head = pts[i + 1];
        continue;
      }
      const t = segs[i] ? (want - acc) / segs[i] : 0;
      head = [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t];
      break;
    }
    const last = series[n - 1];
    const lastTxt = fmtValue(Number(last?.value) || 0, unit);
    const pillW = Math.min(textWidth(lastTxt, 28) + 30, 240);
    const pillX = Math.min(head[0] + 18, x1 - pillW);
    const pillY = Math.max(y0 - 6, head[1] - 62);
    const labels = n > 1 ? [series[0], series[n - 1]] : [series[0]];
    return (
      <g>
        <path d={area} fill={`url(#${gid}-area)`} opacity={0.9} />
        <path
          d={d}
          fill="none"
          stroke={`url(#${gid}-line)`}
          strokeWidth={9}
          strokeLinecap="round"
          strokeLinejoin="round"
          pathLength={1}
          strokeDasharray={1}
          strokeDashoffset={1 - p1}
        />
        <line x1={x0} y1={y1} x2={x1} y2={y1} stroke={rgba(p.ink || "#fff", 0.14)} strokeWidth={2} />
        {p1 > 0 && <circle cx={head[0]} cy={head[1]} r={11} fill={p.accent || "#f6cf55"} />}
        {p1 > 0.55 && (
          <g opacity={ramp(local, 24, 40)}>
            <rect x={pillX} y={pillY} width={pillW} height={46} rx={12} fill={p.accent || "#f6cf55"} />
            <text
              x={pillX + pillW / 2}
              y={pillY + 32}
              textAnchor="middle"
              fontFamily={FONT}
              fontSize={28}
              fontWeight={700}
              fill="#131722"
            >
              {clipText(lastTxt, pillW - 20, 28)}
            </text>
          </g>
        )}
        {labels.map((s, i) => (
          <text
            key={`${s?.label}-${i}`}
            x={i === 0 ? x0 : x1}
            y={H - 26}
            textAnchor={i === 0 ? "start" : "end"}
            fontFamily={FONT}
            fontSize={22}
            fontWeight={700}
            fill={rgba(p.sub || "#9fb0c3", 0.9)}
          >
            {clipText(s?.label || "", (x1 - x0) * 0.45, 22)}
          </text>
        ))}
      </g>
    );
  };

  return (
    <div
      style={{
        ...rectStyle(rect),
        background: `linear-gradient(165deg, ${rgba(p.panel || "#0f1723", 0.94)}, ${rgba(p.bg, 0.9)})`,
        border: `2px solid ${rgba("#24365a", 0.95)}`,
        borderRadius: 28,
        boxShadow: "0 22px 60px rgba(0,0,0,0.45)",
        overflow: "hidden",
        boxSizing: "border-box",
      }}
    >
      <div style={{position: "absolute", left: PAD_X, top: 26, width: 6, height: titleSize + 6, borderRadius: 3, background: p.accent || "#f6cf55"}} />
      <div
        style={{
          position: "absolute",
          left: PAD_X + 18,
          top: 26,
          maxWidth: titleMax,
          fontFamily: FONT,
          fontSize: titleSize,
          lineHeight: `${titleSize + 8}px`,
          fontWeight: 700,
          color: rgba(p.ink || "#f2f6fb", 0.9),
          whiteSpace: "nowrap",
        }}
      >
        {title}
      </div>
      {chart.source && (
        <div
          style={{
            position: "absolute",
            right: PAD_X,
            top: 32,
            maxWidth: W * 0.46,
            fontFamily: FONT,
            fontSize: srcSize,
            lineHeight: `${srcSize + 6}px`,
            fontWeight: 400,
            color: rgba(p.sub || "#9fb0c3", 0.9),
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
          }}
        >
          {chart.source}
        </div>
      )}
      <svg width={W} height={H} style={{position: "absolute", left: 0, top: 0}}>
        <defs>
          <linearGradient id={`${gid}-up`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={p.up || "#3dd68c"} />
            <stop offset="100%" stopColor={rgba(p.up || "#3dd68c", 0.68)} />
          </linearGradient>
          <linearGradient id={`${gid}-down`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={p.down || "#ff6b6b"} />
            <stop offset="100%" stopColor={rgba(p.down || "#ff6b6b", 0.68)} />
          </linearGradient>
          <linearGradient id={`${gid}-line`} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#ff8a3d" />
            <stop offset="52%" stopColor={p.accent || "#f6cf55"} />
            <stop offset="100%" stopColor={p.up || "#3dd68c"} />
          </linearGradient>
          <linearGradient id={`${gid}-area`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={rgba(p.accent || "#f6cf55", 0.28)} />
            <stop offset="100%" stopColor={rgba(p.accent || "#f6cf55", 0.02)} />
          </linearGradient>
        </defs>
        {n >= 2 && (chart.kind === "bar" ? bars() : chart.kind === "line" ? line() : null)}
      </svg>
      {n >= 2 && (chart.kind === "donut" || chart.kind === "stack") ? (
        <div style={{position: "absolute", left: 0, top: y0 - 20, width: W, height: y1 - y0 + 20}}>
          <EchartsSvg kind={chart.kind} chart={chart} w={W} h={y1 - y0 + 20} g={ramp(local, 6, 34)} theme={{red: p.alert || "#CC0000", white: p.ink || "#fff", gray: p.sub || "#9fb0c3", navy: p.bg, font: FONT}} />
        </div>
      ) : null}
    </div>
  );
};
