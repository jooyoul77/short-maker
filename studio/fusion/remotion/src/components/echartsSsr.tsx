import React from "react";
import * as echarts from "echarts/core";
import {BarChart, LineChart, PieChart} from "echarts/charts";
import {GraphicComponent, GridComponent} from "echarts/components";
import {SVGRenderer} from "echarts/renderers";
import {NewsChart} from "../storygenNews";

echarts.use([BarChart, LineChart, PieChart, GridComponent, GraphicComponent, SVGRenderer]);

export type SsrKind = "donut" | "stack" | "bar" | "line";
export type SsrTheme = {red: string; white: string; gray: string; navy: string; font: string};

const clamp = (v: number) => Math.max(0, Math.min(1, v));

/**
 * ECharts SSR: DOM 없이 `renderToSVGString()` 으로 SVG 문자열을 얻는다 (animation:false, 진행률 g 는 프레임에서 계산).
 * 축 눈금·축 숫자는 그리지 않는다(컷당 1포인트 규칙). 값 라벨·항목 이름만 표기.
 */
export const renderChartSvg = (kind: SsrKind, chart: NewsChart, w: number, h: number, g: number, t: SsrTheme): string => {
  const s = chart.series;
  const unit = chart.unit || "";
  const base = {animation: false, backgroundColor: "transparent", textStyle: {fontFamily: t.font}};
  const fmt = (v: number) => `${Number.isInteger(v) ? v : +v.toFixed(2)}${unit}`;
  const max = Math.max(...s.map((x) => x.value), 0.0001);
  const k = Math.max(1, h / 520); // 큰 패널(데이터 컷)에서는 글자·막대 굵기를 키운다
  const dm = Math.min(w, h);
  let option: any;
  if (kind === "donut") {
    const total = s.reduce((a, x) => a + x.value, 0) || 1;
    const lead = s[0];
    option = {
      ...base,
      graphic: [
        {type: "text", left: "center", top: "38%", style: {text: `${(+(lead.value / total * 100).toFixed(1) * g).toFixed(1)}%`, fill: t.white, font: `800 ${Math.round(dm * 0.17)}px ${t.font}`, textAlign: "center"}},
        {type: "text", left: "center", top: "62%", style: {text: lead.label, fill: t.gray, font: `700 ${Math.round(dm * 0.06)}px ${t.font}`, textAlign: "center"}},
      ],
      series: [{
        type: "pie", radius: ["60%", "96%"], center: ["50%", "50%"], startAngle: 90, clockwise: true, silent: true,
        label: {show: false}, labelLine: {show: false}, itemStyle: {borderColor: t.navy, borderWidth: 4},
        data: [
          ...s.map((x, i) => ({name: x.label, value: x.value * (i === 0 ? g : 1), itemStyle: {color: i === 0 ? t.red : "rgba(255,255,255,0.22)"}})),
        ].map((d, i) => (i === 0 ? d : {...d, value: d.value})),
      }],
    };
  } else if (kind === "stack") {
    const total = s.reduce((a, x) => a + x.value, 0);
    option = {
      ...base,
      grid: {left: 12, right: 12, top: h * 0.3, bottom: h * 0.22},
      xAxis: {type: "value", show: false, min: 0, max: total},
      yAxis: {type: "category", show: false, data: ["합계"]},
      series: s.map((x, i) => ({
        type: "bar", stack: "t", silent: true, barWidth: Math.min(h * 0.3, 420), name: x.label, data: [x.value * g],
        itemStyle: {color: i === 0 ? t.red : t.white},
        label: {show: g > 0.6, position: "inside", formatter: `${x.label}\n${fmt(x.value)}`, color: i === 0 ? t.white : t.navy, fontWeight: 800, fontSize: Math.round(Math.min(h * 0.085, w * 0.05)), fontFamily: t.font},
      })),
      graphic: [{type: "text", left: "center", top: "6%", style: {text: `합계 약 ${(+total.toFixed(2) * g).toFixed(1)}${unit}`, fill: t.white, font: `800 ${Math.round(Math.min(h * 0.13, w * 0.075))}px ${t.font}`, textAlign: "center"}}],
    };
  } else if (kind === "line") {
    const pos = g * (s.length - 1);
    const data = s.map((x, i) => (i <= Math.floor(pos) ? x.value : i - 1 < pos ? s[i - 1].value + (x.value - s[i - 1].value) * (pos - (i - 1)) : null));
    const last = Math.min(s.length - 1, Math.ceil(pos - 1e-9));
    option = {
      ...base,
      grid: s.length <= 3 ? {left: 190, right: w * 0.26, top: 120, bottom: 120} : {left: 30, right: w * 0.26, top: 30, bottom: 56},
      xAxis: {type: "category", data: s.map((x) => x.label), boundaryGap: false, axisLine: {lineStyle: {color: t.gray, opacity: 0.4}}, axisTick: {show: false}, axisLabel: {show: s.length > 3, color: t.gray, fontWeight: 700, fontSize: 28 * k, fontFamily: t.font}},
      yAxis: {type: "value", show: false, min: Math.min(...s.map((x) => x.value)) - (s.length <= 3 ? 1.6 : 0.5), max: s.length <= 3 ? Math.max(...s.map((x) => x.value)) + 0.9 : max},
      series: [{type: "line", silent: true, data: s.length <= 3 ? data.map((v, i) => (v == null ? null : {value: v, symbolSize: (i === 0 ? 46 : 30) * k, itemStyle: {color: i === 0 ? t.red : t.white, borderColor: t.white, borderWidth: 6},
          label: {show: true, position: i === 0 ? "bottom" : "top", distance: 14, formatter: `${s[i].label}\n${+s[i].value.toFixed(2)}${unit}`, color: i === 0 ? t.red : t.white, backgroundColor: i === 0 ? t.white : t.red, padding: [6, 14], fontWeight: 800, fontSize: Math.round(30 * k), fontFamily: t.font, lineHeight: Math.round(36 * k)}})) : data, lineStyle: {color: t.white, width: 10 * k, cap: "round"}, symbolSize: 26 * k, itemStyle: {color: t.red, borderColor: t.white, borderWidth: 5},
        showSymbol: true, endLabel: {show: false}}],
      graphic: [{type: "text", right: 24, top: "36%", style: {text: `${(s[last].value >= 0 && unit === "%p" ? "+" : "")}${fmt(+(data[last] as number).toFixed(2))}`, fill: t.white, font: `800 ${Math.round(52 * k)}px ${t.font}`, textAlign: "right"}}],
    };
  } else {
    const n = Math.min(4, s.length);
    option = {
      ...base,
      grid: {left: 220 * k, right: 230 * k, top: 24, bottom: 24},
      xAxis: {type: "value", show: false, min: 0, max},
      yAxis: {type: "category", inverse: true, data: s.slice(0, n).map((x) => x.label), axisLine: {show: false}, axisTick: {show: false}, axisLabel: {color: t.white, fontWeight: 700, fontSize: 34 * k, fontFamily: t.font, width: 200 * k, overflow: "truncate"}},
      series: [{type: "bar", silent: true, barWidth: Math.min(70 * k, (h - 48) / n * 0.62), showBackground: true, backgroundStyle: {color: "rgba(255,255,255,0.1)"},
        data: s.slice(0, n).map((x, i) => ({value: x.value * clamp(g * 1.25 - i * 0.08), itemStyle: {color: x.value === max ? t.red : t.white}})),
        label: {show: true, position: "right", color: t.white, fontWeight: 800, fontSize: 46 * k, fontFamily: t.font, formatter: (p: any) => fmt(+(+p.value).toFixed(2))}}],
    };
  }
  const chartInst = echarts.init(null as any, null, {renderer: "svg", ssr: true, width: w, height: h});
  chartInst.setOption(option);
  const svg = chartInst.renderToSVGString();
  chartInst.dispose();
  return svg;
};

export const EchartsSvg: React.FC<{kind: SsrKind; chart: NewsChart; w: number; h: number; g: number; theme: SsrTheme}> = ({kind, chart, w, h, g, theme}) => (
  <div style={{position: "absolute", left: 0, top: 0, width: w, height: h}} dangerouslySetInnerHTML={{__html: renderChartSvg(kind, chart, w, h, clamp(g), theme)}} />
);
