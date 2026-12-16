import React from "react";
import {abs, FONT, lin} from "../util";
import {El} from "../data";

export const NewsPanel: React.FC<{el: El; frame: number; pal: Record<string, string>}> = ({el, frame}) => {
  const t = lin(frame, el.in ?? 0, (el.in ?? 0) + 10);
  return (
    <div style={{...abs(el.rect!), background: `rgba(15,23,35,${el.alpha ?? 0.86})`, borderRadius: 18,
                 border: "2px solid rgba(243,234,214,0.22)", boxSizing: "border-box", overflow: "hidden",
                 opacity: t, transform: `translateY(${12 * (1 - t)}px)`, fontFamily: FONT}}>
      {el.accent && <div style={{position: "absolute", left: 0, top: 0, bottom: 0, width: 8, background: "#f6cf55"}} />}
      {el.header && <div style={{color: "#bfc7d2", fontSize: 30, fontWeight: 700, padding: "6px 24px 0"}}>{el.header}</div>}
      {el.lines && (
        <div style={{color: "#f3ead6", fontSize: 40, fontWeight: 700, padding: "0 24px", lineHeight: 1.2}}>
          {(el.lines as string[]).map((line, i) => <div key={i}>{line}</div>)}
        </div>
      )}
    </div>
  );
};
