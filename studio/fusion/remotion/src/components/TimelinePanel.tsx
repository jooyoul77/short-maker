import React from 'react';
import {interpolate, Easing} from 'remotion';
import {Cut, Palette} from '../data';
import {FONT, abs, el, lin, mo} from '../util';

export const TimelinePanel: React.FC<{cut: Cut; frame: number; sk: Record<string, any>; pal: Palette; fs: Record<string, number>}> = ({cut, frame, sk, pal, fs}) => {
  const chain = el(cut, 'chain');
  const dl = el(cut, 'defense_line');
  const note = el(cut, 'chart_note');
  const nl = mo(cut, 'node_light');
  const q = mo(cut, 'qmark_pop');
  const df = mo(cut, 'dashed_flow');

  const lit = (k: number) => lin(frame, nl.frames![k], nl.frames![k] + (nl.ramp || 12));
  const nodes: any[] = chain.nodes;
  const qs = interpolate(frame, [q.from as number, ((q.from as number) + (q.to as number)) / 2, q.to as number],
    [0.88, 1.06, 1.0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  const flow = Math.max(0, frame - (df.from as number)) * (df.speed_px_per_frame || 3);
  const [dx, dy, dw] = dl.rect!;
  const sl = cut.elements.find((e: any) => e.id === 'section_label') as any;

  return (
    <>
      <svg width={1920} height={1080} style={{position: 'absolute', left: 0, top: 0}}>
        <line x1={chain.axis.x0} y1={chain.axis.y} x2={chain.axis.x1} y2={chain.axis.y} stroke='rgba(243,234,214,0.35)' strokeWidth={6} strokeLinecap='round' />
        {(chain.edges as number[][]).map(([a, b]) => {
          const A = nodes[a - 1], B = nodes[b - 1], p = lit(b - 1);
          const x0 = A.x + A.r + 6, x1 = B.x - B.r - 6;
          return (
            <line
              key={`${a}-${b}`}
              x1={x0}
              y1={A.y}
              x2={x0 + (x1 - x0) * p}
              y2={A.y}
              stroke={pal.cream}
              strokeWidth={chain.edge_width}
              strokeLinecap="round"
            />
          );
        })}
        <line
          x1={dx}
          y1={dy + 3}
          x2={dx + dw}
          y2={dy + 3}
          stroke={pal.red}
          strokeWidth={6}
          strokeDasharray={dl.dash.join(' ')}
          strokeDashoffset={-flow}
        />
      </svg>
      {nodes.map((n, k) => {
        const p = lit(k), last = k === nodes.length - 1;
        const isQ = (n.label as string).endsWith('?');
        const label = n.label as string;
        return (
          <React.Fragment key={n.i}>
            <div style={{
              position: 'absolute',
              left: n.x - n.r,
              top: n.y - n.r,
              width: n.r * 2,
              height: n.r * 2,
              borderRadius: '50%',
              background: p > 0 ? '#f3ead6' : 'rgba(243,234,214,0.16)',
              border: `6px solid ${p > 0.5 ? sk.panel_accent : 'rgba(243,234,214,0.4)'}`,
              boxSizing: 'border-box',
              transform: `scale(${(0.94 + 0.06 * p) * (isQ ? qs : 1)})`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#0f1723',
              fontFamily: FONT,
              fontWeight: 700,
              fontSize: 60,
            }}>
              <span style={{opacity: p}}>{n.i}</span>
            </div>
            <div style={{
              position: 'absolute',
              left: n.x - 210,
              top: n.y + n.r + 18,
              width: 420,
              textAlign: 'center',
              fontFamily: FONT,
              fontWeight: 700,
              fontSize: 40,
              color: '#f3ead6',
              opacity: 0.35 + 0.65 * p,
              whiteSpace: 'nowrap',
            }}>
              {label}
            </div>
            <div style={{position: 'absolute', left: n.x - 100, top: n.y - n.r - 56, width: 200, height: 44, lineHeight: '44px', textAlign: 'center', fontFamily: FONT, fontSize: 30, color: '#fff', background: sk.rail_past_bg, border: '1px solid rgba(255,255,255,0.18)', borderRadius: 6}}>{n.chip}</div>
          </React.Fragment>
        );
      })}
      <div style={{
        position: 'absolute',
        left: dx,
        top: dy - 62,
        fontFamily: FONT,
        fontWeight: 700,
        fontSize: fs.node_label,
        color: pal.cream,
      }}>
        {dl.text}
      </div>
      {sl && (
        <div style={{...abs(sl.rect), fontFamily: FONT, fontWeight: 700, fontSize: sl.font ?? 44, color: sl.color, whiteSpace: 'nowrap'}}>{sl.text}</div>
      )}
      <div style={{...abs(note.rect!), fontFamily: FONT, fontSize: note.font, color: note.color, whiteSpace: 'nowrap'}}>
        {note.text}
      </div>
    </>
  );
};