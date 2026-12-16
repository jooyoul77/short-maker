import React from 'react';
import {Cut, Palette} from '../data';
import {FONT, abs, el, lin, mo, prog} from '../util';

export const SplitCompare: React.FC<{cut: Cut; frame: number; pal: Palette; fs: Record<string, number>}> = ({cut, frame, pal, fs}) => {
  const row1 = el(cut, 'row1'), row2 = el(cut, 'row2');
  const vs = el(cut, 'vs_divider');
  const pill = el(cut, 'delta_pill');
  const ul = el(cut, 'underline');
  const rise = el(cut, 'rise_line');
  const bar = el(cut, 'bar_grow');

  const hi = prog(frame, mo(cut, 'row_highlight'));
  const pd = prog(frame, mo(cut, 'pill_drop_in'));
  const ud = prog(frame, mo(cut, 'underline_draw'));
  const br = prog(frame, mo(cut, 'bar_grow_draw'));

  const [tx1, ty1, tw1, th1] = row1.rect!;
  const [tx2, ty2, tw2, th2] = row2.rect!;

  return (
    <>
      <div style={{...abs(row1.rect!), background: 'rgba(243,234,214,0.18)', border: `3px solid ${pal.cream}`, borderRadius: 14, boxShadow: '0 0 12px rgba(0,0,0,0.2)'}} />
      <div style={{...abs(row2.rect!), background: 'rgba(243,234,214,0.18)', border: `3px solid ${pal.cream}`, borderRadius: 14, boxShadow: '0 0 12px rgba(0,0,0,0.2)'}} />

      <div style={{...abs(vs.rect!), background: vs.color, width: vs.width, height: vs.height, opacity: hi}} />

      <div style={{...abs(pill.rect!), background: pill.bg, color: pill.fg, fontFamily: FONT, fontWeight: 700, fontSize: pill.font,
                   lineHeight: `${pill.rect![3]}px`, textAlign: 'center', borderRadius: 48, opacity: Math.min(1, pd * 2),
                   transform: `translateY(${(1 - pd) * -60}px)`}}>{pill.text}</div>

      <div style={{...abs(ul.rect!), background: ul.color, width: `${ud * 100}%`, height: ul.height, borderRadius: 3}} />

      <div style={{...abs(bar.rect!), background: bar.color, width: `${br * 100}%`, height: bar.height, borderRadius: 3}} />

      <svg width={1920} height={1080} style={{position: 'absolute', left: 0, top: 0}}>
        {(() => {
          const rl = cut.elements.find((e) => e.id === 'rise_line');
          const x0 = rl?.x0 ?? 1230, y0 = rl?.y0 ?? 600, x1 = rl?.x1 ?? 1500, y1 = rl?.y1 ?? 410, p = rise;
          const x = x0 + (x1 - x0) * p, y = y0 + (y1 - y0) * p;
          return (
            <>
              <line x1={x0} y1={y0} x2={x} y2={y} stroke={pal.red} strokeWidth={8} strokeLinecap='round' />
              {p > 0.95 && <polygon points={`${x1},${y1 - 6} ${x1 - 34},${y1 + 4} ${x1 - 8},${y1 + 34}`} fill={pal.red} />}
            </>
          );
        })()}
      </svg>
    </>
};
