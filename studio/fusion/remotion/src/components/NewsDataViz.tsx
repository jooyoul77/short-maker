import React from "react";
import {FONT} from "../util";
import {NewsChart, clamp01, fitSize, ramp} from "../storygenNews";

/** v4 실측 시각화(SVG 직접 작도): gauge(상승 델타) · area(일별 꺾은선+핀) · weekly(주간 막대) · curve(수익률 곡선). 안전 마진 M 이상 유지. */
const C = {red: "#CC0000", white: "#FFFFFF", gray: "#C9D1DC", navy: "#0A1A2F", dim: "rgba(255,255,255,0.14)"};
const M = 64;

const Tag: React.FC<{x: number; y: number; text: string; sub?: string; fill: string; ink: string; size: number; anchor?: "start" | "middle" | "end"; W: number}> = ({x, y, text, sub, fill, ink, size, anchor = "middle", W}) => {
  const tw = Math.max(text.length, (sub || "").length) * size * 0.62 + 36;
  const h = size * (sub ? 2.5 : 1.55);
  let l = anchor === "middle" ? x - tw / 2 : anchor === "end" ? x - tw : x;
  l = Math.max(M, Math.min(W - M - tw, l));
  return (
    <g>
      <rect x={l} y={y - h / 2} width={tw} height={h} fill={fill} />
      {sub ? <text x={l + tw / 2} y={y - size * 0.18} textAnchor="middle" fontFamily={FONT} fontWeight={700} fontSize={size * 0.78} fill={ink} opacity={0.9}>{sub}</text> : null}
      <text x={l + tw / 2} y={y + (sub ? size * 0.82 : size * 0.36)} textAnchor="middle" fontFamily={FONT} fontWeight={800} fontSize={size} fill={ink}>{text}</text>
    </g>
  );
};

const GaugeViz: React.FC<{c: NewsChart; w: number; h: number; g: number}> = ({c, w, h, g}) => {
  const [lo, hi] = c.scale || [3.5, 5.5];
  const a = c.series[0].value, b = c.series[1].value;
  const cx = w / 2, cy = h * (h < 800 ? 0.9 : 0.86), r = Math.min(w / 2 - M - 60, h * (h < 800 ? 0.38 : 0.56));
  const ang = (v: number) => Math.PI * (1 - (v - lo) / (hi - lo));
  const pt = (v: number, rr = r) => [cx + rr * Math.cos(ang(v)), cy - rr * Math.sin(ang(v))];
  const cur = a + (b - a) * g;
  const arc = (v0: number, v1: number, rr: number) => {
    const [x0, y0] = pt(v0, rr), [x1, y1] = pt(v1, rr);
    return `M${x0},${y0} A${rr},${rr} 0 0 1 ${x1},${y1}`;
  };
  const sw = 54;
  const near = Math.abs(b - a) / (hi - lo) < 0.3;
  const bigT = c.delta || "";
  const [nx, ny] = pt(cur, r - sw * 1.1);
  return (
    <svg width={w} height={h}>
      <text x={w / 2} y={h * 0.2} textAnchor="middle" fontFamily={FONT} fontWeight={800} fill={C.white} fontSize={fitSize(bigT, w - M * 2 - 150, h < 800 ? 170 : 250, 120)} letterSpacing={-6} style={{paintOrder: "stroke"}} stroke="rgba(0,0,0,0.5)" strokeWidth={2}>{bigT}</text>
      <text x={w / 2} y={h * 0.2 + 56} textAnchor="middle" fontFamily={FONT} fontWeight={700} fill={C.gray} fontSize={40}>{c.gaugeTitle ?? "1년 새 10년물 변화"}</text>
      {/* 눈금 */}
      {Array.from({length: 9}, (_, i) => lo + (i * (hi - lo)) / 8).map((v, i) => {
        const [x0, y0] = pt(v, r + sw / 2 + 6), [x1, y1] = pt(v, r + sw / 2 + (i % 2 ? 18 : 30));
        return <line key={i} x1={x0} y1={y0} x2={x1} y2={y1} stroke={C.gray} strokeWidth={4} opacity={0.6} />;
      })}
      <path d={arc(lo, hi, r)} stroke={C.dim} strokeWidth={sw} fill="none" />
      <path d={arc(a, cur, r)} stroke={C.red} strokeWidth={sw} fill="none" />
      {[a, b].map((v, i) => { const [x, y] = pt(v, r); return <circle key={i} cx={x} cy={y} r={sw * 0.72} fill={i ? C.red : C.white} stroke={C.white} strokeWidth={8} />; })}
      <line x1={cx} y1={cy} x2={nx} y2={ny} stroke={C.white} strokeWidth={12} strokeLinecap="round" />
      <circle cx={cx} cy={cy} r={22} fill={C.white} />
      {(() => { const [x, y] = pt(a, r + sw * 1.45); return <Tag x={x} y={y + 8} text={`${a}${c.unit ?? "%"}`} sub={c.series[0].sub ?? "1년 전"} fill={C.white} ink={C.navy} size={46} W={w} anchor={near ? "end" : "start"} />; })()}
      {(() => { const [x, y] = pt(b, r + sw * 1.45); return <Tag x={x} y={y - 4} text={`${b}${c.unit ?? "%"}`} sub={c.series[1].sub ?? "12/23"} fill={C.red} ink={C.white} size={46} W={w} anchor={near ? "start" : "end"} />; })()}
    </svg>
  );
};

