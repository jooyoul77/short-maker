import React from "react";
import {Cut, Palette} from "../data";
import {FONT, abs, el, lin, mo, prog} from "../util";

export const CompareTable: React.FC<{cut: Cut; frame: number; pal: Palette; fs: Record<string, number>}> = ({cut, frame, pal, fs}) => {
  const table = el(cut, "table"), rows = [el(cut, "row1"), el(cut, "row2")];
  const pill = el(cut, "delta_pill"), ul = el(cut, "underline");
  const hi = prog(frame, mo(cut, "row_highlight"));
  const rise = prog(frame, mo(cut, "rise_line_draw"));
  const pd = prog(frame, mo(cut, "pill_drop_in"));
  const bs = cut.motion.find((m) => m.id === "bar_grow");
  const bp = bs ? lin(frame, bs.from as number, bs.to as number) : 0;
  const ud = prog(frame, mo(cut, "underline_draw"));
  const [tx, ty, tw, th] = table.rect!;
  return (
    <>
      <div style={{...abs(table.rect!), background: "rgba(12,8,48,0.86)", border: `4px solid ${pal.cream}`, borderRadius: 20}} />
      {rows.map((r, i) => {
        const top = r.y - 70;
        return (
          <div key={r.id} style={{position: "absolute", left: tx + 24, top, width: tw - 48, height: 140, display: "flex", alignItems: "center",
                                  background: i === 0 ? `rgba(243,234,214,${0.18 * hi})` : "transparent", borderRadius: 12,
                                  color: r.color, fontFamily: FONT, fontWeight: 700}}>
            <div style={{width: 300, paddingLeft: 40, fontSize: fs.table_label + 8}}>{r.cells[0]}</div>
            <div style={{position: "relative", fontSize: fs.table_value}}>
              {r.cells[1]}
              {i === 1 && <div style={{position: "absolute", left: 0, bottom: -8, height: ul.width, width: `${ud * 100}%`, background: ul.color, borderRadius: 3}} />}
              {i === 1 && bp > 0 && <div style={{position: "absolute", left: 0, bottom: -18, height: 6, width: `${bp * 100}%`, background: "#f6cf55", borderRadius: 3}} />}
            </div>
          </div>
        );
      })}
      <svg width={1920} height={1080} style={{position: "absolute", left: 0, top: 0}}>
        {(() => {
          const rl = cut.elements.find((e) => e.id === "rise_line");
          const x0 = rl?.x0 ?? 1230, y0 = rl?.y0 ?? 600, x1 = rl?.x1 ?? 1500, y1 = rl?.y1 ?? 410, p = rise;
          const x = x0 + (x1 - x0) * p, y = y0 + (y1 - y0) * p;
          return <>
            <line x1={x0} y1={y0} x2={x} y2={y} stroke={pal.red} strokeWidth={8} strokeLinecap="round" />
            {p > 0.95 && <polygon points={`${x1},${y1 - 6} ${x1 - 34},${y1 + 4} ${x1 - 8},${y1 + 34}`} fill={pal.red} />}
          </>;
        })()}
      </svg>
      <div style={{...abs(pill.rect!), background: pill.bg, color: pill.fg, fontFamily: FONT, fontWeight: 700, fontSize: pill.font,
                   lineHeight: `${pill.rect![3]}px`, textAlign: "center", borderRadius: 48, opacity: Math.min(1, pd * 2),
                   transform: `translateY(${(1 - pd) * -60}px)`}}>{pill.text}</div>
    </>
  );
};
