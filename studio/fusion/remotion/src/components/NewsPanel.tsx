import React from "react";
import {abs, FONT, lin} from "../util";
import {El} from "../data";

export const NewsPanel: React.FC<{el: El; frame: number; sk: Record<string, any>}> = ({el, frame, sk}) => {
  const t = lin(frame, el.in ?? 0, (el.in ?? 0) + 10);
  return (
    <div style={{...abs(el.rect!), background: `rgba(${sk.panel_rgb},${el.alpha ?? 0.86})`, borderRadius: sk.panel_radius,
                 border: sk.panel_stroke, boxSizing: "border-box", overflow: "hidden",
                 opacity: t, transform: `translateY(${12 * (1 - t)}px)`, fontFamily: FONT}}>
      {el.accent && <div style={{position: "absolute", left: 0, top: 0, bottom: 0, width: sk.panel_accent_w, background: sk.panel_accent}} />}
      {el.header && <div style={{color: sk.panel_sub, fontSize: 30, fontWeight: 700, padding: "6px 24px 0"}}>{el.header}</div>}
      {el.lines && (
        <div style={{color: sk.panel_text, fontSize: 40, fontWeight: 700, padding: "0 24px", lineHeight: 1.2}}>
          {(el.lines as string[]).map((line, i) => <div key={i}>{line}</div>)}
        </div>
      )}
    </div>
  );
};