const AreaViz: React.FC<{c: NewsChart; w: number; h: number; g: number}> = ({c, w, h, g}) => {
  const s = c.series, n = s.length;
  const vs = s.map((p) => p.value);
  const mn = Math.min(...vs), mx = Math.max(...vs);
  const L = M, R = w - M, T = 200, B = h - 215;
  const X = (i: number) => L + ((R - L) * i) / (n - 1);
  const Y = (v: number) => B - ((B - T) * (v - mn)) / (mx - mn);
  const k = Math.max(2, Math.floor(n * g));
  const pts = s.slice(0, k).map((p, i) => `${X(i)},${Y(p.value)}`);
  const id = "ag" + n;
  return (
    <svg width={w} height={h}>
      <defs><linearGradient id={id} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#FFFFFF" stopOpacity="0.30" /><stop offset="1" stopColor="#FFFFFF" stopOpacity="0" /></linearGradient></defs>
      {[0, 0.25, 0.5, 0.75, 1].map((t, i) => <line key={i} x1={L} x2={R} y1={T + (B - T) * t} y2={T + (B - T) * t} stroke={C.white} opacity={0.12} strokeWidth={2} />)}
      <polygon points={`${X(0)},${B} ${pts.join(" ")} ${X(k - 1)},${B}`} fill={`url(#${id})`} />
      <polyline points={pts.join(" ")} fill="none" stroke={C.white} strokeWidth={7} strokeLinejoin="round" strokeLinecap="round" />
      {(c.pins || []).map((p, j) => {
        if (p.i >= k) return null;
        const x = X(p.i), y = Y(s[p.i].value);
        const low = p.tone === "low", now = p.tone === "now";
        const ty = low ? y + 96 : now ? y + 106 : y - 96;  // now 배지: 꺾은선 끝과 겹침 방지 하단 +10px
        return (
          <g key={j}>
            <line x1={x} y1={y} x2={x} y2={ty + (low || now ? -42 : 42)} stroke={now ? C.white : low ? C.white : C.red} strokeWidth={4} opacity={0.8} />
            <circle cx={x} cy={y} r={20} fill={low ? C.white : C.red} stroke={C.white} strokeWidth={7} />
            <Tag x={now ? x + 8 : x} y={ty} text={`${s[p.i].value}%`} sub={p.label} fill={low ? C.white : C.red} ink={low ? C.navy : C.white} size={40} W={w} anchor={now ? "end" : "middle"} />
          </g>
        );
      })}
      <text x={L} y={h - 24} fontFamily={FONT} fontWeight={700} fontSize={28} fill={C.gray}>{c.startLabel ?? `1년 전 ${s[0].label}`}</text>
      <text x={R} y={h - 22} textAnchor="end" fontFamily={FONT} fontWeight={700} fontSize={28} fill={C.gray}>{s[n - 1].label}</text>
    </svg>
  );
};

