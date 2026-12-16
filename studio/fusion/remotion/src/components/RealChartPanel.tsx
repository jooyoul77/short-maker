import React from 'react';
import {Cut, Palette} from '../data';
import {abs, el, lin, mo, prog} from '../util';

export const RealChartPanel: React.FC<{cut: Cut; frame: number; sk: any; pal: Palette}> = ({cut, frame,e, sk, pal}) => {
  const card = el(cut, 'graph_card');
  const p = prog(frame, mo(cut, 'graph_draw'));
  const rect = card.rect;
  const width = rect[2];
  const height = rect[3];
  const margin = {top: 80, bottom: 110, left: 120, right: 120};
  const chartWidth = width - margin.left - margin.right;
  const chartHeight = height - margin.top - margin.bottom;
  const xScale = (d: number) => ((d - min) / (max - min)) * chartWidth;
  const yScale = (d: number) => chartHeight - ((d - min) / (max - min)) * chartHeight;
  const series = cut.elements.filter(e => e.id.startsWith('series'));
  const min = Math.min(...series.map(s => s.value));
  const max = Math.max(...series.map(s => s.value));
  const points = series.map(s => ({x: xScale(s.value), y: yScale(s.value)}));
  const line = (
    <polyline
      points={points.map(p => `${p.x},${p.y}`).join(' ')}
      fill='none'
      stroke={sk.panel_accent}
      strokeWidth={2}
      strokeLinecap='round'
      strokeLinejoin='round'
    />
  );
  const fill = (
    <polygon
      points={[
        ...points.map(p => `${p.x},${p.y}`),
        `${points[points.length - 1].x},${chartHeight}`,
        `${points[0].x},${chartHeight}`
      ].join(' ')}
      fill={`rgba(243,234,214,0.13)`}
      opacity={p}
    />
  );
  const pin = (
    <circle
      cx={points[points.length - 1].x}
      cy={points[points.length - 1].y}
      r={12}
      fill={sk.panel_accent}
      stroke={sk.panel_accent}
      strokeWidth={2}
    >
      <text x={points[points.length - 1].x} y={points[points.length - 1].y} dy={12} fill='#fff' fontSize={44} textAnchor='middle' dominantBaseline='middle'>
        {series[series.length - 1].value}
      </text>
    </circle>
  );
  const sourceBadge = (
    <div style={{
      position: 'absolute',
      bottom: 24,
      right: 24,
      fontSize: 24,
      color: sk.panel_sub,
      borderLeft: '4px solid #e0261c',
      opacity: p
    }}>
      출처: 이데일리
    </div>
  );
  const background = (
    <div style={{
      ...abs(rect),
      background: `rgba(${sk.panel_rgb},0.5)`,
      border: `3px solid ${sk.panel_stroke}`,
      borderRadius: sk.panel_radius
    }}>
      {line}
      {fill}
      {pin}
      {sourceBadge}
    </div>
  );
  return (
    <div style={{position: 'absolute', left: rect[0], top: rect[1], width: rect[2], height: rect[3]}}>
      {background}
    </div>
  );
};

// TODO: Add more implementation details based on the spec.