import React from "react";
import {El} from "../data";
import {FONT, abs, lin} from "../util";

export const NewsStatRow: React.FC<{el: El; frame: number}> = ({el, frame}) => {
  const t = lin(frame, el.in ?? 0, (el.in ?? 0) + 10);
  const items = (el.items ?? []) as {label: string; value: string}[];
  return (
    <div style={{...abs(el.rect!), display: "flex", gap: el.gap ?? 12, fontFamily: FONT,
                 opacity: t, transform: `translateY(${8 * (1 - t)}px)`}}>
      {items.map((it, i) => (
        <div key={i} style={{flex: 1, background: "#f3ead6", borderRadius: 10,
                             padding: "14px 18px", boxSizing: "border-box"}}>
          <div style={{fontSize: 26, fontWeight: 700, lineHeight: "30px", color: "rgba(15,23,35,0.72)"}}>{it.label}</div>
          <div style={{fontSize: 46, fontWeight: 700, lineHeight: "56px", color: "#0f1723"}}>{it.value}</div>
        </div>
      ))}
    </div>
  );
};