const WeeklyViz: React.FC<{c: NewsChart; w: number; h: number; g: number}> = ({c, w, h, g}) => {
  const s = c.series, n = s.length;
  const [lo, hi] = c.scale || [15, 22];
  const L = M + 70, R = w - M, T = 70, B = h - 80;
  const bw = ((R - L) / n) * 0.66;
  const Y = (v: number) => B - ((B - T) * (v - lo)) / (hi - lo);
  const SF = c.suffix ?? "만";
  const ticks = (c.ticks ?? [lo + 1, 18, 20, hi - 1]).filter((v, i, a) => a.indexOf(v) === i);
  return (
    <svg width={w} height={h}>
      {ticks.map((v, i) => (
        <g key={i}><line x1={L - 10} x2={R} y1={Y(v)} y2={Y(v)} stroke={C.white} opacity={0.16} strokeWidth={2} />
          <text x={L - 18} y={Y(v) + 10} textAnchor="end" fontFamily={FONT} fontWeight={700} fontSize={28} fill={C.gray}>{v}{SF}</text></g>
      ))}
      {s.map((p, i) => {
        const x = L + ((R - L) * (i + 0.5)) / n - bw / 2;
        const gi = clamp01(g * 1.4 - (i / n) * 0.4);
        const top = Y(p.value), hh = (B - top) * gi;
        const on = i === c.hi, prev = i === c.prevHi;
        return (
          <g key={i}>
            <rect x={x} y={B - hh} width={bw} height={hh} fill={on ? C.red : prev ? C.gray : C.white} opacity={on || prev ? 1 : 0.55} />
            {(i === 0 || i === n - 1 || prev || c.allLabels) ? <text x={x + bw / 2} y={B + 40} textAnchor="middle" fontFamily={FONT} fontWeight={700} fontSize={26} fill={on ? C.white : C.gray}>{p.label}</text> : null}
            {on && gi > 0.9 ? <Tag x={x + bw / 2} y={top - 70} text={`${p.value}${SF}`} sub={c.hiSub ?? "12/12 마감 주"} fill={C.red} ink={C.white} size={44} W={w} anchor="end" /> : null}
            {prev && gi > 0.9 ? <Tag x={x + bw / 2} y={top - 70} text={`${p.value}${SF}`} sub={c.prevSub ?? "직전 주"} fill={C.white} ink={C.navy} size={36} W={w} /> : null}
          </g>
        );
      })}
      <line x1={L - 10} x2={R} y1={B} y2={B} stroke={C.white} strokeWidth={3} opacity={0.5} />
    </svg>
  );
};

