import React from 'react';
import {Cut} from '../data';
import {FONT, abs, el, lin, mo, prog} from '../util';

export const RealChartPanel: React.FC<{cut: Cut; frame: number; sk: Record<string, any>}> = ({cut, frame, sk}) => {
  const g = el(cut, 'graph_card');
  const W = g.rect![2], H = g.rect![3];
  const padX = 120, padTop = 80, padBot = 110;
  const ser: {label: string; value: number}[] = g.series;
  const vals = ser.map((s) => s.value), lo = Math.min(...vals), hi = Math.max(...vals);
  const x = (i: number) => padX + (i * (W - 2 * padX)) / Math.max(1, ser.length - 1);
  const y = (v: number) => padTop + (1 - (v - lo) / (hi - lo || 1)) * (H - padTop - padBot);
  const pts = ser.map((s, i) => [x(i), y(s.value)]);
  let L = 0;
  for (let i = 1; i < pts.length; i++) L += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
  const p = prog(frame, mo(cut, 'graph_draw'));
  const target = L * p;
  const drawn: number[][] = [pts[0]];
  let acc = 0, head = pts[0];
  for (let i = 1; i < pts.length; i++) {
    const seg = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    if (acc + seg <= target) { drawn.push(pts[i]); head = pts[i]; acc += seg; continue; }
    const t = seg ? (target - acc) / seg : 0;
    head = [pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * t, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * t];
    drawn.push(head); break;
  }
  const poly = [...drawn, [head[0], H - padBot], [pts[0][0], H - padBot]].map((q) => q.join(',')).join(' ');
  const pm = mo(cut, 'pin_pop') as any;
  const note = prog(frame, mo(cut, 'note_rise'));
  return (
    <div style={{...abs(g.rect!), background: `rgba(${sk.panel_rgb},0.5)`, border: sk.panel_stroke, borderRadius: sk.panel_radius, overflow: 'hidden'}}>
      <svg width={W} height={H} style={{position: 'absolute', left: 0, top: 0}}>
        <polygon points={poly} fill='rgba(243,234,214,0.13)' />
        <polyline points={pts.map((q) => q.join(',')).join(' ')} fill='none' stroke={g.line.color} strokeWidth={g.line.width}
                  strokeLinecap='round' strokeLinejoin='round' strokeDasharray={L} strokeDashoffset={L * (1 - p)} />
        {g.pins.map((pin: any, k: number) => {
          const pk = lin(frame, pm.frames[k], pm.frames[k] + pm.ramp);
          return <circle key={k} cx={x(pin.i)} cy={y(ser[pin.i].value)} r={12 * pk} fill={pin.kind === 'low' ? sk.panel_accent : '#f6cf55'} />;
        })}
      </svg>
      {g.pins.map((pin: any, k: number) => {
        const pk = lin(frame, pm.frames[k], pm.frames[k] + pm.ramp);
        return <div key={k} style={{position: 'absolute', left: x(pin.i) - 150, width: 300, textAlign: 'center', top: y(ser[pin.i].value) + pin.dy - 26,
                                    fontFamily: FONT, fontWeight: 700, fontSize: 44, color: '#fff', WebkitTextStroke: '6px #10131a',
                                    paintOrder: 'stroke fill', opacity: pk}}>{pin.text}</div>;
      })}
      <div style={{position: 'absolute', right: 24, bottom: 20, display: 'flex', alignItems: 'center', gap: 10, opacity: note}}>
        <div style={{width: 4, height: 18, background: '#e0261c'}} />
        <div style={{fontFamily: FONT, fontSize: 24, color: sk.panel_sub}}>{g.source}</div>
      </div>
    </div>
  );
};
