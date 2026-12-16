import React from 'react';
import {Cut, Palette} from '../data';
import {FONT, abs, el, hasEl, mo, prog} from '../util';

export const SplitCompare: React.FC<{cut: Cut; frame: number; sk: Record<string, any>; pal: Palette}> = ({cut, frame, sk, pal}) => {
  const hi = prog(frame, mo(cut, 'row_highlight')), sp = prog(frame, mo(cut, 'split_in'));
  const ud = prog(frame, mo(cut, 'underline_draw')), bp = prog(frame, mo(cut, 'bar_grow'));
  const pd = prog(frame, mo(cut, 'pill_drop_in')), rise = prog(frame, mo(cut, 'rise_line_draw'));
  const vs = el(cut, 'vs_divider'), pill = el(cut, 'delta_pill'), ul = el(cut, 'underline'), rl = el(cut, 'rise_line');
  const card = (id: string) => {
    const r = el(cut, id), left = r.side === 'left', p = left ? hi : sp;
    const ink = '#3b4452', pad = {padding: '0 26px'};
    return (
      <div key={id} style={{...abs(r.rect!), background: '#f3ead6', borderRadius: sk.panel_radius ?? 14, border: `3px solid ${left ? '#e0261c' : '#f6cf55'}`,
                            overflow: 'hidden', boxSizing: 'border-box', fontFamily: FONT, opacity: p, transform: `translateX(${(1 - p) * (left ? -60 : 60)}px)`}}>
        <div style={{width: 180, height: 56, lineHeight: '56px', textAlign: 'center', fontSize: 32, fontWeight: 700,
                     background: left ? '#e0261c' : '#f6cf55', color: left ? '#fff' : '#0f1723'}}>{r.header}</div>
        <div style={{...pad, marginTop: 18, fontSize: 34, color: ink}}>{r.chip}</div>
        <div style={{...pad, position: 'relative', fontSize: 96, lineHeight: 1.05, fontWeight: 700, color: '#0f1723'}}>
          <span style={{position: 'relative'}}>{r.value}
            {!left && <div style={{position: 'absolute', left: 0, bottom: -4, height: ul.width, width: `${ud * 100}%`, background: ul.color, borderRadius: 3}} />}
            {!left && <div style={{position: 'absolute', left: 0, bottom: -14, height: 6, width: `${bp * 100}%`, background: '#f6cf55', borderRadius: 3}} />}
          </span>
        </div>
        <div style={{...pad, marginTop: 20, fontSize: 30, color: ink}}>{r.note}</div>
      </div>
    );
  };
  const x = rl.x0 + (rl.x1 - rl.x0) * rise, y = rl.y0 + (rl.y1 - rl.y0) * rise;
  return (
    <>
      {card('row1')}
      {card('row2')}
      {hasEl(cut, 'vs_divider') && <div style={{...abs(vs.rect!), background: vs.color, opacity: hi}} />}
      <svg width={1920} height={1080} style={{position: 'absolute', left: 0, top: 0}}>
        <line x1={rl.x0} y1={rl.y0} x2={x} y2={y} stroke={pal.red} strokeWidth={8} strokeLinecap='round' />
        {rise > 0.95 && <polygon points={`${rl.x1},${rl.y1 - 6} ${rl.x1 - 34},${rl.y1 + 4} ${rl.x1 - 8},${rl.y1 + 34}`} fill={pal.red} />}
      </svg>
      <div style={{...abs(pill.rect!), background: pill.bg, color: pill.fg, fontFamily: FONT, fontWeight: 700, fontSize: pill.font,
                   lineHeight: `${pill.rect![3]}px`, textAlign: 'center', borderRadius: 48, opacity: Math.min(1, pd * 2),
                   transform: `translateY(${(1 - pd) * -60}px)`}}>{pill.text}</div>
    </>
  );
};