const CurveViz: React.FC<{c: NewsChart; w: number; h: number; g: number}> = ({c, w, h, g}) => {
  const s = c.series, n = s.length;
  const vs = s.map((p) => p.value);
  const mn = Math.min(...vs) - 0.25, mx = Math.max(...vs) + 0.2;
  const L = M + 40, R = w - M - 40, T = 270, B = h - 110;
  const X = (i: number) => L + ((R - L) * i) / (n - 1);
  const Y = (v: number) => B - ((B - T) * (v - mn)) / (mx - mn);
  const path = s.map((p, i) => `${i ? "L" : "M"}${X(i)},${Y(p.value)}`).join(" ");
  const len = (R - L) * 1.4;
  const hot = (label: string) => label === "10년물" || label === "30년물";
  return (
    <svg width={w} height={h}>
      <text x={M} y={90} fontFamily={FONT} fontWeight={800} fontSize={48} fill={C.white}>미 국채 수익률 곡선</text>
      <text x={M} y={140} fontFamily={FONT} fontWeight={700} fontSize={32} fill={C.gray}>12/23 · 만기가 길수록 금리↑</text>
      {[0, 0.33, 0.66, 1].map((t, i) => <line key={i} x1={L - 20} x2={R + 20} y1={T + (B - T) * t} y2={T + (B - T) * t} stroke={C.white} opacity={0.13} strokeWidth={2} />)}
      <path d={path} fill="none" stroke={C.white} strokeWidth={9} strokeLinejoin="round" strokeLinecap="round" strokeDasharray={len} strokeDashoffset={len * (1 - ramp(g * 38, 0, 36))} />
      {s.map((p, i) => {
        const x = X(i), y = Y(p.value), on = hot(p.label), is30 = p.label === "30년물";
        const o = clamp01(g * 1.6 - i * 0.25);
        return (
          <g key={i} opacity={o}>
            <line x1={x} x2={x} y1={y} y2={B} stroke={C.white} opacity={0.18} strokeWidth={3} strokeDasharray="8 8" />
            <circle cx={x} cy={y} r={on ? 24 : 16} fill={is30 ? C.red : on ? C.white : C.navy} stroke={C.white} strokeWidth={7} />
            <Tag x={x} y={y - 74} text={`${p.value.toFixed(2)}%`} fill={is30 ? C.red : on ? C.white : "rgba(16,40,74,0.95)"} ink={on && !is30 ? C.navy : C.white} size={on ? 44 : 36} W={w} />
            <text x={x} y={B + 56} textAnchor="middle" fontFamily={FONT} fontWeight={800} fontSize={36} fill={on ? C.white : C.gray}>{p.label}</text>
          </g>
        );
      })}
    </svg>
  );
};


const DivergeViz: React.FC<{c: NewsChart; w: number; h: number; g: number}> = ({c, w, h, g}) => {
  const s = c.series, n = s.length;
  const [lo, hi] = c.scale || [-5, 5];
  const L = M, R = w - M, T = 150, B = h - 70;
  const Y = (v: number) => T + ((B - T) * (hi - v)) / (hi - lo);
  const y0 = Y(0), bw = ((R - L) / n) * 0.52;
  return (
    <svg width={w} height={h}>
      <line x1={L} x2={R} y1={y0} y2={y0} stroke={C.white} strokeWidth={4} opacity={0.7} />
      <text x={L} y={y0 - 10} fontFamily={FONT} fontWeight={700} fontSize={26} fill={C.gray}>0%</text>
      {s.map((p, i) => {
        const x = L + ((R - L) * (i + 0.5)) / n - bw / 2, up = p.value >= 0, gi = clamp01(g * 1.3 - i * 0.2);
        const yv = y0 + (Y(p.value) - y0) * gi, top = Math.min(y0, yv), hh = Math.abs(yv - y0);
        const tx = x + bw / 2, ty = up ? top - 78 : top + hh + 78;
        return (
          <g key={i}>
            <rect x={x} y={top} width={bw} height={hh} fill={up ? C.white : C.red} />
            {gi > 0.85 ? <Tag x={tx} y={ty} text={`${p.value > 0 ? "+" : ""}${p.value}%`} sub={p.label} fill={up ? C.white : C.red} ink={up ? C.navy : C.white} size={50} W={w} /> : null}
          </g>
        );
      })}
    </svg>
  );
};

export const VIZ_KINDS = ["gauge", "area", "weekly", "curve", "diverge"];

export const NewsDataViz: React.FC<{chart: NewsChart; w: number; h: number; g: number}> = ({chart, w, h, g}) => {
  const p = {c: chart, w, h, g: clamp01(g)};
  return (
    <div style={{position: "absolute", left: 0, top: 0, width: w, height: h}}>
      {chart.kind === "gauge" ? <GaugeViz {...p} /> : chart.kind === "area" ? <AreaViz {...p} /> : chart.kind === "weekly" ? <WeeklyViz {...p} /> : chart.kind === "diverge" ? <DivergeViz {...p} /> : <CurveViz {...p} />}
    </div>
  );
};
